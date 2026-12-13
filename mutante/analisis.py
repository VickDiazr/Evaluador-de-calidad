import ast
import os
import re
from dataclasses import dataclass
from pathlib import Path

from antlr4 import CommonTokenStream, InputStream
from antlr4.error.ErrorListener import ErrorListener
from antlr4.tree.Tree import ParseTreeWalker, TerminalNode

from mutante.modelo import Condicion, Funcion, Mutante, NoSoportada, Parametro, Spec
from mutante.parser.Python3Lexer import Python3Lexer
from mutante.parser.Python3Parser import Python3Parser as P
from mutante.parser.Python3ParserListener import Python3ParserListener
from mutante.parser.Python3ParserVisitor import Python3ParserVisitor

CARPETAS_EXCLUIDAS = {"tests", "test", ".venv", "venv", "__pycache__"}
ARCHIVOS_EXCLUIDOS = {"conftest.py", "setup.py", "mutante_specs.py"}
RELACIONALES = {
    "<": ["<=", ">="],
    "<=": ["<"],
    ">": [">=", "<="],
    ">=": [">", "<"],
    "==": ["!="],
    "!=": ["=="],
}
ARITMETICOS = {"+": ["-"], "-": ["+"], "*": ["/"], "/": ["*", "//"], "//": ["/"], "%": ["*"], "**": ["*"]}
ASIGNACIONES = {"+=": ["-="], "-=": ["+="], "*=": ["/="], "/=": ["*="]}
OPERADORES_COMPARACION = set(RELACIONALES)
SIN_LINEA = {P.NEWLINE, P.INDENT, P.DEDENT, P.EOF}
RE_NOMBRE = re.compile(r"^[A-Za-z_]\w*$")
RE_ENTERO = re.compile(r"^\d+$")
RE_FLOTANTE = re.compile(r"^(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$")


class Errores(ErrorListener):
    def __init__(self):
        self.linea = None

    def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
        if self.linea is None:
            self.linea = line


def parsear(texto):
    errores = Errores()
    lexer = Python3Lexer(InputStream(texto))
    lexer.removeErrorListeners()
    lexer.addErrorListener(errores)
    flujo = CommonTokenStream(lexer)
    parser = P(flujo)
    parser.removeErrorListeners()
    parser.addErrorListener(errores)
    arbol = parser.file_input()
    if errores.linea is not None:
        raise NoSoportada(f"error de sintaxis en la línea {errores.linea}")
    return arbol, flujo.tokens


@dataclass
class Detectada:
    definicion: object
    tipo: str
    nombre: str
    clase: str | None = None
    clasedef: object = None
    clase_decorada: bool = False
    contenedora: str | None = None


def definicion_de(compuesta):
    decorada = compuesta.decorated()
    if decorada is not None:
        interna = decorada.classdef() or decorada.funcdef()
        if interna is None and decorada.async_funcdef() is not None:
            interna = decorada.async_funcdef().funcdef()
        return interna, decorada.decorators()
    interna = compuesta.classdef() or compuesta.funcdef()
    if interna is None and compuesta.async_stmt() is not None:
        interna = compuesta.async_stmt().funcdef()
    return interna, None


def nombres_de_decoradores(decoradores):
    if decoradores is None:
        return set()
    return {d.dotted_name().getText() for d in decoradores.decorator()}


def sentencias_de(bloque_o_arbol):
    for sentencia in bloque_o_arbol.stmt():
        compuesta = sentencia.compound_stmt()
        if compuesta is not None:
            yield definicion_de(compuesta)


def buscar_anidadas(ctx, contenedora, encontradas):
    for hijo in ctx.getChildren():
        if isinstance(hijo, (TerminalNode, P.ClassdefContext)):
            continue
        if isinstance(hijo, P.FuncdefContext):
            nombre = f"{contenedora.nombre}.{hijo.name().getText()}"
            interna = Detectada(hijo, "anidada", nombre, contenedora=contenedora.nombre)
            encontradas.append(interna)
            buscar_anidadas(hijo.block(), interna, encontradas)
        else:
            buscar_anidadas(hijo, contenedora, encontradas)


def detectar_funciones(arbol):
    encontradas = []
    for definicion, decoradores in sentencias_de(arbol):
        if isinstance(definicion, P.FuncdefContext):
            funcion = Detectada(definicion, "funcion", definicion.name().getText())
            encontradas.append(funcion)
            buscar_anidadas(definicion.block(), funcion, encontradas)
        elif isinstance(definicion, P.ClassdefContext):
            clase = definicion.name().getText()
            decorada = decoradores is not None
            bloque = definicion.block()
            for metodo, marcas in sentencias_de(bloque):
                if not isinstance(metodo, P.FuncdefContext):
                    continue
                suelto = metodo.name().getText()
                marcas = nombres_de_decoradores(marcas)
                if suelto == "__init__":
                    tipo = "constructor"
                elif "staticmethod" in marcas:
                    tipo = "estatico"
                elif "classmethod" in marcas:
                    tipo = "de_clase"
                else:
                    tipo = "metodo"
                detectado = Detectada(metodo, tipo, f"{clase}.{suelto}", clase, definicion, decorada)
                encontradas.append(detectado)
                buscar_anidadas(metodo.block(), detectado, encontradas)
    return encontradas


def texto_de(texto, ctx):
    return texto[ctx.start.start : ctx.stop.stop + 1]


def modulo_de(relativa):
    partes = relativa[:-3].split("/")
    if partes[-1] == "__init__":
        partes = partes[:-1]
    return ".".join(partes)


def nombre_suelto(expr):
    if expr.getChildCount() != 1:
        return None
    atom_expr = expr.atom_expr()
    if atom_expr is None or atom_expr.getChildCount() != 1:
        return None
    atomo = atom_expr.atom()
    if atomo.getChildCount() == 1 and atomo.name() is not None:
        return atomo.name().getText()
    return None


def literal_de(texto, expr):
    if expr.getChildCount() == 2 and expr.getChild(0).getText() == "-":
        interno = literal_de(texto, expr.getChild(1))
        if interno is not None and type(interno[0]) in (int, float):
            return (-interno[0],)
        return None
    if expr.getChildCount() != 1 or expr.atom_expr() is None:
        return None
    atom_expr = expr.atom_expr()
    if atom_expr.getChildCount() != 1:
        return None
    atomo = atom_expr.atom()
    simbolos = [h.symbol for h in atomo.getChildren() if isinstance(h, TerminalNode)]
    if len(simbolos) != atomo.getChildCount():
        return None
    if len(simbolos) == 1 and simbolos[0].type == P.TRUE:
        return (True,)
    if len(simbolos) == 1 and simbolos[0].type == P.FALSE:
        return (False,)
    if len(simbolos) == 1 and simbolos[0].type == P.NUMBER:
        crudo = texto_de(texto, atomo)
        if crudo[-1] in "jJ":
            return None
        return (ast.literal_eval(crudo),)
    if simbolos and all(s.type == P.STRING for s in simbolos):
        for s in simbolos:
            crudo = texto[s.start : s.stop + 1]
            letras = crudo[: len(crudo) - len(crudo.lstrip("rRuUfFbB"))].lower()
            if "f" in letras or "b" in letras:
                return None
        return (ast.literal_eval(texto_de(texto, atomo)),)
    return None


def literales_de(texto, prueba):
    while prueba.getChildCount() == 1 and not isinstance(prueba, P.ExprContext):
        prueba = prueba.getChild(0)
    return literal_de(texto, prueba) if isinstance(prueba, P.ExprContext) else None


def literal_de_prueba(texto, prueba):
    return literales_de(texto, prueba) is not None


def literal_de_texto(texto, expr_stmt):
    if expr_stmt.getChildCount() != 1:
        return False
    lista = expr_stmt.getChild(0)
    return lista.getChildCount() == 1 and literal_de_prueba(texto, lista.getChild(0))


def condicion_de(texto, comparacion, nombres):
    if comparacion.getChildCount() != 3:
        return None
    operador = comparacion.comp_op(0).getText()
    if operador not in OPERADORES_COMPARACION:
        return None
    izquierda, derecha = comparacion.expr(0), comparacion.expr(1)
    li, ld = literal_de(texto, izquierda), literal_de(texto, derecha)
    ni, nd = nombre_suelto(izquierda), nombre_suelto(derecha)
    parametro, literal = None, None
    if li is not None and ld is None:
        literal = li[0]
        parametro = nd if nd in nombres else None
    elif ld is not None and li is None:
        literal = ld[0]
        parametro = ni if ni in nombres else None
    return Condicion(
        comparacion.start.line,
        texto_de(texto, comparacion),
        operador,
        parametro,
        literal,
    )


class DatosDeFuncion(Python3ParserVisitor):
    def __init__(self, texto):
        self.texto = texto
        self.parametros = []
        self.condiciones = []
        self.excepciones = []
        self.nombres = set()
        self.en_parametros = False

    def analizar(self, definicion):
        self.en_parametros = True
        self.visit(definicion.parameters())
        self.en_parametros = False
        self.nombres = {p.nombre for p in self.parametros}
        self.visit(definicion.block())
        return self

    def visitTfpdef(self, ctx):
        if not self.en_parametros:
            return self.visitChildren(ctx)
        hermanos = list(ctx.parentCtx.getChildren())
        posicion = hermanos.index(ctx)
        estrella = hermanos[posicion - 1].getText() if posicion else None
        anotacion = ctx.test()
        tipo = estrella if estrella in ("*", "**") else (
            "".join(texto_de(self.texto, anotacion).split()) if anotacion else None
        )
        parametro = Parametro(ctx.name().getText(), tipo)
        if posicion + 2 < len(hermanos) and hermanos[posicion + 1].getText() == "=":
            parametro.por_defecto = texto_de(self.texto, hermanos[posicion + 2])
        self.parametros.append(parametro)
        return None

    def visitComparison(self, ctx):
        condicion = condicion_de(self.texto, ctx, self.nombres)
        if condicion is not None:
            self.condiciones.append(condicion)
        return self.visitChildren(ctx)

    def visitRaise_stmt(self, ctx):
        if ctx.test(0) is not None:
            for nombre in nombres_de(ctx.test(0)):
                if nombre not in self.excepciones:
                    self.excepciones.append(nombre)
                break
        return self.visitChildren(ctx)


def nombres_de(ctx):
    if isinstance(ctx, P.NameContext):
        yield ctx.getText()
    elif not isinstance(ctx, TerminalNode):
        for hijo in ctx.getChildren():
            yield from nombres_de(hijo)


def motivo_no_soportada(detectada, tiene_init, sin_self):
    clase = detectada.clase
    if detectada.tipo == "anidada":
        return (
            "función anidada: no se puede llamar desde afuera; "
            f"sus mutantes se prueban con las entradas de {detectada.contenedora}"
        )
    if detectada.tipo in ("metodo", "de_clase") and sin_self:
        return "el método no recibe self"
    if detectada.tipo in ("metodo", "constructor") and detectada.clase_decorada:
        return f"la clase {clase} tiene decoradores (por ejemplo @dataclass); no se sabe cómo construirla"
    if detectada.tipo == "metodo" and not tiene_init:
        bases = detectada.clasedef.arglist()
        if bases is not None and bases.getText() != "object":
            return (
                f"la clase {clase} hereda de {bases.getText()} y no define __init__; "
                "no se sabe cómo construirla"
            )
    return None


def construir_funcion(texto, lineas, tokens, detectada, relativa, tiene_init):
    definicion = detectada.definicion
    inicio = definicion.DEF().symbol.line
    fin = inicio
    for t in tokens[definicion.start.tokenIndex : definicion.stop.tokenIndex + 1]:
        if t.type not in SIN_LINEA:
            fin = max(fin, t.line + texto[t.start : t.stop + 1].count("\n"))
    datos = DatosDeFuncion(texto).analizar(definicion)
    parametros = datos.parametros
    sin_self = False
    if detectada.tipo in ("metodo", "de_clase", "constructor"):
        sin_self = not parametros or parametros[0].tipo in ("*", "**")
        if not sin_self:
            parametros = parametros[1:]
    return Funcion(
        relativa,
        modulo_de(relativa),
        detectada.nombre,
        inicio,
        fin,
        "\n".join(lineas[inicio - 1 : fin]),
        parametros,
        datos.condiciones,
        datos.excepciones,
        detectada.tipo,
        detectada.clase,
        None,
        motivo_no_soportada(detectada, tiene_init, sin_self),
    )


class PuntosDeMutacion(Python3ParserListener):
    def __init__(self, texto, definiciones):
        self.texto = texto
        self.definiciones = set(definiciones)
        self.pila = []
        self.puntos = {}

    @property
    def actual(self):
        return self.pila[-1][0] if self.pila else None

    @property
    def dentro(self):
        return bool(self.pila) and self.pila[-1][1]

    def enterFuncdef(self, ctx):
        if ctx in self.definiciones:
            self.pila.append([ctx, False])
            self.puntos[ctx] = []

    def exitFuncdef(self, ctx):
        if self.pila and ctx is self.pila[-1][0]:
            self.pila.pop()

    def enterBlock(self, ctx):
        if self.pila and ctx.parentCtx is self.pila[-1][0]:
            self.pila[-1][1] = True

    def exitBlock(self, ctx):
        if self.pila and ctx.parentCtx is self.pila[-1][0]:
            self.pila[-1][1] = False

    def agregar(self, inicio, fin, familia, reemplazos, linea, columna):
        original = self.texto[inicio : fin + 1]
        for r in reemplazos:
            self.puntos[self.actual].append((inicio, fin, familia, original, r, linea, columna))

    def agregar_token(self, t, familia, reemplazos):
        self.agregar(t.start, t.stop, familia, reemplazos, t.line, t.column + 1)

    def agregar_ctx(self, ctx, familia, reemplazos):
        self.agregar(ctx.start.start, ctx.stop.stop, familia, reemplazos, ctx.start.line, ctx.start.column + 1)

    def enterExpr_stmt(self, ctx):
        if not self.dentro:
            return
        anotacion = ctx.annassign()
        if anotacion is not None and anotacion.getChildCount() < 4:
            return
        if literal_de_texto(self.texto, ctx) or texto_de(self.texto, ctx) == "...":
            return
        self.agregar_ctx(ctx, "sentencia", ["pass"])

    def enterTrailer(self, ctx):
        if not self.dentro:
            return
        primero = ctx.getChild(0).getText()
        if primero == "[":
            self.indice(ctx)
        elif primero == "(" and ctx.arglist() is not None:
            self.argumentos(ctx.arglist())

    def indice(self, ctx):
        lista = ctx.subscriptlist()
        if lista.getChildCount() != 1 or lista.subscript_(0).getChildCount() != 1:
            return
        interno = lista.subscript_(0).getChild(0)
        padre = ctx.parentCtx
        while padre is not None and not isinstance(padre, P.Expr_stmtContext):
            if isinstance(padre, P.AnnassignContext):
                return
            padre = padre.parentCtx
        if literal_de_prueba(self.texto, interno):
            return
        cuerpo = texto_de(self.texto, interno)
        base = cuerpo if RE_NOMBRE.match(cuerpo) else f"({cuerpo})"
        self.agregar_ctx(interno, "indice", [f"{base} + 1", f"{base} - 1"])

    def argumentos(self, lista):
        argumentos = lista.argument()
        for a, b in zip(argumentos, argumentos[1:]):
            if a.getChildCount() != 1 or b.getChildCount() != 1:
                continue
            ta, tb = texto_de(self.texto, a), texto_de(self.texto, b)
            if ta == tb:
                continue
            la, lb = literales_de(self.texto, a.getChild(0)), literales_de(self.texto, b.getChild(0))
            if la is not None and lb is not None and type(la[0]) is not type(lb[0]):
                continue
            separador = self.texto[a.stop.stop + 1 : b.start.start]
            self.agregar(
                a.start.start, b.stop.stop, "argumentos", [tb + separador + ta], a.start.line, a.start.column + 1
            )

    def enterComp_op(self, ctx):
        if self.dentro and ctx.getChildCount() == 1:
            t = ctx.getChild(0).symbol
            self.agregar_token(t, "relacional", RELACIONALES.get(t.text, []))

    def enterExpr(self, ctx):
        if (
            self.dentro
            and ctx.getChildCount() == 3
            and isinstance(ctx.getChild(0), P.ExprContext)
            and isinstance(ctx.getChild(2), P.ExprContext)
            and isinstance(ctx.getChild(1), TerminalNode)
        ):
            t = ctx.getChild(1).symbol
            self.agregar_token(t, "aritmetico", ARITMETICOS.get(t.text, []))

    def logico(self, ctx, tipo, cambio):
        if self.dentro:
            for h in ctx.getChildren():
                if isinstance(h, TerminalNode) and h.symbol.type == tipo:
                    self.agregar_token(h.symbol, "logico", [cambio])

    def enterAnd_test(self, ctx):
        self.logico(ctx, P.AND, "or")

    def enterOr_test(self, ctx):
        self.logico(ctx, P.OR, "and")

    def enterNot_test(self, ctx):
        if self.dentro and ctx.getChildCount() == 2 and isinstance(ctx.getChild(0), TerminalNode):
            t = ctx.getChild(0).symbol
            siguiente = ctx.getChild(1).start.start
            self.puntos[self.actual].append(
                (t.start, siguiente - 1, "logico", "not", "", t.line, t.column + 1)
            )

    def enterAtom(self, ctx):
        if not self.dentro or ctx.getChildCount() != 1:
            return
        h = ctx.getChild(0)
        if not isinstance(h, TerminalNode):
            return
        t = h.symbol
        if t.type == P.NUMBER:
            if RE_ENTERO.match(t.text):
                n = int(t.text)
                reemplazos = [str(n + 1), str(n - 1)]
            elif "_" not in t.text and t.text[-1] not in "jJ" and RE_FLOTANTE.match(t.text):
                v = float(t.text)
                reemplazos = [repr(round(v + 1, 10)), repr(round(v - 1, 10))]
            else:
                reemplazos = []
            self.agregar_token(t, "constante", reemplazos)
        elif t.type == P.TRUE:
            self.agregar_token(t, "constante", ["False"])
        elif t.type == P.FALSE:
            self.agregar_token(t, "constante", ["True"])

    def enterReturn_stmt(self, ctx):
        lista = ctx.testlist()
        if self.dentro and lista is not None and texto_de(self.texto, lista) != "None":
            self.agregar(
                lista.start.start,
                lista.stop.stop,
                "retorno",
                ["None"],
                lista.start.line,
                lista.start.column + 1,
            )

    def enterAugassign(self, ctx):
        if self.dentro and ctx.getChildCount() == 1:
            t = ctx.getChild(0).symbol
            self.agregar_token(t, "asignacion", ASIGNACIONES.get(t.text, []))


class LlamadasSpec(Python3ParserVisitor):
    def __init__(self, texto):
        self.texto = texto
        self.specs = []

    def visitExpr_stmt(self, ctx):
        raiz = ctx
        for _ in range(4):
            raiz = raiz.parentCtx
        if not isinstance(raiz, P.File_inputContext) or ctx.getChildCount() != 1:
            return None
        llamada = ctx.getChild(0)
        while llamada is not None and not isinstance(llamada, P.Atom_exprContext):
            llamada = llamada.getChild(0) if llamada.getChildCount() == 1 else None
        if llamada is None or llamada.getChildCount() != 2 or llamada.atom().getText() != "spec":
            return None
        trailer = llamada.trailer(0)
        if trailer.getChild(0).getText() != "(":
            return None
        self.specs.append(self.leer(llamada, trailer.arglist()))
        return None

    def valor(self, argumento, clave, tipos):
        try:
            valor = ast.literal_eval(texto_de(self.texto, argumento))
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            return None, f"el argumento {clave} no es un literal"
        if not isinstance(valor, tipos):
            esperado = " o ".join(t.__name__ for t in tipos)
            return None, f"el argumento {clave} debe ser de tipo {esperado}"
        return valor, None

    def leer(self, llamada, lista):
        linea = llamada.start.line
        vacia = Spec("", (), None, linea)
        argumentos = lista.argument() if lista is not None else []
        posicionales, con_nombre = [], {}
        for a in argumentos:
            if a.getChildCount() == 1:
                posicionales.append(a.test(0))
            elif a.getChildCount() == 3 and a.getChild(1).getText() == "=":
                nombre = a.test(0).getText()
                if nombre not in ("init", "estado"):
                    vacia.error = f"el argumento {nombre} no existe en spec"
                    return vacia
                if nombre in con_nombre:
                    vacia.error = f"el argumento {nombre} está repetido"
                    return vacia
                con_nombre[nombre] = a.test(1)
            else:
                vacia.error = "spec no admite argumentos con * o **, ni comprensiones"
                return vacia
        if len(posicionales) < 3:
            vacia.error = "faltan argumentos: spec necesita nombre, args y esperado"
            return vacia
        if len(posicionales) > 3:
            vacia.error = "sobran argumentos: spec recibe nombre, args y esperado (init y estado van con nombre)"
            return vacia
        pedidos = [
            ("nombre", posicionales[0], (str,)),
            ("args", posicionales[1], (list, tuple)),
            ("esperado", posicionales[2], (object,)),
        ] + [(k, v, (list, tuple) if k == "init" else (dict,)) for k, v in con_nombre.items()]
        valores = {}
        for clave, nodo, tipos in pedidos:
            valores[clave], error = self.valor(nodo, clave, tipos)
            if error:
                if clave != "nombre":
                    vacia.funcion = valores.get("nombre") or ""
                vacia.error = error
                return vacia
        return Spec(
            valores["nombre"],
            tuple(valores["args"]),
            valores["esperado"],
            linea,
            tuple(valores.get("init", ())),
            valores.get("estado"),
        )


def leer_specs(raiz) -> list[Spec]:
    ruta = Path(raiz) / "mutante_specs.py"
    if not ruta.exists():
        return []
    texto = ruta.read_text(encoding="utf-8")
    try:
        arbol, _ = parsear(texto)
    except NoSoportada as e:
        linea = int(re.search(r"\d+", str(e)).group())
        return [Spec("", (), None, linea, error=str(e))]
    visitante = LlamadasSpec(texto)
    visitante.visit(arbol)
    return visitante.specs


def analizar_archivo(ruta: Path, raiz: Path) -> tuple[list[Funcion], list[Mutante]]:
    ruta, raiz = Path(ruta), Path(raiz)
    relativa = ruta.relative_to(raiz).as_posix()
    texto = ruta.read_text(encoding="utf-8")
    arbol, tokens = parsear(texto)
    lineas = texto.split("\n")
    lineas = [l.rstrip("\r") for l in lineas]
    funciones, mutantes = [], []
    detectadas = detectar_funciones(arbol)
    listener = PuntosDeMutacion(texto, [d.definicion for d in detectadas])
    ParseTreeWalker.DEFAULT.walk(listener, arbol)
    con_init = {d.clasedef for d in detectadas if d.tipo == "constructor"}
    construidas = [
        construir_funcion(texto, lineas, tokens, d, relativa, d.clasedef in con_init) for d in detectadas
    ]
    constructores = {d.clasedef: f for d, f in zip(detectadas, construidas) if d.tipo == "constructor"}
    for d, funcion in zip(detectadas, construidas):
        if d.tipo == "metodo":
            funcion.constructor = constructores.get(d.clasedef)
    for detectada, funcion in zip(detectadas, construidas):
        definicion = detectada.definicion
        funciones.append(funcion)
        puntos = sorted(listener.puntos[definicion], key=lambda p: p[0])
        for inicio, fin, familia, original, reemplazo, linea, columna in puntos:
            codigo = texto[:inicio] + reemplazo + texto[fin + 1 :]
            if codigo == texto:
                continue
            try:
                compile(codigo, relativa, "exec")
            except (SyntaxError, ValueError):
                continue
            mutadas = codigo.split("\n")
            mutantes.append(
                Mutante(
                    len(mutantes) + 1,
                    relativa,
                    funcion.modulo,
                    funcion.nombre,
                    linea,
                    columna,
                    familia,
                    original,
                    reemplazo,
                    lineas[linea - 1],
                    mutadas[linea - 1].rstrip("\r"),
                    codigo,
                )
            )
    return funciones, mutantes


def archivos_de(raiz):
    encontrados = []
    for carpeta, subcarpetas, nombres in os.walk(raiz):
        subcarpetas[:] = [
            s for s in subcarpetas if s not in CARPETAS_EXCLUIDAS and not s.startswith(".")
        ]
        for nombre in nombres:
            if (
                nombre.endswith(".py")
                and not nombre.startswith("test_")
                and not nombre.endswith("_test.py")
                and nombre not in ARCHIVOS_EXCLUIDOS
            ):
                encontrados.append(Path(carpeta) / nombre)
    return sorted(encontrados, key=lambda p: p.relative_to(raiz).as_posix())


def analizar_proyecto(raiz) -> tuple[list[Funcion], list[Mutante], dict[str, str]]:
    raiz = Path(raiz)
    funciones, mutantes, avisos = [], [], {}
    for ruta in archivos_de(raiz):
        try:
            f, m = analizar_archivo(ruta, raiz)
        except NoSoportada as e:
            avisos[ruta.relative_to(raiz).as_posix()] = str(e)
            continue
        except UnicodeDecodeError:
            avisos[ruta.relative_to(raiz).as_posix()] = "no se pudo leer como UTF-8"
            continue
        for mutante in m:
            mutante.id = len(mutantes) + 1
            mutantes.append(mutante)
        funciones.extend(f)
    return funciones, mutantes, avisos
