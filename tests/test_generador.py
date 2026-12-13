import shutil
from pathlib import Path

import pytest

from mutante.analisis import analizar_proyecto
from mutante.generador import _iguales, generar

NOTAS = Path(__file__).resolve().parent.parent / "ejemplos" / "notas"


@pytest.fixture
def notas(tmp_path):
    destino = tmp_path / "notas"
    shutil.copytree(NOTAS, destino, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "test_mutante_*.py"))
    return destino


def test_iguales():
    assert _iguales(0.1 + 0.2, 0.3)
    assert _iguales([1, (2.0, "a")], [1.0, (2, "a")])
    assert not _iguales([1, 2], [1, 3])
    assert not _iguales([1], [1, 1])


def test_archivo_exacto(notas):
    funciones, mutantes, _ = analizar_proyecto(notas)
    avances = []
    casos, alertas, archivos, no_soportadas = generar(notas, funciones, mutantes, al_avanzar=lambda h, t: avances.append((h, t)))
    assert archivos == ["tests/test_mutante_notas.py"] and no_soportadas == {}
    texto = (notas / archivos[0]).read_text(encoding="utf-8")
    assert texto.startswith("import pytest\n\nfrom notas import estado, mejor, promedio\n\n\n")
    assert '@pytest.mark.parametrize("nota", [\n    -1.0,\n    5.01,\n])\ndef test_estado_valueerror(nota):' in texto
    assert "assert mejor(a, b) == pytest.approx(esperado)\n" in texto and texto.endswith("\n")
    assert avances[-1][0] == avances[-1][1] and all(c.mata == [] for c in casos if c.razon.startswith("cubre"))


def test_no_soportada(tmp_path):
    (tmp_path / "m.py").write_text("def f(*args):\n    return 1\n", encoding="utf-8")
    funciones, mutantes, _ = analizar_proyecto(tmp_path)
    casos, alertas, archivos, no_soportadas = generar(tmp_path, funciones, mutantes)
    assert casos == [] and archivos == [] and list(no_soportadas) == ["m.f"]
