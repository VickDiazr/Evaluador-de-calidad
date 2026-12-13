import shutil
from pathlib import Path

import pytest

from mutante.ejecutor import cobertura, copia_temporal, correr_pytest, ejecutar_funcion, medir_base, probar_mutantes
from mutante.modelo import Mutante

NOTAS = Path(__file__).resolve().parent.parent / "ejemplos" / "notas"


@pytest.fixture
def notas(tmp_path):
    destino = tmp_path / "notas"
    shutil.copytree(NOTAS, destino, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "test_mutante_*.py"))
    return destino


def mutante(raiz, original, nuevo):
    fuente = (raiz / "notas.py").read_text(encoding="utf-8")
    assert original in fuente
    return Mutante(1, "notas.py", "notas", "estado", 1, 0, "relacional", original, nuevo, "", "", fuente.replace(original, nuevo, 1))


def proyecto(tmp_path, fuente):
    raiz = tmp_path / "proy"
    raiz.mkdir()
    (raiz / "m.py").write_text(fuente, encoding="utf-8")
    return raiz


def test_medir_base(notas):
    segundos, cantidad = medir_base(notas)
    assert cantidad == 4 and segundos > 0


def test_medir_base_falla(tmp_path):
    raiz = proyecto(tmp_path, "def f():\n    return 1\n")
    (raiz / "test_m.py").write_text("from m import f\n\n\ndef test_f():\n    assert f() == 2\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="test_f"):
        medir_base(raiz)


def test_sobrevive_y_detectado(notas):
    vivo = mutante(notas, "if nota >= 3.0:", "if nota > 3.0:")
    muerto = mutante(notas, 'return "aprobado"', "return None")
    muerto.id = 2
    avances = []
    probar_mutantes(notas, [vivo, muerto], "antes", 60, al_avanzar=lambda h, t: avances.append((h, t)))
    assert vivo.antes == "sobrevive"
    assert muerto.antes == "detectado" and "test_estado_aprobado" in muerto.detectado_por
    assert sorted(avances) == [(1, 2), (2, 2)]


def test_bytecode_viejo(notas):
    estado, _ = correr_pytest(notas)
    assert estado == "pasa"
    m = mutante(notas, "nota < 0", "nota > 0")
    with copia_temporal(notas) as carpeta:
        assert not list(carpeta.rglob("__pycache__"))
    probar_mutantes(notas, [m], "despues", 60)
    assert m.despues == "detectado"


def test_ciclo_infinito(tmp_path):
    raiz = proyecto(tmp_path, "def f():\n    while True:\n        pass\n")
    (raiz / "test_m.py").write_text("from m import f\n\n\ndef test_f():\n    f()\n", encoding="utf-8")
    m = Mutante(1, "m.py", "m", "f", 1, 0, "x", "", "", "", "", "def f():\n    while True:\n        pass\n")
    probar_mutantes(raiz, [m], "antes", 2)
    assert m.antes == "tiempo"


def test_ejecutar_estado(notas):
    r = ejecutar_funcion(notas, "notas", "estado", [(3.0,), (-1.0,)])
    assert r[0]["salida"] == "aprobado" and r[0]["comparable"] and r[0]["excepcion"] is None
    assert {2, 4, 5} <= set(r[0]["lineas"])
    assert r[1]["excepcion"] == "ValueError" and r[1]["salida"] is None


def test_ejecutar_promedio_vacio(notas):
    assert ejecutar_funcion(notas, "notas", "promedio", [([],)])[0]["excepcion"] == "ZeroDivisionError"


def test_ejecutar_con_reemplazo(notas):
    m = mutante(notas, 'return "aprobado"', 'return "x"')
    r = ejecutar_funcion(notas, "notas", "estado", [(4.0,)], {"notas.py": m.codigo})
    assert r[0]["salida"] == "x"


def test_entrada_colgada(tmp_path):
    raiz = proyecto(tmp_path, "def f(x):\n    while x == 0:\n        pass\n    return x * 2\n")
    r = ejecutar_funcion(raiz, "m", "f", [(1,), (0,), (3,)], tiempo=1.0)
    assert [e["tiempo_agotado"] for e in r] == [False, True, False]
    assert r[0]["salida"] == 2 and r[2]["salida"] == 6


def test_print_no_rompe(tmp_path):
    raiz = proyecto(tmp_path, 'def f(x):\n    print("hola")\n    return x\n')
    r = ejecutar_funcion(raiz, "m", "f", [(1,), (2,)])
    assert [e["salida"] for e in r] == [1, 2]


def test_no_literal(tmp_path):
    raiz = proyecto(tmp_path, "def f():\n    return object()\n")
    r = ejecutar_funcion(raiz, "m", "f", [()])[0]
    assert r["comparable"] is False and r["salida"] is None and r["repr"].startswith("<object")


def test_error_de_importacion(tmp_path):
    raiz = proyecto(tmp_path, "def f():\n    return 1\n")
    with pytest.raises(RuntimeError):
        ejecutar_funcion(raiz, "no_existe", "f", [()])


def test_sin_generadas(notas):
    (notas / "tests" / "test_mutante_notas.py").write_text("def test_x():\n    assert False\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="test_x"):
        medir_base(notas)
    assert medir_base(notas, sin_generadas=True)[1] == 4
    with copia_temporal(notas, sin_generadas=True) as c:
        assert not (c / "tests" / "test_mutante_notas.py").exists()


CLASE = (
    "class C:\n"
    "    def __init__(self, a, b=2):\n"
    "        self.a = a\n"
    "        self.b = b\n"
    "        self.o = object()\n"
    "\n"
    "    def suma(self, x):\n"
    "        self.a += x\n"
    "        return self.a + self.b\n"
    "\n"
    "    @staticmethod\n"
    "    def doble(x):\n"
    "        return x * 2\n"
    "\n"
    "    @classmethod\n"
    "    def nombre(cls, y):\n"
    "        return cls.__name__ + str(y)\n"
)


def test_metodo_con_n_init_y_estado(tmp_path):
    raiz = proyecto(tmp_path, CLASE)
    r = ejecutar_funcion(raiz, "m", "C.suma", [(1, 2, 10)], tipo="metodo", n_init=2)[0]
    assert r["salida"] == 13 and r["estado"] == {"a": 11, "b": 2}
    assert {8, 9} <= set(r["lineas"]) and 3 not in r["lineas"]


def test_constructor(tmp_path):
    raiz = proyecto(tmp_path, CLASE)
    r = ejecutar_funcion(raiz, "m", "C.__init__", [(5, 6)], tipo="constructor")[0]
    assert r["salida"] is None and r["comparable"] and r["estado"] == {"a": 5, "b": 6}
    assert {3, 4} <= set(r["lineas"])


def test_estatico_y_de_clase(tmp_path):
    raiz = proyecto(tmp_path, CLASE)
    assert ejecutar_funcion(raiz, "m", "C.doble", [(4,)], tipo="estatico")[0]["salida"] == 8
    r = ejecutar_funcion(raiz, "m", "C.nombre", [(7,)], tipo="de_clase")[0]
    assert r["salida"] == "C7" and r["estado"] is None


def test_excepcion_del_constructor_en_metodo(tmp_path):
    fuente = "class C:\n    def __init__(self, a):\n        if a < 0:\n            raise ValueError\n\n    def f(self):\n        return 1\n"
    raiz = proyecto(tmp_path, fuente)
    r = ejecutar_funcion(raiz, "m", "C.f", [(-1,), (1,)], tipo="metodo", n_init=1)
    assert r[0]["excepcion"] == "ValueError" and r[1]["salida"] == 1


def test_funcion_sin_estado(tmp_path):
    raiz = proyecto(tmp_path, "def f():\n    return 1\n")
    assert ejecutar_funcion(raiz, "m", "f", [()])[0]["estado"] is None


def test_cobertura(tmp_path):
    raiz = proyecto(tmp_path, "def f(x):\n    if x:\n        return 1\n    return 2\n")
    (raiz / "test_m.py").write_text("from m import f\n\n\ndef test_f():\n    assert f(1) == 1\n", encoding="utf-8")
    cubiertas = cobertura(raiz)
    assert {1, 2, 3} <= cubiertas["m.py"] and 4 not in cubiertas["m.py"]
    assert not any(k.startswith("_mutante") for k in cubiertas)


def test_cobertura_sin_generadas(tmp_path):
    raiz = proyecto(tmp_path, "def f(x):\n    return x\n\n\ndef g():\n    return 2\n")
    (raiz / "test_m.py").write_text("from m import f\n\n\ndef test_f():\n    assert f(1) == 1\n", encoding="utf-8")
    (raiz / "test_mutante_m.py").write_text("from m import g\n\n\ndef test_g():\n    assert g() == 2\n", encoding="utf-8")
    assert 6 in cobertura(raiz)["m.py"]
    assert 6 not in cobertura(raiz, sin_generadas=True)["m.py"]
