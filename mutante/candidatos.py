import ast
import itertools
import math
import random

from mutante.modelo import Funcion, NoSoportada

BASICOS = {"int": int, "float": float, "bool": bool, "str": str}
SOPORTADOS = set(BASICOS) | {f"list[{t}]" for t in BASICOS}
BASE = {"int": [-1, 0], "float": [-1.0, 0.0], "str": ["", "a"], "bool": [False, True]}


def nombre_de_tipo(valor):
    for nombre in ("bool", "int", "float", "str"):
        if type(valor) is BASICOS[nombre]:
            return nombre
    return None


def tipo_de_valor(valor):
    if isinstance(valor, list):
        base = nombre_de_tipo(valor[0]) if valor else None
        return f"list[{base}]" if base else None
    return nombre_de_tipo(valor)


def tipos(funcion: Funcion) -> dict[str, str]:
    if any(p.tipo in ("*", "**") for p in funcion.parametros):
        raise NoSoportada("usa *args o **kwargs")
    resultado = {}
    for p in funcion.parametros:
        if p.tipo is not None:
            if p.tipo not in SOPORTADOS:
                raise NoSoportada(f"tipo no soportado: {p.tipo}")
            resultado[p.nombre] = p.tipo
            continue
        tipo = None
        if p.por_defecto is not None:
            try:
                tipo = tipo_de_valor(ast.literal_eval(p.por_defecto))
            except (ValueError, SyntaxError):
                tipo = None
        if tipo is None:
            for c in funcion.condiciones:
                if c.parametro == p.nombre and c.literal is not None:
                    tipo = nombre_de_tipo(c.literal)
                    if tipo:
                        break
        if tipo is None:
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


def valores(funcion, nombre, tipo):
    if tipo == "bool":
        return [False, True]
    if tipo == "int":
        conjunto = {-1, 0, 1}
        for c in literales(funcion, nombre, (int, float)):
            c = int(c)
            conjunto |= {c - 1, c, c + 1}
        return sorted(conjunto)
    if tipo == "float":
        conjunto = {-1.0, 0.0, 1.0}
        for c in literales(funcion, nombre, (int, float)):
            c = float(c)
            conjunto |= {round(c - 0.01, 10), round(c, 10), round(c + 0.01, 10)}
        return sorted(conjunto)
    if tipo == "str":
        return sorted({"", "a"} | set(literales(funcion, nombre, str)))
    a, b = BASE[tipo[5:-1]]
    return [[], [a], [a, b], [b, a]]


def candidatos(funcion: Funcion, tope: int = 200) -> list[tuple]:
    por_tipo = tipos(funcion)
    listas = [valores(funcion, n, t) for n, t in por_tipo.items()]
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
