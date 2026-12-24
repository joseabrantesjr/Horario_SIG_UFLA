// Horario SIG UFLA (web). Interface em JS; regras de negocio em Python (Pyodide): sigagenda.api
const $ = (s, el = document) => el.querySelector(s);
const DOW = ["dom", "seg", "ter", "qua", "qui", "sex", "sáb"];
const WEEK_PT = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"];
const KEY = "sigagenda.web.v1";
const DEFAULT_TITLE = "{code} - {name} ({turma})";
const STEPS = [
  ["Horário", "enviar o HTML"], ["Disciplinas", "conferir"], ["Período", "e opções"],
  ["Conferir", "editar eventos"], ["Exportar", ".ics / .csv"],
];

const state = {
  step: 1, slots: [], off: [], termId: "", events: [], info: null, pageSize: 200, filter: "",
  opts: { title: DEFAULT_TITLE, duration: "", extra_no_class: "", alarm: "0" },
};
let api = null;

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "value") el.value = v;
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

const fmtDate = (iso) => { const [y, m, d] = iso.split("-"); return `${d}/${m}/${y}`; };
const dowOf = (iso) => DOW[new Date(`${iso}T12:00:00`).getDay()];
const call = (fn, ...args) => JSON.parse(api[fn](...args));
const activeEvents = () => state.events.filter((e) => !e.deleted);

function save() {
  try {
    const { slots, off, termId, opts, events } = state;
    localStorage.setItem(KEY, JSON.stringify({ slots, off, termId, opts, events }));
  } catch (_) { /* armazenamento indisponivel: segue sem persistir */ }
}
function load() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || "null");
    if (saved && Array.isArray(saved.slots)) Object.assign(state, saved, { opts: { ...state.opts, ...saved.opts } });
  } catch (_) { /* ignora dados corrompidos */ }
}
function resetAll() {
  if (!confirm("Apagar horário, eventos e edições guardados neste navegador?")) return;
  try { localStorage.removeItem(KEY); } catch (_) {}
  Object.assign(state, { step: 1, slots: [], off: [], events: [], filter: "", opts: { title: DEFAULT_TITLE, duration: "", extra_no_class: "", alarm: "0" } });
  render();
}

function setStatus(msg, isErr = false) {
  const el = $("#status");
  el.textContent = msg || "";
  el.className = "status" + (isErr ? " err" : "");
  el.hidden = !msg;
}

function canGo(n) {
  if (n <= 1) return true;
  if (!state.info) return false;
  if (n <= 3) return state.slots.length > 0;
  return state.events.length > 0;
}
function go(n) { if (canGo(n)) { state.step = n; render(); window.scrollTo({ top: 0, behavior: "smooth" }); } }

function renderNav() {
  const ol = $("#steps");
  ol.replaceChildren(...STEPS.map(([t, s], i) => h("li", null,
    h("button", { type: "button", disabled: !canGo(i + 1), "aria-current": state.step === i + 1 ? "step" : false, onclick: () => go(i + 1) },
      `${i + 1}. ${t}`, h("small", null, s)))));
}

function render() {
  renderNav();
  const panel = $("#panel");
  const view = [step1, step2, step3, step4, step5][state.step - 1];
  panel.replaceChildren(view());
}

// ---------- Passo 1: horario ----------
async function decodeFile(file) {
  const buf = await file.arrayBuffer();
  try { return new TextDecoder("utf-8", { fatal: true }).decode(buf); }
  catch (_) { return new TextDecoder("windows-1252").decode(buf); }
}
function acceptHtml(html) {
  if (!api) { setStatus("O motor Python ainda está carregando. Aguarde um instante.", true); return; }
  const res = call("parse_html", html);
  if (!res.ok) { setStatus(res.error, true); return; }
  setStatus("");
  Object.assign(state, { slots: res.slots, off: [], events: [], step: 2, filter: "" });
  save();
  render();
}
function step1() {
  const ta = h("textarea", { placeholder: "Ou cole aqui o código-fonte da página Horário…", "aria-label": "HTML do horário" });
  const input = h("input", { type: "file", accept: ".html,.htm,text/html", hidden: true, onchange: async (e) => { const f = e.target.files[0]; if (f) acceptHtml(await decodeFile(f)); } });
  const drop = h("div", { class: "drop", tabindex: "0", role: "button",
    onclick: () => input.click(), onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") input.click(); },
    ondragover: (e) => { e.preventDefault(); drop.classList.add("over"); },
    ondragleave: () => drop.classList.remove("over"),
    ondrop: async (e) => { e.preventDefault(); drop.classList.remove("over"); const f = e.dataTransfer.files[0]; if (f) acceptHtml(await decodeFile(f)); } },
    "📄 Arraste o arquivo HTML do horário aqui ou clique para escolher");
  const resume = state.slots.length ? h("div", { class: "card" },
    h("p", null, `Você tem um horário guardado neste navegador (${new Set(state.slots.map((s) => s.code)).size} disciplinas${state.events.length ? `, ${state.events.length} eventos` : ""}).`),
    h("div", { class: "row" },
      h("button", { class: "primary", type: "button", onclick: () => go(state.events.length ? 4 : 2) }, "Continuar de onde parei"),
      h("button", { class: "danger", type: "button", onclick: resetAll }, "Apagar dados guardados"))) : null;
  return h("div", null, resume,
    h("div", { class: "card" },
      h("h2", null, "1. Envie o horário do SIG"),
      h("ol", null,
        h("li", null, "Entre no SIG e abra a tela ", h("b", null, "Horário"), "."),
        h("li", null, "Salve a página: ", h("b", null, "Ctrl+S"), " (⌘+S no Mac) → “Página da Web, somente HTML”."),
        h("li", null, "Envie o arquivo salvo abaixo (ou cole o código-fonte).")),
      drop, input,
      h("div", { class: "row" }, ta, h("button", { type: "button", class: "primary", onclick: () => ta.value.trim() ? acceptHtml(ta.value) : setStatus("Cole o HTML antes de ler.", true) }, "Ler HTML colado")),
      h("p", { class: "hint" }, "🔒 O arquivo é lido localmente pelo navegador. Nenhum dado é enviado para a internet. Não é necessário informar login nem senha do SIG."),
      h("div", { class: "row" },
        h("button", { type: "button", onclick: async () => { const r = await fetch("exemplo-horario.html"); acceptHtml(await r.text()); } }, "Testar com um horário de exemplo"))));
}

// ---------- Passo 2: disciplinas ----------
function disciplines() {
  const m = new Map();
  for (const s of state.slots) {
    if (!m.has(s.code)) m.set(s.code, { code: s.code, name: s.name, items: [] });
    m.get(s.code).items.push(s);
  }
  return [...m.values()];
}
function weekGrid() {
  const used = [...new Set(state.slots.map((s) => s.weekday))].sort();
  const days = [0, 1, 2, 3, 4, 5].concat(used.includes(6) ? [6] : []);
  return h("div", { class: "scroll" }, h("table", { class: "week" },
    h("thead", null, h("tr", null, days.map((d) => h("th", null, WEEK_PT[d])))),
    h("tbody", null, h("tr", null, days.map((d) => h("td", null,
      state.slots.filter((s) => s.weekday === d).map((s) =>
        h("div", { class: "slot" + (state.off.includes(s.code) ? " off" : "") },
          h("b", null, `${s.start}–${s.end}`), h("br"), s.code, s.turma ? ` ${s.turma}` : "", s.room ? h("br") : null, s.room)))))))
  );
}
function step2() {
  const list = disciplines().map((d) => {
    const cb = h("input", { type: "checkbox", checked: !state.off.includes(d.code), id: `d-${d.code}`,
      onchange: (e) => { state.off = e.target.checked ? state.off.filter((c) => c !== d.code) : [...state.off, d.code]; save(); render(); } });
    return h("div", { class: "disc" }, cb,
      h("label", { for: `d-${d.code}`, style: "color:inherit;font-size:1rem" },
        h("b", null, d.code), ` – ${d.name}`, h("br"),
        h("span", { class: "muted" }, d.items.map((s) => `${WEEK_PT[s.weekday].slice(0, 3)} ${s.start}–${s.end}${s.turma ? ` · turma ${s.turma}` : ""}${s.room ? ` · ${s.room}` : ""}`).join("  |  "))));
  });
  const n = disciplines().length - state.off.length;
  return h("div", null, h("div", { class: "card" },
    h("h2", null, "2. Confira as disciplinas"),
    h("p", { class: "hint" }, "Desmarque o que você não quer na agenda. Aulas em horários seguidos já foram unidas em um único bloco."),
    list, h("h3", null, "Visão semanal"), weekGrid(),
    h("div", { class: "row" },
      h("button", { type: "button", onclick: () => go(1) }, "← Voltar"),
      h("button", { type: "button", class: "primary", disabled: n === 0, onclick: () => go(3) }, `Continuar com ${n} disciplina(s) →`))));
}

// ---------- Passo 3: periodo ----------
function termInfoBox(t) {
  return h("div", { class: "hint" },
    h("p", null, `Período letivo: ${fmtDate(t.start)} a ${fmtDate(t.end)}.`),
    t.holidays.length || t.no_class_days.length ? h("p", null, "Dias sem aula já considerados: ",
      [...t.holidays, ...t.no_class_days].map((x) => h("span", { class: "chip" }, `${fmtDate(x.date)} ${x.name}`))) : null,
    t.notes ? h("p", { class: "warn" }, `⚠️ ${t.notes}`) : null,
    h("p", null, "Fonte: ", h("a", { href: t.source_url, target: "_blank", rel: "noopener" }, t.source_version || t.source_url)));
}
function step3() {
  const terms = state.info.terms;
  if (!terms.some((t) => t.id === state.termId)) state.termId = state.info.suggested;
  const box = h("div");
  const sel = h("select", { id: "term", onchange: (e) => { state.termId = e.target.value; save(); box.replaceChildren(termInfoBox(terms.find((t) => t.id === state.termId))); } },
    terms.map((t) => h("option", { value: t.id, selected: t.id === state.termId }, t.id.replace("-", "/") + (t.id === state.info.suggested ? " (sugerido)" : ""))));
  box.append(termInfoBox(terms.find((t) => t.id === state.termId)));
  const f = (key, label, attrs) => h("div", null, h("label", { for: key }, label),
    h("input", { id: key, type: "text", value: state.opts[key], ...attrs, oninput: (e) => { state.opts[key] = e.target.value; save(); } }));
  const alarm = h("select", { id: "alarm", onchange: (e) => { state.opts.alarm = e.target.value; save(); } },
    [["0", "Sem alerta"], ["10", "10 min antes"], ["15", "15 min antes"], ["30", "30 min antes"], ["60", "1 hora antes"]]
      .map(([v, t]) => h("option", { value: v, selected: state.opts.alarm === v }, t)));
  const err = h("p", { class: "error", hidden: true });
  const gen = () => {
    if (state.events.some((e) => e.edited || e.deleted || e.uid.startsWith("manual-")) && !confirm("Gerar de novo descarta suas edições e eventos manuais. Continuar?")) return;
    const slots = state.slots.filter((s) => !state.off.includes(s.code));
    const res = call("build_events", JSON.stringify(slots), state.termId, JSON.stringify(state.opts));
    if (!res.ok) { err.textContent = res.error; err.hidden = false; return; }
    state.events = res.events; state.filter = ""; state.pageSize = 200; save(); go(4);
  };
  return h("div", { class: "card" },
    h("h2", null, "3. Período e opções"),
    h("div", { class: "grid2" }, h("div", null, h("label", { for: "term" }, "Período letivo"), sel, box),
      h("div", null,
        f("title", "Modelo do título ({code} {name} {turma} {room})", { placeholder: DEFAULT_TITLE }),
        f("duration", "Duração por aula, em minutos (vazio = usa a grade do SIG)", { placeholder: "ex.: 50", inputmode: "numeric" }),
        f("extra_no_class", "Outros dias sem aula (AAAA-MM-DD ou DD/MM/AAAA, separados por vírgula)", { placeholder: "ex.: 2027-04-22, 23/04/2027" }),
        h("label", { for: "alarm" }, "Alerta nos eventos (.ics)"), alarm)),
    err,
    h("div", { class: "row" },
      h("button", { type: "button", onclick: () => go(2) }, "← Voltar"),
      h("button", { type: "button", class: "primary", onclick: gen }, "Gerar eventos →")));
}

// ---------- Passo 4: conferir ----------
function step4() {
  const evs = state.events;
  const codes = [...new Set(evs.map((e) => e.code).filter(Boolean))].sort();
  const shown = evs.filter((e) => !e.deleted && (!state.filter || e.code === state.filter));
  const page = shown.slice(0, state.pageSize);
  const deleted = evs.filter((e) => e.deleted).length;
  const touch = (e) => { e.edited = true; save(); };
  const inp = (e, key, type, extra) => h("input", { type, value: e[key], "aria-label": key, ...extra,
    onchange: (ev) => { if (ev.target.value === "" && (key === "date" || key === "start" || key === "end")) { ev.target.value = e[key]; return; } e[key] = ev.target.value; touch(e); ev.target.closest("tr").classList.add("edited"); } });
  const rows = page.map((e) => h("tr", { class: e.edited ? "edited" : "" },
    h("td", null, inp(e, "date", "date"), h("div", { class: "muted" }, dowOf(e.date))),
    h("td", null, inp(e, "start", "time")), h("td", null, inp(e, "end", "time")),
    h("td", { class: "t" }, inp(e, "title", "text")), h("td", null, inp(e, "room", "text")),
    h("td", null, h("button", { type: "button", class: "danger", title: "Excluir evento", onclick: () => { e.deleted = true; save(); render(); } }, "✕"))));

  const bulk = bulkPanel(codes);
  const add = addPanel();
  return h("div", null, h("div", { class: "card" },
    h("h2", null, "4. Confira e edite os eventos"),
    h("div", { class: "kpis" },
      h("div", { class: "kpi" }, h("b", null, activeEvents().length), "eventos"),
      h("div", { class: "kpi" }, h("b", null, codes.length), "disciplinas"),
      h("div", { class: "kpi" }, h("b", null, evs.filter((e) => e.edited).length), "editados")),
    h("p", { class: "warn" }, "⚠️ O calendário traz só as datas oficiais e os feriados nacionais. Dias sem aula específicos (ex.: trilhas docentes) não estão todos listados: exclua aqui os eventos que não acontecerão."),
    h("div", { class: "row" },
      h("div", null, h("label", { for: "flt" }, "Filtrar disciplina"),
        h("select", { id: "flt", onchange: (e) => { state.filter = e.target.value; state.pageSize = 200; render(); } },
          h("option", { value: "" }, "Todas"), codes.map((c) => h("option", { value: c, selected: state.filter === c }, c)))),
      deleted ? h("button", { type: "button", onclick: () => { evs.forEach((e) => { e.deleted = false; }); save(); render(); } }, `Restaurar ${deleted} excluído(s)`) : null),
    h("div", { class: "scroll" }, h("table", null,
      h("thead", null, h("tr", null, ["Data", "Início", "Fim", "Título", "Local", ""].map((t) => h("th", null, t)))),
      h("tbody", null, rows))),
    shown.length > page.length ? h("div", { class: "row" }, h("span", { class: "muted" }, `Mostrando ${page.length} de ${shown.length}.`),
      h("button", { type: "button", onclick: () => { state.pageSize += 200; render(); } }, "Mostrar mais")) : null),
    bulk, add,
    h("div", { class: "row" },
      h("button", { type: "button", onclick: () => go(3) }, "← Voltar"),
      h("button", { type: "button", class: "primary", disabled: !activeEvents().length, onclick: () => go(5) }, "Exportar →")));
}
function bulkPanel(codes) {
  const sel = h("select", { id: "b-code" }, codes.map((c) => h("option", { value: c }, c)));
  const f = (id, label, type, ph) => h("div", null, h("label", { for: id }, label), h("input", { id, type, placeholder: ph || "" }));
  const [s, e, r, t] = [f("b-start", "Novo início", "time"), f("b-end", "Novo fim", "time"), f("b-room", "Novo local", "text", "vazio = manter"), f("b-title", "Novo título", "text", "vazio = manter")];
  const apply = () => {
    const code = sel.value; const v = (n) => $(`#${n}`).value.trim();
    let n = 0;
    for (const ev of state.events) {
      if (ev.code !== code || ev.deleted) continue;
      if (v("b-start")) ev.start = v("b-start");
      if (v("b-end")) ev.end = v("b-end");
      if (v("b-room")) ev.room = v("b-room");
      if (v("b-title")) ev.title = v("b-title");
      ev.edited = true; n++;
    }
    save(); render(); setStatus(`${n} evento(s) de ${code} alterados.`);
  };
  const del = () => {
    if (!confirm(`Excluir todos os eventos de ${sel.value}?`)) return;
    state.events.forEach((ev) => { if (ev.code === sel.value) ev.deleted = true; });
    save(); render();
  };
  return h("details", { class: "card" }, h("summary", null, "Alterar uma disciplina inteira"),
    h("div", { class: "grid2" }, h("div", null, h("label", { for: "b-code" }, "Disciplina"), sel), s, e, r, t),
    h("div", { class: "row" }, h("button", { type: "button", onclick: apply }, "Aplicar a todos os eventos"), h("button", { type: "button", class: "danger", onclick: del }, "Excluir disciplina")));
}
function addPanel() {
  const f = (id, label, type, extra) => h("div", null, h("label", { for: id }, label), h("input", { id, type, ...extra }));
  const err = h("p", { class: "error", hidden: true });
  const add = () => {
    const v = (n) => $(`#${n}`).value.trim();
    if (!v("m-date") || !v("m-start") || !v("m-end") || !v("m-title")) { err.textContent = "Preencha data, início, fim e título."; err.hidden = false; return; }
    if (v("m-end") <= v("m-start")) { err.textContent = "O fim precisa ser depois do início."; err.hidden = false; return; }
    const uid = `manual-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}@sigagenda`;
    state.events.push({ uid, title: v("m-title"), date: v("m-date"), start: v("m-start"), end: v("m-end"), room: v("m-room"), description: "Evento adicionado manualmente", code: "", turma: "", edited: true, deleted: false });
    state.events.sort((a, b) => (a.date + a.start).localeCompare(b.date + b.start));
    save(); render();
  };
  return h("details", { class: "card" }, h("summary", null, "Adicionar evento manual"),
    h("div", { class: "grid2" }, f("m-date", "Data", "date"), f("m-start", "Início", "time"), f("m-end", "Fim", "time"), f("m-title", "Título", "text"), f("m-room", "Local", "text")),
    err, h("div", { class: "row" }, h("button", { type: "button", onclick: add }, "Adicionar")));
}

// ---------- Passo 5: exportar ----------
function download(text, filename, mime) {
  const url = URL.createObjectURL(new Blob([text], { type: mime }));
  const a = h("a", { href: url, download: filename });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
function step5() {
  const evs = activeEvents();
  const dates = evs.map((e) => e.date).sort();
  const by = {};
  evs.forEach((e) => { const k = e.code || "Manual"; by[k] = (by[k] || 0) + 1; });
  const payload = () => JSON.stringify(evs);
  return h("div", { class: "card" },
    h("h2", null, "5. Exporte para a sua agenda"),
    h("div", { class: "kpis" },
      h("div", { class: "kpi" }, h("b", null, evs.length), "eventos"),
      h("div", { class: "kpi" }, h("b", null, `${fmtDate(dates[0])} → ${fmtDate(dates[dates.length - 1])}`), "intervalo")),
    h("p", null, Object.entries(by).map(([k, n]) => h("span", { class: "chip" }, `${k}: ${n}`))),
    h("div", { class: "row" },
      h("button", { type: "button", class: "primary", onclick: () => download(api.export_ics(payload(), Number(state.opts.alarm) || 0, `web-${Date.now()}`), "horario-ufla.ics", "text/calendar;charset=utf-8") }, "⬇️ Baixar .ics (Google, Apple, Outlook)"),
      h("button", { type: "button", onclick: () => download(api.export_csv(payload()), "horario-ufla.csv", "text/csv;charset=utf-8") }, "⬇️ Baixar .csv (Google Agenda)")),
    h("h3", null, "Como importar"),
    h("ul", null,
      h("li", null, h("b", null, "Google Agenda: "), "calendar.google.com → Configurações → Importar e exportar → escolha o .ics e a agenda de destino."),
      h("li", null, h("b", null, "iPhone/Mac: "), "abra o .ics e escolha a agenda; o Calendário oferece adicionar todos os eventos."),
      h("li", null, h("b", null, "Outlook: "), "Arquivo → Abrir e Exportar → Importar/Exportar → arquivo iCalendar (.ics).")),
    h("p", { class: "hint" }, "💡 Importe em uma agenda nova (ex.: “UFLA 2027/1”). Arquivos .ics/.csv não podem ser desfeitos automaticamente; para remover tudo, basta apagar essa agenda."),
    h("div", { class: "row" }, h("button", { type: "button", onclick: () => go(4) }, "← Voltar"), h("button", { type: "button", class: "danger", onclick: resetAll }, "Apagar meus dados deste navegador")));
}

// ---------- Boot ----------
async function boot() {
  load();
  render();
  try {
    if (typeof loadPyodide !== "function") await new Promise((ok) => addEventListener("load", ok, { once: true }));
    const py = await loadPyodide();
    const meta = await (await fetch("build-info.json", { cache: "no-cache" })).json();
    const buf = await (await fetch(`sigagenda.zip?v=${meta.sha}`)).arrayBuffer();
    py.unpackArchive(buf, "zip", { extractDir: "/home/pyodide/app" });
    py.runPython("import sys\nif '/home/pyodide/app' not in sys.path: sys.path.insert(0, '/home/pyodide/app')");
    api = py.pyimport("sigagenda.api");
    const today = new Date(); const iso = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
    state.info = call("info", iso);
    if (!state.info.ok) throw new Error(state.info.error);
    $("#ver").textContent = `v${state.info.version} · build ${meta.sha}`;
    setStatus("");
    render();
  } catch (err) {
    console.error(err);
    setStatus(`Não consegui iniciar o motor Python: ${err.message || err}. Verifique sua conexão e recarregue a página.`, true);
  }
}
boot();
