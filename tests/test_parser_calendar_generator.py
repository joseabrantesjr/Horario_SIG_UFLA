from datetime import date

import pytest

from sigagenda.calendar_ufla.loader import CalendarError, current_term, list_terms, load_term, parse_term
from sigagenda.domain.generator import generate, make_title, make_uid, with_extra_no_class
from sigagenda.sig.parser import ParseError, parse_schedule


def test_parser_com_cabecalho_agrupa_blocos(html_ok):
    slots = parse_schedule(html_ok)
    seg = [s for s in slots if s.weekday == 0]
    assert [(s.code, s.start, s.end) for s in seg] == [("GCC101", "07:00", "09:00")]
    assert seg[0].turma == "10A" and seg[0].room == "Prédio 5 sala 12"
    assert seg[0].name == "Introdução à Programação"
    ter = [s for s in slots if s.weekday == 1]
    assert [(s.code, s.start, s.end) for s in ter] == [("GEX200", "08:00", "10:00")]
    sab = [s for s in slots if s.weekday == 5][0]
    assert sab.room == "Auditório - Bloco A" and sab.name == "Estatística"
    assert len(slots) == 5
    assert [s.id for s in slots] == list(range(5))


def test_parser_layout_legado_sem_thead_mesmo_resultado(html_ok, html_legado):
    assert parse_schedule(html_legado) == parse_schedule(html_ok)


def test_parser_sem_tbody_usa_linhas_td():
    html = ("<table><tr><th>Hora</th><th>Dom</th><th>Seg</th></tr>"
            "<tr><td>07:00</td><td></td><td>ABC1 T1 - Sala 1</td></tr></table>")
    s = parse_schedule(html)
    assert len(s) == 1 and s[0].weekday == 0 and s[0].room == "Sala 1"


def test_parser_tolera_html_mal_fechado():
    html = ("<table><tbody><tr><td>07:00<td></td><td>ABC1 T1 - Sala 1<tr><td>08:00<td></td>"
            "<td>ABC1 T1 - Sala 1</tbody></table>")
    s = parse_schedule(html)
    assert [(x.start, x.end) for x in s] == [("07:00", "09:00")]


def test_parser_ignora_html_malicioso_como_texto():
    html = ("<table><tbody><tr><td>07:00</td><td></td><td><script>x</script>ABC1 T1 - <b>Sala</b></td></tr></tbody></table>")
    s = parse_schedule(html)
    assert len(s) == 1


def test_parser_erros_didaticos():
    with pytest.raises(ParseError):
        parse_schedule("<html><body>nada</body></html>")
    with pytest.raises(ParseError):
        parse_schedule("<table><tbody><tr><td>07:00</td><td>-</td></tr></tbody></table>")
    with pytest.raises(ParseError):
        parse_schedule("")


def test_calendario_datas_oficiais():
    t = load_term("2027-1")
    assert t.start == date(2027, 3, 8) and t.end == date(2027, 7, 10)
    assert load_term("2026-2").end == date(2026, 12, 19)
    assert set(list_terms()) >= {"2026-2", "2027-1"}


def test_periodo_vigente():
    assert current_term(date(2026, 12, 24)).term_id == "2027-1"
    assert current_term(date(2026, 9, 1)).term_id == "2026-2"
    assert current_term(date(2030, 1, 1)).term_id == "2027-1"


def test_dias_letivos():
    t = load_term("2027-1")
    assert not t.is_class_day(date(2027, 4, 21))
    assert not t.is_class_day(date(2027, 5, 19))
    assert t.is_class_day(date(2027, 3, 8))
    assert not t.is_class_day(date(2027, 7, 12))


def test_schema_invalido():
    with pytest.raises(CalendarError):
        parse_term({"term_id": "x"})
    with pytest.raises(CalendarError):
        parse_term({"term_id": "x", "start": "2027-02-01", "end": "2027-01-01", "holidays": [],
                    "no_class_days": [], "source_url": "", "source_version": ""})
    with pytest.raises(CalendarError):
        load_term("1999-9")


def test_gerador_pula_feriados_e_e_idempotente(html_ok):
    t = load_term("2027-1")
    slots = parse_schedule(html_ok)
    a, b = generate(slots, t), generate(slots, t)
    assert [o.uid for o in a] == [o.uid for o in b] and len({o.uid for o in a}) == len(a)
    assert "2027-04-21" not in {o.date for o in a}
    assert "2027-03-26" not in {o.date for o in a}
    assert all(t.start <= date.fromisoformat(o.date) <= t.end for o in a)
    assert a[0].date == "2027-03-08" and a[0].title.startswith("GCC101 - Introdução")
    assert make_uid("2027-1", "A", "", "2027-03-08", "07:00") != make_uid("2026-2", "A", "", "2027-03-08", "07:00")


def test_gerador_duracao_e_dias_extras(html_ok):
    t = load_term("2027-1")
    slots = parse_schedule(html_ok)
    occs = generate(slots, t, duration_min=50)
    assert occs[0].end == "07:50"
    t2 = with_extra_no_class(t, {date(2027, 3, 8): "teste"})
    assert generate(slots, t2)[0].date != "2027-03-08"
    assert t.is_class_day(date(2027, 3, 8))  # original intacto


def test_modelo_de_titulo(html_ok):
    s = parse_schedule(html_ok)[0]
    assert make_title(s) == "GCC101 - Introdução à Programação (10A)"
    assert make_title(s, "{code}") == "GCC101"
    assert make_title(s, "{name} - {room}") == "Introdução à Programação - Prédio 5 sala 12"
    assert make_title(s, "{desconhecido} {code}") == "{desconhecido} GCC101"
