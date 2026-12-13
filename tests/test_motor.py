import shutil
from pathlib import Path

import pytest

from mutante.ejecutor import copia_temporal, correr_pytest
from mutante.modelo import puntaje
from mutante.motor import Motor

NOTAS = Path(__file__).resolve().parent.parent / "ejemplos" / "notas"


@pytest.fixture
def notas(tmp_path):
    destino = tmp_path / "notas"
    shutil.copytree(NOTAS, destino, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "test_mutante_*.py"))
    return destino


def test_ciclo_completo(notas):
    eventos = []
    motor = Motor(notas)
    motor.al_evento = lambda tipo, **datos: eventos.append((tipo, datos))
    assert motor.ciclo() is True
    r = motor.resultado
    assert puntaje(r.mutantes, "antes") == (11, 22)
    assert puntaje(r.mutantes, "despues") == (21, 22)
    por_id = {m.id: m for m in r.mutantes}
    assert por_id[19].despues == "sobrevive" and por_id[19].posible_equivalente
    assert por_id[10].despues == "detectado"
    assert por_id[10].detectado_por.endswith("test_estado[3.0-aprobado]")
    assert [(a.funcion, a.excepcion, a.entrada) for a in r.alertas] == [("promedio", "ZeroDivisionError", ([],))]
    assert r.archivos_generados == ["tests/test_mutante_notas.py"]
    assert r.pruebas_antes == 4 and r.pruebas_despues == 12
    assert [(c.funcion, c.entrada, c.excepcion) for c in r.casos] == [
        ("estado", (-1.0,), "ValueError"), ("estado", (0.0,), None), ("estado", (2.99,), None),
        ("estado", (3.0,), None), ("estado", (5.0,), None), ("estado", (5.01,), "ValueError"),
        ("mejor", (-1.0, -1.0), None), ("mejor", (0.0, -1.0), None),
    ]
    assert any(t == "progreso" for t, _ in eventos) and eventos[-1][0] == "listo"
    with copia_temporal(notas) as carpeta:
        assert correr_pytest(carpeta, rutas=["tests/test_mutante_notas.py"])[0] == "pasa"


def test_ciclo_repetido(notas):
    motor = Motor(notas)
    assert motor.ciclo() and motor.ciclo()
    assert puntaje(motor.resultado.mutantes, "antes") == (11, 22)
    assert motor.resultado.pruebas_antes == 4


def test_error_se_emite(tmp_path):
    (tmp_path / "m.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / "test_m.py").write_text("from m import f\n\n\ndef test_f():\n    assert f() == 2\n", encoding="utf-8")
    eventos = []
    motor = Motor(tmp_path)
    motor.al_evento = lambda tipo, **datos: eventos.append(tipo)
    assert motor.medir("antes") is False
    assert "error" in eventos


def test_segundo_ciclo_con_objetos_nuevos(notas):
    motor = Motor(notas)
    assert motor.ciclo()
    primeros = motor.resultado.mutantes
    resultados = [(m.id, m.antes, m.despues, m.detectado_por, m.posible_equivalente) for m in primeros]
    assert motor.ciclo()
    segundos = motor.resultado.mutantes
    assert all(a is not b for a, b in zip(primeros, segundos))
    assert [(m.id, m.antes, m.despues, m.detectado_por, m.posible_equivalente) for m in segundos] == resultados


def test_textos_con_tilde_y_singular(notas):
    textos = []
    motor = Motor(notas)
    motor.al_evento = lambda tipo, **datos: textos.append(datos.get("texto") or datos.get("etapa") or "")
    assert motor.ciclo()
    assert any(t.startswith("1 archivo,") for t in textos)
    assert "Midiendo (después)" in textos and any(t.startswith("Puntaje después: 95 %") for t in textos)
