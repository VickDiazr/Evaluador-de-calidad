import pytest

from notas import estado, mejor


@pytest.mark.parametrize("nota, esperado", [
    (0.0, "reprobado"),
    (2.99, "reprobado"),
    (3.0, "aprobado"),
    (5.0, "aprobado"),
])
def test_estado(nota, esperado):
    assert estado(nota) == esperado


@pytest.mark.parametrize("nota", [
    -1.0,
    5.01,
])
def test_estado_valueerror(nota):
    with pytest.raises(ValueError):
        estado(nota)


@pytest.mark.parametrize("a, b, esperado", [
    (-1.0, -1.0, -1.0),
    (0.0, -1.0, 0.0),
])
def test_mejor(a, b, esperado):
    assert mejor(a, b) == pytest.approx(esperado)
