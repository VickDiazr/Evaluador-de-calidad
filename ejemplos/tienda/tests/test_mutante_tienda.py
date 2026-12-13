import pytest

from tienda import descuento, envio


@pytest.mark.parametrize("edad, total, esperado", [
    (-1, 0.0, 0.0),
    (-1, 100.0, 100.0),
    (17, 100.01, 90.009),
    (18, 100.01, 100.01),
    (59, 0.01, 0.01),
    (60, 0.01, 0.008),
])
def test_descuento(edad, total, esperado):
    assert descuento(edad, total) == pytest.approx(esperado)


@pytest.mark.parametrize("edad, total", [
    (-1, -1.0),
])
def test_descuento_valueerror(edad, total):
    with pytest.raises(ValueError):
        descuento(edad, total)


@pytest.mark.parametrize("peso, express, esperado", [
    (-1.0, True, 9000),
    (1.0, False, 5000),
    (1.01, False, 9000),
    (5.0, False, 9000),
    (5.01, False, 15000),
])
def test_envio(peso, express, esperado):
    assert envio(peso, express) == esperado
