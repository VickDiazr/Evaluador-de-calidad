from notas import estado, mejor, promedio


def test_estado_aprobado():
    assert estado(4.5) == "aprobado"


def test_estado_reprobado():
    assert estado(1.0) == "reprobado"


def test_promedio():
    assert promedio([3.0, 4.0]) == 3.5


def test_mejor():
    assert mejor(4.0, 2.0) == 4.0
