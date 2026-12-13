import pytest

from banco import Cuenta, cobrar_cuotas, resumen, saldo_total, ultimo


@pytest.mark.parametrize("titular, saldo, estado", [
    ("", 0.0, {"titular": "", "saldo": 0.0, "movimientos": 0}),
])
def test_Cuenta_init(titular, saldo, estado):
    objeto = Cuenta(titular, saldo)
    assert {k: getattr(objeto, k) for k in estado} == pytest.approx(estado)


@pytest.mark.parametrize("titular, saldo", [
    ("", -1.0),
])
def test_Cuenta_init_valueerror(titular, saldo):
    with pytest.raises(ValueError):
        Cuenta(titular, saldo)


@pytest.mark.parametrize("titular, saldo, monto, esperado, estado", [
    ("ana", 100.0, 50.0, 150.0, {"titular": "ana", "saldo": 150.0, "movimientos": 1}),
    ("", 0.0, 0.01, 0.01, {"titular": "", "saldo": 0.01, "movimientos": 1}),
])
def test_Cuenta_depositar(titular, saldo, monto, esperado, estado):
    objeto = Cuenta(titular, saldo)
    assert objeto.depositar(monto) == pytest.approx(esperado)
    assert {k: getattr(objeto, k) for k in estado} == pytest.approx(estado)


@pytest.mark.parametrize("titular, saldo, monto", [
    ("", 0.0, 0.0),
])
def test_Cuenta_depositar_valueerror(titular, saldo, monto):
    with pytest.raises(ValueError):
        objeto = Cuenta(titular, saldo)
        objeto.depositar(monto)


@pytest.mark.parametrize("titular, saldo, monto, esperado, estado", [
    ("", 0.01, 0.01, 0.0, {"titular": "", "saldo": 0.0, "movimientos": 1}),
])
def test_Cuenta_retirar(titular, saldo, monto, esperado, estado):
    objeto = Cuenta(titular, saldo)
    assert objeto.retirar(monto) == pytest.approx(esperado)
    assert {k: getattr(objeto, k) for k in estado} == pytest.approx(estado)


@pytest.mark.parametrize("titular, saldo, monto", [
    ("", 0.0, 0.0),
])
def test_Cuenta_retirar_valueerror(titular, saldo, monto):
    with pytest.raises(ValueError):
        objeto = Cuenta(titular, saldo)
        objeto.retirar(monto)


@pytest.mark.parametrize("titular, saldo, esperado", [
    ("ana", 1000.0, True),
    ("ana", 999.99, False),
])
def test_Cuenta_es_vip(titular, saldo, esperado):
    objeto = Cuenta(titular, saldo)
    assert objeto.es_vip() == esperado


@pytest.mark.parametrize("monto, cuotas, esperado", [
    (100.0, 1, (100.0, 0.0)),
    (100.0, 6, (112.0, 12.0)),
    pytest.param(100.0, 12, (136.0, 36.0), marks=pytest.mark.xfail(strict=True, reason="no cumple la especificación")),
])
def test_cobrar_cuotas(monto, cuotas, esperado):
    assert cobrar_cuotas(monto, cuotas) == pytest.approx(esperado)


@pytest.mark.parametrize("cuentas, minimo, esperado", [
    ({"a": 10.0, "b": -5.0}, 0.0, 10.0),
    ({"": -1.0}, -1.0, 0.0),
])
def test_saldo_total(cuentas, minimo, esperado):
    assert saldo_total(cuentas, minimo) == pytest.approx(esperado)


@pytest.mark.parametrize("movimientos, esperado", [
    ([-1.0], (0, 1.0)),
])
def test_resumen(movimientos, esperado):
    assert resumen(movimientos) == pytest.approx(esperado)


@pytest.mark.parametrize("movimientos, defecto, esperado", [
    ([], -1.0, -1.0),
    ([-1.0, 0.0], -1.0, 0.0),
])
def test_ultimo(movimientos, defecto, esperado):
    assert ultimo(movimientos, defecto) == pytest.approx(esperado)
