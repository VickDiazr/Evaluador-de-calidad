import pytest

from mutante.analisis import analizar_proyecto
from mutante.candidatos import candidatos, tipos
from mutante.modelo import Funcion, NoSoportada, Parametro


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
    with pytest.raises(NoSoportada, match=r"parámetro 'x': falta indicar el tipo de los elementos de 'dict' \(por ejemplo list\[int\] o dict\[str, int\]\)"):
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


def hecha(parametros, tipo="funcion", clase=None, constructor=None, no_soportada=None, nombre="f"):
    return Funcion("m.py", "m", nombre, 1, 2, "", parametros=parametros, tipo=tipo, clase=clase,
                   constructor=constructor, no_soportada=no_soportada)


def una(tipo, defecto=None):
    return hecha([Parametro("x", tipo, defecto)])


def vals(tipo):
    return [c[0] for c in candidatos(una(tipo))]


def test_list_de_tuplas():
    assert vals("list[tuple[int,int]]")[:2] == [[], [(-1, -1)]]


def test_tuple_variable():
    assert vals("tuple[bool,...]") == [(), (False,), (False, True), (True, False)]


def test_tuple_fija_se_recorta():
    resultado = vals("tuple[int,int,int]")
    assert len(resultado) == 12
    assert resultado[0] == (-1, -1, -1) and resultado[-1] == (1, 1, 1)
    assert vals("tuple[bool,bool]") == [(False, False), (False, True), (True, False), (True, True)]


def test_dict():
    assert vals("dict[str,int]") == [{}, {"": -1}, {"": -1, "a": 0}, {"": 0}]


def test_none_y_opcionales():
    assert vals("None") == [None]
    assert vals("Optional[bool]") == [False, True, None]
    assert vals("typing.Optional[bool]") == [False, True, None]
    assert vals("int|None")[-1] is None
    assert vals("None|bool") == [False, True, None]
    assert tipos(una("Optional[list[int]]")) == {"x": "list[int]|None"}


def test_alias_de_typing():
    assert tipos(una("List[int]")) == {"x": "list[int]"}
    assert tipos(una("typing.Tuple[int,str]")) == {"x": "tuple[int,str]"}
    assert tipos(una("Tuple[int,...]")) == {"x": "tuple[int,...]"}
    assert tipos(una("Dict[str,List[float]]")) == {"x": "dict[str,list[float]]"}


def test_valores_basicos_sin_cambios():
    assert vals("list[int]") == [[], [-1], [-1, 0], [0, -1]]
    assert vals("bool") == [False, True]
    assert vals("str") == ["", "a"]
    assert vals("int") == [-1, 0, 1]


def test_defecto_tuple_y_dict():
    assert tipos(una(None, "(1.5, 2.5)")) == {"x": "tuple[float,...]"}
    assert tipos(una(None, "{'a': 1}")) == {"x": "dict[str,int]"}


def test_defecto_none_deduce_de_condicion(tmp_path):
    f = funciones_de(tmp_path, "def f(x=None):\n    if x > 10:\n        return 1\n    return 0\n")["f"]
    assert tipos(f) == {"x": "int|None"}
    assert None in [c[0] for c in candidatos(f)]


def test_defecto_none_sin_pista():
    with pytest.raises(NoSoportada) as e:
        candidatos(una(None, "None"))
    assert str(e.value) == "no se pudo deducir el tipo de 'x' (su valor por defecto es None)"


def test_clase_no_soportada():
    with pytest.raises(NoSoportada) as e:
        candidatos(una("Producto"))
    assert str(e.value) == (
        "parámetro 'x': el tipo 'Producto' es una clase u objeto; "
        "solo se soportan int, float, bool, str, None y list, tuple o dict de esos tipos"
    )
    for malo in ("list[Producto]", "int|str", "dict[list[int],int]", "Optional", "tuple[]"):
        with pytest.raises(NoSoportada):
            candidatos(una(malo))


def test_metodo_con_constructor():
    ctor = hecha([Parametro("titular", "str"), Parametro("saldo", "bool")], tipo="constructor", clase="C", nombre="__init__")
    metodo = hecha([Parametro("monto", "bool")], tipo="metodo", clase="C", constructor=ctor)
    resultado = candidatos(metodo)
    assert len(resultado) == 8
    assert resultado[0] == ("", False, False)
    assert resultado[1] == ("", False, True)
    assert resultado[-1] == ("a", True, True)


def test_metodo_sin_constructor():
    metodo = hecha([Parametro("n", "bool")], tipo="metodo", clase="C")
    assert candidatos(metodo) == [(False,), (True,)]


def test_constructor_no_soportado():
    ctor = hecha([Parametro("p", "Producto")], tipo="constructor", clase="C", nombre="__init__")
    metodo = hecha([], tipo="metodo", clase="C", constructor=ctor)
    with pytest.raises(NoSoportada, match="^constructor de C: parámetro 'p'"):
        candidatos(metodo)


def test_funcion_no_soportada():
    with pytest.raises(NoSoportada) as e:
        candidatos(hecha([], no_soportada="es un generador"))
    assert str(e.value) == "es un generador"
