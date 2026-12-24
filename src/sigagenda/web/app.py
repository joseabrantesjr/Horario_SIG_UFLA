"""Aplicativo web local (WSGI puro, sem dependencias) - wizard didatico (F4-E6, F4-E11, F4-E12)."""
from __future__ import annotations
import hmac
import html
import json
import re
import secrets
import time
import uuid
from datetime import date, datetime
from email.parser import BytesParser
from email.policy import HTTP
from http.cookies import SimpleCookie
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs

from .. import __version__
from ..calendar_ufla.loader import CalendarError, current_term, list_terms, load_term
from ..domain.generator import generate
from ..domain.models import WEEKDAYS_PT, Occurrence
from ..providers.csv_google import CsvGoogleProvider
from ..providers.ics import IcsProvider
from ..sig.client import AuthError, SigUnavailable, fetch_schedule_html
from ..sig.parser import ParseError, parse_schedule
from ..storage.db import Database
from .validation import check_hhmm, validate_fields

MAX_BODY = 2 * 1024 * 1024
TEMPLATES = {"{code} - {name} ({turma})": "CÓDIGO - Disciplina (Turma)", "{name} ({turma})": "Disciplina (Turma)",
             "{code} - {name}": "CÓDIGO - Disciplina"}
e = html.escape
CSS = """body{font:16px/1.5 system-ui,sans-serif;max-width:60rem;margin:0 auto;padding:1rem;color:#111;background:#fff}
a{color:#0b4fa8}h1{font-size:1.6rem}table{border-collapse:collapse;width:100%}th,td{border:1px solid #888;padding:.35rem;text-align:left}
.btn,button{background:#0b4fa8;color:#fff;border:0;padding:.55rem 1rem;border-radius:4px;font-size:1rem;cursor:pointer;text-decoration:none;display:inline-block}
.btn.sec,button.sec{background:#fff;color:#0b4fa8;border:2px solid #0b4fa8}button.danger{background:#a40000}
:focus{outline:3px solid #ffb000;outline-offset:2px}.err{background:#fde8e8;border:2px solid #a40000;padding:.6rem}.ok{background:#e6f4ea;border:2px solid #14632b;padding:.6rem}
.steps{display:flex;gap:.5rem;list-style:none;padding:0;flex-wrap:wrap}.steps li{padding:.2rem .6rem;border:1px solid #888;border-radius:1rem}.steps .on{background:#0b4fa8;color:#fff}
label{display:block;margin:.5rem 0 .1rem}input,select,textarea{font:inherit;padding:.3rem;max-width:100%}.skip{position:absolute;left:-999px}.skip:focus{left:0}
details{margin:1rem 0}.muted{color:#444}"""
STEPS_LABELS = ["1 Horário", "2 Disciplinas", "3 Período", "4 Conferir", "5 Exportar"]


class Resp:
    def __init__(self, body="", status="200 OK", ctype="text/html; charset=utf-8", headers=None, raw: Optional[bytes] = None):
        self.status, self.ctype, self.headers = status, ctype, list(headers or [])
        self.raw = raw if raw is not None else body.encode("utf-8")


def redirect(to: str) -> Resp:
    return Resp(status="303 See Other", headers=[("Location", to)])


class Req:
    def __init__(self, environ):
        self.env = environ
        self.method = environ["REQUEST_METHOD"].upper()
        self.path = environ.get("PATH_INFO", "/")
        self.query = {k: v[0] for k, v in parse_qs(environ.get("QUERY_STRING", "")).items()}
        c = SimpleCookie(environ.get("HTTP_COOKIE", ""))
        self.cookies = {k: m.value for k, m in c.items()}
        self.form: Dict[str, str] = {}
        self.files: Dict[str, Tuple[str, bytes]] = {}
        self.too_big = False
        if self.method == "POST":
            self._read_body()

    def _read_body(self):
        n = int(self.env.get("CONTENT_LENGTH") or 0)
        if n > MAX_BODY:
            self.too_big = True
            return
        raw = self.env["wsgi.input"].read(n) if n else b""
        ctype = self.env.get("CONTENT_TYPE", "")
        if ctype.startswith("multipart/form-data"):
            msg = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + ctype.encode() + b"\r\nMIME-Version: 1.0\r\n\r\n" + raw)
            for part in msg.iter_parts():
                name = part.get_param("name", header="content-disposition")
                fn = part.get_filename()
                data = part.get_payload(decode=True) or b""
                if fn:
                    self.files[name] = (fn, data)
                elif name:
                    self.form[name] = data.decode("utf-8", "replace")
        else:
            self.form = {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True).items()}


def decode_html(data: bytes) -> str:
    for enc in ("utf-8", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def fmt_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%d/%m/%Y} ({WEEKDAYS_PT[d.weekday()][:3]})"


class App:
    def __init__(self, db: Database, settings=None, lan_token: Optional[str] = None, lan_expires: Optional[float] = None,
                 factories: Optional[Dict[str, Callable]] = None, sig_fetch: Callable = fetch_schedule_html, today: Optional[date] = None):
        self.db, self.settings = db, settings
        self.lan_token, self.lan_expires = lan_token, lan_expires
        self.factories = factories or {}
        self.sig_fetch, self.today = sig_fetch, today
        self.routes: List[Tuple[str, "re.Pattern", Callable]] = []
        for m, pat, fn in [
            ("GET", r"/health", self.health), ("GET", r"/", self.step1), ("POST", r"/wizard/1/html", self.post_html),
            ("POST", r"/wizard/1/login", self.post_login), ("GET", r"/wizard/2", self.step2),
            ("POST", r"/slots/(\d+)/delete", self.slot_delete), ("GET", r"/wizard/3", self.step3), ("POST", r"/wizard/3", self.post_step3),
            ("GET", r"/occurrences", self.occurrences), ("GET", r"/occurrences/new", self.occ_new),
            ("POST", r"/occurrences/new", self.occ_new_post), ("GET", r"/occurrences/(\d+)/edit", self.occ_edit),
            ("POST", r"/occurrences/(\d+)/edit", self.occ_edit_post), ("POST", r"/occurrences/(\d+)/delete", self.occ_delete),
            ("POST", r"/series/(\d+)/time", self.series_time), ("POST", r"/series/(\d+)/delete", self.series_delete),
            ("GET", r"/export", self.export_page), ("POST", r"/export/(ics|csv|google|caldav)", self.export_do),
            ("GET", r"/batches", self.batches), ("POST", r"/batches/([0-9a-f]+)/delete", self.batch_delete),
            ("POST", r"/data/erase", self.erase)]:
            self.routes.append((m, re.compile("^" + pat + "$"), fn))

    # ------------------------------------------------------------ WSGI
    def __call__(self, environ, start_response):
        req = Req(environ)
        cookies_out: List[Tuple[str, str]] = []
        csrf = req.cookies.get("sigagenda_csrf") or secrets.token_urlsafe(24)
        if "sigagenda_csrf" not in req.cookies:
            cookies_out.append(("Set-Cookie", f"sigagenda_csrf={csrf}; Path=/; HttpOnly; SameSite=Strict"))
        req.csrf = csrf
        resp = self._dispatch(req, cookies_out)
        headers = [("Content-Type", resp.ctype), ("Content-Length", str(len(resp.raw))),
                   ("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"),
                   ("X-Frame-Options", "DENY"), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                   ("Cache-Control", "no-store")] + resp.headers + cookies_out
        start_response(resp.status, headers)
        return [resp.raw]

    def _dispatch(self, req: Req, cookies_out) -> Resp:
        denied = self._guard(req, cookies_out)
        if denied:
            return denied
        if req.too_big:
            return self.page(req, "Arquivo grande demais", "<p class='err'>O arquivo passa de 2 MB. Salve apenas a página de horário.</p>", status="413 Payload Too Large")
        for method, rx, fn in self.routes:
            m = rx.match(req.path)
            if m and method == req.method:
                if method == "POST" and not (req.form.get("csrf") and hmac.compare_digest(req.form["csrf"], req.csrf)):
                    return self.page(req, "Pedido recusado", "<p class='err'>Sessão inválida. Volte e recarregue a página.</p>", status="403 Forbidden")
                try:
                    return fn(req, *m.groups())
                except CalendarError as ex:
                    return self.page(req, "Calendário", f"<p class='err'>{e(str(ex))}</p>", status="500 Internal Server Error")
        return self.page(req, "Não encontrado", "<p>Página não encontrada. <a href='/'>Voltar ao início</a></p>", status="404 Not Found")

    def _guard(self, req: Req, cookies_out) -> Optional[Resp]:
        remote = req.env.get("REMOTE_ADDR", "127.0.0.1")
        host = req.env.get("HTTP_HOST", "").rsplit(":", 1)[0].strip("[]")
        local = remote in ("127.0.0.1", "::1")
        if local and not self.lan_token and host not in ("127.0.0.1", "localhost", "::1", ""):
            return Resp("Host não permitido", "403 Forbidden", "text/plain; charset=utf-8")
        if not local:
            if not self.lan_token:
                return Resp("Acesso pela rede desativado", "403 Forbidden", "text/plain; charset=utf-8")
            tok = req.query.get("t") or req.cookies.get("sigagenda_lan", "")
            if time.time() > (self.lan_expires or 0) or not hmac.compare_digest(tok, self.lan_token):
                return Resp("Acesso negado ou expirado", "403 Forbidden", "text/plain; charset=utf-8")
            if req.query.get("t"):
                cookies_out.append(("Set-Cookie", f"sigagenda_lan={tok}; Path=/; HttpOnly; SameSite=Strict"))
        return None

    # ------------------------------------------------------------ helpers
    def page(self, req: Req, title: str, body: str, step: Optional[int] = None, status: str = "200 OK") -> Resp:
        nav = ""
        if step:
            nav = "<ol class='steps' aria-label='Passos'>" + "".join(
                f"<li{' class=on aria-current=step' if i == step else ''}>{e(l)}</li>" for i, l in enumerate(STEPS_LABELS, 1)) + "</ol>"
        doc = (f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
               f"<title>{e(title)} - SIG Agenda UFLA</title><style>{CSS}</style></head><body><a class='skip' href='#main'>Pular para o conteúdo</a>"
               f"<header><strong>SIG Agenda UFLA</strong> · <a href='/'>Início</a> · <a href='/occurrences'>Meus eventos</a> · "
               f"<a href='/batches'>Exportações</a></header>{nav}<main id='main'><h1>{e(title)}</h1>{body}</main>"
               f"<footer class='muted'><hr>Tudo roda no seu computador. v{__version__}. Sem vínculo oficial com a UFLA: confira datas no site da PROGRAD.</footer></body></html>")
        return Resp(doc, status)

    def csrf(self, req) -> str:
        return f"<input type='hidden' name='csrf' value='{e(req.csrf)}'>"

    def err(self, req, title, msg, step=None, status="422 Unprocessable Entity", back="/") -> Resp:
        return self.page(req, title, f"<p class='err' role='alert'>{e(msg)}</p><p><a class='btn sec' href='{e(back)}'>Voltar</a></p>", step, status)

    def term(self):
        tid = self.db.get_setting("term_id")
        return load_term(tid) if tid else current_term(self.today)

    # ------------------------------------------------------------ passo 1
    def health(self, req):
        return Resp(json.dumps({"status": "ok", "version": __version__}), ctype="application/json")

    def step1(self, req):
        cont = ""
        if self.db.current_import():
            cont = "<p class='ok'>Você já tem um horário carregado. <a href='/occurrences'>Continuar de onde parou</a>.</p>"
        body = f"""{cont}<p>Vamos transformar o horário do SIG em eventos de agenda. Escolha como trazer o horário:</p>
<h2>Opção recomendada: página salva do SIG (sem senha)</h2>
<ol><li>Entre no SIG e abra <em>Horário</em>.</li><li>Pressione Ctrl+S (⌘+S no Mac) e salve como "Página da Web, somente HTML".</li><li>Envie o arquivo abaixo.</li></ol>
<form method='post' action='/wizard/1/html' enctype='multipart/form-data'>{self.csrf(req)}
<label for='file'>Arquivo .html do horário</label><input id='file' type='file' name='file' accept='.html,.htm,text/html'>
<label for='html'>ou cole aqui o código HTML da página</label><textarea id='html' name='html' rows='4' cols='60'></textarea>
<p><button type='submit'>Ler meu horário</button></p></form>
<details><summary>Avançado: entrar com meu login do SIG</summary>
<p class='muted'>Seu login e senha são usados só agora, neste computador, e não são gravados. Se o SIG pedir verificação extra, use a opção acima.</p>
<form method='post' action='/wizard/1/login' autocomplete='off'>{self.csrf(req)}
<label for='login'>Login</label><input id='login' name='login' autocomplete='off'>
<label for='senha'>Senha</label><input id='senha' name='senha' type='password' autocomplete='off'>
<p><button type='submit' class='sec'>Entrar e ler horário</button></p></form></details>"""
        return self.page(req, "Passo 1: traga seu horário", body, 1)

    def _import_html(self, req, text: str, source: str):
        try:
            slots = parse_schedule(text)
        except ParseError as ex:
            return self.err(req, "Não consegui ler o horário", str(ex), 1)
        self.db.create_import(source, slots)
        return redirect("/wizard/2")

    def post_html(self, req):
        text = ""
        if "file" in req.files and req.files["file"][1]:
            text = decode_html(req.files["file"][1])
        elif req.form.get("html", "").strip():
            text = req.form["html"]
        if not text:
            return self.err(req, "Falta o horário", "Envie o arquivo .html ou cole o código da página.", 1)
        return self._import_html(req, text, "html")

    def post_login(self, req):
        login, senha = req.form.get("login", ""), req.form.get("senha", "")
        if not login or not senha:
            return self.err(req, "Falta login ou senha", "Preencha os dois campos ou use a página salva.", 1)
        base = self.settings.sig_base_url if self.settings else "https://sig.ufla.br"
        try:
            text = self.sig_fetch(login, senha, base)
        except AuthError as ex:
            return self.err(req, "Login não aceito", str(ex), 1, "401 Unauthorized")
        except SigUnavailable as ex:
            return self.err(req, "SIG indisponível", str(ex), 1, "502 Bad Gateway")
        finally:
            senha = ""  # noqa: F841
        return self._import_html(req, text, "sig_login")

    # ------------------------------------------------------------ passo 2/3
    def step2(self, req):
        iid = self.db.current_import()
        if not iid:
            return redirect("/")
        slots = self.db.list_slots(iid)
        if not slots:
            return self.page(req, "Passo 2: suas disciplinas", "<p class='err'>Nenhuma disciplina. <a href='/'>Recomeçar</a></p>", 2)
        rows = "".join(f"<tr><td>{e(s.code)}</td><td>{e(s.name)}</td><td>{e(s.turma)}</td><td>{WEEKDAYS_PT[s.weekday]}</td>"
                       f"<td>{s.start}–{s.end}</td><td>{e(s.room)}</td><td><form method='post' action='/slots/{s.id}/delete'>{self.csrf(req)}"
                       f"<button class='sec' type='submit' aria-label='Remover {e(s.code)} de {WEEKDAYS_PT[s.weekday]}'>Remover</button></form></td></tr>" for s in slots)
        body = (f"<p>Conferi {len(slots)} bloco(s) de aula. Remova o que não quiser na agenda.</p><table><caption class='muted'>Aulas encontradas</caption>"
                f"<thead><tr><th>Código</th><th>Disciplina</th><th>Turma</th><th>Dia</th><th>Horário</th><th>Local</th><th>Ação</th></tr></thead><tbody>{rows}</tbody></table>"
                "<p class='muted'>Aulas seguidas da mesma disciplina e sala foram unidas em um só bloco.</p><p><a class='btn' href='/wizard/3'>Continuar</a></p>")
        return self.page(req, "Passo 2: suas disciplinas", body, 2)

    def slot_delete(self, req, sid):
        self.db.delete_slot(int(sid))
        return redirect("/wizard/2")

    def step3(self, req):
        if not self.db.current_import():
            return redirect("/")
        cur = self.term()
        opts = "".join(f"<option value='{e(t)}'{' selected' if t == cur.term_id else ''}>{e(t.replace('-', '/'))}</option>" for t in list_terms())
        tpl = "".join(f"<option value='{e(k)}'>{e(v)}</option>" for k, v in TEMPLATES.items())
        body = f"""<form method='post' action='/wizard/3'>{self.csrf(req)}
<label for='term'>Período letivo</label><select id='term' name='term'>{opts}</select>
<p class='muted'>Sugerido: {cur.term_id.replace('-', '/')} ({cur.start:%d/%m/%Y} a {cur.end:%d/%m/%Y}). Fonte: {e(cur.source_version)}. {e(cur.notes)}</p>
<label for='dur'>Duração de cada aula</label><select id='dur' name='duration'><option value=''>Usar a duração da grade do SIG</option>
<option value='50'>50 minutos</option><option value='100'>100 minutos</option></select>
<label for='tpl'>Formato do título</label><select id='tpl' name='tpl'>{tpl}</select>
<p><button type='submit'>Gerar meus eventos</button></p></form>"""
        return self.page(req, "Passo 3: período letivo", body, 3)

    def post_step3(self, req):
        iid = self.db.current_import()
        if not iid:
            return redirect("/")
        term_id = req.form.get("term", "")
        if term_id not in list_terms():
            return self.err(req, "Período inválido", "Escolha um período da lista.", 3, back="/wizard/3")
        tpl = req.form.get("tpl", "")
        if tpl not in TEMPLATES:
            tpl = "{code} - {name} ({turma})"
        dur = req.form.get("duration", "")
        if dur not in ("", "50", "100"):
            return self.err(req, "Duração inválida", "Escolha uma opção da lista.", 3, back="/wizard/3")
        term = load_term(term_id)
        occs = generate(self.db.list_slots(iid), term, iid, int(dur) if dur else None, tpl)
        self.db.replace_occurrences(iid, occs)
        self.db.set_setting("term_id", term_id)
        return redirect("/occurrences")

    # ------------------------------------------------------------ passo 4
    def occurrences(self, req):
        iid = self.db.current_import()
        if not iid:
            return redirect("/")
        occs = self.db.list_occurrences(iid)
        slots = {s.id: s for s in self.db.list_slots(iid)}
        counts: Dict[int, int] = {}
        for o in occs:
            if o.slot_id:
                counts[o.slot_id] = counts.get(o.slot_id, 0) + 1
        srows = "".join(
            f"<tr><td>{e(s.code)} {e(s.turma)}</td><td>{e(s.name)}</td><td>{WEEKDAYS_PT[s.weekday]}</td><td>{counts.get(s.id, 0)}</td><td>"
            f"<form method='post' action='/series/{s.id}/time'>{self.csrf(req)}<label class='skip' for='a{s.id}'>Início</label><input id='a{s.id}' name='start' value='{s.start}' size='5'>"
            f"<label class='skip' for='b{s.id}'>Fim</label><input id='b{s.id}' name='end' value='{s.end}' size='5'> <button class='sec' type='submit'>Mudar horário de todas</button></form>"
            f"<form method='post' action='/series/{s.id}/delete'>{self.csrf(req)}<button class='danger' type='submit'>Excluir esta disciplina do período</button></form></td></tr>"
            for s in slots.values() if counts.get(s.id))
        orows = "".join(
            f"<tr><td>{fmt_date(o.date)}</td><td>{o.start}–{o.end}</td><td>{e(o.title)}{' (editado)' if o.edited else ''}</td><td>{e(o.room)}</td>"
            f"<td><a href='/occurrences/{o.id}/edit'>Editar</a></td></tr>" for o in occs)
        empty = "<p class='ok'>Nenhum evento. Volte ao <a href='/wizard/3'>passo 3</a> para gerar.</p>" if not occs else ""
        term = self.term()
        body = (f"<p>{len(occs)} evento(s) em {term.term_id.replace('-', '/')}. Feriados e dias sem aula já foram descontados. "
                f"<strong>Revise</strong>: o app só conhece os dias sem aula listados no calendário embutido.</p>{empty}"
                f"<h2>Por disciplina</h2><table><thead><tr><th>Turma</th><th>Disciplina</th><th>Dia</th><th>Eventos</th><th>Ações em lote</th></tr></thead><tbody>{srows}</tbody></table>"
                f"<h2>Todos os eventos</h2><p><a class='btn sec' href='/occurrences/new'>Adicionar evento manual</a> <a class='btn' href='/export'>Ir para exportar</a></p>"
                f"<table><thead><tr><th>Data</th><th>Horário</th><th>Título</th><th>Local</th><th>Ação</th></tr></thead><tbody>{orows}</tbody></table>")
        return self.page(req, "Passo 4: confira e ajuste", body, 4)

    def _occ_form(self, req, action, vals, title, error=""):
        v = lambda k: e(str(vals.get(k, "")))  # noqa: E731
        err = f"<p class='err' role='alert'>{e(error)}</p>" if error else ""
        body = f"""{err}<form method='post' action='{action}'>{self.csrf(req)}
<label for='title'>Título</label><input id='title' name='title' value='{v("title")}' size='60' maxlength='200' required>
<label for='date'>Data</label><input id='date' name='date' type='date' value='{v("date")}' required>
<label for='start'>Início (HH:MM)</label><input id='start' name='start' value='{v("start")}' size='5' required>
<label for='end'>Fim (HH:MM)</label><input id='end' name='end' value='{v("end")}' size='5' required>
<label for='room'>Local</label><input id='room' name='room' value='{v("room")}' size='40'>
<label for='description'>Descrição</label><textarea id='description' name='description' rows='4' cols='60'>{v("description")}</textarea>
<p><button type='submit'>Salvar</button> <a class='btn sec' href='/occurrences'>Cancelar</a></p></form>"""
        return self.page(req, title, body, 4, "422 Unprocessable Entity" if error else "200 OK")

    def occ_edit(self, req, oid):
        o = self.db.get_occurrence(int(oid))
        if not o:
            return self.err(req, "Evento não encontrado", "Esse evento não existe.", status="404 Not Found", back="/occurrences")
        vals = dict(title=o.title, date=o.date, start=o.start, end=o.end, room=o.room, description=o.description)
        extra = (f"<form method='post' action='/occurrences/{o.id}/delete'>{self.csrf(req)}<button class='danger' type='submit'>Excluir só este evento</button></form>")
        r = self._occ_form(req, f"/occurrences/{o.id}/edit", vals, "Editar evento")
        r.raw = r.raw.replace(b"</main>", extra.encode() + b"</main>")
        return r

    def occ_edit_post(self, req, oid):
        o = self.db.get_occurrence(int(oid))
        if not o:
            return self.err(req, "Evento não encontrado", "Esse evento não existe.", status="404 Not Found", back="/occurrences")
        f = req.form
        try:
            clean = validate_fields(f.get("title", ""), f.get("date", ""), f.get("start", ""), f.get("end", ""), f.get("room", ""), f.get("description", ""), self.term())
        except ValueError as ex:
            return self._occ_form(req, f"/occurrences/{o.id}/edit", f, "Editar evento", str(ex))
        self.db.update_occurrence(o.id, **clean)
        return redirect("/occurrences")

    def occ_delete(self, req, oid):
        self.db.soft_delete_occurrence(int(oid))
        return redirect("/occurrences")

    def occ_new(self, req):
        t = self.term()
        return self._occ_form(req, "/occurrences/new", dict(date=t.start.isoformat(), start="08:00", end="10:00"), "Novo evento manual")

    def occ_new_post(self, req):
        iid = self.db.current_import()
        if not iid:
            return redirect("/")
        f = req.form
        try:
            c = validate_fields(f.get("title", ""), f.get("date", ""), f.get("start", ""), f.get("end", ""), f.get("room", ""), f.get("description", ""), self.term())
        except ValueError as ex:
            return self._occ_form(req, "/occurrences/new", f, "Novo evento manual", str(ex))
        uid = f"manual-{uuid.uuid4().hex}@sigagenda"
        self.db.add_occurrence(iid, Occurrence(uid, c["title"], c["date"], c["start"], c["end"], c["room"], c["description"]))
        return redirect("/occurrences")

    def series_time(self, req, sid):
        try:
            check_hhmm(req.form.get("start", ""), req.form.get("end", ""))
        except ValueError as ex:
            return self.err(req, "Horário inválido", str(ex), 4, back="/occurrences")
        self.db.shift_series_time(int(sid), req.form["start"], req.form["end"])
        return redirect("/occurrences")

    def series_delete(self, req, sid):
        self.db.delete_series(int(sid))
        return redirect("/occurrences")

    # ------------------------------------------------------------ passo 5
    def export_page(self, req):
        iid = self.db.current_import()
        if not iid:
            return redirect("/")
        n = len(self.db.list_occurrences(iid))
        c = self.csrf(req)
        body = f"""<p>{n} evento(s) prontos. Dica: importe em uma <strong>agenda nova</strong> (ex.: "UFLA"), assim você apaga tudo de uma vez depois.</p>
<h2>Arquivo .ics (Google, Apple/iPhone/Mac, Outlook e qualquer agenda)</h2>
<form method='post' action='/export/ics'>{c}<label for='al'>Lembrete antes da aula</label><select id='al' name='alarm'><option value=''>Sem lembrete</option><option value='10'>10 min</option><option value='30'>30 min</option></select>
<p><button type='submit'>Baixar .ics</button></p></form>
<ul><li><strong>Google Agenda:</strong> calendar.google.com → Configurações → Importar e exportar.</li><li><strong>Mac/iPhone:</strong> abra o .ics e escolha a agenda.</li></ul>
<h2>Arquivo .csv (somente Google Agenda)</h2><form method='post' action='/export/csv'>{c}<button class='sec' type='submit'>Baixar .csv</button></form>
<details><summary>Gravar direto no Google Agenda (avançado)</summary><form method='post' action='/export/google'>{c}<p class='muted'>Requer instalar o extra 'google' e configurar SIGAGENDA_GOOGLE_CLIENT_ID/SECRET (veja o README).</p><button class='sec' type='submit'>Conectar e gravar</button></form></details>
<details><summary>Gravar via CalDAV (iCloud e outras, avançado)</summary><form method='post' action='/export/caldav' autocomplete='off'>{c}
<label for='cu'>Endereço do servidor</label><input id='cu' name='url' value='https://caldav.icloud.com' size='40'><label for='cn'>Usuário</label><input id='cn' name='user'>
<label for='cp'>Senha específica de app (não é a senha da conta)</label><input id='cp' name='password' type='password'><p><button class='sec' type='submit'>Gravar</button></p></form></details>"""
        return self.page(req, "Passo 5: exportar", body, 5)

    def export_do(self, req, kind):
        iid = self.db.current_import()
        occs = self.db.list_occurrences(iid) if iid else []
        if not occs:
            return self.err(req, "Nada para exportar", "Gere seus eventos antes.", 5, back="/wizard/3")
        batch_id = uuid.uuid4().hex[:12]
        try:
            if kind == "ics":
                alarm = req.form.get("alarm", "")
                prov = IcsProvider(int(alarm) if alarm in ("10", "30") else None)
            elif kind == "csv":
                prov = CsvGoogleProvider()
            else:
                if kind not in self.factories:
                    return self.err(req, "Recurso opcional", "Este destino precisa de pacotes extras. Veja o README (instalação opcional).", 5, "501 Not Implemented", "/export")
                prov = self.factories[kind](req.form)
            res = prov.export(batch_id, occs)
        except Exception as ex:  # noqa: BLE001
            return self.err(req, "Falha ao exportar", f"{type(ex).__name__}: {ex}", 5, "502 Bad Gateway", "/export")
        if res.count:
            self.db.create_batch(batch_id, kind, occs, res.remote_ref, "done" if res.ok else "partial")
        if res.payload is not None:
            return Resp(ctype=res.mimetype, raw=res.payload, headers=[("Content-Disposition", f"attachment; filename={res.filename}")])
        msg = f"{res.count} evento(s) gravados." + ("" if res.ok else " Erros: " + "; ".join(res.errors[:3]))
        return self.page(req, "Exportação concluída" if res.ok else "Exportação parcial", f"<p class='{'ok' if res.ok else 'err'}'>{e(msg)}</p><p><a href='/batches'>Ver exportações</a></p>", 5, "200 OK" if res.ok else "207 Multi-Status")

    # ------------------------------------------------------------ lotes
    def batches(self, req):
        rows = ""
        for b in self.db.list_batches():
            extra = ""
            if b["provider"] == "caldav" and b["status"] != "deleted":
                extra = ("<input name='url' placeholder='URL CalDAV'> <input name='user' placeholder='Usuário'> <input name='password' type='password' placeholder='Senha de app'> ")
            form = ""
            if b["status"] != "deleted":
                form = (f"<form method='post' action='/batches/{b['id']}/delete' autocomplete='off'>{self.csrf(req)}{extra}<label for='c{b['id']}' class='skip'>Digite EXCLUIR</label>"
                        f"<input id='c{b['id']}' name='confirm' placeholder='Digite EXCLUIR' size='10'> <button class='danger' type='submit'>Excluir tudo deste lote</button></form>")
            rows += f"<tr><td>{e(b['id'])}</td><td>{e(b['provider'])}</td><td>{e(b['created_at'])}</td><td>{b['event_count']}</td><td>{e(b['status'])}</td><td>{form}</td></tr>"
        table = ("<table><thead><tr><th>Lote</th><th>Destino</th><th>Data</th><th>Eventos</th><th>Situação</th><th>Ação</th></tr></thead><tbody>" + rows + "</tbody></table>") if rows else "<p>Nenhuma exportação ainda.</p>"
        body = (f"{table}<p class='muted'>Para .ics/.csv o app não consegue apagar eventos que você já importou: apague a agenda criada para a importação "
                f"(no Google: Configurações da agenda → Remover agenda). Google API e CalDAV são apagados automaticamente.</p>"
                f"<h2>Privacidade</h2><form method='post' action='/data/erase'>{self.csrf(req)}<label for='ec'>Apagar todos os dados locais (digite APAGAR)</label>"
                f"<input id='ec' name='confirm' size='10'> <button class='danger' type='submit'>Apagar meus dados</button></form>")
        return self.page(req, "Exportações e exclusão", body)

    def batch_delete(self, req, bid):
        b = self.db.get_batch(bid)
        if not b:
            return self.err(req, "Lote não encontrado", "Esse lote não existe.", status="404 Not Found", back="/batches")
        if req.form.get("confirm", "").strip() != "EXCLUIR":
            return self.err(req, "Confirmação necessária", "Digite EXCLUIR para confirmar.", back="/batches")
        if b["provider"] in ("ics", "csv"):
            self.db.set_batch_status(bid, "deleted")
            return self.page(req, "Lote marcado como excluído", "<p class='ok'>O registro foi removido. Arquivos .ics/.csv já importados não podem ser apagados remotamente: remova a agenda onde importou.</p><p><a href='/batches'>Voltar</a></p>")
        try:
            prov = self.factories[b["provider"]](req.form)
            res = prov.delete(bid, self.db.batch_occurrences(bid), b["remote_ref"])
        except Exception as ex:  # noqa: BLE001
            return self.err(req, "Falha ao excluir", f"{type(ex).__name__}: {ex}", status="502 Bad Gateway", back="/batches")
        self.db.set_batch_status(bid, "deleted" if res.ok else "partial")
        msg = f"{res.count} evento(s) removidos." + ("" if res.ok else " Erros: " + "; ".join(res.errors[:3]))
        return self.page(req, "Exclusão do lote", f"<p class='{'ok' if res.ok else 'err'}'>{e(msg)}</p><p><a href='/batches'>Voltar</a></p>", status="200 OK" if res.ok else "207 Multi-Status")

    def erase(self, req):
        if req.form.get("confirm", "").strip() != "APAGAR":
            return self.err(req, "Confirmação necessária", "Digite APAGAR para confirmar.", back="/batches")
        self.db.delete_all_data()
        return self.page(req, "Dados apagados", "<p class='ok'>Todos os horários e registros locais foram apagados.</p><p><a href='/'>Início</a></p>")
