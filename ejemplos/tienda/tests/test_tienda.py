from tienda import descuento, envio


def test_descuento_mayor():
    assert descuento(75, 200.0) == 160.0


def test_descuento_adulto():
    assert descuento(30, 50.0) == 50.0


def test_envio_liviano():
    assert envio(0.5, False) == 5000


def test_envio_express_pesado():
    assert envio(20.0, True) == 19000
