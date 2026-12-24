"""Exportador iCalendar (RFC 5545) sem dependencias externas (F4-E7)."""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Optional, Sequence

from ..domain.models import Occurrence
from .base import Provider, Result

TZID = "America/Sao_Paulo"
VTIMEZONE = ("BEGIN:VTIMEZONE", f"TZID:{TZID}", "BEGIN:STANDARD", "DTSTART:19700101T000000",
             "TZOFFSETFROM:-0300", "TZOFFSETTO:-0300", "TZNAME:-03", "END:STANDARD", "END:VTIMEZONE")


def esc(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r", "").replace("\n", "\\n"))


def fold(line: str) -> str:
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    out, cur = [], b""
    limit = 75
    for ch in line:
        b = ch.encode("utf-8")
        if len(cur) + len(b) > limit:
            out.append(cur.decode("utf-8"))
            cur, limit = b"", 74
        cur += b
    out.append(cur.decode("utf-8"))
    return "\r\n ".join(out)


def _dt(day: str, hhmm: str) -> str:
    return day.replace("-", "") + "T" + hhmm.replace(":", "") + "00"


def build_ics(occs: Sequence[Occurrence], batch_id: str, alarm_min: Optional[int] = None,
              now: Optional[datetime] = None) -> str:
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SIG Agenda UFLA//PT-BR//", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:Horário UFLA", f"X-WR-TIMEZONE:{TZID}", *VTIMEZONE]
    for o in occs:
        lines += ["BEGIN:VEVENT", f"UID:{o.uid}", f"DTSTAMP:{stamp}",
                  f"DTSTART;TZID={TZID}:{_dt(o.date, o.start)}", f"DTEND;TZID={TZID}:{_dt(o.date, o.end)}",
                  f"SUMMARY:{esc(o.title)}"]
        if o.room:
            lines.append(f"LOCATION:{esc(o.room)}")
        if o.description:
            lines.append(f"DESCRIPTION:{esc(o.description)}")
        lines.append(f"X-SIGAGENDA-BATCH:{batch_id}")
        if alarm_min:
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Aula", f"TRIGGER:-PT{int(alarm_min)}M", "END:VALARM"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(x) for x in lines) + "\r\n"


class IcsProvider(Provider):
    name = "ics"

    def __init__(self, alarm_min: Optional[int] = None):
        self.alarm_min = alarm_min

    def export(self, batch_id, occs) -> Result:
        data = build_ics(occs, batch_id, self.alarm_min).encode("utf-8")
        return Result(True, len(occs), payload=data, filename="horario-ufla.ics", mimetype="text/calendar; charset=utf-8")
