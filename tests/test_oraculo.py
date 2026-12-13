from mutante.modelo import Funcion, Parametro, Spec
from mutante.oraculo import comparar, iguales, mata, vincular


def funcion(nombre, parametros=(), tipo="funcion", clase=None, constructor=None):
    return Funcion("m.py", "m", nombre, 1, 2, "", list(parametros), tipo=tipo, clase=clase, constructor=constructor)


def resultado(**extra):
    base = {"salida": None, "repr": None, "comparable": True, "excepcion": None, "lineas": [], "estado": None, "tiempo_agotado": False}
    return {**base, **extra}


def test_iguales():
    assert iguales(0.1 + 0.2, 0.3)
    assert iguales([1, (2.0, "a")], [1.0, (2, "a")])
    assert not iguales([1, 2], [1, 3])
    assert not iguales([1], [1, 1])
    assert iguales({"a": 1.0, "b": [1]}, {"a": 1, "b": (1,)})
    assert not iguales({"a": 1}, {"a": 1, "b": 2})
    assert not iguales({"a": 1}, {"b": 1})
    assert not iguales(True, 2)


def test_vincular_rellena_por_defecto():
    ctor = funcion("C.__init__", [Parametro("t"), Parametro("s", "float", "0.0")], "constructor", "C")
    metodo = funcion("C.dep", [Parametro("x"), Parametro("y", None, "'a'")], "metodo", "C", ctor)
    libre = funcion("g", [Parametro("a"), Parametro("b", None, "(1, 2)")])
    specs = [Spec("m.C.dep", (5,), 1, 1, init=("ana",)), Spec("m.g", (1,), 1, 2), Spec("m.g", (1, 3), 1, 3)]
    enlaces = vincular(specs, [ctor, metodo, libre])
    assert enlaces[0] == (metodo, ("ana", 0.0, 5, "a"))
    assert enlaces[1][1] == (1, (1, 2)) and enlaces[2][1] == (1, 3)
    assert all(s.error is None for s in specs)


def test_vincular_errores():
    ctor = funcion("C.__init__", [Parametro("t")], "constructor", "C")
    metodo = funcion("C.dep", [Parametro("x")], "metodo", "C", ctor)
    libre = funcion("g", [Parametro("a")])
    anidada = funcion("g.h", [], "anidada")
    specs = [
        Spec("m.nada", (), 1, 1),
        Spec("m.g.h", (), 1, 2),
        Spec("m.g", (1, 2), 1, 3),
        Spec("m.g", (), 1, 4),
        Spec("m.g", (1,), 1, 5, init=(1,)),
        Spec("m.C.dep", (1,), 1, 6),
        Spec("m.C.dep", (1,), 1, 7, init=("a", "b")),
        Spec("m.g", (1,), 1, 8, error="previo"),
    ]
    enlaces = vincular(specs, [ctor, metodo, libre, anidada])
    assert enlaces == {}
    assert [s.error for s in specs] == [
        "no existe la función m.nada",
        "es una función anidada: no se puede llamar desde afuera",
        "sobran argumentos en g: recibe 1 y la especificación da 2",
        "falta el argumento 'a' de g y no tiene un valor por defecto literal",
        "init solo aplica a métodos",
        "falta el argumento 't' de el constructor de C y no tiene un valor por defecto literal",
        "sobran argumentos en el constructor de C: recibe 1 y la especificación da 2",
        "previo",
    ]


def test_vincular_metodo_no_soportada_con_init():
    ctor = funcion("C.__init__", [Parametro("a"), Parametro("b")], "constructor", "C")
    metodo = funcion("C.f", [], "metodo", "C", ctor)
    metodo.no_soportada = "la clase C tiene decoradores (por ejemplo @dataclass); no se sabe cómo construirla"
    spec = Spec("m.C.f", (), 1, 1, init=(1, 2))
    assert vincular([spec], [metodo])[0][1] == (1, 2) and spec.error is None


def test_comparar_casos():
    spec = Spec("m.g", (), (1.0, 2), 1)
    assert comparar(spec, resultado(salida=(1, 2.0), repr="(1, 2.0)")) == (True, "(1, 2.0)")
    assert comparar(spec, resultado(salida=(1, 3), repr="(1, 3)")) == (False, "(1, 3)")
    assert comparar(spec, resultado(tiempo_agotado=True)) == (False, "no terminó a tiempo")
    assert comparar(spec, resultado(excepcion="KeyError")) == (False, "lanza KeyError")
    assert comparar(spec, resultado(comparable=False, repr="<object>")) == (False, "devolvió <object>")


def test_comparar_estado_y_constructor():
    spec = Spec("m.C.f", (), 5, 1, estado={"a": 1})
    ok = resultado(salida=5, repr="5", estado={"a": 1.0, "b": 9})
    assert comparar(spec, ok) == (True, "5 con estado {'a': 1.0}")
    assert comparar(spec, resultado(salida=5, repr="5", estado={"a": 2}))[0] is False
    assert comparar(spec, resultado(salida=5, repr="5", estado={"b": 1}))[0] is False
    assert comparar(spec, resultado(salida=5, repr="5"))[0] is False
    ctor = Spec("m.C.__init__", (1,), None, 1, estado={"a": 1})
    assert comparar(ctor, resultado(salida=None, repr="None", estado={"a": 1}))[0] is True
    sin_valor = Spec("m.C.__init__", (1,), 99, 1)
    assert comparar(sin_valor, resultado(salida=None, repr="None"))[0] is True


def test_mata():
    spec = Spec("m.g", (), 3, 1)
    assert mata(spec, resultado(salida=4, repr="4"))
    assert not mata(spec, resultado(salida=3, repr="3"))
    assert mata(spec, resultado(excepcion="ValueError"))
