import pytest

from texto import digitos, saludo


@pytest.mark.parametrize("idioma, esperado", [
    ("", "?"),
    ("en", "Hello"),
    ("es", "Hola"),
])
def test_saludo(idioma, esperado):
    assert saludo(idioma) == esperado


@pytest.mark.parametrize("n, esperado", [
    (-1, 1),
    (9, 1),
    (10, 2),
])
def test_digitos(n, esperado):
    assert digitos(n) == esperado
