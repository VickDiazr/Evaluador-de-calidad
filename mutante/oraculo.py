import ast
import math

_FALTA = object()


def _numero(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def iguales(a, b):
    if _numero(a) and _numero(b):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(iguales(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(iguales(a[k], b[k]) for k in a)
    return a == b


def _por_defecto(parametro):
    if parametro.por_defecto is None:
        return _FALTA
    try:
        return ast.literal_eval(parametro.por_defecto)
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return _FALTA


def _completar(valores, parametros, quien):
    if len(valores) > len(parametros):
        raise ValueError(f"sobran argumentos en {quien}: recibe {len(parametros)} y la especificación da {len(valores)}")
    resultado = list(valores)
    for p in parametros[len(valores):]:
        valor = _por_defecto(p)
        if valor is _FALTA:
            raise ValueError(f"falta el argumento '{p.nombre}' de {quien} y no tiene un valor por defecto literal")
        resultado.append(valor)
    return tuple(resultado)


def _entrada(spec, f):
    if f.tipo == "anidada":
        raise ValueError("es una función anidada: no se puede llamar desde afuera")
    if f.tipo != "metodo" and spec.init:
        raise ValueError("init solo aplica a métodos")
    if f.tipo == "metodo":
        parametros_init = f.constructor.parametros if f.constructor is not None else []
        previos = _completar(tuple(spec.init), parametros_init, f"el constructor de {f.clase}")
        return previos + _completar(tuple(spec.args), f.parametros, f.nombre)
    return _completar(tuple(spec.args), f.parametros, f.nombre)


def vincular(specs, funciones):
    enlaces = {}
    por_nombre = {f"{f.modulo}.{f.nombre}": f for f in funciones}
    for i, s in enumerate(specs):
        if s.error:
            continue
        f = por_nombre.get(s.funcion)
        if f is None:
            s.error = f"no existe la función {s.funcion}"
            continue
        try:
            enlaces[i] = (f, _entrada(s, f))
        except ValueError as e:
            s.error = str(e)
    return enlaces


def comparar(spec, r):
    if r["tiempo_agotado"]:
        return False, "no terminó a tiempo"
    if r["excepcion"]:
        return False, f"lanza {r['excepcion']}"
    if not r["comparable"]:
        return False, f"devolvió {r['repr']}"
    salida = r["salida"]
    cumple = spec.funcion.endswith(".__init__") or iguales(salida, spec.esperado)
    obtenido = repr(salida)
    if spec.estado:
        estado = r.get("estado") or {}
        propio = {k: estado[k] for k in spec.estado if k in estado}
        cumple = cumple and len(propio) == len(spec.estado) and iguales(propio, spec.estado)
        obtenido += f" con estado {propio}"
    return cumple, obtenido


def mata(spec, r):
    return not comparar(spec, r)[0]
