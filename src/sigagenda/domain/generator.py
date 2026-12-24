"""Gerador de ocorrencias: slots + calendario letivo -> eventos datados (F4-E5)."""
from __future__ import annotations
import hashlib
from datetime import date, datetime, timedelta
from typing import List, Optional, Sequence

from .models import ClassSlot, Occurrence, Term


def add_minutes(hhmm: str, minutes: int) -> str:
    t = datetime.strptime(hhmm, "%H:%M") + timedelta(minutes=minutes)
    return t.strftime("%H:%M")


def make_uid(import_id: int, code: str, turma: str, day: str, start: str) -> str:
    raw = f"{import_id}|{code}|{turma}|{day}|{start}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest() + "@sigagenda"


def make_title(slot: ClassSlot, template: str = "{code} - {name} ({turma})") -> str:
    title = template.format(code=slot.code, name=slot.name, turma=slot.turma)
    return title.replace("()", "").replace("  ", " ").strip()


def make_description(slot: ClassSlot, term: Term) -> str:
    lines = [f"Código: {slot.code}", f"Disciplina: {slot.name}"]
    if slot.turma:
        lines.append(f"Turma: {slot.turma}")
    if slot.room:
        lines.append(f"Local: {slot.room}")
    lines.append(f"Período letivo: {term.term_id}")
    lines.append("Gerado pelo SIG Agenda UFLA")
    return "\n".join(lines)


def generate(slots: Sequence[ClassSlot], term: Term, import_id: int, duration_min: Optional[int] = None,
             title_template: str = "{code} - {name} ({turma})") -> List[Occurrence]:
    out: List[Occurrence] = []
    d = term.start
    one = timedelta(days=1)
    while d <= term.end:
        if term.is_class_day(d):
            for s in slots:
                if s.weekday != d.weekday():
                    continue
                end = add_minutes(s.start, duration_min) if duration_min else s.end
                day = d.isoformat()
                out.append(Occurrence(
                    uid=make_uid(import_id, s.code, s.turma, day, s.start),
                    title=make_title(s, title_template), date=day, start=s.start, end=end,
                    room=s.room, description=make_description(s, term), slot_id=s.id))
        d += one
    out.sort(key=lambda o: (o.date, o.start, o.title))
    return out
