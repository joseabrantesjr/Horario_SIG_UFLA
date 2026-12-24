"""Parser do horario do SIG (HTML -> ClassSlot). Funcao pura, sem rede (F4-E3).

Layout do SIG, conforme o script legado: <tbody> com uma linha por hora; coluna 0 = hora,
colunas 1..7 = dias (o legado mapeia coluna i -> weekday (i-2) % 7, ou seja, coluna 1 = domingo).
Celula: "CODIGO TURMA - LOCAL"; o nome vem de <abbr title="Nome / ...">CODIGO</abbr>.
Aqui o mapeamento usa o cabecalho (thead) quando existir; senao, o layout legado.
"""
from __future__ import annotations
import re
import unicodedata
from typing import Dict, List, Optional, Tuple

from bs4 import BeautifulSoup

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


def _header_map(soup: BeautifulSoup, ncols: int) -> Optional[Dict[int, int]]:
    thead = soup.find("thead")
    if not thead:
        return None
    ths = [_norm(th.get_text()) for th in thead.find_all(["th", "td"])]
    if len(ths) != ncols:
        return None
    mapping: Dict[int, int] = {}
    for i, h in enumerate(ths):
        if i and h[:3] in _DAYS:
            mapping[i] = _DAYS[h[:3]]
    return mapping or None


def parse_schedule(html: str) -> List[ClassSlot]:
    soup = BeautifulSoup(html, "html.parser")
    body = soup.find("tbody")
    if body is None:
        raise ParseError("Não encontrei a tabela de horários. Salve a página 'Horário' do SIG "
                         "(Ctrl+S, 'Página da Web, somente HTML') e tente de novo.")
    rows = [[_clean(td.get_text(" ")) for td in tr.find_all("td")] for tr in body.find_all("tr")]
    rows = [r for r in rows if len(r) >= 2]
    if not rows:
        raise ParseError("A tabela de horários está vazia.")
    ncols = len(rows[0])
    colmap = _header_map(soup, ncols) or {i: (i - 2) % 7 for i in range(1, min(ncols, 8))}
    names = {}
    for ab in soup.find_all("abbr"):
        code = _clean(ab.get_text())
        title = ab.get("title", "")
        if code and title:
            names[code] = _clean(title.split(" / ")[0])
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
        starts.sort()
        run_start = prev_end = None
        for st in starts:
            end = add_minutes(st, 60)
            if run_start is not None and st == prev_end:
                prev_end = end
                continue
            if run_start is not None:
                slots.append(ClassSlot(code, names.get(code, code), turma, room, wd, run_start, prev_end))
            run_start, prev_end = st, end
        slots.append(ClassSlot(code, names.get(code, code), turma, room, wd, run_start, prev_end))
    slots.sort(key=lambda s: (s.weekday, s.start, s.code))
    return slots
