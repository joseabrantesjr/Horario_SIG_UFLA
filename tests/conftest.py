import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def html_ok():
    return (FIX / "horario_com_cabecalho.html").read_text(encoding="utf-8")


@pytest.fixture
def html_legado():
    return (FIX / "horario_legado.html").read_text(encoding="utf-8")
