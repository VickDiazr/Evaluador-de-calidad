from banco import Cuenta, cobrar_cuotas, resumen


def test_depositar():
    cuenta = Cuenta("ana", 100.0)
    cuenta.depositar(50.0)
    assert cuenta.saldo > 100


def test_cobrar_una_cuota():
    assert cobrar_cuotas(100.0, 1)[0] == 100.0


def test_resumen():
    assert resumen([10.0, -4.0]) is not None
