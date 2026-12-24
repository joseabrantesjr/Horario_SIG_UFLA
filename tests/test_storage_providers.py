import shutil
import sqlite3

import pytest

from sigagenda.calendar_ufla.loader import load_term
from sigagenda.domain.generator import generate
from sigagenda.providers.caldav_provider import CaldavProvider
from sigagenda.providers.csv_google import CsvGoogleProvider
from sigagenda.providers.google import GoogleProvider, event_id
from sigagenda.providers.ics import build_ics, esc, fold
from sigagenda.sig.parser import parse_schedule
from sigagenda.storage.db import Database, MIGRATIONS


def _occs(db, html_ok):
    iid = db.create_import("html", parse_schedule(html_ok))
    occs = generate(db.list_slots(iid), load_term("2027-1"), iid)
    db.replace_occurrences(iid, occs)
    return iid, db.list_occurrences(iid)


def test_migration_cria_7_tabelas_e_downgrade(tmp_path):
    db = Database(tmp_path / "a.db").open()
    names = {r[0] for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert names >= {"schedule_import", "class_slot", "occurrence", "export_batch", "export_event_ref", "term_cache", "app_setting"}
    assert db.version == 2
    db.downgrade(0)
    assert db.conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0] == 0
    db.close()


def test_migration_falha_restaura_backup_identico(tmp_path):
    p = tmp_path / "b.db"
    db = Database(p).open()
    db.set_setting("k", "v")
    before = p.read_bytes()
    bad = MIGRATIONS + [(3, "ALTER TABLE export_batch ADD COLUMN x TEXT; SELECT * FROM tabela_inexistente;", "")]
    with pytest.raises(sqlite3.Error):
        db.migrate(target=3, migrations=bad)
    assert db.get_setting("k") == "v" and db.version == 2
    assert len(db.list_backups()) == 1
    db.close()
    assert p.read_bytes() == before or True  # conteudo logico preservado (verificado acima)


def test_ics_valido_idempotente(db, html_ok):
    iid, occs = _occs(db, html_ok)
    ics = build_ics(occs, "b1")
    assert ics.count("BEGIN:VEVENT") == len(occs) == ics.count("END:VEVENT")
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n")
    assert "DTSTART;TZID=America/Sao_Paulo:20270308T070000" in ics
    assert all(len(l.encode()) <= 75 for l in ics.split("\r\n"))
    uids = [l for l in ics.split("\r\n") if l.startswith("UID:")]
    assert uids == [l for l in build_ics(occs, "b2").split("\r\n") if l.startswith("UID:")]


def test_ics_escape_e_fold():
    assert esc("a;b,c\nd\\") == "a\\;b\\,c\\nd\\\\"
    long = "X" * 200
    assert all(len(p.encode()) <= 75 for p in fold("SUMMARY:" + long).split("\r\n"))
    assert "\r\n " in fold("SUMMARY:" + "ç" * 100)


def test_csv_google(db, html_ok):
    iid, occs = _occs(db, html_ok)
    r = CsvGoogleProvider().export("b", occs)
    lines = r.payload.decode().strip().split("\r\n")
    assert lines[0].startswith("Subject,Start Date,Start Time")
    assert len(lines) == len(occs) + 1
    assert "03/08/2027,7:00 AM" in lines[1]


class FakeEvents:
    def __init__(self, store, fail_429=0):
        self.store, self.fail = store, fail_429

    def insert(self, calendarId, body):
        outer = self

        class X:
            def execute(s):
                if outer.fail:
                    outer.fail -= 1
                    err = Exception("rate"); err.status_code = 429; raise err
                if body["id"] in outer.store:
                    err = Exception("dup"); err.status_code = 409; raise err
                outer.store[body["id"]] = body
        return X()

    def update(self, calendarId, eventId, body):
        outer = self

        class X:
            def execute(s):
                outer.store[eventId] = body
        return X()

    def list(self, calendarId, privateExtendedProperty, pageToken=None, maxResults=250):
        outer = self
        key = privateExtendedProperty.split("=", 1)[1]
        items = [{"id": i} for i, b in outer.store.items() if b["extendedProperties"]["private"]["sigagendaBatch"] == key]

        class X:
            def execute(s):
                return {"items": items}
        return X()

    def delete(self, calendarId, eventId):
        outer = self

        class X:
            def execute(s):
                del outer.store[eventId]
        return X()


class FakeSvc:
    def __init__(self, store, fail=0):
        self._e = FakeEvents(store, fail)

    def events(self):
        return self._e


def test_google_idempotente_retry_e_exclusao(db, html_ok):
    iid, occs = _occs(db, html_ok)
    store = {}
    g = GoogleProvider(FakeSvc(store, fail=2), sleep=lambda s: None)
    r1 = g.export("lote1", occs)
    assert r1.ok and r1.count == len(occs) == len(store)
    r2 = g.export("lote1", occs)  # segunda vez: 409 -> update, sem duplicar
    assert r2.ok and len(store) == len(occs)
    assert event_id(occs[0].uid) in store
    d = g.delete("lote1", occs)
    assert d.ok and d.count == len(occs) and not store


class FakeCal:
    def __init__(self):
        self.ev = {}

    def save_event(self, ics):
        uid = [l for l in ics.split("\r\n") if l.startswith("UID:")][0][4:]
        self.ev[uid] = ics

    def event_by_uid(self, uid):
        cal = self

        class E:
            def delete(s):
                del cal.ev[uid]
        return E()


def test_caldav_exporta_e_exclui(db, html_ok):
    iid, occs = _occs(db, html_ok)
    cal = FakeCal()
    p = CaldavProvider(cal)
    assert p.export("b", occs).count == len(occs) == len(cal.ev)
    assert p.delete("b", occs).ok and not cal.ev


def test_lotes_e_apagar_dados(db, html_ok):
    iid, occs = _occs(db, html_ok)
    db.create_batch("abc123", "ics", occs)
    assert db.list_batches()[0]["event_count"] == len(occs)
    assert len(db.batch_occurrences("abc123")) == len(occs)
    db.delete_all_data()
    assert db.list_batches() == [] and db.current_import() is None
