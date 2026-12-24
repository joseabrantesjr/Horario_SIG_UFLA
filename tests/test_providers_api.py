import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from sigagenda import api
from sigagenda.domain.models import Occurrence
from sigagenda.providers.csv_google import build_csv
from sigagenda.providers.ics import build_ics, esc, fold


def _occ(**kw):
    base = dict(uid="u1@sigagenda", title="GCC101 - Introdução; à, Programação", date="2027-03-08",
                start="07:00", end="09:00", room="Prédio 5", description="Linha 1\nLinha 2")
    base.update(kw)
    return Occurrence(**base)


def test_ics_estrutura_e_escape():
    now = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
    ics = build_ics([_occ()], "b1", alarm_min=15, now=now)
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n")
    assert "DTSTART;TZID=America/Sao_Paulo:20270308T070000" in ics
    assert "DTSTAMP:20261224T120000Z" in ics
    assert "TRIGGER:-PT15M" in ics
    assert "Introdução\\; à\\, Programação" in ics
    assert "Linha 1\\nLinha 2" in ics
    assert ics.count("BEGIN:VEVENT") == ics.count("END:VEVENT") == 1


def test_ics_dobra_linhas_em_75_octetos():
    longo = _occ(description="á" * 200)
    ics = build_ics([longo], "b1")
    for line in ics.split("\r\n"):
        assert len(line.encode("utf-8")) <= 75
    unfolded = ics.replace("\r\n ", "")
    assert "á" * 200 in unfolded
    assert fold("curta") == "curta" and esc("a;b,c\\") == "a\\;b\\,c\\\\"


def test_ics_e_csv_ignoram_excluidos():
    occs = [_occ(), _occ(uid="u2@sigagenda", deleted=True)]
    assert build_ics(occs, "b").count("BEGIN:VEVENT") == 1
    assert build_csv(occs).count("\r\n") == 2  # cabecalho + 1 evento


def test_csv_formato_google():
    rows = build_csv([_occ(start="13:05", end="14:00")]).split("\r\n")
    assert rows[0].startswith("Subject,Start Date,Start Time")
    assert "03/08/2027" in rows[1] and "1:05 PM" in rows[1] and "2:00 PM" in rows[1]
    assert "Linha 1 | Linha 2" in rows[1]


def test_api_fluxo_completo(html_ok):
    meta = json.loads(api.info("2026-12-24"))
    assert meta["ok"] and meta["suggested"] == "2027-1" and len(meta["terms"]) >= 2
    parsed = json.loads(api.parse_html(html_ok))
    assert parsed["ok"] and len(parsed["slots"]) == 5
    res = json.loads(api.build_events(json.dumps(parsed["slots"]), "2027-1",
                                      json.dumps({"duration": "50", "extra_no_class": "08/03/2027, 2027-03-09"})))
    assert res["ok"]
    dates = {e["date"] for e in res["events"]}
    assert "2027-03-08" not in dates and "2027-03-09" not in dates
    assert res["events"][0]["code"] and res["events"][0]["end"].endswith((":50", ":50"))
    ics = api.export_ics(json.dumps(res["events"]), 10, "teste")
    assert ics.count("BEGIN:VEVENT") == len(res["events"]) and "X-SIGAGENDA-BATCH:teste" in ics
    assert api.export_csv(json.dumps(res["events"])).count("\r\n") == len(res["events"]) + 1


def test_api_erros_amigaveis(html_ok):
    assert json.loads(api.parse_html("<p>x</p>"))["ok"] is False
    slots = json.loads(api.parse_html(html_ok))["slots"]
    assert json.loads(api.build_events("[]", "2027-1"))["ok"] is False
    assert json.loads(api.build_events(json.dumps(slots), "9999-9"))["ok"] is False
    assert "inválida" in json.loads(api.build_events(json.dumps(slots), "2027-1", json.dumps({"extra_no_class": "xx"})))["error"]
    assert json.loads(api.build_events(json.dumps(slots), "2027-1", json.dumps({"duration": "5"})))["ok"] is False
    assert json.loads(api.build_events(json.dumps(slots), "2027-1", json.dumps({"duration": "abc"})))["ok"] is False


def test_pacote_zip_funciona_isolado(tmp_path):
    import subprocess
    import sys
    root = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, str(root / "tools" / "build_web.py"), "--out", str(tmp_path)], check=True)
    z = tmp_path / "sigagenda.zip"
    assert z.exists()
    with zipfile.ZipFile(z) as zf:
        names = zf.namelist()
        assert "sigagenda/api.py" in names and "sigagenda/calendar_ufla/data/2027-1.json" in names
        assert not any("__pycache__" in n or n.endswith(".pyc") for n in names)
        zf.extractall(tmp_path / "x")
    code = ("import sys; sys.path.insert(0, r'%s'); from sigagenda import api; import json; "
            "print(json.loads(api.info('2026-12-24'))['suggested'])" % (tmp_path / "x"))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "2027-1"
    assert json.loads((tmp_path / "build-info.json").read_text())["sha"]
