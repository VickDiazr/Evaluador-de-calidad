import shutil
from pathlib import Path

from mutante.analisis import analizar_archivo, analizar_proyecto, leer_specs

ESPERADOS = [
    (1, 2, "relacional", "<", "<="), (2, 2, "relacional", "<", ">="),
    (3, 2, "constante", "0", "1"), (4, 2, "constante", "0", "-1"),
    (5, 2, "logico", "or", "and"), (6, 2, "relacional", ">", ">="),
    (7, 2, "relacional", ">", "<="), (8, 2, "constante", "5", "6"),
    (9, 2, "constante", "5", "4"), (10, 4, "relacional", ">=", ">"),
    (11, 4, "relacional", ">=", "<"), (12, 4, "constante", "3.0", "4.0"),
    (13, 4, "constante", "3.0", "2.0"), (14, 5, "retorno", '"aprobado"', "None"),
    (15, 6, "retorno", '"reprobado"', "None"),
    (16, 10, "retorno", "sum(notas) / len(notas)", "None"),
    (17, 10, "aritmetico", "/", "*"), (18, 10, "aritmetico", "/", "//"),
    (19, 14, "relacional", ">", ">="), (20, 14, "relacional", ">", "<="),
    (21, 15, "retorno", "a", "None"), (22, 16, "retorno", "b", "None"),
]


def mutantes_de(tmp_path, codigo):
    (tmp_path / "m.py").write_text(codigo, encoding="utf-8")
    _, mutantes, avisos = analizar_proyecto(tmp_path)
    assert avisos == {}
    return mutantes


def pares(mutantes):
    return [(m.original, m.reemplazo) for m in mutantes]


def test_aceptacion_notas():
    funciones, mutantes, avisos = analizar_proyecto("ejemplos/notas")
    assert avisos == {}
    assert [(m.id, m.linea, m.familia, m.original, m.reemplazo) for m in mutantes] == ESPERADOS
    estado, promedio, mejor = funciones
    assert (estado.nombre, estado.linea_inicio, estado.linea_fin) == ("estado", 1, 6)
    assert [(p.nombre, p.tipo, p.por_defecto) for p in estado.parametros] == [("nota", "float", None)]
    assert [(c.texto, c.parametro, c.literal) for c in estado.condiciones] == [
        ("nota < 0", "nota", 0), ("nota > 5", "nota", 5), ("nota >= 3.0", "nota", 3.0),
    ]
    assert estado.excepciones_propias == ["ValueError"]
    assert estado.modulo == "notas" and estado.archivo == "notas.py"
    assert (promedio.linea_inicio, promedio.linea_fin) == (9, 10)
    assert [(p.nombre, p.tipo) for p in promedio.parametros] == [("notas", "list[float]")]
    assert (mejor.linea_inicio, mejor.linea_fin) == (13, 16)
    assert [(c.texto, c.parametro, c.literal) for c in mejor.condiciones] == [("a > b", None, None)]
    assert mejor.codigo.split("\n")[0] == "def mejor(a: float, b: float) -> float:"


def test_codigo_solo_difiere_en_el_tramo(tmp_path):
    codigo = "def f(a, b):  # uno\n    x = a  +  b  # dos\n    if a  <  b:  # tres\n        return -1\n    return x\n"
    mutantes = mutantes_de(tmp_path, codigo)
    assert mutantes
    for m in mutantes:
        i = 0
        while codigo[i] == m.codigo[i]:
            i += 1
        j = 1
        while codigo[-j] == m.codigo[-j]:
            j += 1
        assert len(m.codigo) - len(codigo) == len(m.reemplazo) - len(m.original)
        assert codigo[i : len(codigo) - j + 1].strip() in m.original or m.original in codigo
        assert "# uno" in m.codigo and "# dos" in m.codigo and "# tres" in m.codigo
        assert "a  +  b" in m.codigo or m.original == "+" or m.familia == "sentencia"
        assert m.linea_original == codigo.split("\n")[m.linea - 1]
        assert m.linea_mutada == m.codigo.split("\n")[m.linea - 1]


def test_no_se_muta(tmp_path):
    codigo = (
        "X = 1 + 2\n"
        "class C:\n"
        "    W = 1 + 2\n"
        "    def m(self, d=3 + 4):\n"
        "        pass\n"
        "def f(a: int = 3 + 4, *args, **kwargs):\n"
        "    # 1 + 2\n"
        "    s = 'a + b'\n"
        "    return -a\n"
    )
    mutantes = mutantes_de(tmp_path, codigo)
    assert all(m.familia != "aritmetico" for m in mutantes)
    assert pares(mutantes) == [("s = 'a + b'", "pass"), ("-a", "None")]


def test_no_y_asignacion_y_booleano(tmp_path):
    mutantes = mutantes_de(tmp_path, "def f(x):\n    if not x:\n        x += 1\n    return True\n")
    familias = [(m.familia, m.original, m.reemplazo) for m in mutantes]
    assert ("logico", "not", "") in familias
    assert ("asignacion", "+=", "-=") in familias
    assert ("constante", "True", "False") in familias
    quitado = [m for m in mutantes if m.original == "not"][0]
    assert quitado.linea_mutada == "    if x:"


def test_not_in_no_se_muta(tmp_path):
    mutantes = mutantes_de(tmp_path, "def f(x, y):\n    return x not in y\n")
    assert [m.familia for m in mutantes] == ["retorno"]


def test_sintaxis_invalida_va_a_avisos(tmp_path):
    (tmp_path / "bueno.py").write_text("def f(a):\n    return a > 1\n", encoding="utf-8")
    (tmp_path / "malo.py").write_text("def g(a):\n    if (b := a):\n        return b\n", encoding="utf-8")
    funciones, mutantes, avisos = analizar_proyecto(tmp_path)
    assert list(avisos) == ["malo.py"]
    assert avisos["malo.py"].startswith("error de sintaxis en la línea")
    assert [f.nombre for f in funciones] == ["f"]
    assert mutantes


def test_exclusiones_y_modulos(tmp_path):
    for ruta in ["pkg/__init__.py", "pkg/mod.py", "tests/test_x.py", "test_y.py", "z_test.py", "conftest.py", "setup.py", ".oculta/a.py", "venv/a.py"]:
        destino = tmp_path / ruta
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text("def f(a):\n    return a\n", encoding="utf-8")
    funciones, mutantes, _ = analizar_proyecto(tmp_path)
    assert [(f.archivo, f.modulo) for f in funciones] == [("pkg/__init__.py", "pkg"), ("pkg/mod.py", "pkg.mod")]
    assert [m.id for m in mutantes] == [1, 2]


def test_decoradas_y_anidadas(tmp_path):
    codigo = "@deco\ndef f(a):\n    def g(b):\n        return b + 1\n    return g(a)\n"
    (tmp_path / "m.py").write_text(codigo, encoding="utf-8")
    funciones, mutantes = analizar_archivo(tmp_path / "m.py", tmp_path)
    assert [(f.nombre, f.linea_inicio, f.linea_fin) for f in funciones] == [("f", 2, 5), ("f.g", 3, 4)]
    assert {(m.funcion, m.linea) for m in mutantes} == {("f.g", 4), ("f", 5)}


def test_parametros_variados(tmp_path):
    (tmp_path / "m.py").write_text("def f(a: list[int], b=2, *args, c: str = 'x', **kw):\n    return a\n", encoding="utf-8")
    funciones, _ = analizar_archivo(tmp_path / "m.py", tmp_path)
    assert [(p.nombre, p.tipo, p.por_defecto) for p in funciones[0].parametros] == [
        ("a", "list[int]", None), ("b", None, "2"), ("args", "*", None), ("c", "str", "'x'"), ("kw", "**", None),
    ]


CLASES = (
    "import functools\n"
    "def libre(a):\n"
    "    def aux(b):\n"
    "        def hondo(c):\n"
    "            return c + 1\n"
    "        return hondo(b) - 1\n"
    "    return aux(a)\n"
    "class Cuenta:\n"
    "    tasa = 1 + 2\n"
    "    def __init__(self, saldo=0):\n"
    "        self.saldo = saldo\n"
    "    def depositar(self, x):\n"
    "        def aux(y):\n"
    "            return y * 2\n"
    "        return self.saldo + aux(x)\n"
    "    @staticmethod\n"
    "    def limpiar(t):\n"
    "        return t.strip()\n"
    "    @classmethod\n"
    "    async def crear(cls, n):\n"
    "        return cls(n)\n"
    "    @functools.cache\n"
    "    def con_marca(self):\n"
    "        return 1\n"
    "    def sin_nada():\n"
    "        return 2\n"
    "    class Interna:\n"
    "        def m(self):\n"
    "            return 5\n"
    "class Sola:\n"
    "    def uno(self):\n"
    "        class Dentro:\n"
    "            def k(self):\n"
    "                return 7\n"
    "        return 1\n"
    "class Hija(Base, otra.Mixin):\n"
    "    def __init__(self):\n"
    "        pass\n"
    "    def a(self):\n"
    "        return 1\n"
    "class SinInit(Base):\n"
    "    def a(self):\n"
    "        return 1\n"
    "class Plana(object):\n"
    "    def a(self):\n"
    "        return 1\n"
    "@dataclass\n"
    "class Dato:\n"
    "    x: int\n"
    "    def __init__(self):\n"
    "        pass\n"
    "    def a(self):\n"
    "        return 1\n"
    "    @staticmethod\n"
    "    def s(q):\n"
    "        return q\n"
)


def test_deteccion_de_tipos_y_nombres(tmp_path):
    (tmp_path / "m.py").write_text(CLASES, encoding="utf-8")
    funciones, mutantes = analizar_archivo(tmp_path / "m.py", tmp_path)
    resumen = [(f.nombre, f.tipo, f.clase) for f in funciones]
    assert resumen == [
        ("libre", "funcion", None),
        ("libre.aux", "anidada", None),
        ("libre.aux.hondo", "anidada", None),
        ("Cuenta.__init__", "constructor", "Cuenta"),
        ("Cuenta.depositar", "metodo", "Cuenta"),
        ("Cuenta.depositar.aux", "anidada", None),
        ("Cuenta.limpiar", "estatico", "Cuenta"),
        ("Cuenta.crear", "de_clase", "Cuenta"),
        ("Cuenta.con_marca", "metodo", "Cuenta"),
        ("Cuenta.sin_nada", "metodo", "Cuenta"),
        ("Sola.uno", "metodo", "Sola"),
        ("Hija.__init__", "constructor", "Hija"),
        ("Hija.a", "metodo", "Hija"),
        ("SinInit.a", "metodo", "SinInit"),
        ("Plana.a", "metodo", "Plana"),
        ("Dato.__init__", "constructor", "Dato"),
        ("Dato.a", "metodo", "Dato"),
        ("Dato.s", "estatico", "Dato"),
    ]
    por_nombre = {f.nombre: f for f in funciones}
    assert [p.nombre for p in por_nombre["Cuenta.__init__"].parametros] == ["saldo"]
    assert [p.nombre for p in por_nombre["Cuenta.depositar"].parametros] == ["x"]
    assert [p.nombre for p in por_nombre["Cuenta.crear"].parametros] == ["n"]
    assert [p.nombre for p in por_nombre["Cuenta.limpiar"].parametros] == ["t"]
    assert por_nombre["Cuenta.depositar"].constructor is por_nombre["Cuenta.__init__"]
    assert por_nombre["Cuenta.con_marca"].constructor is por_nombre["Cuenta.__init__"]
    assert por_nombre["Sola.uno"].constructor is None
    assert por_nombre["Hija.a"].constructor is por_nombre["Hija.__init__"]
    assert por_nombre["Cuenta.limpiar"].constructor is None
    assert all(m.funcion in por_nombre for m in mutantes)
    assert not any(m.funcion.startswith("Cuenta.Interna") for m in mutantes)
    assert {m.original for m in mutantes if m.funcion == "Sola.uno"} == {"1", "7"}


def test_mensajes_no_soportada(tmp_path):
    (tmp_path / "m.py").write_text(CLASES, encoding="utf-8")
    funciones, _ = analizar_archivo(tmp_path / "m.py", tmp_path)
    motivos = {f.nombre: f.no_soportada for f in funciones}
    assert motivos["libre"] is None
    assert motivos["libre.aux"] == (
        "función anidada: no se puede llamar desde afuera; sus mutantes se prueban con las entradas de libre"
    )
    assert motivos["libre.aux.hondo"].endswith("las entradas de libre.aux")
    assert motivos["Cuenta.depositar.aux"].endswith("las entradas de Cuenta.depositar")
    assert motivos["Cuenta.__init__"] is None
    assert motivos["Cuenta.depositar"] is None
    assert motivos["Cuenta.limpiar"] is None
    assert motivos["Cuenta.sin_nada"] == "el método no recibe self"
    assert motivos["Sola.uno"] is None
    assert motivos["Hija.a"] is None
    assert motivos["SinInit.a"] == (
        "la clase SinInit hereda de Base y no define __init__; no se sabe cómo construirla"
    )
    assert motivos["Plana.a"] is None
    for nombre in ("Dato.__init__", "Dato.a"):
        assert motivos[nombre] == (
            "la clase Dato tiene decoradores (por ejemplo @dataclass); no se sabe cómo construirla"
        )
    assert motivos["Dato.s"] is None


def test_atribucion_a_la_funcion_mas_interna(tmp_path):
    codigo = (
        "def f(a, b=1 + 2):\n"
        "    def g(c, d=3 + 4):\n"
        "        return c + 1\n"
        "    class K:\n"
        "        z = 5 + 6\n"
        "        def m(self):\n"
        "            return 8 * 9\n"
        "    return g(a) - 1\n"
    )
    mutantes = mutantes_de(tmp_path, codigo)
    por_funcion = {}
    for m in mutantes:
        por_funcion.setdefault(m.funcion, []).append((m.linea, m.original))
    assert {l for l, _ in por_funcion["f.g"]} == {3}
    assert {l for l, _ in por_funcion["f"]} == {5, 7, 8}
    assert all(o not in ("3 + 4", "1 + 2") for lista in por_funcion.values() for _, o in lista)
    assert (2, "1") not in por_funcion["f"] and (2, "3") not in por_funcion["f.g"]


def test_sentencia(tmp_path):
    codigo = (
        "def f(x, l):\n"
        "    \"\"\"doc\"\"\"\n"
        "    y = x + 1\n"
        "    y += 2; l.append(y)\n"
        "    ...\n"
        "    z: int\n"
        "    w: int = 3\n"
        "    'texto'\n"
        "    print(y)\n"
        "    return y\n"
    )
    mutantes = [m for m in mutantes_de(tmp_path, codigo) if m.familia == "sentencia"]
    assert [(m.linea, m.original) for m in mutantes] == [
        (3, "y = x + 1"), (4, "y += 2"), (4, "l.append(y)"), (7, "w: int = 3"), (9, "print(y)"),
    ]
    assert {m.reemplazo for m in mutantes} == {"pass"}
    assert mutantes[1].linea_mutada == "    pass; l.append(y)"
    assert mutantes[0].columna == 5


def test_sentencia_multilinea_y_en_linea(tmp_path):
    codigo = "def f(a):\n    if a: b = (1 +\n        2)\n    return a\n"
    mutantes = [m for m in mutantes_de(tmp_path, codigo) if m.familia == "sentencia"]
    assert [m.original for m in mutantes] == ["b = (1 +\n        2)"]
    assert mutantes[0].linea_mutada == "    if a: pass"


def test_indice(tmp_path):
    codigo = (
        "def f(v, d, i, j):\n"
        "    a = v[i]\n"
        "    b = v[i + j]\n"
        "    c = v[0]\n"
        "    e = d['k']\n"
        "    g = v[1:2]\n"
        "    h = v[i, j]\n"
        "    k: list[int] = []\n"
        "    return v[-1] + v[i][j]\n"
    )
    mutantes = [m for m in mutantes_de(tmp_path, codigo) if m.familia == "indice"]
    assert [(m.linea, m.original, m.reemplazo) for m in mutantes] == [
        (2, "i", "i + 1"), (2, "i", "i - 1"),
        (3, "i + j", "(i + j) + 1"), (3, "i + j", "(i + j) - 1"),
        (9, "i", "i + 1"), (9, "i", "i - 1"),
        (9, "j", "j + 1"), (9, "j", "j - 1"),
    ]
    assert mutantes[0].linea_mutada == "    a = v[i + 1]"


def test_argumentos(tmp_path):
    codigo = (
        "def f(a, b, c, k):\n"
        "    g(a, b)\n"
        "    g(a, b, c)\n"
        "    g(a, a)\n"
        "    g(1, 'x')\n"
        "    g(1, 2)\n"
        "    g(a, *c)\n"
        "    g(a, k=b)\n"
        "    g(x for x in a)\n"
        "    g(a,\n      b)\n"
        "    g(a)\n"
    )
    mutantes = [m for m in mutantes_de(tmp_path, codigo) if m.familia == "argumentos"]
    assert [(m.linea, m.original, m.reemplazo) for m in mutantes] == [
        (2, "a, b", "b, a"),
        (3, "a, b", "b, a"),
        (3, "b, c", "c, b"),
        (6, "1, 2", "2, 1"),
        (10, "a,\n      b", "b,\n      a"),
    ]


def test_familias_nuevas_no_cambian_notas():
    _, mutantes, _ = analizar_proyecto("ejemplos/notas")
    assert {m.familia for m in mutantes} <= {"relacional", "constante", "logico", "retorno", "aritmetico"}


def specs_de(tmp_path, codigo):
    (tmp_path / "mutante_specs.py").write_text(codigo, encoding="utf-8")
    return leer_specs(tmp_path)


def test_leer_specs_sin_archivo(tmp_path):
    assert leer_specs(tmp_path) == []


def test_leer_specs_validas(tmp_path):
    specs = specs_de(
        tmp_path,
        "# comentario\n"
        "spec('m.f', [1, 2], 3)\n"
        "spec('m.C.g', (1,), -2.5, init=[10], estado={'x': 1})\n"
        "x = spec('m.f', [], 0)\n"
        "otra('m.f', [], 0)\n"
        "def h():\n"
        "    spec('m.f', [], 9)\n"
        "spec(\n    'm.f',\n    ['a', None],\n    {'k': [True]},\n)\n",
    )
    assert [(s.funcion, s.args, s.esperado, s.linea, s.init, s.estado, s.error) for s in specs] == [
        ("m.f", (1, 2), 3, 2, (), None, None),
        ("m.C.g", (1,), -2.5, 3, (10,), {"x": 1}, None),
        ("m.f", ("a", None), {"k": [True]}, 8, (), None, None),
    ]


def test_leer_specs_con_errores(tmp_path):
    specs = specs_de(
        tmp_path,
        "spec('m.f', [x], 3)\n"
        "spec('m.f', [1])\n"
        "spec('m.f', [1], 2, 3)\n"
        "spec('m.f', 5, 2)\n"
        "spec('m.f', [1], 2, init=foo())\n"
        "spec('m.f', [1], 2, otro=1)\n"
        "spec('m.f', [1], 2, *a)\n"
        "spec(f'{a}', [1], 2)\n"
        "spec('m.f', [1], 2)\n",
    )
    assert [(s.linea, s.error) for s in specs] == [
        (1, "el argumento args no es un literal"),
        (2, "faltan argumentos: spec necesita nombre, args y esperado"),
        (3, "sobran argumentos: spec recibe nombre, args y esperado (init y estado van con nombre)"),
        (4, "el argumento args debe ser de tipo list o tuple"),
        (5, "el argumento init no es un literal"),
        (6, "el argumento otro no existe en spec"),
        (7, "spec no admite argumentos con * o **, ni comprensiones"),
        (8, "el argumento nombre no es un literal"),
        (9, None),
    ]
    assert specs[0].funcion == "m.f"


def test_leer_specs_error_de_sintaxis(tmp_path):
    specs = specs_de(tmp_path, "spec('m.f', [1], 2)\nspec('m.f', [1],\n")
    assert len(specs) == 1
    assert specs[0].funcion == "" and specs[0].args == () and specs[0].esperado is None
    assert specs[0].error == f"error de sintaxis en la línea {specs[0].linea}"
    assert specs[0].linea >= 2


def test_specs_se_excluyen_del_analisis(tmp_path):
    (tmp_path / "m.py").write_text("def f(a):\n    return a\n", encoding="utf-8")
    (tmp_path / "mutante_specs.py").write_text("spec('m.f', [1], 1)\n", encoding="utf-8")
    funciones, mutantes, avisos = analizar_proyecto(tmp_path)
    assert [f.archivo for f in funciones] == ["m.py"] and avisos == {}
    assert {m.archivo for m in mutantes} == {"m.py"}


def test_analizar_banco(tmp_path):
    origen = Path("ejemplos/banco")
    if not origen.exists():
        (tmp_path / "banco.py").write_text(CLASES, encoding="utf-8")
        raiz = tmp_path
    else:
        raiz = tmp_path / "banco"
        shutil.copytree(origen, raiz, ignore=shutil.ignore_patterns("__pycache__"))
    funciones, mutantes, avisos = analizar_proyecto(raiz)
    assert avisos == {} and funciones and mutantes
    assert [m.id for m in mutantes] == list(range(1, len(mutantes) + 1))
    assert all(m.funcion in {f.nombre for f in funciones} for m in mutantes)
    if origen.exists():
        assert not any(f.archivo == "mutante_specs.py" for f in funciones)
        assert {"constructor", "metodo"} <= {f.tipo for f in funciones}
        assert leer_specs(raiz)
