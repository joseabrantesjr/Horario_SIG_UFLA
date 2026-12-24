# SIG Agenda UFLA (web)

Transforma o horário do SIG da UFLA em eventos de agenda (`.ics` / `.csv`) **direto no navegador**, hospedado no GitHub Pages. O Python do projeto original roda no cliente via [Pyodide](https://pyodide.org) (WebAssembly): não há servidor, banco nem custo, e o arquivo do horário nunca sai do dispositivo do aluno.

Evolução de [`Horario_SIG_UFLA`](https://github.com/joseabrantesjr/Horario_SIG_UFLA) (app local WSGI) → versão estática para Pages.

## Como usar (aluno)
1. No SIG, abra *Horário* e salve a página (Ctrl+S / ⌘+S, "somente HTML").
2. Abra o site, envie o arquivo (ou cole o HTML), confira disciplinas, escolha o período, edite eventos e baixe o `.ics`.
3. Importe em uma **agenda nova** (assim dá para desfazer apagando a agenda inteira).

## Publicar no GitHub Pages
**Opção A – GitHub Actions (recomendada):** *Settings → Pages → Source: GitHub Actions*. O workflow `.github/workflows/pages.yml` roda os testes, gera `docs/sigagenda.zip` e publica.

**Opção B – pasta `/docs`:** rode `python tools/build_web.py`, faça commit de `docs/` e escolha *Settings → Pages → Deploy from a branch → `main` / `/docs`*. Sempre rode o build antes do commit quando mudar algo em `src/`.

## Desenvolvimento
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q                  # testes do núcleo Python
python tools/build_web.py            # gera docs/sigagenda.zip + docs/build-info.json
python -m http.server -d docs 8000   # abra http://localhost:8000
```
(Abrir `index.html` por `file://` não funciona: o navegador bloqueia `fetch` e WebAssembly. Use o servidor local.)

## Estrutura
```
src/sigagenda/
  domain/        models.py, generator.py        regras: slots + calendário → eventos
  sig/parser.py                                 HTML do SIG → aulas (só biblioteca padrão)
  calendar_ufla/ loader.py, data/AAAA-S.json    calendário letivo versionado
  providers/     ics.py, csv_google.py          exportadores
  api.py                                        fachada JSON chamada pelo JavaScript
docs/            index.html, app.js, style.css  interface (publicada no Pages)
tools/build_web.py                              empacota src/sigagenda em docs/sigagenda.zip
tests/                                          pytest
```

## Novo semestre
Crie `src/sigagenda/calendar_ufla/data/AAAA-S.json` (copie um existente), rode `pytest` e `python tools/build_web.py`. Campos obrigatórios: `term_id`, `start`, `end`, `holidays`, `no_class_days`, `source_url`, `source_version` (`notes` opcional). Confira datas e dias sem aula específicos nos PDFs da [PROGRAD](https://prograd.ufla.br/calendario-cronograma).

## Mudanças em relação à versão local
| Antes | Agora |
|---|---|
| Servidor WSGI + wizard em HTML renderizado no servidor | Página estática + JS; regras continuam em Python (Pyodide) |
| SQLite, migrations e backup | `localStorage` do navegador (botão "Apagar dados") |
| Parser com BeautifulSoup | Parser só com `html.parser` (sem dependências; tolera HTML mal fechado e tabelas sem `<tbody>`) |
| Login opcional no SIG | Removido: o navegador bloqueia (CORS) e não há backend. Use o HTML salvo |
| Gravação direta Google/CalDAV, modo `--lan` | Removidos; use `.ics`/`.csv`. No celular basta abrir o site |
| UID com id de importação | UID = sha1(período\|código\|turma\|data\|início): reimportar atualiza em vez de duplicar |

## Limitações conhecidas
- O parser foi validado com HTML sintético, não com uma página real do SIG. Se aparecer "Não consegui ler o horário", abra uma issue com o HTML **anonimizado** para virar fixture em `tests/fixtures/`.
- Duração padrão de 1 h por linha da grade (ou o valor informado); aulas seguidas são unidas.
- Dias sem aula específicos de cada departamento não estão no calendário: exclua-os na etapa 4.
- O Pyodide é baixado do CDN jsDelivr; a primeira visita leva alguns segundos e exige internet. A versão fica na tag `<script>` de `docs/index.html`.
