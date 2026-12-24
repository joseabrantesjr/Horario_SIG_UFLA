"""SQLite local com migrations versionadas, backup automatico e restauracao (F4-E1, F6-E3).

Decisao registrada em docs/DECISOES.md (ADR-011): sqlite3 da biblioteca padrao + runner proprio,
em vez de SQLAlchemy/Alembic, para zero dependencias em maquinas antigas.
"""
from __future__ import annotations
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from ..domain.models import ClassSlot, Occurrence

MIGRATIONS = [
    (1, """
CREATE TABLE schedule_import(id INTEGER PRIMARY KEY, source TEXT NOT NULL CHECK(source IN('html','sig_login')),
  term_id TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE class_slot(id INTEGER PRIMARY KEY, import_id INTEGER NOT NULL REFERENCES schedule_import(id) ON DELETE CASCADE,
  code TEXT NOT NULL, name TEXT NOT NULL, turma TEXT NOT NULL DEFAULT '', room TEXT NOT NULL DEFAULT '',
  weekday INTEGER NOT NULL CHECK(weekday BETWEEN 0 AND 6), start_time TEXT NOT NULL, end_time TEXT NOT NULL);
CREATE TABLE occurrence(id INTEGER PRIMARY KEY, import_id INTEGER NOT NULL REFERENCES schedule_import(id) ON DELETE CASCADE,
  slot_id INTEGER REFERENCES class_slot(id) ON DELETE SET NULL,
  uid TEXT NOT NULL UNIQUE, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', room TEXT NOT NULL DEFAULT '',
  date TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL,
  edited INTEGER NOT NULL DEFAULT 0, deleted INTEGER NOT NULL DEFAULT 0);
CREATE TABLE export_batch(id TEXT PRIMARY KEY, provider TEXT NOT NULL CHECK(provider IN('ics','csv','google','caldav')),
  created_at TEXT NOT NULL, event_count INTEGER NOT NULL, remote_ref TEXT, status TEXT NOT NULL CHECK(status IN('done','deleted','partial')));
CREATE TABLE export_event_ref(batch_id TEXT NOT NULL REFERENCES export_batch(id) ON DELETE CASCADE,
  occurrence_id INTEGER NOT NULL REFERENCES occurrence(id) ON DELETE CASCADE, remote_id TEXT, PRIMARY KEY(batch_id, occurrence_id));
CREATE TABLE term_cache(term_id TEXT PRIMARY KEY, source_version TEXT NOT NULL, loaded_at TEXT NOT NULL);
CREATE TABLE app_setting(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX ix_occ_date ON occurrence(date);
CREATE INDEX ix_slot_import ON class_slot(import_id);
CREATE INDEX ix_ref_batch ON export_event_ref(batch_id);
""", """
DROP TABLE export_event_ref; DROP TABLE export_batch; DROP TABLE occurrence; DROP TABLE class_slot;
DROP TABLE schedule_import; DROP TABLE term_cache; DROP TABLE app_setting;
"""),
    (2, "ALTER TABLE export_batch ADD COLUMN note TEXT;", "ALTER TABLE export_batch DROP COLUMN note;"),
]
LATEST = MIGRATIONS[-1][0]
KEEP_BACKUPS = 5


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.conn: Optional[sqlite3.Connection] = None

    # ---- conexao e migrations
    def open(self) -> "Database":
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.migrate()
        return self

    def close(self) -> None:
        if self.conn:
            self.conn.close()
            self.conn = None

    @property
    def version(self) -> int:
        return self.conn.execute("PRAGMA user_version").fetchone()[0]

    def backup(self) -> Optional[Path]:
        if str(self.path) == ":memory:" or not self.path.exists() or self.path.stat().st_size == 0:
            return None
        bdir = self.path.parent / "backups"
        bdir.mkdir(exist_ok=True)
        dest = bdir / f"{datetime.now():%Y%m%d-%H%M%S}-v{self.version}.db"
        self.conn.execute("PRAGMA wal_checkpoint(FULL)")
        shutil.copy2(self.path, dest)
        for old in sorted(bdir.glob("*.db"))[:-KEEP_BACKUPS]:
            old.unlink()
        return dest

    def migrate(self, target: int = LATEST, migrations=None) -> None:
        migs = migrations or MIGRATIONS
        cur = self.version
        pending = [m for m in migs if cur < m[0] <= target]
        if not pending:
            return
        bkp = self.backup() if cur > 0 else None
        try:
            self.conn.execute("BEGIN")
            for ver, up, _down in pending:
                for stmt in [s for s in up.split(";") if s.strip()]:
                    self.conn.execute(stmt)
                self.conn.execute(f"PRAGMA user_version={ver}")
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            if bkp:
                self.restore(bkp)
            raise

    def downgrade(self, target: int) -> None:
        """Reversao manual; 0002 requer SQLite >= 3.35 (DROP COLUMN). Faz backup antes."""
        self.backup()
        self.conn.execute("BEGIN")
        try:
            for ver, _up, down in sorted(MIGRATIONS, reverse=True):
                if target < ver <= self.version:
                    for stmt in [s for s in down.split(";") if s.strip()]:
                        self.conn.execute(stmt)
                    self.conn.execute(f"PRAGMA user_version={ver - 1}")
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise

    def restore(self, backup_path) -> None:
        self.close()
        shutil.copy2(backup_path, self.path)
        self.conn = sqlite3.connect(str(self.path), isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")

    def list_backups(self) -> List[Path]:
        return sorted((self.path.parent / "backups").glob("*.db"))

    # ---- configuracao
    def get_setting(self, key: str, default: str = "") -> str:
        r = self.conn.execute("SELECT value FROM app_setting WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute("INSERT INTO app_setting(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    # ---- importacao e slots
    def create_import(self, source: str, slots: Sequence[ClassSlot]) -> int:
        self.conn.execute("BEGIN")
        try:
            cur = self.conn.execute("INSERT INTO schedule_import(source,created_at) VALUES(?,?)", (source, _now()))
            iid = cur.lastrowid
            for s in slots:
                self.conn.execute("INSERT INTO class_slot(import_id,code,name,turma,room,weekday,start_time,end_time) VALUES(?,?,?,?,?,?,?,?)",
                                  (iid, s.code, s.name, s.turma, s.room, s.weekday, s.start, s.end))
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise
        self.set_setting("current_import", str(iid))
        return iid

    def current_import(self) -> Optional[int]:
        v = self.get_setting("current_import")
        return int(v) if v else None

    def list_slots(self, import_id: int) -> List[ClassSlot]:
        rows = self.conn.execute("SELECT * FROM class_slot WHERE import_id=? ORDER BY weekday,start_time,code", (import_id,))
        return [ClassSlot(r["code"], r["name"], r["turma"], r["room"], r["weekday"], r["start_time"], r["end_time"], r["id"]) for r in rows]

    def delete_slot(self, slot_id: int) -> None:
        self.conn.execute("DELETE FROM occurrence WHERE slot_id=?", (slot_id,))
        self.conn.execute("DELETE FROM class_slot WHERE id=?", (slot_id,))

    # ---- ocorrencias
    @staticmethod
    def _occ(r) -> Occurrence:
        return Occurrence(r["uid"], r["title"], r["date"], r["start_time"], r["end_time"], r["room"], r["description"],
                          r["slot_id"], bool(r["edited"]), bool(r["deleted"]), r["id"])

    def replace_occurrences(self, import_id: int, occs: Sequence[Occurrence]) -> None:
        self.conn.execute("BEGIN")
        try:
            self.conn.execute("DELETE FROM occurrence WHERE import_id=?", (import_id,))
            self.conn.executemany(
                "INSERT INTO occurrence(import_id,slot_id,uid,title,description,room,date,start_time,end_time) VALUES(?,?,?,?,?,?,?,?,?)",
                [(import_id, o.slot_id, o.uid, o.title, o.description, o.room, o.date, o.start, o.end) for o in occs])
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK")
            raise

    def list_occurrences(self, import_id: int, include_deleted: bool = False) -> List[Occurrence]:
        q = "SELECT * FROM occurrence WHERE import_id=?" + ("" if include_deleted else " AND deleted=0") + " ORDER BY date,start_time,title"
        return [self._occ(r) for r in self.conn.execute(q, (import_id,))]

    def get_occurrence(self, occ_id: int) -> Optional[Occurrence]:
        r = self.conn.execute("SELECT * FROM occurrence WHERE id=?", (occ_id,)).fetchone()
        return self._occ(r) if r else None

    def update_occurrence(self, occ_id: int, **f) -> None:
        cols = {"title": "title", "description": "description", "room": "room", "date": "date", "start": "start_time", "end": "end_time"}
        sets = ", ".join(f"{cols[k]}=?" for k in f)
        self.conn.execute(f"UPDATE occurrence SET {sets}, edited=1 WHERE id=?", (*f.values(), occ_id))

    def soft_delete_occurrence(self, occ_id: int) -> None:
        self.conn.execute("UPDATE occurrence SET deleted=1 WHERE id=?", (occ_id,))

    def delete_series(self, slot_id: int) -> int:
        return self.conn.execute("UPDATE occurrence SET deleted=1 WHERE slot_id=? AND deleted=0", (slot_id,)).rowcount

    def shift_series_time(self, slot_id: int, start: str, end: str) -> int:
        return self.conn.execute("UPDATE occurrence SET start_time=?, end_time=?, edited=1 WHERE slot_id=? AND deleted=0", (start, end, slot_id)).rowcount

    def add_occurrence(self, import_id: int, o: Occurrence) -> int:
        cur = self.conn.execute(
            "INSERT INTO occurrence(import_id,slot_id,uid,title,description,room,date,start_time,end_time,edited) VALUES(?,?,?,?,?,?,?,?,?,1)",
            (import_id, None, o.uid, o.title, o.description, o.room, o.date, o.start, o.end))
        return cur.lastrowid

    # ---- lotes
    def create_batch(self, batch_id: str, provider: str, occs: Sequence[Occurrence], remote_ref: Optional[str] = None,
                     status: str = "done") -> None:
        self.conn.execute("INSERT INTO export_batch(id,provider,created_at,event_count,remote_ref,status) VALUES(?,?,?,?,?,?)",
                          (batch_id, provider, _now(), len(occs), remote_ref, status))
        self.conn.executemany("INSERT OR IGNORE INTO export_event_ref(batch_id,occurrence_id) VALUES(?,?)",
                              [(batch_id, o.id) for o in occs if o.id is not None])

    def list_batches(self) -> List[Dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM export_batch ORDER BY created_at DESC, rowid DESC")]

    def get_batch(self, batch_id: str) -> Optional[Dict]:
        r = self.conn.execute("SELECT * FROM export_batch WHERE id=?", (batch_id,)).fetchone()
        return dict(r) if r else None

    def batch_occurrences(self, batch_id: str) -> List[Occurrence]:
        q = ("SELECT o.* FROM occurrence o JOIN export_event_ref e ON e.occurrence_id=o.id WHERE e.batch_id=? ORDER BY o.date,o.start_time")
        return [self._occ(r) for r in self.conn.execute(q, (batch_id,))]

    def set_batch_status(self, batch_id: str, status: str) -> None:
        self.conn.execute("UPDATE export_batch SET status=? WHERE id=?", (status, batch_id))

    def delete_all_data(self) -> None:
        """Direito de exclusao (LGPD): apaga horarios, ocorrencias e lotes locais."""
        for t in ("export_event_ref", "export_batch", "occurrence", "class_slot", "schedule_import", "app_setting"):
            self.conn.execute(f"DELETE FROM {t}")
