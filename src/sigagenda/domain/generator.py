"""Gerador de ocorrencias: slots + calendario letivo -> eventos datados."""
from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Sequence

from .models import ClassSlot, Occurrence, Term

DEFAULT_TITLE = "{code} - {name} ({turma})"


def add_minutes(hhmm: str, minutes: int) -> str:
    t = datetime.strptime(hhmm, "%H:%M") + timedelta(minutes=minutes)
    return t.strftime("%H:%M")


def make_uid(term_id: str, code: str, turma: str, day: str, start: str) -> str:
    """UID estavel: reimportar o mesmo horario atualiza os eventos em vez de duplicar."""
    raw = f"{term_id}|{code}|{turma}|{day}|{start}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest() + "@sigagenda"


def make_title(slot: ClassSlot, template: str = DEFAULT_TITLE) -> str:
    title = (template or DEFAULT_TITLE)
    for key, value in (("{code}", slot.code), ("{name}", slot.name), ("{turma}", slot.turma), ("{room}", slot.room)):
        title = title.replace(key, value)
    title = title.replace("()", "")
    return " ".join(title.split()).strip(" -")


def make_description(slot: ClassSlot, term: Term) -> str:
    lines = [f"Código: {slot.code}", f"Disciplina: {slot.name}"]
    if slot.turma:
        lines.append(f"Turma: {slot.turma}")
    if slot.room:
        lines.append(f"Local: {slot.room}")
    lines.append(f"Período letivo: {term.term_id}")
    lines.append("Gerado pelo SIG Agenda UFLA (web)")
    return "\n".join(lines)


def with_extra_no_class(term: Term, extra: Optional[Dict[date, str]]) -> Term:
    if not extra:
        return term
    merged = dict(term.no_class_days)
    merged.update(extra)
    return replace(term, no_class_days=merged)


def generate(slots: Sequence[ClassSlot], term: Term, duration_min: Optional[int] = None,
             title_template: str = DEFAULT_TITLE) -> List[Occurrence]:
    by_weekday: Dict[int, List[ClassSlot]] = {}
    for s in slots:
        by_weekday.setdefault(s.weekday, []).append(s)
    out: List[Occurrence] = []
    d = term.start
    one = timedelta(days=1)
    while d <= term.end:
        if term.is_class_day(d):
            for s in by_weekday.get(d.weekday(), ()):
                end = add_minutes(s.start, duration_min) if duration_min else s.end
                day = d.isoformat()
                out.append(Occurrence(
                    uid=make_uid(term.term_id, s.code, s.turma, day, s.start),
                    title=make_title(s, title_template), date=day, start=s.start, end=end,
                    room=s.room, description=make_description(s, term), code=s.code, turma=s.turma))
        d += one
    out.sort(key=lambda o: (o.date, o.start, o.title))
    return out
