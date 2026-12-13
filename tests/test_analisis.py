from mutante.analisis import analizar_archivo, analizar_proyecto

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
        assert "a  +  b" in m.codigo or m.original == "+"
        assert m.linea_original == codigo.split("\n")[m.linea - 1]
        assert m.linea_mutada == m.codigo.split("\n")[m.linea - 1]


def test_no_se_muta(tmp_path):
    codigo = (
        "X = 1 + 2\n"
        "class C:\n"
        "    def m(self):\n"
        "        return 1 + 2\n"
        "def f(a: int = 3 + 4, *args, **kwargs):\n"
        "    # 1 + 2\n"
        "    s = 'a + b'\n"
        "    return -a\n"
    )
    mutantes = mutantes_de(tmp_path, codigo)
    assert all(m.familia != "aritmetico" for m in mutantes)
    assert pares(mutantes) == [("-a", "None")]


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
    assert [(f.nombre, f.linea_inicio, f.linea_fin) for f in funciones] == [("f", 2, 5)]
    assert {m.funcion for m in mutantes} == {"f"}


def test_parametros_variados(tmp_path):
    (tmp_path / "m.py").write_text("def f(a: list[int], b=2, *args, c: str = 'x', **kw):\n    return a\n", encoding="utf-8")
    funciones, _ = analizar_archivo(tmp_path / "m.py", tmp_path)
    assert [(p.nombre, p.tipo, p.por_defecto) for p in funciones[0].parametros] == [
        ("a", "list[int]", None), ("b", None, "2"), ("args", "*", None), ("c", "str", "'x'"), ("kw", "**", None),
    ]
