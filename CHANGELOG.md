# Changelog

## 2.0.0 – versão web (GitHub Pages + Pyodide)
- Interface estática (`docs/`) com 5 passos: horário, disciplinas, período/opções, conferência e exportação.
- Núcleo Python reaproveitado (domínio, calendário, ICS, CSV) e exposto por `sigagenda.api` (JSON).
- Parser sem BeautifulSoup; aceita colar o HTML; detecta UTF-8 ou Windows-1252.
- Dias sem aula extras, duração por aula, modelo de título, alerta no `.ics`, edição em lote por disciplina, evento manual.
- Persistência em `localStorage`; botão para apagar dados.
- Workflow de testes + deploy no Pages.
