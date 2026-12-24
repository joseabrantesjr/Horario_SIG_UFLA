"""Fachada JSON para o navegador (Pyodide). Toda funcao recebe/retorna str ou tipos simples.

Uso no JS:  const api = pyodide.pyimport("sigagenda.api");  JSON.parse(api.parse_html(html))
"""
from __future__ import annotations

import json
from dataclasses import asdict, fields
from datetime import date
from typing import Dict, List

from . import __version__
from .calendar_ufla.loader import CalendarError, current_term, list_terms, load_term
from .domain.generator import generate, with_extra_no_class
from .domain.models import ClassSlot, Occurrence
from .providers.csv_google import build_csv
from .providers.ics import build_ics
from .sig.parser import ParseError, parse_schedule

_OCC_FIELDS = {f.name for f in fields(Occurrence)}


def _ok(**kw) -> str:
    return json.dumps({"ok": True, **kw}, ensure_ascii=False)


def _err(msg: str) -> str:
    return json.dumps({"ok": False, "error": msg}, ensure_ascii=False)


def _term_dict(t) -> dict:
    return {"id": t.term_id, "start": t.start.isoformat(), "end": t.end.isoformat(),
            "holidays": [{"date": d.isoformat(), "name": n} for d, n in sorted(t.holidays.items())],
            "no_class_days": [{"date": d.isoformat(), "name": n} for d, n in sorted(t.no_class_days.items())],
            "source_url": t.source_url, "source_version": t.source_version, "notes": t.notes}


def info(today_iso: str = "") -> str:
    """Calendarios instalados e o periodo sugerido para a data informada (padrao: hoje)."""
    try:
        today = date.fromisoformat(today_iso) if today_iso else date.today()
        terms = [_term_dict(load_term(t)) for t in list_terms()]
        return _ok(version=__version__, terms=terms, suggested=current_term(today).term_id)
    except (CalendarError, ValueError) as exc:
        return _err(str(exc))


def parse_html(html: str) -> str:
    try:
        slots = parse_schedule(html)
    except ParseError as exc:
        return _err(str(exc))
    return _ok(slots=[asdict(s) for s in slots])


def _parse_extra_days(raw: str) -> Dict[date, str]:
    out: Dict[date, str] = {}
    for tok in raw.replace(",", " ").replace(";", " ").split():
        tok = tok.strip()
        try:
            if "/" in tok:
                dd, mm, yy = tok.split("/")
                out[date(int(yy), int(mm), int(dd))] = "Dia sem aula (informado por você)"
            elif tok:
                out[date.fromisoformat(tok)] = "Dia sem aula (informado por você)"
        except ValueError:
            raise ValueError(f"Data inválida em 'dias sem aula': {tok} (use AAAA-MM-DD ou DD/MM/AAAA)")
    return out


def build_events(slots_json: str, term_id: str, options_json: str = "{}") -> str:
    """Gera as ocorrencias. options: title (modelo), duration (min), extra_no_class (datas)."""
    try:
        opts = json.loads(options_json or "{}")
        slots = [ClassSlot(**{k: v for k, v in s.items() if k in ClassSlot.__dataclass_fields__})
                 for s in json.loads(slots_json)]
        if not slots:
            return _err("Selecione ao menos uma disciplina.")
        term = with_extra_no_class(load_term(term_id), _parse_extra_days(str(opts.get("extra_no_class", ""))))
        dur_raw = str(opts.get("duration", "") or "").strip()
        duration = int(dur_raw) if dur_raw else None
        if duration is not None and not 10 <= duration <= 600:
            return _err("A duração deve ficar entre 10 e 600 minutos.")
        occs = generate(slots, term, duration, opts.get("title") or "{code} - {name} ({turma})")
    except (CalendarError, ValueError, TypeError, KeyError) as exc:
        return _err(str(exc))
    return _ok(events=[asdict(o) for o in occs], term=_term_dict(term))


def _to_occs(events_json: str) -> List[Occurrence]:
    return [Occurrence(**{k: v for k, v in e.items() if k in _OCC_FIELDS}) for e in json.loads(events_json)]


def export_ics(events_json: str, alarm_min: int = 0, batch_id: str = "web") -> str:
    return build_ics(_to_occs(events_json), batch_id, int(alarm_min) or None)


def export_csv(events_json: str) -> str:
    return build_csv(_to_occs(events_json))
