# Desvios do guia (registro de decisões)

| ADR | Guia previa | Implementado | Motivo |
|---|---|---|---|
| ADR-011 | Flask + HTMX | WSGI da biblioteca padrão, HTML renderizado no servidor, sem JS | Zero dependências, roda em Python 3.9 (macOS 12) e foi testável por completo |
| ADR-012 | SQLAlchemy + Alembic | `sqlite3` + runner de migrations (`PRAGMA user_version`), backup automático e restauração em falha | Menos dependências; mesmo contrato de dados da Seção 4 |
| ADR-013 | `icalendar` | Escritor RFC 5545 próprio (VTIMEZONE fixo -03, escape, folding 75 octetos) | Sem dependência; Brasil sem horário de verão desde 2019 |
| ADR-014 | JSON Schema (`jsonschema`) | Validação própria em `parse_term` | Sem dependência |
| ADR-015 | UID com batch id | UID = sha1(import\|código\|turma\|data\|início) | Estável entre exportações; lote registrado à parte |
| ADR-016 | pywebview | Não implementado | Navegador padrão basta no MVP |
