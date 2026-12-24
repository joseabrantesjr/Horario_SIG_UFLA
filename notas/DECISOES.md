# Registro de decisões (ADR)

| ADR | Decisão | Motivo |
|---|---|---|
| ADR-011 | Interface estática em JS puro, sem framework | Zero build; funciona direto no Pages |
| ADR-012 | Regras de negócio em Python via Pyodide | Reaproveita o código e os testes do projeto original |
| ADR-013 | Persistência em `localStorage` (JSON) | Sem backend; dados ficam no dispositivo do aluno |
| ADR-014 | Escritor RFC 5545 próprio (VTIMEZONE fixo -03, escape, folding 75 octetos) | Sem dependência; Brasil sem horário de verão desde 2019 |
| ADR-015 | Parser com `html.parser` da biblioteca padrão | Evita baixar BeautifulSoup no navegador |
| ADR-016 | UID = sha1(período\|código\|turma\|data\|início) | Estável entre exportações; reimportar atualiza |
| ADR-017 | Sem login no SIG nem Google/CalDAV na versão web | CORS e segredos OAuth inviáveis sem servidor |
| ADR-018 | `docs/sigagenda.zip` gerado por `tools/build_web.py` (build reprodutível) | Mesmo conteúdo ⇒ mesmo hash ⇒ cache correto |
