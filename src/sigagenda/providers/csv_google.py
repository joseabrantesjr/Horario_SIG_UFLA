"""CSV no formato de importacao do Google Agenda (F4-E7)."""
from __future__ import annotations
import csv
import io
from datetime import datetime

from .base import Provider, Result

HEADER = ["Subject", "Start Date", "Start Time", "End Date", "End Time", "All Day Event", "Description", "Location", "Private"]


def _d(iso: str) -> str:
    return datetime.strptime(iso, "%Y-%m-%d").strftime("%m/%d/%Y")


def _t(hhmm: str) -> str:
    t = datetime.strptime(hhmm, "%H:%M")
    return t.strftime("%I:%M %p").lstrip("0")


class CsvGoogleProvider(Provider):
    name = "csv"

    def export(self, batch_id, occs) -> Result:
        buf = io.StringIO(newline="")
        w = csv.writer(buf, lineterminator="\r\n")
        w.writerow(HEADER)
        for o in occs:
            w.writerow([o.title, _d(o.date), _t(o.start), _d(o.date), _t(o.end), "False",
                        o.description.replace("\n", " | "), o.room, "False"])
        return Result(True, len(occs), payload=buf.getvalue().encode("utf-8"), filename="horario-ufla.csv",
                      mimetype="text/csv; charset=utf-8")
