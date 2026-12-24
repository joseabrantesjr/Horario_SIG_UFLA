"""Modelos de dominio (sem dependencias externas)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, Optional

WEEKDAYS_PT = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]


@dataclass(frozen=True)
class ClassSlot:
    code: str
    name: str
    turma: str
    room: str
    weekday: int  # 0 = segunda
    start: str  # "HH:MM"
    end: str
    id: Optional[int] = None


@dataclass
class Term:
    term_id: str
    start: date
    end: date
    holidays: Dict[date, str] = field(default_factory=dict)
    no_class_days: Dict[date, str] = field(default_factory=dict)
    source_url: str = ""
    source_version: str = ""
    notes: str = ""

    def is_class_day(self, d: date) -> bool:
        return self.start <= d <= self.end and d not in self.holidays and d not in self.no_class_days


@dataclass
class Occurrence:
    uid: str
    title: str
    date: str  # ISO AAAA-MM-DD
    start: str
    end: str
    room: str = ""
    description: str = ""
    code: str = ""
    turma: str = ""
    edited: bool = False
    deleted: bool = False
