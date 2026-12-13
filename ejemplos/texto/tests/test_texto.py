from texto import digitos, primero, saludo


def test_saludo_es():
    assert saludo("es") == "Hola"


def test_saludo_otro():
    assert saludo("fr") == "?"


def test_digitos():
    assert digitos(12345) == 5


def test_primero():
    assert primero([7, 8]) == 7
