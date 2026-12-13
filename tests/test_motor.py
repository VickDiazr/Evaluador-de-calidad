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


BANCO = Path(__file__).resolve().parent.parent / "ejemplos" / "banco"


@pytest.fixture(scope="module")
def ciclo_banco(tmp_path_factory):
    destino = tmp_path_factory.mktemp("banco") / "banco"
    shutil.copytree(BANCO, destino, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "test_mutante_*.py"))
    eventos = []
    motor = Motor(destino)
    motor.al_evento = lambda tipo, **datos: eventos.append((tipo, datos))
    assert motor.ciclo() is True
    return destino, motor.resultado, eventos


def test_banco_specs(ciclo_banco):
    destino, r, eventos = ciclo_banco
    assert len(r.specs) == 7 and all(s.error is None for s in r.specs)
    assert [s.cumple for s in r.specs] == [True, True, False, True, True, True, True]
    assert r.specs[2].obtenido == "(124.0, 24.0)"
    assert [a.excepcion for a in r.alertas if a.excepcion == "NoCumpleEspecificacion"] == ["NoCumpleEspecificacion"]
    textos = [d["texto"] for t, d in eventos if t == "log"]
    assert "7 especificaciones en mutante_specs.py" in textos
    assert any(t.startswith("Huecos: ") for t in textos)
    assert {t for t, _ in eventos} <= {"log", "progreso", "listo", "error"}


def test_banco_archivo_con_xfail(ciclo_banco):
    destino, r, _ = ciclo_banco
    assert r.archivos_generados == ["tests/test_mutante_banco.py"]
    texto = (destino / r.archivos_generados[0]).read_text(encoding="utf-8")
    assert 'pytest.param(100.0, 12, (136.0, 36.0), marks=pytest.mark.xfail(strict=True, reason="no cumple la especificación"))' in texto
    assert any(c.spec == 2 and c.incumple for c in r.casos)
    with copia_temporal(destino) as carpeta:
        assert correr_pytest(carpeta)[0] == "pasa"


def test_banco_spec_mata_mutante(ciclo_banco):
    _, r, _ = ciclo_banco
    vip = next(m for m in r.mutantes if m.funcion == "Cuenta.es_vip" and m.original == ">=" and m.reemplazo == ">")
    assert vip.id in r.specs[4].mata and vip.id not in r.specs[5].mata
    assert vip.despues == "detectado"
    assert r.specs[2].mata == []


def test_banco_huecos(ciclo_banco):
    _, r, _ = ciclo_banco
    for m in r.mutantes:
        if m.antes == "sobrevive":
            assert m.hueco_antes in ("sin cobertura", "sin assert")
        else:
            assert m.hueco_antes is None
        if m.despues != "sobrevive":
            assert m.hueco_despues is None
    cuotas = next(m for m in r.mutantes if m.funcion == "cobrar_cuotas" and m.original == "tasa = 0.03" and m.antes == "sobrevive")
    assert cuotas.hueco_antes == "sin cobertura"
    assert any(m.hueco_antes == "sin assert" for m in r.mutantes)


def test_banco_mejora(ciclo_banco):
    _, r, _ = ciclo_banco
    antes, despues = puntaje(r.mutantes, "antes"), puntaje(r.mutantes, "despues")
    assert antes[1] == despues[1] == 97 and despues[0] > antes[0]
    assert r.pruebas_despues > r.pruebas_antes == 3
