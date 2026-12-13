import builtins
import json
from pathlib import Path

from mutante.candidatos import candidatos
from mutante.ejecutor import copia_temporal, correr_pytest, ejecutar_funcion
from mutante.modelo import Alerta, Caso, NoSoportada
from mutante.oraculo import comparar, iguales, mata, vincular

RESERVADOS = ("esperado", "estado", "objeto", "pytest")
RAZON_XFAIL = "no cumple la especificación"


def _numero(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _mata(original, mutado):
    if mutado["tiempo_agotado"] or mutado["excepcion"] != original["excepcion"]:
        return True
    if mutado["excepcion"] is not None:
        return False
    if original["estado"] is not None and mutado["estado"] is not None and not iguales(original["estado"], mutado["estado"]):
        return True
    if original["comparable"] and mutado["comparable"]:
        return not iguales(original["salida"], mutado["salida"])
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
    if isinstance(x, dict):
        return "{" + ", ".join(f"{_rep(k)}: {_rep(v)}" for k, v in x.items()) + "}"
    return repr(x)


def _hijos(x):
    if isinstance(x, dict):
        return list(x.values())
    return list(x) if isinstance(x, (list, tuple)) else []


def _con_flotantes(x):
    return isinstance(x, float) or any(_con_flotantes(y) for y in _hijos(x))


def _anidado(x):
    return any(isinstance(y, (list, tuple, dict)) or _anidado(y) for y in _hijos(x))


def _aproximar(valores):
    return any(_con_flotantes(v) for v in valores) and not any(_anidado(v) for v in valores)


def _llamada(f, entrada, n_init):
    if f.tipo == "metodo":
        previos = ", ".join(repr(x) for x in entrada[:n_init])
        return f"{f.clase}({previos}).{f.nombre.split('.', 1)[1]}({', '.join(repr(x) for x in entrada[n_init:])})"
    return f"{f.nombre}({', '.join(repr(x) for x in entrada)})"


def _propias(f):
    extra = f.constructor.excepciones_propias if f.tipo == "metodo" and f.constructor is not None else []
    return list(f.excepciones_propias) + list(extra)


def _n_init(f):
    return len(f.constructor.parametros) if f.tipo == "metodo" and f.constructor is not None else 0


def _nombre_prueba(f):
    return "test_" + f.nombre.replace(".", "_").replace("__", "")


def _columnas(f, reservados):
    propios = [p.nombre for p in f.parametros]
    previos = [p.nombre for p in f.constructor.parametros] if f.tipo == "metodo" and f.constructor is not None else []
    previos = [n + "_init" if n in propios else n for n in previos]
    return [n + "_" if n in reservados else n for n in previos + propios]


def _fila(valores, caso):
    if caso.incumple:
        return f"    pytest.param({', '.join(valores)}, marks=pytest.mark.xfail(strict=True, reason=\"{RAZON_XFAIL}\")),"
    if len(valores) == 1:
        return f"    {valores[0]},"
    return f"    ({', '.join(valores)}),"


def _bloque(f, nombre, casos, excepcion, reservados):
    columnas = _columnas(f, reservados)
    n_init = _n_init(f)
    con_salida = not excepcion and f.tipo != "constructor"
    con_estado = not excepcion and f.tipo in ("metodo", "constructor") and any(c.estado for c in casos)
    extras = ["esperado"] * con_salida + ["estado"] * con_estado
    filas = [list(c.entrada) + ([c.salida] if con_salida else []) + ([c.estado or {}] if con_estado else []) for c in casos]
    aprox = con_salida and _aproximar([c.salida for c in casos])
    aprox_estado = con_estado and _aproximar([c.estado or {} for c in casos])
    en_linea = not columnas and (bool(excepcion) or len(casos) == 1)
    esperado = "esperado"
    previas = []
    if en_linea and con_salida:
        esperado = _rep(casos[0].salida)
    if en_linea and con_estado:
        previas.append(f"estado = {_rep(casos[0].estado or {})}")
    if aprox:
        esperado = f"pytest.approx({esperado})"
    estado = "pytest.approx(estado)" if aprox_estado else "estado"
    if f.tipo == "metodo":
        construccion = f"objeto = {f.clase}({', '.join(columnas[:n_init])})"
        llamada = f"objeto.{f.nombre.split('.', 1)[1]}({', '.join(columnas[n_init:])})"
    elif f.tipo == "constructor":
        construccion = f"objeto = {f.clase}({', '.join(columnas)})"
        llamada = None
    else:
        construccion = None
        llamada = f"{f.nombre}({', '.join(columnas)})"
    if excepcion and f.tipo == "constructor":
        construccion = construccion.removeprefix("objeto = ")
    pasos = [construccion] if construccion else []
    if llamada:
        pasos.append(llamada)
    if excepcion:
        cuerpo = [f"with pytest.raises({excepcion}):"] + [f"    {p}" for p in pasos]
    else:
        cuerpo = list(previas)
        if construccion:
            cuerpo.append(construccion)
        if con_salida:
            cuerpo.append(f"assert {llamada} == {esperado}")
        if con_estado:
            cuerpo.append(f"assert {{k: getattr(objeto, k) for k in estado}} == {estado}")
    texto = "\n".join(f"    {l}" for l in cuerpo) + "\n"
    if en_linea:
        marca = ""
        if casos[0].incumple:
            marca = f'@pytest.mark.xfail(strict=True, reason="{RAZON_XFAIL}")\n'
        return f"{marca}def {nombre}():\n{texto}"
    todas = columnas + extras
    return (f'@pytest.mark.parametrize("{", ".join(todas)}", [\n'
            + "\n".join(_fila([_rep(x) for x in fila], c) for fila, c in zip(filas, casos))
            + f"\n])\ndef {nombre}({', '.join(todas)}):\n{texto}")


def _grupos(funciones, casos):
    grupos = {}
    for f in funciones:
        propios = [c for c in casos if c.modulo == f.modulo and c.funcion == f.nombre]
        normales = [c for c in propios if c.excepcion is None]
        if normales:
            grupos[_nombre_prueba(f)] = (f, None, normales)
        for exc in dict.fromkeys(c.excepcion for c in propios if c.excepcion):
            grupos[f"{_nombre_prueba(f)}_{exc.lower()}"] = (f, exc, [c for c in propios if c.excepcion == exc])
    return grupos


def _texto(modulo, grupos):
    importados = set()
    for f, exc, _ in grupos.values():
        importados.add(f.clase if f.tipo in ("metodo", "constructor", "estatico", "de_clase") else f.nombre)
        if exc and not hasattr(builtins, exc):
            importados.add(exc)
    reservados = set(RESERVADOS) | importados
    bloques = [_bloque(f, nombre, casos, exc, reservados) for nombre, (f, exc, casos) in grupos.items()]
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


def _alerta_excepcion(f, entrada, r, n_init):
    llamada = _llamada(f, entrada, n_init)
    if r["tiempo_agotado"]:
        return "TiempoAgotado", f"{llamada} no terminó a tiempo."
    if r["excepcion"] and r["excepcion"] not in _propias(f):
        exc = r["excepcion"]
        return exc, f"{llamada} lanza {exc} y la función no la lanza a propósito. Puede ser un error del programa."
    return None


def generar(raiz, funciones, mutantes, tiempo=2.0, al_avanzar=None, specs=None):
    raiz = Path(raiz)
    specs = specs if specs is not None else []
    enlaces = vincular(specs, funciones)
    for viejo in (raiz / "tests").glob("test_mutante_*.py"):
        viejo.unlink()
    no_soportadas = {}
    plan = []
    for f in funciones:
        try:
            cands = candidatos(f)
        except NoSoportada as e:
            no_soportadas[f"{f.modulo}.{f.nombre}"] = str(e)
            cands = []
        propias = [i for i, (g, _) in enlaces.items() if g is f]
        if f.tipo == "anidada" or not (cands or propias):
            continue
        propios = [m for m in mutantes if m.modulo == f.modulo and (m.funcion == f.nombre or m.funcion.startswith(f.nombre + "."))]
        vivos = [m for m in propios if m.antes in ("sobrevive", None)]
        plan.append((f, cands, propias, propios if propias else vivos, vivos))
    total = sum(1 + len(o) for _, _, _, o, _ in plan)
    hecho = [0]

    def avanzar():
        hecho[0] += 1
        if al_avanzar:
            al_avanzar(hecho[0], total)

    casos, alertas = [], []
    for f, cands, propias, objetivo, vivos in plan:
        n_init = _n_init(f)
        usados = 0
        entradas_spec = [enlaces[i][1] for i in propias]
        todas = cands + entradas_spec
        orig = ejecutar_funcion(raiz, f.modulo, f.nombre, todas, tiempo=tiempo, tipo=f.tipo, n_init=n_init)
        avanzar()
        usados += 1
        orig_cands, orig_specs = orig[:len(cands)], orig[len(cands):]
        vistas = set()
        for entrada, r in zip(cands, orig_cands):
            alerta = _alerta_excepcion(f, entrada, r, n_init)
            if alerta and alerta[0] not in vistas:
                vistas.add(alerta[0])
                alertas.append(Alerta(f.modulo, f.nombre, entrada, *alerta))
        for i, r in zip(propias, orig_specs):
            s = specs[i]
            s.mata = []
            s.cumple, s.obtenido = comparar(s, r)
            if not s.cumple:
                alertas.append(Alerta(
                    f.modulo, f.nombre, enlaces[i][1], "NoCumpleEspecificacion",
                    f"El código no cumple la especificación (mutante_specs.py, línea {s.linea}): "
                    f"esperado {_rep(s.esperado)}, obtuvo {s.obtenido}."))
        cumplen = [(i, r) for i, r in zip(propias, orig_specs) if specs[i].cumple]
        todas_cumplen = len(cumplen) == len(propias)
        validas = [i for i, r in enumerate(orig_cands)
                   if not r["tiempo_agotado"] and (r["comparable"] or r["excepcion"] in _propias(f))]
        if not todas_cumplen:
            validas = []
        matan = {i: set() for i in validas}
        if cumplen or validas:
            for m in objetivo:
                entradas = [cands[i] for i in validas] + [enlaces[i][1] for i, _ in cumplen]
                r = ejecutar_funcion(raiz, f.modulo, f.nombre, entradas, reemplazos={m.archivo: m.codigo},
                                     tiempo=tiempo, tipo=f.tipo, n_init=n_init)
                avanzar()
                usados += 1
                for i, res in zip(validas, r[:len(validas)]):
                    if _mata(orig_cands[i], res):
                        matan[i].add(m.id)
                for (i, _), res in zip(cumplen, r[len(validas):]):
                    if mata(specs[i], res):
                        specs[i].mata.append(m.id)
        for _ in range(1 + len(objetivo) - usados):
            avanzar()
        casos_f = []
        for i, r in zip(propias, orig_specs):
            s = specs[i]
            incumple = None if s.cumple else f"no cumple la especificación: obtuvo {s.obtenido}"
            casos_f.append(Caso(f.modulo, f.nombre, enlaces[i][1], s.esperado, None,
                                f"especificación (mutante_specs.py, línea {s.linea})", list(s.mata), s.estado, i, incumple))
        casos.extend(casos_f)
        if not vivos:
            continue
        if not todas_cumplen:
            for m in vivos:
                m.posible_equivalente = False
            continue
        matados = {m_id for i in propias for m_id in specs[i].mata}
        pendientes = {m.id for m in vivos} - matados
        elegidas = []
        while True:
            mejor = max(validas, key=lambda i: (len(matan[i] & pendientes), -i), default=None)
            if mejor is None or not matan[mejor] & pendientes:
                break
            elegidas.append(mejor)
            pendientes -= matan[mejor]
        for m in vivos:
            m.posible_equivalente = bool(cands) and m.id in pendientes
        nuevos = []
        cubiertas = set()
        for _, r in cumplen:
            cubiertas |= set(r["lineas"])
        for i in elegidas:
            cubiertas |= set(orig_cands[i]["lineas"])
        asignados = set()
        for i in elegidas:
            propios_ids = sorted(matan[i] - asignados - matados)
            asignados |= matan[i]
            nuevos.append((i, _razon(f, cands[i][n_init:]), propios_ids))
        for i in validas:
            if i in elegidas:
                continue
            extra = set(orig_cands[i]["lineas"]) - cubiertas
            if extra:
                cubiertas |= extra
                nuevos.append((i, f"cubre la línea {min(extra)}", []))
        for i, razon, ids in sorted(nuevos):
            r = orig_cands[i]
            estado = r["estado"] if f.tipo in ("metodo", "constructor") else None
            casos.append(Caso(f.modulo, f.nombre, cands[i], r["salida"], r["excepcion"], razon, ids, estado))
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
