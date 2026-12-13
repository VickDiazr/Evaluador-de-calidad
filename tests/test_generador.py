import shutil
from pathlib import Path

import pytest

from mutante.analisis import analizar_proyecto, leer_specs
from mutante.generador import generar

NOTAS = Path(__file__).resolve().parent.parent / "ejemplos" / "notas"


@pytest.fixture
def notas(tmp_path):
    destino = tmp_path / "notas"
    shutil.copytree(NOTAS, destino, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "test_mutante_*.py"))
    return destino


def test_archivo_exacto(notas):
    funciones, mutantes, _ = analizar_proyecto(notas)
    avances = []
    casos, alertas, archivos, no_soportadas = generar(notas, funciones, mutantes, al_avanzar=lambda h, t: avances.append((h, t)))
    assert archivos == ["tests/test_mutante_notas.py"] and no_soportadas == {}
    texto = (notas / archivos[0]).read_text(encoding="utf-8")
    assert texto.startswith("import pytest\n\nfrom notas import estado, mejor, promedio\n\n\n")
    assert '@pytest.mark.parametrize("nota", [\n    -1.0,\n    5.01,\n])\ndef test_estado_valueerror(nota):' in texto
    assert "assert mejor(a, b) == pytest.approx(esperado)\n" in texto and texto.endswith("\n")
    assert avances[-1][0] == avances[-1][1] and all(c.mata == [] for c in casos if c.razon.startswith("cubre"))


def test_no_soportada(tmp_path):
    (tmp_path / "m.py").write_text("def f(*args):\n    return 1\n", encoding="utf-8")
    funciones, mutantes, _ = analizar_proyecto(tmp_path)
    casos, alertas, archivos, no_soportadas = generar(tmp_path, funciones, mutantes)
    assert casos == [] and archivos == [] and list(no_soportadas) == ["m.f"]


CAJA = (
    "class Caja:\n"
    "    def __init__(self, base: int = 0):\n"
    "        if base < 0:\n"
    "            raise ValueError('negativa')\n"
    "        self.base = base\n"
    "        self.usos = 0\n"
    "\n"
    "    def sumar(self, n: int) -> int:\n"
    "        if n > 5:\n"
    "            return -1\n"
    "        self.base += n\n"
    "        self.usos += 1\n"
    "        return self.base\n"
    "\n"
    "    @staticmethod\n"
    "    def doble(x: int) -> int:\n"
    "        return x * 2\n"
    "\n"
    "    @classmethod\n"
    "    def triple(cls, x: int) -> int:\n"
    "        return x * 3\n"
)


def proyecto(tmp_path, fuente, specs=""):
    (tmp_path / "caja.py").write_text(fuente, encoding="utf-8")
    if specs:
        (tmp_path / "mutante_specs.py").write_text(specs, encoding="utf-8")
    return tmp_path


def correr(raiz):
    funciones, mutantes, _ = analizar_proyecto(raiz)
    specs = leer_specs(raiz)
    resultado = generar(raiz, funciones, mutantes, specs=specs)
    texto = (raiz / "tests" / "test_mutante_caja.py").read_text(encoding="utf-8") if resultado[2] else ""
    return funciones, mutantes, specs, resultado, texto


def test_metodo_con_assert_de_estado(tmp_path):
    raiz = proyecto(tmp_path, CAJA)
    _, _, _, (casos, alertas, archivos, no_soportadas), texto = correr(raiz)
    assert "def test_Caja_init(" in texto and "def test_Caja_sumar(" in texto
    assert "    objeto = Caja(base)\n    assert objeto.sumar(n) == esperado\n" in texto
    assert "assert {k: getattr(objeto, k) for k in estado} == estado" in texto
    assert "@pytest.mark.parametrize(\"base, n, esperado, estado\"" in texto
    assert "def test_Caja_init_valueerror(base):\n    with pytest.raises(ValueError):\n        Caja(base)\n" in texto
    assert any(c.funcion == "Caja.sumar" and c.estado and "usos" in c.estado for c in casos)
    assert any(c.funcion == "Caja.__init__" and c.estado == {"base": 0, "usos": 0} for c in casos)
    assert "from caja import Caja\n" in texto
    assert no_soportadas == {} and alertas == []


def test_estaticos_y_de_clase(tmp_path):
    raiz = proyecto(tmp_path, CAJA)
    _, _, _, _, texto = correr(raiz)
    assert "assert Caja.doble(x) == esperado" in texto and "assert Caja.triple(x) == esperado" in texto
    assert "def test_Caja_doble(x, esperado):" in texto


def test_spec_con_estado_y_xfail(tmp_path):
    specs = (
        'spec("caja.Caja.sumar", [3], 8, init=[5], estado={"base": 8, "usos": 1})\n'
        'spec("caja.Caja.sumar", [2], 99, init=[5])\n'
    )
    raiz = proyecto(tmp_path, CAJA, specs)
    funciones, mutantes, s, (casos, alertas, archivos, _), texto = correr(raiz)
    assert [x.cumple for x in s] == [True, False] and s[1].obtenido == "7"
    assert s[0].obtenido == "8 con estado {'base': 8, 'usos': 1}" and s[0].mata
    assert [a.excepcion for a in alertas] == ["NoCumpleEspecificacion"]
    assert "línea 2" in alertas[0].mensaje and "esperado 99, obtuvo 7" in alertas[0].mensaje
    assert 'pytest.param(5, 2, 99, {}, marks=pytest.mark.xfail(strict=True, reason="no cumple la especificación"))' in texto
    assert '(5, 3, 8, {"base": 8, "usos": 1}),' in texto
    por_spec = {c.spec: c for c in casos if c.spec is not None}
    assert por_spec[1].incumple.startswith("no cumple la especificación: obtuvo 7") and por_spec[0].incumple is None
    assert por_spec[0].mata == s[0].mata and por_spec[0].estado == {"base": 8, "usos": 1}
    assert not any(c.funcion == "Caja.sumar" and c.spec is None for c in casos)
    assert all(not m.posible_equivalente for m in mutantes if m.funcion == "Caja.sumar")


def test_spec_en_constructor(tmp_path):
    raiz = proyecto(tmp_path, CAJA, 'spec("caja.Caja.__init__", [4], None, estado={"base": 4, "usos": 0})\n')
    *_, texto = correr(raiz)
    assert "def test_Caja_init(base, estado):\n    objeto = Caja(base)\n    assert {k: getattr(objeto, k) for k in estado} == estado" in texto
    assert "(4, {\"base\": 4, \"usos\": 0})," in texto


def test_literales_dict_tuple_none(tmp_path):
    fuente = (
        "def f(d: dict[str, int], p: int | None = None):\n"
        "    if p is None:\n"
        "        return (len(d), None)\n"
        "    return (p, d)\n"
        "\n"
        "def g():\n"
        "    return {'a': (1, None)}\n"
    )
    (tmp_path / "caja.py").write_text(fuente, encoding="utf-8")
    funciones, mutantes, _ = analizar_proyecto(tmp_path)
    casos, _, archivos, _ = generar(tmp_path, funciones, mutantes)
    texto = (tmp_path / archivos[0]).read_text(encoding="utf-8")
    assert "def test_g():\n    assert g() == {\"a\": (1, None)}\n" in texto
    assert "(0, None)" in texto and "None" in texto
    assert "{\"a\": " in texto or "{}" in texto
    assert "pytest.approx" not in texto


def test_sin_approx_con_anidados(tmp_path):
    fuente = "def f(x: float):\n    if x > 0.5:\n        return [(x, 1.0)]\n    return [(0.0, 0.0)]\n"
    (tmp_path / "caja.py").write_text(fuente, encoding="utf-8")
    funciones, mutantes, _ = analizar_proyecto(tmp_path)
    _, _, archivos, _ = generar(tmp_path, funciones, mutantes)
    texto = (tmp_path / archivos[0]).read_text(encoding="utf-8")
    assert "assert f(x) == esperado\n" in texto and "approx" not in texto


def test_nombres_reservados_y_choques(tmp_path):
    fuente = (
        "class Caja:\n"
        "    def __init__(self, estado: int = 0, n: int = 0):\n"
        "        self.estado = estado\n"
        "        self.n = n\n"
        "\n"
        "    def f(self, n: int) -> int:\n"
        "        if n > 2:\n"
        "            return n + self.n\n"
        "        return self.estado\n"
    )
    (tmp_path / "caja.py").write_text(fuente, encoding="utf-8")
    *_, texto = correr(tmp_path)
    assert "estado_, n_init, n, esperado, estado" in texto
    assert "Caja(estado_, n_init)" in texto and "objeto.f(n)" in texto


def test_anidada_via_contenedora(tmp_path):
    fuente = (
        "def total(xs: list[int]) -> int:\n"
        "    def positivo(v):\n"
        "        return v > 0\n"
        "    return sum(1 for x in xs if positivo(x))\n"
    )
    (tmp_path / "caja.py").write_text(fuente, encoding="utf-8")
    funciones, mutantes, _ = analizar_proyecto(tmp_path)
    internos = [m for m in mutantes if m.funcion == "total.positivo"]
    assert internos
    casos, _, archivos, no_soportadas = generar(tmp_path, funciones, mutantes)
    assert "caja.total.positivo" in no_soportadas
    assert any(m.id in c.mata for c in casos for m in internos)
    assert all(c.funcion == "total" for c in casos)
    assert "def test_total(xs, esperado):" in (tmp_path / archivos[0]).read_text(encoding="utf-8")


def test_spec_con_error_se_ignora(tmp_path):
    raiz = proyecto(tmp_path, CAJA, 'spec("caja.nada", [], 1)\n')
    funciones, mutantes, s, (casos, alertas, *_), _ = correr(raiz)
    assert s[0].error == "no existe la función caja.nada"
    assert alertas == [] and s[0].cumple is None and not any(c.spec is not None for c in casos)
