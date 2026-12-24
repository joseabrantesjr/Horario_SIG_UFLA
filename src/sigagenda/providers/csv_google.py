"""CSV no formato de importacao do Google Agenda."""
from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Sequence

from ..domain.models import Occurrence

HEADER = ["Subject", "Start Date", "Start Time", "End Date", "End Time", "All Day Event",
          "Description", "Location", "Private"]


def _d(iso: str) -> str:
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%m/%d/%Y")


def _t(hhmm: str) -> str:
    return datetime.strptime(hhmm, "%H:%M").strftime("%I:%M %p").lstrip("0")


def build_csv(occs: Sequence[Occurrence]) -> str:
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(HEADER)
    for o in occs:
        if o.deleted:
            continue
        w.writerow([o.title, _d(o.date), _t(o.start), _d(o.date), _t(o.end), "False",
                    o.description.replace("\n", " | "), o.room, "False"])
    return buf.getvalue()
