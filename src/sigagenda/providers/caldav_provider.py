"""CalDAV (iCloud, Nextcloud, Fastmail...) (F4-E10). Opcional: pip install 'sigagenda[caldav]'.

iCloud exige "senha especifica de app". Nao testado contra servidor real nesta entrega.
"""
from __future__ import annotations
from typing import Optional, Sequence

from ..domain.models import Occurrence
from .base import Provider, Result
from .ics import build_ics


def open_calendar(url: str, user: str, password: str, name: Optional[str] = None):  # pragma: no cover - rede
    import caldav
    principal = caldav.DAVClient(url=url, username=user, password=password).principal()
    cals = principal.calendars()
    if not cals:
        raise RuntimeError("Nenhuma agenda encontrada nesse servidor.")
    if name:
        for c in cals:
            if c.name == name:
                return c
    return cals[0]


class CaldavProvider(Provider):
    name = "caldav"
    can_delete_remote = True

    def __init__(self, calendar):
        self.cal = calendar

    def export(self, batch_id, occs: Sequence[Occurrence]) -> Result:
        errors, n = [], 0
        for o in occs:
            try:
                self.cal.save_event(build_ics([o], batch_id))
                n += 1
            except Exception as e:  # noqa: BLE001
                errors.append(f"{o.title} {o.date}: {e}")
        return Result(not errors, n, errors)

    def delete(self, batch_id, occs: Sequence[Occurrence] = (), remote_ref=None) -> Result:
        errors, n = [], 0
        for o in occs:
            try:
                self.cal.event_by_uid(o.uid).delete()
                n += 1
            except Exception as e:  # noqa: BLE001
                errors.append(f"{o.uid}: {e}")
        return Result(not errors, n, errors)
