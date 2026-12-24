# SIG Agenda UFLA

App **100% local** (sem nuvem, sem servidor, sem custo) que transforma o horário do SIG da UFLA em eventos de agenda: disciplina, código, turma, local e horário, respeitando o calendário letivo. Evolução do repositório `https://github.com/joseabrantesjr/SIG-to-GoogleCalendar`, fork do repositorio : https://github.com/eduflm/SIG-to-GoogleCalendar.

## Como usar (aluno)
Requer Python 3.9 ou mais novo (macOS 12 traz 3.9 com as Ferramentas de Linha de Comando; ou instale o do python.org).

- macOS / Linux: `chmod +x iniciar.sh && ./iniciar.sh`
- Windows: dê dois cliques em `iniciar.bat`

O navegador abre em `http://127.0.0.1:<porta>/`. Siga os 5 passos:
1. **Horário:** no SIG abra *Horário*, salve a página (Ctrl+S / ⌘+S, "somente HTML") e envie o arquivo. (Opcional: login do SIG; a senha não é gravada.)
2. **Disciplinas:** confira e remova o que não quiser.
3. **Período:** o app sugere o semestre vigente (hoje: 2027/1, de 08/03 a 10/07/2027).
4. **Conferir:** edite data, hora, título, local, descrição de qualquer evento; altere o horário de uma disciplina inteira; exclua evento ou disciplina; adicione evento manual.
5. **Exportar:** `.ics` (Google, Apple/iPhone/Mac, Outlook e qualquer agenda), `.csv` (Google), ou gravação direta no Google/CalDAV (opcional).

Exclusão: em *Exportações* cada lote pode ser excluído. Google API e CalDAV removem os eventos do lote; para `.ics/.csv` o app não consegue apagar o que você importou, então **importe em uma agenda nova** e remova a agenda inteira depois.

### Celular
`./iniciar.sh --lan` libera o acesso pela mesma rede Wi-Fi por 15 minutos, com um endereço secreto (QR code se instalar `pip install qrcode`). No celular, exporte o `.ics` e abra-o. Use só em rede de confiança.

### Google Agenda direto e CalDAV (opcionais)
`pip install -r requirements.txt "google-api-python-client" google-auth-oauthlib keyring` e defina `SIGAGENDA_GOOGLE_CLIENT_ID` e `SIGAGENDA_GOOGLE_CLIENT_SECRET` (crie um cliente OAuth "App para computador" no Google Cloud; é gratuito). CalDAV: `pip install caldav`; no iCloud use uma *senha específica de app*. **Estes dois provedores foram testados só com simulações**, não com os serviços reais.

## Desenvolvimento
```
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
python -m pytest -q          # 31 testes
python -m sigagenda --no-browser
```
Executável: `pip install pyinstaller && pyinstaller packaging/sigagenda.spec` (rode em cada SO; para macOS 12 compile em macOS 12 ou com Python do python.org e deployment target baixo).

## Estrutura
`src/sigagenda/` → `domain` (modelos e gerador), `sig` (parser e cliente), `calendar_ufla` (JSON versionados), `providers` (ics, csv, google, caldav), `storage` (SQLite + migrations + backup), `web` (WSGI + wizard).

## Calendário letivo
`src/sigagenda/calendar_ufla/data/*.json`, transcritos dos PDFs da PROGRAD. Cada arquivo traz `source_version` e `notes`. **Datas de início/fim conferidas; feriados nacionais incluídos por data legal; dias sem aula específicos (trilhas docentes por departamento etc.) não estão todos listados**: revise na etapa 4 e edite. A cada semestre, crie `AAAA-S.json` (guia, F8-E3).

## Limitações conhecidas
- O parser foi escrito a partir do código do script legado (layout de `horario.php`) e testado com HTML **sintético**. Não tive acesso a uma página real do SIG: ao primeiro uso, se aparecer "Não consegui ler o horário", abra uma issue com o HTML **anonimizado** para virar fixture (guia F0-E3, F8-E2).
- Duração padrão: 1 h por linha da grade (como no legado); aulas seguidas são unidas.
- Sem janela nativa (pywebview) nem assinatura/notarização de executáveis.
