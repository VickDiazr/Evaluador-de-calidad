import builtins
import json
import math
from pathlib import Path

from mutante.candidatos import candidatos
from mutante.ejecutor import copia_temporal, correr_pytest, ejecutar_funcion
from mutante.modelo import Alerta, Caso, NoSoportada


def _numero(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _iguales(a, b):
    if _numero(a) and _numero(b):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_iguales(x, y) for x, y in zip(a, b))
    return a == b


def _mata(original, mutado):
    if mutado["tiempo_agotado"] or mutado["excepcion"] != original["excepcion"]:
        return True
    if mutado["excepcion"] is not None:
        return False
    if original["comparable"] and mutado["comparable"]:
        return not _iguales(original["salida"], mutado["salida"])
    return original["repr"] != mutado["repr"]


def _razon(funcion, entrada):
    nombres = [p.nombre for p in funcion.parametros]
    for c in funcion.condiciones:
        if c.parametro not in nombres or not _numero(c.literal) or isinstance(c.literal, bool):
            continue
        valor = entrada[nombres.index(c.parametro)]
        if not _numero(valor):
            continue
        tolerancia = 1 if isinstance(valor, int) else 0.01 + 1e-9
        if abs(valor - c.literal) <= tolerancia:
            return f"frontera de {c.texto}"
    return "mata un mutante sobreviviente"


def _rep(x):
    if isinstance(x, str):
        return json.dumps(x, ensure_ascii=False)
    if isinstance(x, list):
        return "[" + ", ".join(_rep(y) for y in x) + "]"
    if isinstance(x, tuple):
        return "(" + ", ".join(_rep(y) for y in x) + ("," if len(x) == 1 else "") + ")"
    return repr(x)


def _con_flotantes(x):
    if isinstance(x, float):
        return True
    return isinstance(x, (list, tuple)) and any(_con_flotantes(y) for y in x)


def _bloque(funcion, nombre, casos, excepcion):
    columnas = [p.nombre for p in funcion.parametros]
    llamada = f"{funcion.nombre}({', '.join(columnas)})"
    if excepcion:
        cuerpo = f"    with pytest.raises({excepcion}):\n        {llamada}\n"
        filas = [c.entrada for c in casos]
    else:
        esperado = "esperado_" if "esperado" in columnas else "esperado"
        usa_approx = any(_con_flotantes(c.salida) for c in casos)
        comparacion = f"pytest.approx({esperado})" if usa_approx else esperado
        cuerpo = f"    assert {llamada} == {comparacion}\n"
        filas = [(*c.entrada, c.salida) for c in casos]
        columnas = columnas + [esperado]
    if not funcion.parametros:
        if excepcion:
            return f"def {nombre}():\n{cuerpo}"
        return f"def {nombre}():\n    assert {funcion.nombre}() == {_literal(casos[0].salida, casos)}\n"
    lineas = []
    for fila in filas:
        if len(columnas) == 1:
            lineas.append(f"    {_rep(fila[0])},")
        else:
            lineas.append(f"    ({', '.join(_rep(x) for x in fila)}),")
    return (f'@pytest.mark.parametrize("{", ".join(columnas)}", [\n' + "\n".join(lineas) + "\n])\n"
            f"def {nombre}({', '.join(columnas)}):\n{cuerpo}")


def _literal(salida, casos):
    return f"pytest.approx({_rep(salida)})" if any(_con_flotantes(c.salida) for c in casos) else _rep(salida)


def _grupos(funciones, casos):
    grupos = {}
    for f in funciones:
        propios = [c for c in casos if c.funcion == f.nombre]
        normales = [c for c in propios if c.excepcion is None]
        if normales:
            grupos[f"test_{f.nombre}"] = (f, None, normales)
        for exc in dict.fromkeys(c.excepcion for c in propios if c.excepcion):
            grupos[f"test_{f.nombre}_{exc.lower()}"] = (f, exc, [c for c in propios if c.excepcion == exc])
    return grupos


def _texto(modulo, grupos):
    importados = set()
    for f, exc, _ in grupos.values():
        importados.add(f.nombre)
        if exc and not hasattr(builtins, exc):
            importados.add(exc)
    bloques = [_bloque(f, nombre, casos, exc) for nombre, (f, exc, casos) in grupos.items()]
    cabecera = f"import pytest\n\nfrom {modulo} import {', '.join(sorted(importados))}\n"
    return cabecera + "\n\n" + "\n\n".join(bloques)


def _escribir_validado(raiz, modulo, funciones, casos):
    ruta = Path(raiz) / "tests" / f"test_mutante_{modulo.replace('.', '_')}.py"
    relativa = ruta.relative_to(raiz).as_posix()
    grupos = _grupos(funciones, casos)
    while grupos:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(_texto(modulo, grupos), encoding="utf-8")
        with copia_temporal(raiz) as carpeta:
            estado, ids = correr_pytest(carpeta, 120, [relativa])
        if estado == "pasa":
            return relativa, [c for _, _, cs in grupos.values() for c in cs]
        fallidos = {i.split("::")[1].split("[")[0] for i in ids if "::" in i}
        if estado != "falla" or not (fallidos & set(grupos)):
            grupos = {}
        for n in fallidos:
            grupos.pop(n, None)
    ruta.unlink(missing_ok=True)
    return None, []


def generar(raiz, funciones, mutantes, tiempo=2.0, al_avanzar=None):
    raiz = Path(raiz)
    for viejo in (raiz / "tests").glob("test_mutante_*.py"):
        viejo.unlink()
    no_soportadas = {}
    plan = []
    for f in funciones:
        try:
            cands = candidatos(f)
        except NoSoportada as e:
            no_soportadas[f"{f.modulo}.{f.nombre}"] = str(e)
            continue
        objetivo = [m for m in mutantes if m.modulo == f.modulo and m.funcion == f.nombre and m.antes in ("sobrevive", None)]
        plan.append((f, cands, objetivo))
    total = sum(1 + len(o) for _, _, o in plan)
    hecho = [0]

    def avanzar():
        hecho[0] += 1
        if al_avanzar:
            al_avanzar(hecho[0], total)

    casos, alertas = [], []
    for f, cands, objetivo in plan:
        orig = ejecutar_funcion(raiz, f.modulo, f.nombre, cands, tiempo=tiempo)
        avanzar()
        vistas = set()
        for entrada, r in zip(cands, orig):
            args = ", ".join(repr(x) for x in entrada)
            if r["tiempo_agotado"]:
                exc, mensaje = "TiempoAgotado", f"{f.nombre}({args}) no terminó a tiempo."
            elif r["excepcion"] and r["excepcion"] not in f.excepciones_propias:
                exc = r["excepcion"]
                mensaje = f"{f.nombre}({args}) lanza {exc} y la función no la lanza a propósito. Puede ser un error del programa."
            else:
                continue
            if exc not in vistas:
                vistas.add(exc)
                alertas.append(Alerta(f.modulo, f.nombre, entrada, exc, mensaje))
        validas = [i for i, r in enumerate(orig)
                   if not r["tiempo_agotado"] and (r["comparable"] or r["excepcion"] in f.excepciones_propias)]
        if not objetivo:
            continue
        matan = {i: set() for i in validas}
        for m in objetivo:
            r = ejecutar_funcion(raiz, f.modulo, f.nombre, [cands[i] for i in validas],
                                 reemplazos={m.archivo: m.codigo}, tiempo=tiempo)
            avanzar()
            for i, res in zip(validas, r):
                if _mata(orig[i], res):
                    matan[i].add(m.id)
        pendientes = {m.id for m in objetivo}
        elegidas = []
        while True:
            mejor = max(validas, key=lambda i: (len(matan[i] & pendientes), -i), default=None)
            if mejor is None or not matan[mejor] & pendientes:
                break
            elegidas.append(mejor)
            pendientes -= matan[mejor]
        for m in objetivo:
            m.posible_equivalente = m.id in pendientes
        nuevos = []
        cubiertas = set()
        for i in elegidas:
            cubiertas |= set(orig[i]["lineas"])
        asignados = set()
        for i in elegidas:
            propios = sorted(matan[i] - asignados)
            asignados |= matan[i]
            nuevos.append((i, _razon(f, cands[i]), propios))
        for i in validas:
            if i in elegidas:
                continue
            extra = set(orig[i]["lineas"]) - cubiertas
            if extra:
                cubiertas |= extra
                nuevos.append((i, f"cubre la línea {min(extra)}", []))
        for i, razon, mata in sorted(nuevos):
            casos.append(Caso(f.modulo, f.nombre, cands[i], orig[i]["salida"], orig[i]["excepcion"], razon, mata))
    archivos = []
    por_modulo = {}
    for f in funciones:
        por_modulo.setdefault(f.modulo, []).append(f)
    final = []
    for modulo, fs in por_modulo.items():
        propios = [c for c in casos if c.modulo == modulo]
        if not propios:
            continue
        fs = sorted(fs, key=lambda f: f.linea_inicio)
        ruta, buenos = _escribir_validado(raiz, modulo, fs, propios)
        if ruta:
            archivos.append(ruta)
            final.extend(c for c in propios if any(c is b for b in buenos))
    return final, alertas, archivos, no_soportadas
