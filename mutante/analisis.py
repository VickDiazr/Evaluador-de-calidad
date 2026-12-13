import ast
import os
import re
from pathlib import Path

from antlr4 import CommonTokenStream, InputStream
from antlr4.error.ErrorListener import ErrorListener
from antlr4.tree.Tree import ParseTreeWalker, TerminalNode

from mutante.modelo import Condicion, Funcion, Mutante, NoSoportada, Parametro
from mutante.parser.Python3Lexer import Python3Lexer
from mutante.parser.Python3Parser import Python3Parser as P
from mutante.parser.Python3ParserListener import Python3ParserListener
from mutante.parser.Python3ParserVisitor import Python3ParserVisitor

CARPETAS_EXCLUIDAS = {"tests", "test", ".venv", "venv", "__pycache__"}
ARCHIVOS_EXCLUIDOS = {"conftest.py", "setup.py"}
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


def funciones_de_nivel_superior(arbol):
    for sentencia in arbol.stmt():
        compuesta = sentencia.compound_stmt()
        if compuesta is None:
            continue
        definicion = compuesta.funcdef()
        if definicion is None and compuesta.decorated() is not None:
            decorada = compuesta.decorated()
            definicion = decorada.funcdef()
            if definicion is None and decorada.async_funcdef() is not None:
                definicion = decorada.async_funcdef().funcdef()
        if definicion is None and compuesta.async_stmt() is not None:
            definicion = compuesta.async_stmt().funcdef()
        if definicion is not None:
            yield definicion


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


def construir_funcion(texto, lineas, tokens, definicion, relativa):
    inicio = definicion.DEF().symbol.line
    fin = inicio
    for t in tokens[definicion.start.tokenIndex : definicion.stop.tokenIndex + 1]:
        if t.type not in SIN_LINEA:
            fin = max(fin, t.line + texto[t.start : t.stop + 1].count("\n"))
    datos = DatosDeFuncion(texto).analizar(definicion)
    return Funcion(
        relativa,
        modulo_de(relativa),
        definicion.name().getText(),
        inicio,
        fin,
        "\n".join(lineas[inicio - 1 : fin]),
        datos.parametros,
        datos.condiciones,
        datos.excepciones,
    )


class PuntosDeMutacion(Python3ParserListener):
    def __init__(self, texto, definiciones):
        self.texto = texto
        self.definiciones = set(definiciones)
        self.actual = None
        self.dentro = False
        self.puntos = {}

    def enterFuncdef(self, ctx):
        if ctx in self.definiciones:
            self.actual = ctx
            self.puntos[ctx] = []

    def exitFuncdef(self, ctx):
        if ctx is self.actual:
            self.actual = None

    def enterBlock(self, ctx):
        if ctx.parentCtx is self.actual and self.actual is not None:
            self.dentro = True

    def exitBlock(self, ctx):
        if ctx.parentCtx is self.actual:
            self.dentro = False

    def agregar(self, inicio, fin, familia, reemplazos, linea, columna):
        original = self.texto[inicio : fin + 1]
        for r in reemplazos:
            self.puntos[self.actual].append((inicio, fin, familia, original, r, linea, columna))

    def agregar_token(self, t, familia, reemplazos):
        self.agregar(t.start, t.stop, familia, reemplazos, t.line, t.column + 1)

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


def analizar_archivo(ruta: Path, raiz: Path) -> tuple[list[Funcion], list[Mutante]]:
    ruta, raiz = Path(ruta), Path(raiz)
    relativa = ruta.relative_to(raiz).as_posix()
    texto = ruta.read_text(encoding="utf-8")
    arbol, tokens = parsear(texto)
    lineas = texto.split("\n")
    lineas = [l.rstrip("\r") for l in lineas]
    funciones, mutantes = [], []
    definiciones = list(funciones_de_nivel_superior(arbol))
    listener = PuntosDeMutacion(texto, definiciones)
    ParseTreeWalker.DEFAULT.walk(listener, arbol)
    for definicion in definiciones:
        funcion = construir_funcion(texto, lineas, tokens, definicion, relativa)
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
