from __future__ import annotations
import re
from datetime import date, datetime
from typing import Dict, Optional

from ..domain.models import Term

_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def validate_fields(title: str, day: str, start: str, end: str, room: str = "", description: str = "",
                    term: Optional[Term] = None) -> Dict[str, str]:
    title, room = title.strip(), room.strip()
    if not title:
        raise ValueError("Informe o título.")
    if len(title) > 200:
        raise ValueError("O título pode ter no máximo 200 caracteres.")
    if re.search(r"[\r\n\x00]", title) or re.search(r"[\r\n\x00]", room):
        raise ValueError("Título e local não podem ter quebras de linha.")
    if len(room) > 200:
        raise ValueError("O local pode ter no máximo 200 caracteres.")
    description = description.replace("\r", "").strip()
    if len(description) > 2000:
        raise ValueError("A descrição pode ter no máximo 2000 caracteres.")
    try:
        d = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("Data inválida (use AAAA-MM-DD).") from None
    if not (_HHMM.match(start) and _HHMM.match(end)):
        raise ValueError("Horário inválido (use HH:MM).")
    if end <= start:
        raise ValueError("O horário final deve ser depois do inicial.")
    if term and not (term.start <= d <= term.end):
        raise ValueError(f"A data deve estar dentro do período letivo ({term.start:%d/%m/%Y} a {term.end:%d/%m/%Y}).")
    return dict(title=title, date=d.isoformat(), start=start, end=end, room=room, description=description)


def check_hhmm(start: str, end: str) -> None:
    if not (_HHMM.match(start) and _HHMM.match(end)) or end <= start:
        raise ValueError("Horários inválidos: use HH:MM e o final deve ser depois do inicial.")
