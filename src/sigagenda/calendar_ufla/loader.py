"""Calendario letivo UFLA em JSON versionado. Fonte: PDFs oficiais da PROGRAD."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import List, Optional

from ..domain.models import Term

DATA_DIR = Path(__file__).parent / "data"


class CalendarError(Exception):
    pass


def _d(s: str) -> date:
    try:
        return date.fromisoformat(s)
    except ValueError as exc:
        raise CalendarError(f"data inválida: {s}") from exc


def parse_term(raw: dict) -> Term:
    for k in ("term_id", "start", "end", "holidays", "no_class_days", "source_url", "source_version"):
        if k not in raw:
            raise CalendarError(f"campo obrigatório ausente: {k}")
    term = Term(raw["term_id"], _d(raw["start"]), _d(raw["end"]),
                {_d(h["date"]): h["name"] for h in raw["holidays"]},
                {_d(h["date"]): h["name"] for h in raw["no_class_days"]},
                raw["source_url"], raw["source_version"], raw.get("notes", ""))
    if term.start > term.end:
        raise CalendarError("início depois do fim")
    return term


def list_terms(data_dir: Path = DATA_DIR) -> List[str]:
    return sorted(p.stem for p in data_dir.glob("*.json"))


def load_term(term_id: str, data_dir: Path = DATA_DIR) -> Term:
    p = data_dir / f"{term_id}.json"
    if not p.exists():
        raise CalendarError(f"calendário {term_id} não encontrado")
    return parse_term(json.loads(p.read_text(encoding="utf-8")))


def current_term(today: Optional[date] = None, data_dir: Path = DATA_DIR) -> Term:
    """Periodo em curso; em ferias, o proximo; depois do ultimo, o ultimo."""
    today = today or date.today()
    terms = sorted((load_term(t, data_dir) for t in list_terms(data_dir)), key=lambda t: t.start)
    if not terms:
        raise CalendarError("nenhum calendário instalado")
    for t in terms:
        if t.start <= today <= t.end:
            return t
    for t in terms:
        if t.start > today:
            return t
    return terms[-1]
