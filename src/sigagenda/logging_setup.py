"""Log local rotativo em JSON, sem PII (F6-E2)."""
from __future__ import annotations
import json
import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_SECRET = re.compile(r"(senha|password|token|secret|login)\s*[=:]\s*\S+", re.I)


class JsonRedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        msg = _SECRET.sub(r"\1=***", record.getMessage())
        if record.exc_info:
            msg += " | " + _SECRET.sub(r"\1=***", self.formatException(record.exc_info))
        return json.dumps({"ts": self.formatTime(record), "level": record.levelname, "msg": msg}, ensure_ascii=False)


def setup(data_dir: Path, level: str = "INFO") -> logging.Logger:
    log = logging.getLogger("sigagenda")
    log.setLevel(level)
    if not log.handlers:
        h = RotatingFileHandler(Path(data_dir) / "sigagenda.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        h.setFormatter(JsonRedactingFormatter())
        log.addHandler(h)
    return log
