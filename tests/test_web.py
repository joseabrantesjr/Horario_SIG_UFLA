import time

import pytest

from conftest import Client, call
from sigagenda.sig.client import AuthError
from sigagenda.web.app import App
from sigagenda.providers.base import Result


@pytest.fixture
def app(db):
    from datetime import date
    return App(db, today=date(2026, 12, 24))


def wizard(c, html_ok):
    s, h, b, _ = c.post("/wizard/1/html", files={"file": ("h.html", html_ok.encode())})
    assert s == 303 and h["Location"] == "/wizard/2"
    s, h, b, _ = c.post("/wizard/3", {"term": "2027-1", "tpl": "{code} - {name} ({turma})", "duration": ""})
    assert s == 303 and h["Location"] == "/occurrences"


def test_health_e_cabecalhos(app):
    c = Client(app)
    s, h, b, _ = c.get("/health")
    assert s == 200 and b'"status": "ok"' in b
    assert "default-src 'self'" in h["Content-Security-Policy"] and h["X-Frame-Options"] == "DENY"


def test_host_estranho_bloqueado(app):
    assert call(app, "GET", "/", host="evil.com")[0] == 403


def test_csrf_obrigatorio(app, html_ok):
    c = Client(app)
    s, *_ = call(app, "POST", "/wizard/3", form={"term": "2027-1"}, cookie=c.cookie, host="127.0.0.1:8000")
    assert s == 403


def test_fluxo_completo_ics_edicao_e_exclusao(app, html_ok, db):
    c = Client(app)
    assert c.get("/")[0] == 200
    wizard(c, html_ok)
    s, h, b, _ = c.get("/occurrences")
    assert s == 200 and "Prédio 5 sala 12".encode() in b
    iid = db.current_import()
    occs = db.list_occurrences(iid)
    first = occs[0]
    s, *_ = c.post(f"/occurrences/{first.id}/edit", {"title": "Prova GCC101", "date": "2027-03-10", "start": "09:00", "end": "10:50", "room": "Sala 1", "description": "x\ny"})
    assert s == 303
    ed = db.get_occurrence(first.id)
    assert (ed.title, ed.start, ed.end, ed.edited) == ("Prova GCC101", "09:00", "10:50", True)
    assert db.get_occurrence(occs[1].id).title == occs[1].title  # so ela mudou
    s, h, b, _ = c.post("/export/ics", {"alarm": "30"})
    assert s == 200 and h["Content-Disposition"].startswith("attachment") and b.count(b"BEGIN:VEVENT") == len(occs)
    assert b"TRIGGER:-PT30M" in b and b"SUMMARY:Prova GCC101" in b
    bid = db.list_batches()[0]["id"]
    assert c.post(f"/batches/{bid}/delete", {"confirm": "nao"})[0] == 422
    assert c.post(f"/batches/{bid}/delete", {"confirm": "EXCLUIR"})[0] == 200
    assert db.get_batch(bid)["status"] == "deleted"


def test_csv_e_serie(app, html_ok, db):
    c = Client(app)
    wizard(c, html_ok)
    iid = db.current_import()
    slot = db.list_slots(iid)[0]
    n = len(db.list_occurrences(iid))
    assert c.post(f"/series/{slot.id}/time", {"start": "10:00", "end": "09:00"})[0] == 422
    assert c.post(f"/series/{slot.id}/time", {"start": "10:00", "end": "11:50"})[0] == 303
    assert {o.start for o in db.list_occurrences(iid) if o.slot_id == slot.id} == {"10:00"}
    assert c.post(f"/series/{slot.id}/delete")[0] == 303
    assert len(db.list_occurrences(iid)) < n
    s, h, b, _ = c.post("/export/csv")
    assert s == 200 and b.startswith(b"Subject,Start Date")


def test_injecao_crlf_e_data_fora_do_periodo(app, html_ok, db):
    c = Client(app)
    wizard(c, html_ok)
    oid = db.list_occurrences(db.current_import())[0].id
    base = {"title": "ok", "date": "2027-03-10", "start": "08:00", "end": "09:00"}
    s, h, b, _ = c.post(f"/occurrences/{oid}/edit", {**base, "title": "x\r\nATTENDEE:evil"})
    assert s == 422 and b"quebras de linha" in b
    assert c.post(f"/occurrences/{oid}/edit", {**base, "date": "2030-01-01"})[0] == 422
    assert c.post(f"/occurrences/{oid}/edit", {**base, "end": "07:00"})[0] == 422
    s, h, b, _ = c.post(f"/occurrences/{oid}/edit", {**base, "title": "<script>alert(1)</script>"})
    assert s == 303
    page = c.get("/occurrences")[2]
    assert b"<script>alert(1)" not in page and b"&lt;script&gt;" in page


def test_adicionar_evento_manual(app, html_ok, db):
    c = Client(app)
    wizard(c, html_ok)
    n = len(db.list_occurrences(db.current_import()))
    assert c.post("/occurrences/new", {"title": "Monitoria", "date": "2027-04-01", "start": "18:00", "end": "19:00"})[0] == 303
    assert len(db.list_occurrences(db.current_import())) == n + 1


def test_html_invalido_e_arquivo_grande(app):
    c = Client(app)
    s, h, b, _ = c.post("/wizard/1/html", files={"file": ("h.html", b"<html>nada</html>")})
    assert s == 422 and "Não encontrei".encode() in b
    assert c.post("/wizard/1/html", form={})[0] == 422
    big = b"x" * (2 * 1024 * 1024 + 1)
    s, *_ = call(app, "POST", "/wizard/1/html", body=big, ctype="application/x-www-form-urlencoded", cookie=c.cookie)
    assert s == 413


def test_login_sig_mock_sem_gravar_senha(db, html_ok, tmp_path):
    from datetime import date
    seen = {}

    def fake(login, pwd, base):
        seen["p"] = pwd
        if pwd == "ruim":
            raise AuthError("Login ou senha inválidos")
        return html_ok

    app = App(db, sig_fetch=fake, today=date(2026, 12, 24))
    c = Client(app)
    assert c.post("/wizard/1/login", {"login": "u", "senha": "ruim"})[0] == 401
    s, h, b, _ = c.post("/wizard/1/login", {"login": "u", "senha": "S3NHA-SECRETA"})
    assert s == 303
    dump = "\n".join(db.conn.iterdump())
    assert "S3NHA-SECRETA" not in dump
    assert b"S3NHA-SECRETA" not in c.get("/wizard/2")[2]


def test_provedor_remoto_injetado_e_exclusao_de_lote(db, html_ok):
    from datetime import date
    log = {}

    class Fake:
        def export(self, bid, occs):
            log["exp"] = (bid, len(occs)); return Result(True, len(occs), remote_ref="primary")

        def delete(self, bid, occs, ref=None):
            log["del"] = (bid, len(occs), ref); return Result(True, len(occs))

    app = App(db, factories={"google": lambda form: Fake()}, today=date(2026, 12, 24))
    c = Client(app)
    wizard(c, html_ok)
    assert c.post("/export/google")[0] == 200
    b = db.list_batches()[0]
    assert b["provider"] == "google" and b["event_count"] == log["exp"][1]
    assert c.post(f"/batches/{b['id']}/delete", {"confirm": "EXCLUIR"})[0] == 200
    assert log["del"] == (b["id"], b["event_count"], "primary") and db.get_batch(b["id"])["status"] == "deleted"


def test_provedor_sem_extras_da_501(app, html_ok):
    c = Client(app)
    wizard(c, html_ok)
    assert c.post("/export/caldav")[0] == 501


def test_modo_lan_token_e_expiracao(db):
    app = App(db, lan_token="tok123", lan_expires=time.time() + 60)
    assert call(app, "GET", "/", remote="192.168.0.9", host="192.168.0.2:8000")[0] == 403
    assert call(app, "GET", "/?t=errado", remote="192.168.0.9", host="192.168.0.2:8000")[0] == 403
    s, h, b, cookies = call(app, "GET", "/?t=tok123", remote="192.168.0.9", host="192.168.0.2:8000")
    assert s == 200 and any("sigagenda_lan=tok123" in c for c in cookies)
    app.lan_expires = time.time() - 1
    assert call(app, "GET", "/?t=tok123", remote="192.168.0.9", host="192.168.0.2:8000")[0] == 403
    off = App(db)
    assert call(off, "GET", "/", remote="192.168.0.9", host="192.168.0.2:8000")[0] == 403


def test_apagar_dados_locais(app, html_ok, db):
    c = Client(app)
    wizard(c, html_ok)
    assert c.post("/data/erase", {"confirm": "x"})[0] == 422
    assert c.post("/data/erase", {"confirm": "APAGAR"})[0] == 200
    assert db.current_import() is None


def test_acessibilidade_basica(app):
    b = Client(app).get("/")[2].decode()
    assert "<html lang='pt-BR'>" in b and "Pular para o conteúdo" in b and "<label for='file'>" in b
