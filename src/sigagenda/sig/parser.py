"""Parser do horario do SIG (HTML -> ClassSlot). Funcao pura, so biblioteca padrao.

Layout do SIG (script legado): <tbody> com uma linha por hora; coluna 0 = hora,
colunas 1..7 = dias (coluna 1 = domingo). Celula: "CODIGO TURMA - LOCAL"; o nome da
disciplina vem de <abbr title="Nome / ...">CODIGO</abbr>. Com <thead>, o mapeamento
de dias usa o cabecalho; sem ele, vale o layout legado.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import replace
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple

from ..domain.generator import add_minutes
from ..domain.models import ClassSlot


class ParseError(Exception):
    pass


_DAYS = {"seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "sab": 5, "dom": 6}
_TIME = re.compile(r"(\d{1,2}):(\d{2})")


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


def _clean(text: str) -> str:
    return " ".join(text.split())


class _Collector(HTMLParser):
    """Coleta linhas/celulas de tabelas e os <abbr title> sem depender de bs4."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_thead = False
        self.in_tbody = False
        self.has_tbody = False
        self.rows: List[dict] = []
        self.names: Dict[str, str] = {}
        self._row: Optional[dict] = None
        self._cell: Optional[Tuple[str, List[str]]] = None
        self._abbr_title: Optional[str] = None
        self._abbr_text: List[str] = []

    def _end_cell(self) -> None:
        if self._cell is not None and self._row is not None:
            tag, parts = self._cell
            self._row["cells"].append((tag, _clean(" ".join(parts))))
        self._cell = None

    def _end_row(self) -> None:
        self._end_cell()
        if self._row is not None:
            self.rows.append(self._row)
        self._row = None

    def handle_starttag(self, tag, attrs):
        if tag == "thead":
            self.in_thead = True
        elif tag == "tbody":
            self.in_tbody = True
            self.has_tbody = True
            self.in_thead = False
        elif tag == "tr":
            self._end_row()
            self._row = {"thead": self.in_thead, "tbody": self.in_tbody, "cells": []}
        elif tag in ("td", "th"):
            if self._row is None:
                self._row = {"thead": self.in_thead, "tbody": self.in_tbody, "cells": []}
            self._end_cell()
            self._cell = (tag, [])
        elif tag == "br" and self._cell is not None:
            self._cell[1].append(" ")
        elif tag == "abbr":
            self._abbr_title = dict(attrs).get("title") or ""
            self._abbr_text = []

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self._end_cell()
        elif tag == "tr":
            self._end_row()
        elif tag == "thead":
            self._end_row()
            self.in_thead = False
        elif tag == "tbody":
            self._end_row()
            self.in_tbody = False
        elif tag == "abbr" and self._abbr_title is not None:
            code = _clean("".join(self._abbr_text))
            if code and self._abbr_title:
                self.names[code] = _clean(self._abbr_title.split(" / ")[0])
            self._abbr_title = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell[1].append(data)
        if self._abbr_title is not None:
            self._abbr_text.append(data)

    def close(self):
        super().close()
        self._end_row()


def _header_map(header: Optional[List[str]], ncols: int) -> Optional[Dict[int, int]]:
    if not header or len(header) != ncols:
        return None
    mapping: Dict[int, int] = {}
    for i, h in enumerate(header):
        h = _norm(h)
        if i and h[:3] in _DAYS:
            mapping[i] = _DAYS[h[:3]]
    return mapping or None


def parse_schedule(html: str) -> List[ClassSlot]:
    col = _Collector()
    col.feed(html or "")
    col.close()

    if col.has_tbody:
        body_rows = [r for r in col.rows if r["tbody"]]
    else:
        body_rows = [r for r in col.rows if not r["thead"] and sum(1 for t, _ in r["cells"] if t == "td") >= 2]
        if not body_rows:
            raise ParseError("Não encontrei a tabela de horários. Salve a página 'Horário' do SIG "
                             "(Ctrl+S, 'Página da Web, somente HTML') e tente de novo.")

    rows = [[text for tag, text in r["cells"] if tag == "td"] for r in body_rows]
    rows = [r for r in rows if len(r) >= 2]
    if not rows:
        raise ParseError("A tabela de horários está vazia.")

    header: Optional[List[str]] = None
    for r in col.rows:
        if r["thead"] or (not r["tbody"] and any(t == "th" for t, _ in r["cells"])):
            header = [text for _, text in r["cells"]]
            break

    ncols = len(rows[0])
    colmap = _header_map(header, ncols) or {i: (i - 2) % 7 for i in range(1, min(ncols, 8))}

    cells: Dict[Tuple[int, str, str, str], List[str]] = {}
    for row in rows:
        m = _TIME.search(row[0])
        if not m:
            continue
        start = f"{int(m.group(1)):02d}:{m.group(2)}"
        for i, cell in enumerate(row[1:], start=1):
            if i not in colmap or cell in ("", "-"):
                continue
            parts = cell.split(" - ")
            head = parts[0].split()
            if not head:
                continue
            code = head[0]
            turma = " ".join(head[1:])
            room = " - ".join(parts[1:]).strip()
            cells.setdefault((colmap[i], code, turma, room), []).append(start)
    if not cells:
        raise ParseError("Não encontrei nenhuma aula na tabela. O formato do SIG pode ter mudado.")

    slots: List[ClassSlot] = []
    for (wd, code, turma, room), starts in cells.items():
        name = col.names.get(code, code)
        run_start = prev_end = None
        for st in sorted(set(starts)):
            end = add_minutes(st, 60)
            if run_start is not None and st == prev_end:
                prev_end = end
                continue
            if run_start is not None:
                slots.append(ClassSlot(code, name, turma, room, wd, run_start, prev_end))
            run_start, prev_end = st, end
        slots.append(ClassSlot(code, name, turma, room, wd, run_start, prev_end))
    slots.sort(key=lambda s: (s.weekday, s.start, s.code))
    return [replace(s, id=i) for i, s in enumerate(slots)]
