from datetime import date
from pathlib import Path

import pytest

from sigagenda.calendar_ufla.loader import CalendarError, current_term, list_terms, load_term, parse_term
from sigagenda.domain.generator import generate, make_uid
from sigagenda.sig.parser import ParseError, parse_schedule

FIX = Path(__file__).parent / "fixtures"


def test_parser_com_cabecalho_agrupa_blocos(html_ok):
    slots = parse_schedule(html_ok)
    seg = [s for s in slots if s.weekday == 0]
    assert [(s.code, s.start, s.end) for s in seg] == [("GCC101", "07:00", "09:00")]  # 2 linhas consecutivas viram 1 bloco
    assert seg[0].turma == "10A" and seg[0].room == "Prédio 5 sala 12"
    assert seg[0].name == "Introdução à Programação"
    ter = [s for s in slots if s.weekday == 1]
    assert [(s.code, s.start, s.end) for s in ter] == [("GEX200", "08:00", "10:00")]
    sab = [s for s in slots if s.weekday == 5][0]
    assert sab.room == "Auditório - Bloco A" and sab.name == "Estatística"
    assert len(slots) == 5  # seg, ter, qua(GCC101 7-9), qui 14h, sab


def test_parser_layout_legado_sem_thead_mesmo_resultado(html_ok):
    legado = (FIX / "horario_legado.html").read_text(encoding="utf-8")
    assert parse_schedule(legado) == parse_schedule(html_ok)


def test_parser_erros_didaticos():
    with pytest.raises(ParseError):
        parse_schedule("<html><body>nada</body></html>")
    with pytest.raises(ParseError):
        parse_schedule("<table><tbody><tr><td>07:00</td><td>-</td></tr></tbody></table>")


def test_calendario_datas_oficiais():
    t = load_term("2027-1")
    assert t.start == date(2027, 3, 8) and t.end == date(2027, 7, 10)
    assert load_term("2026-2").end == date(2026, 12, 19)
    assert set(list_terms()) >= {"2026-2", "2027-1"}


def test_periodo_vigente_em_24_12_2026_e_2027_1():
    assert current_term(date(2026, 12, 24)).term_id == "2027-1"
    assert current_term(date(2026, 9, 1)).term_id == "2026-2"


def test_dias_letivos():
    t = load_term("2027-1")
    assert not t.is_class_day(date(2027, 4, 21))  # Tiradentes
    assert not t.is_class_day(date(2027, 5, 19))  # Portas Abertas
    assert t.is_class_day(date(2027, 3, 8))
    assert not t.is_class_day(date(2027, 7, 12))


def test_schema_invalido():
    with pytest.raises(CalendarError):
        parse_term({"term_id": "x"})
    with pytest.raises(CalendarError):
        parse_term({"term_id": "x", "start": "2027-02-01", "end": "2027-01-01", "holidays": [], "no_class_days": [], "source_url": "", "source_version": ""})


def test_gerador_pula_feriados_e_e_idempotente(html_ok):
    t = load_term("2027-1")
    slots = parse_schedule(html_ok)
    a = generate(slots, t, 1)
    b = generate(slots, t, 1)
    assert [o.uid for o in a] == [o.uid for o in b] and len({o.uid for o in a}) == len(a)
    assert "2027-04-21" not in {o.date for o in a}  # quarta, feriado
    assert "2027-03-26" not in {o.date for o in a}  # sexta santa
    assert all(t.start <= date.fromisoformat(o.date) <= t.end for o in a)
    assert a[0].date == "2027-03-08" and a[0].title.startswith("GCC101 - Introdução")
    assert make_uid(1, "A", "", "2027-03-08", "07:00") != make_uid(2, "A", "", "2027-03-08", "07:00")


def test_gerador_duracao_e_desempenho(html_ok):
    import time
    t = load_term("2027-1")
    slots = parse_schedule(html_ok) * 3
    t0 = time.perf_counter()
    occs = generate(slots, t, 1, duration_min=50)
    assert time.perf_counter() - t0 < 2
    assert occs[0].end == "07:50"
