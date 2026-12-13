import pytest

from mutante.analisis import analizar_proyecto
from mutante.candidatos import candidatos, tipos
from mutante.modelo import NoSoportada


def funciones_de(tmp_path, codigo):
    (tmp_path / "m.py").write_text(codigo, encoding="utf-8")
    funciones, _, _ = analizar_proyecto(tmp_path)
    return {f.nombre: f for f in funciones}


@pytest.fixture(scope="module")
def notas():
    funciones, _, _ = analizar_proyecto("ejemplos/notas")
    return {f.nombre: f for f in funciones}


def test_estado(notas):
    assert candidatos(notas["estado"]) == [
        (-1.0,), (-0.01,), (0.0,), (0.01,), (1.0,), (2.99,), (3.0,), (3.01,), (4.99,), (5.0,), (5.01,),
    ]


def test_mejor(notas):
    assert len(candidatos(notas["mejor"])) == 9
    assert set(candidatos(notas["mejor"])) == {(a, b) for a in (-1.0, 0.0, 1.0) for b in (-1.0, 0.0, 1.0)}


def test_promedio(notas):
    assert candidatos(notas["promedio"]) == [([],), ([-1.0],), ([-1.0, 0.0],), ([0.0, -1.0],)]


def test_entero_deducido_de_condicion(tmp_path):
    f = funciones_de(tmp_path, "def f(n):\n    if n > 10:\n        return 1\n    return 0\n")["f"]
    assert tipos(f) == {"n": "int"}
    assert {9, 10, 11} <= {c[0] for c in candidatos(f)}


def test_tipo_por_valor_por_defecto(tmp_path):
    f = funciones_de(tmp_path, "def f(x=1.5):\n    return x\n")["f"]
    assert tipos(f) == {"x": "float"}


def test_args_no_soportado(tmp_path):
    f = funciones_de(tmp_path, "def f(*args):\n    return args\n")["f"]
    with pytest.raises(NoSoportada, match="usa"):
        candidatos(f)


def test_tipo_no_soportado(tmp_path):
    f = funciones_de(tmp_path, "def f(x: dict):\n    return x\n")["f"]
    with pytest.raises(NoSoportada, match="tipo no soportado: dict"):
        tipos(f)


def test_sin_tipo_deducible(tmp_path):
    f = funciones_de(tmp_path, "def f(x):\n    return x\n")["f"]
    with pytest.raises(NoSoportada, match="no se pudo deducir el tipo de 'x'"):
        tipos(f)


def test_sin_parametros(tmp_path):
    f = funciones_de(tmp_path, "def f():\n    return 1\n")["f"]
    assert candidatos(f) == [()]


def test_tope_conserva_orden(tmp_path):
    f = funciones_de(tmp_path, "def f(a: int, b: int, c: int, d: int):\n    return a\n")["f"]
    todos = candidatos(f, tope=10000)
    elegidos = candidatos(f, tope=20)
    assert len(elegidos) == 20
    assert [t for t in todos if t in set(elegidos)] == elegidos
    assert candidatos(f, tope=20) == elegidos
