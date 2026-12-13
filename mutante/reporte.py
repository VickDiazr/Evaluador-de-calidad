from datetime import datetime
from html import escape
from pathlib import Path

from mutante.modelo import FAMILIAS, HUECOS, calor, estado_final, fin_de, hueco, puntaje, puntos

ESTADOS = {
    "detectado": "detectado", "sobrevive": "sobrevivió",
    "tiempo": "tiempo agotado", None: "sin medir",
}
CALORES = {
    "sobrevive": "sobrevive",
    "equivalente": "posible equivalente",
    "detectado": "detectado",
}

CSS = """
*{box-sizing:border-box}
body{margin:0;background:#f3f5f8;color:#1d2330;font:14px/1.5 -apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
header{background:#236a97;color:#fff;padding:20px 40px}
header h1{margin:0;font-size:22px;font-weight:600}
header p{margin:2px 0 0;opacity:.85;font-size:13px}
main{max-width:1180px;margin:0 auto;padding:24px 40px 48px}
section{background:#fff;border:1px solid #dde2ea;border-radius:4px;padding:20px 24px;margin-bottom:20px}
h2{margin:0 0 14px;font-size:16px;font-weight:600;color:#236a97}
.puntaje{display:flex;gap:32px;align-items:center;flex-wrap:wrap}
.cifra{font-size:46px;font-weight:700;line-height:1}
.cifra small{display:block;font-size:12px;font-weight:400;color:#6b7686;margin-top:6px}
.flecha{font-size:34px;color:#9aa4b2}
.datos{color:#4b5565;font-size:13px}
.ok{color:#1c8a3d}.medio{color:#b58105}.mal{color:#c62f2f}.na{color:#8a94a3}
table{border-collapse:collapse;width:100%}
th{text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:#6b7686;border-bottom:2px solid #dde2ea;padding:6px 10px}
td{padding:7px 10px;border-bottom:1px solid #edf0f4;vertical-align:top}
tr:last-child td{border-bottom:0}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
code,pre{font-family:"JetBrains Mono","DejaVu Sans Mono",Consolas,monospace;font-size:12.5px}
.vacio{color:#8a94a3;font-style:italic}
.etiqueta{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;background:#edf0f4;color:#4b5565}
.etiqueta.mal{background:#fbe3e3;color:#a32323}.etiqueta.medio{background:#fbf0d0;color:#8a6205}.etiqueta.ok{background:#dcf1e2;color:#16702f}
.leyenda{display:flex;gap:18px;font-size:12.5px;color:#4b5565;margin-bottom:14px;flex-wrap:wrap}
.muestra{display:inline-block;width:14px;height:14px;border-radius:2px;vertical-align:-2px;margin-right:6px}
.funcion{margin-bottom:18px}
.funcion h3{margin:0 0 6px;font-size:13.5px;font-weight:600}
pre.codigo{margin:0;padding:10px 0;background:#f8f9fb;border:1px solid #e3e7ee;border-radius:3px;overflow-x:auto;line-height:1.55}
.l{display:block;padding:0 14px 0 0;white-space:pre}
.n{display:inline-block;width:46px;padding-right:12px;text-align:right;color:#9aa4b2;user-select:none}
.c-sobrevive{background:#f6c5c5;border-bottom:2px solid #c62f2f}
.c-detectado{background:#c9ecd4;border-bottom:2px solid #1c8a3d}
.c-equivalente{background:#f7e3a3;border-bottom:2px solid #b58105}
.m-sobrevive{background:#f6c5c5}.m-detectado{background:#c9ecd4}.m-equivalente{background:#f7e3a3}
footer{text-align:center;color:#8a94a3;font-size:12px;padding-bottom:30px}
"""


def pct(mutantes, momento):
    hechos, total = puntaje(mutantes, momento)
    return None if total == 0 else round(100 * hechos / total)


def txt_pct(valor):
    return "—" if valor is None else f"{valor} %"


def clase_pct(valor):
    return "na" if valor is None else "ok" if valor >= 80 else "medio" if valor >= 50 else "mal"


def estado_spec(s):
    if s.error:
        return "!"
    if s.cumple is None:
        return "·"
    return "✓" if s.cumple else "✗"


def llamada_spec(s):
    return f"{s.funcion}({', '.join(repr(x) for x in s.args)}) → {s.esperado!r}"


def resultado_spec(s):
    if s.error:
        return f"error: {s.error}"
    if s.cumple is None:
        return "sin medir"
    if s.cumple:
        return "cumple"
    return f"no cumple: esperado {s.esperado!r}, obtuvo {s.obtenido}"


def de_funcion(r, f):
    return [m for m in r.mutantes if m.modulo == f.modulo and m.funcion == f.nombre]


def de_spec(r, f):
    return [s for s in r.specs if s.funcion == f"{f.modulo}.{f.nombre}"]


def puntos_de(f, mutantes):
    cercanos = [m for m in mutantes if m.archivo == f.archivo and f.linea_inicio <= m.linea <= f.linea_fin]
    rangos = []
    for (archivo, linea, columna, original), grupo in puntos(cercanos).items():
        fin_linea, fin_columna = fin_de(grupo[0])
        rangos.append((
            linea - f.linea_inicio + 1, columna - 1,
            fin_linea - f.linea_inicio + 1, fin_columna - 1,
            calor(grupo), grupo,
        ))
    return rangos


def tooltip(grupo):
    return "\n".join(
        f"#{m.id} {m.original} → {m.reemplazo}: {ESTADOS[estado_final(m)]}" for m in grupo
    )


def esc(x):
    return escape(str(x), quote=True)


def celda(valor, clase=""):
    return f'<td class="{clase}">{valor}</td>' if clase else f"<td>{valor}</td>"


def tabla(columnas, filas, numericas=()):
    cab = "".join(
        f'<th class="num">{esc(c)}</th>' if i in numericas else f"<th>{esc(c)}</th>"
        for i, c in enumerate(columnas)
    )
    cuerpo = "".join(
        "<tr>" + "".join(
            f'<td class="num">{c}</td>' if i in numericas else f"<td>{c}</td>"
            for i, c in enumerate(fila)
        ) + "</tr>"
        for fila in filas
    )
    return f"<table><thead><tr>{cab}</tr></thead><tbody>{cuerpo}</tbody></table>"


def porcentaje_html(valor):
    return f'<span class="{clase_pct(valor)}">{esc(txt_pct(valor))}</span>'


def seccion(identificador, titulo, contenido):
    return f'<section id="{identificador}"><h2>{esc(titulo)}</h2>{contenido}</section>'


def vacio(texto):
    return f'<p class="vacio">{esc(texto)}</p>'


def html_puntaje(r):
    pa, pd = pct(r.mutantes, "antes"), pct(r.mutantes, "despues")
    a, d = puntaje(r.mutantes, "antes"), puntaje(r.mutantes, "despues")

    def cifra(valor, rotulo):
        return f'<div class="cifra {clase_pct(valor)}">{esc(txt_pct(valor))}<small>{esc(rotulo)}</small></div>'

    return (
        '<div class="puntaje">'
        + cifra(pa, "antes de generar pruebas")
        + '<div class="flecha">→</div>'
        + cifra(pd, "después de generar pruebas")
        + '<div class="datos">'
        f"Detectados: antes {a[0]}/{a[1]} · después {d[0]}/{d[1]}<br>"
        f"Mutantes: {len(r.mutantes)}<br>"
        f"Pruebas: antes {r.pruebas_antes} · después {r.pruebas_despues}"
        "</div></div>"
    )


def html_funciones(r):
    filas = []
    for f in r.funciones:
        muts = de_funcion(r, f)
        motivo = f.no_soportada or r.no_soportadas.get(f"{f.modulo}.{f.nombre}")
        filas.append([
            f"<code>{esc(f.nombre)}</code>", str(len(muts)),
            porcentaje_html(pct(muts, "antes")), porcentaje_html(pct(muts, "despues")),
            str(sum(c.modulo == f.modulo and c.funcion == f.nombre for c in r.casos)),
            str(sum(a.modulo == f.modulo and a.funcion == f.nombre for a in r.alertas)),
            esc(motivo) if motivo else "",
        ])
    if not filas:
        return vacio("No se encontraron funciones.")
    return tabla(
        ["Función", "Mutantes", "Antes", "Después", "Pruebas nuevas", "Alertas", "No soportada"],
        filas, numericas=(1, 2, 3, 4, 5),
    )


def html_familias(r):
    filas = []
    for nombre in FAMILIAS:
        muts = [m for m in r.mutantes if m.familia == nombre]
        if muts:
            filas.append([
                esc(nombre), str(len(muts)),
                porcentaje_html(pct(muts, "antes")), porcentaje_html(pct(muts, "despues")),
            ])
    if not filas:
        return vacio("No hay mutantes.")
    return tabla(["Familia", "Mutantes", "Antes", "Después"], filas, numericas=(1, 2, 3))


def html_sobrevivientes(r):
    vivos = [m for m in r.mutantes if estado_final(m) == "sobrevive"]
    if not vivos:
        return vacio("Ningún mutante sobrevive.")
    filas = []
    for m in vivos:
        h = hueco(m)
        filas.append([
            f"#{m.id}", f"<code>{esc(m.funcion)}</code>", str(m.linea),
            f"<code>{esc(m.original)}</code> → <code>{esc(m.reemplazo)}</code>",
            '<span class="etiqueta medio">posible equivalente</span>' if m.posible_equivalente else "",
            f'<span class="etiqueta mal">{esc(h)}</span> {esc(HUECOS[h])}' if h else "",
        ])
    return tabla(["Id", "Función", "Línea", "Cambio", "Equivalente", "Hueco"], filas, numericas=(0, 2))


def html_alertas(r):
    if not r.alertas:
        return vacio("No hay alertas.")
    filas = [[
        f"<code>{esc(a.funcion)}({esc(', '.join(repr(x) for x in a.entrada))})</code>",
        esc(a.excepcion), esc(a.mensaje),
    ] for a in r.alertas]
    return tabla(["Llamada", "Excepción", "Detalle"], filas)


def html_specs(r):
    filas = []
    for s in r.specs:
        if s.error:
            clase, texto = "medio", "error"
        elif s.cumple is None:
            clase, texto = "na", "sin medir"
        elif s.cumple:
            clase, texto = "ok", "cumple"
        else:
            clase, texto = "mal", "no cumple"
        entrada = ", ".join(repr(x) for x in s.args)
        if s.init:
            entrada = f"init=({', '.join(repr(x) for x in s.init)}) · {entrada}"
        obtenido = esc(s.error) if s.error else esc(s.obtenido) if s.obtenido is not None else ""
        filas.append([
            f"<code>{esc(s.funcion)}</code>", f"<code>{esc(entrada)}</code>",
            f"<code>{esc(repr(s.esperado))}</code>", f"<code>{obtenido}</code>",
            f'<span class="etiqueta {clase}">{texto}</span>',
            ", ".join(f"#{i}" for i in s.mata) or "ninguno",
        ])
    return tabla(["Función", "Entrada", "Esperado", "Obtenido", "Cumple", "Mata"], filas)


def html_codigo(f, rangos):
    lineas = f.codigo.split("\n")
    inicios = [0]
    for linea in lineas[:-1]:
        inicios.append(inicios[-1] + len(linea) + 1)
    cobertura = [[] for _ in f.codigo]
    for i, (l, c, el, ec, _, _) in enumerate(rangos):
        ini = inicios[min(max(l, 1), len(lineas)) - 1] + c
        fin = inicios[min(max(el, 1), len(lineas)) - 1] + ec
        for k in range(max(ini, 0), min(fin, len(cobertura))):
            cobertura[k].append(i)
    salida = []
    for n, linea in enumerate(lineas):
        base = inicios[n]
        trozos = []
        k = 0
        while k < len(linea):
            clave = tuple(cobertura[base + k])
            j = k
            while j < len(linea) and tuple(cobertura[base + j]) == clave:
                j += 1
            texto = esc(linea[k:j])
            if clave:
                interno = min(clave, key=lambda i: (rangos[i][2] - rangos[i][0], rangos[i][3] - rangos[i][1]))
                grupo = [m for i in clave for m in rangos[i][5]]
                clase = rangos[interno][4]
                if clase:
                    texto = f'<span class="c-{clase}" title="{esc(tooltip(grupo))}">{texto}</span>'
            trozos.append(texto)
            k = j
        salida.append(f'<span class="l"><span class="n">{f.linea_inicio + n}</span>{"".join(trozos)}</span>')
    return f'<pre class="codigo">{"".join(salida)}</pre>'


def html_mapa(r):
    leyenda = (
        '<div class="leyenda">'
        '<span><span class="muestra m-sobrevive"></span>sobrevive</span>'
        '<span><span class="muestra m-equivalente"></span>posible equivalente</span>'
        '<span><span class="muestra m-detectado"></span>detectado</span>'
        "<span>sin color: sin medir</span></div>"
    )
    bloques = []
    for f in r.funciones:
        if f.tipo == "anidada":
            continue
        bloques.append(
            f'<div class="funcion"><h3><code>{esc(f.nombre)}</code> · {esc(f.archivo)}, '
            f"líneas {f.linea_inicio}-{f.linea_fin}</h3>{html_codigo(f, puntos_de(f, r.mutantes))}</div>"
        )
    if not bloques:
        return leyenda + vacio("No hay funciones para mostrar.")
    return leyenda + "".join(bloques)


def construir_html(r):
    proyecto = Path(r.proyecto)
    fecha = datetime.now().strftime("%Y-%m-%d %H:%M")
    secciones = [
        seccion("puntaje", "Puntaje de mutación", html_puntaje(r)),
        seccion("funciones", "Por función", html_funciones(r)),
        seccion("familias", "Por familia", html_familias(r)),
        seccion("sobrevivientes", "Mutantes que sobreviven", html_sobrevivientes(r)),
        seccion("alertas", "Alertas", html_alertas(r)),
    ]
    if r.specs:
        secciones.append(seccion("specs", "Especificaciones", html_specs(r)))
    secciones.append(seccion("mapa", "Mapa de calor", html_mapa(r)))
    return (
        '<!DOCTYPE html>\n<html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Mutante · {esc(proyecto.name)}</title><style>{CSS}</style></head><body>"
        f"<header><h1>Mutante · {esc(proyecto.name)}</h1>"
        f"<p>{esc(proyecto.name)} · {esc(fecha)}</p></header>"
        f'<main>{"".join(secciones)}</main>'
        "<footer>Informe generado por Mutante</footer></body></html>\n"
    )


def escribir_reporte(resultado, ruta=None):
    destino = Path(ruta) if ruta else Path(resultado.proyecto) / "reporte.html"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(construir_html(resultado), encoding="utf-8")
    return destino
