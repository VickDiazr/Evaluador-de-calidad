import ast
import itertools
import math
import random

from mutante.modelo import Funcion, NoSoportada

BASICOS = {"int": int, "float": float, "bool": bool, "str": str}
BASE = {"int": [-1, 0], "float": [-1.0, 0.0], "str": ["", "a"], "bool": [False, True]}
ALIAS = {"List": "list", "Tuple": "tuple", "Dict": "dict", "Optional": "Optional"}
MAX_TUPLA = 12


CONTENEDORES_SIN_PARAMETROS = ("list", "tuple", "dict", "List", "Tuple", "Dict")


class TipoInvalido(Exception):
    pass


def partir(texto, separador):
    partes, profundidad, inicio = [], 0, 0
    for i, c in enumerate(texto):
        if c == "[":
            profundidad += 1
        elif c == "]":
            profundidad -= 1
        elif c == separador and profundidad == 0:
            partes.append(texto[inicio:i])
            inicio = i + 1
    partes.append(texto[inicio:])
    return partes


def opcional(arbol):
    return arbol if arbol[0] == "opt" else ("opt", arbol)


def parsear(texto):
    texto = texto.strip()
    if not texto:
        raise TipoInvalido
    union = partir(texto, "|")
    if len(union) > 1:
        sin_none = [p for p in union if p != "None"]
        if len(sin_none) != 1 or len(sin_none) == len(union):
            raise TipoInvalido
        return opcional(parsear(sin_none[0]))
    if texto == "None":
        return ("none",)
    if texto in BASICOS:
        return (texto,)
    base = texto[len("typing."):] if texto.startswith("typing.") else texto
    if "[" not in base or not base.endswith("]"):
        raise TipoInvalido
    nombre, interior = base[: base.index("[")], base[base.index("[") + 1 : -1]
    nombre = ALIAS.get(nombre, nombre)
    partes = partir(interior, ",")
    if nombre == "Optional" and len(partes) == 1:
        return opcional(parsear(partes[0]))
    if nombre == "list" and len(partes) == 1:
        return ("list", parsear(partes[0]))
    if nombre == "dict" and len(partes) == 2:
        clave = parsear(partes[0])
        if clave[0] in ("list", "dict"):
            raise TipoInvalido
        return ("dict", clave, parsear(partes[1]))
    if nombre == "tuple":
        if len(partes) == 2 and partes[1] == "...":
            return ("tuplav", parsear(partes[0]))
        if partes and partes[-1] != "" and "..." not in partes:
            return ("tuple", tuple(parsear(p) for p in partes))
    raise TipoInvalido


def texto_de_tipo(arbol):
    cabeza = arbol[0]
    if cabeza in BASICOS:
        return cabeza
    if cabeza == "none":
        return "None"
    if cabeza == "opt":
        return f"{texto_de_tipo(arbol[1])}|None"
    if cabeza == "list":
        return f"list[{texto_de_tipo(arbol[1])}]"
    if cabeza == "dict":
        return f"dict[{texto_de_tipo(arbol[1])},{texto_de_tipo(arbol[2])}]"
    if cabeza == "tuplav":
        return f"tuple[{texto_de_tipo(arbol[1])},...]"
    return f"tuple[{','.join(texto_de_tipo(t) for t in arbol[1])}]"


def nombre_de_tipo(valor):
    for nombre in ("bool", "int", "float", "str"):
        if type(valor) is BASICOS[nombre]:
            return nombre
    return None


def tipo_de_valor(valor):
    if valor is None:
        return "None"
    if isinstance(valor, list):
        base = tipo_de_valor(valor[0]) if valor else None
        return f"list[{base}]" if base else None
    if isinstance(valor, tuple):
        base = tipo_de_valor(valor[0]) if valor else None
        return f"tuple[{base},...]" if base else None
    if isinstance(valor, dict):
        if not valor:
            return None
        clave, contenido = next(iter(valor.items()))
        k, v = tipo_de_valor(clave), tipo_de_valor(contenido)
        return f"dict[{k},{v}]" if k and v else None
    return nombre_de_tipo(valor)


def tipos(funcion: Funcion) -> dict[str, str]:
    if any(p.tipo in ("*", "**") for p in funcion.parametros):
        raise NoSoportada("usa *args o **kwargs")
    resultado = {}
    for p in funcion.parametros:
        if p.tipo is not None:
            try:
                resultado[p.nombre] = texto_de_tipo(parsear(p.tipo))
            except TipoInvalido:
                if p.tipo.strip().removeprefix("typing.") in CONTENEDORES_SIN_PARAMETROS:
                    raise NoSoportada(
                        f"parámetro '{p.nombre}': falta indicar el tipo de los elementos de "
                        f"'{p.tipo}' (por ejemplo list[int] o dict[str, int])"
                    ) from None
                raise NoSoportada(
                    f"parámetro '{p.nombre}': el tipo '{p.tipo}' es una clase u objeto; "
                    "solo se soportan int, float, bool, str, None y list, tuple o dict de esos tipos"
                ) from None
            continue
        tipo, es_none = None, False
        if p.por_defecto is not None:
            try:
                valor = ast.literal_eval(p.por_defecto)
            except (ValueError, SyntaxError):
                valor = None
            es_none = valor is None and p.por_defecto.strip() == "None"
            if not es_none:
                tipo = tipo_de_valor(valor)
        if tipo is None:
            for c in funcion.condiciones:
                if c.parametro == p.nombre and c.literal is not None:
                    tipo = nombre_de_tipo(c.literal)
                    if tipo:
                        break
            if tipo is not None and es_none:
                tipo = f"{tipo}|None"
        if tipo is None:
            if es_none:
                raise NoSoportada(f"no se pudo deducir el tipo de '{p.nombre}' (su valor por defecto es None)")
            raise NoSoportada(f"no se pudo deducir el tipo de '{p.nombre}'")
        resultado[p.nombre] = tipo
    return resultado


def literales(funcion, nombre, clases):
    propios = [c for c in funcion.condiciones if c.parametro == nombre]
    fuente = propios or [c for c in funcion.condiciones if c.parametro is None]
    return [
        c.literal
        for c in fuente
        if c.literal is not None
        and not isinstance(c.literal, bool)
        and isinstance(c.literal, clases)
    ]


def distintos(valores_):
    resultado = []
    for v in valores_:
        if not any(v == r and type(v) is type(r) for r in resultado):
            resultado.append(v)
    return resultado


def muestra(combinaciones, tope):
    if len(combinaciones) <= tope:
        return combinaciones
    return [combinaciones[round(i * (len(combinaciones) - 1) / (tope - 1))] for i in range(tope)]


def valores_de(funcion, nombre, arbol):
    cabeza = arbol[0]
    if cabeza == "bool":
        return [False, True]
    if cabeza == "int":
        conjunto = {-1, 0, 1}
        for c in literales(funcion, nombre, (int, float)):
            c = int(c)
            conjunto |= {c - 1, c, c + 1}
        return sorted(conjunto)
    if cabeza == "float":
        conjunto = {-1.0, 0.0, 1.0}
        for c in literales(funcion, nombre, (int, float)):
            c = float(c)
            conjunto |= {round(c - 0.01, 10), round(c, 10), round(c + 0.01, 10)}
        return sorted(conjunto)
    if cabeza == "str":
        return sorted({"", "a"} | set(literales(funcion, nombre, str)))
    if cabeza == "none":
        return [None]
    if cabeza == "opt":
        return valores_de(funcion, nombre, arbol[1]) + [None]
    if cabeza == "list":
        if arbol[1][0] in BASE:
            a, b = BASE[arbol[1][0]]
        else:
            a, b = elegir_dos(valores_de(funcion, nombre, arbol[1]))
        return [[], [a], [a, b], [b, a]]
    if cabeza == "tuplav":
        a, b = elegir_dos(valores_de(funcion, nombre, arbol[1]))
        return [(), (a,), (a, b), (b, a)]
    if cabeza == "tuple":
        todas = list(itertools.product(*(valores_de(funcion, nombre, t) for t in arbol[1])))
        return muestra(todas, MAX_TUPLA)
    claves = distintos(valores_de(funcion, nombre, arbol[1]))
    contenidos = valores_de(funcion, nombre, arbol[2])
    k1, k2 = claves[0], claves[1] if len(claves) > 1 else None
    v1, v2 = contenidos[0], contenidos[1] if len(contenidos) > 1 else contenidos[0]
    resultado = [{}, {k1: v1}]
    if len(claves) > 1:
        resultado.append({k1: v1, k2: v2})
    resultado.append({k1: v2})
    return resultado


def elegir_dos(vals):
    return vals[0], vals[1] if len(vals) > 1 else vals[0]


def valores(funcion, nombre, tipo):
    return valores_de(funcion, nombre, parsear(tipo))


def listas_de(funcion):
    return [valores(funcion, n, t) for n, t in tipos(funcion).items()]


def candidatos(funcion: Funcion, tope: int = 200) -> list[tuple]:
    if funcion.no_soportada:
        raise NoSoportada(funcion.no_soportada)
    previas = []
    constructor = funcion.constructor
    if funcion.tipo == "metodo" and constructor is not None:
        try:
            if constructor.no_soportada:
                raise NoSoportada(constructor.no_soportada)
            previas = listas_de(constructor)
        except NoSoportada as e:
            raise NoSoportada(f"constructor de {funcion.clase}: {e}") from None
    listas = previas + listas_de(funcion)
    total = math.prod(len(l) for l in listas)
    if total <= tope:
        return list(itertools.product(*listas))
    resultado = []
    for i in sorted(random.Random(0).sample(range(total), tope)):
        combinacion = []
        for l in reversed(listas):
            i, resto = divmod(i, len(l))
            combinacion.append(l[resto])
        resultado.append(tuple(reversed(combinacion)))
    return resultado
