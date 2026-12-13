from datetime import datetime
from pathlib import Path

from rich import box
from rich.console import Group
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Label, OptionList, ProgressBar, RichLog, Static
from textual.widgets.option_list import Option

from mutante.modelo import FAMILIAS, HUECOS, estado_final, hueco, puntaje
from mutante.reporte import (
    ESTADOS, escribir_reporte, estado_spec, llamada_spec, puntos_de, resultado_spec,
)

PANELES = ["p1", "p2", "p3", "p4", "p5", "detalle"]
TITULOS = {
    "p1": "\\[1] Funciones",
    "p3": "\\[3] Pruebas generadas",
    "p4": "\\[4] Alertas",
    "p5": "\\[5] Especificaciones",
}
COLORES_CALOR = {"sobrevive": "on #7a1f1f", "detectado": "on #1f5f2f", "equivalente": "on #7a6a10"}
ETIQUETAS_HUECO = {"sin cobertura": "sin cubrir", "sin assert": "sin assert"}
SIN_SPECS = (
    'No hay mutante_specs.py en el proyecto. Escribe spec("modulo.funcion", [args], esperado) '
    "para usar tu propio oráculo."
)
FILTROS = ["Todos", "Sobreviven", "Cambiaron"]
AYUDA = """\
m          medir (antes; después si ya hay pruebas generadas)
g          generar pruebas en los valores frontera
c          ciclo completo: medir, generar y volver a medir
f          filtro de mutantes: Todos, Sobreviven, Cambiaron
tab        siguiente panel
shift+tab  panel anterior
1 a 5      ir al panel de funciones, mutantes, pruebas, alertas o especificaciones
0          ir al detalle
j / k      bajar / subir (también las flechas)
?          abrir o cerrar esta ayuda
r          escribir el reporte HTML en la carpeta del proyecto
q          salir"""


def pct(mutantes, momento):
    hechos, total = puntaje(mutantes, momento)
    return None if total == 0 else round(100 * hechos / total)


def txt_pct(valor):
    return "—" if valor is None else f"{valor} %"


def icono(m):
    if m.posible_equivalente:
        return Text("≈", style="magenta")
    return {
        "detectado": Text("✓", style="green"),
        "tiempo": Text("⏱", style="yellow"),
        "sobrevive": Text("✗", style="red"),
    }.get(estado_final(m), Text("·", style="grey50"))


def llamada(nombre, entrada):
    return f"{nombre}({', '.join(repr(x) for x in entrada)})"


def barra(detectados, total):
    n = round(8 * detectados / total) if total else 0
    return "█" * n + "░" * (8 - n)


def cuenta(mutantes, momento):
    hechos, total = puntaje(mutantes, momento)
    return f"{hechos}/{total}" if total else "—"


def con_barra(mutantes, momento):
    hechos, total = puntaje(mutantes, momento)
    return f"{barra(hechos, total)} {cuenta(mutantes, momento)}"


def color_pct(valor):
    return "grey50" if valor is None else "green" if valor >= 80 else "yellow" if valor >= 50 else "red"


class Ayuda(ModalScreen):
    BINDINGS = [Binding("escape", "app.pop_screen", "Cerrar"), Binding("question_mark", "app.pop_screen", "Cerrar")]
    DEFAULT_CSS = """
    Ayuda { align: center middle; }
    #ayuda { width: 80; height: auto; border: round green; padding: 1 2; background: $surface; }
    """

    def compose(self) -> ComposeResult:
        caja = Static(AYUDA, id="ayuda", markup=False)
        caja.border_title = "Ayuda"
        yield caja


class MutanteApp(App):
    CSS = """
    Screen { layout: vertical; }
    #arriba { height: 1; padding: 0 1; background: $boost; }
    #titulo { width: 1fr; text-style: bold; }
    #puntaje { width: auto; }
    #principal { height: 1fr; }
    #izquierda { width: 38%; }
    #derecha { width: 1fr; }
    OptionList { height: 1fr; border: round grey; border-title-color: grey; background: transparent; }
    OptionList:focus { border: round green; border-title-color: green; }
    #p5 { max-height: 7; }
    #detalle { height: 1fr; border: round grey; border-title-color: grey; padding: 0 1; }
    #detalle:focus { border: round green; border-title-color: green; }
    #registro { height: 12; border: round grey; border-title-color: grey; }
    #tarea { height: 1; display: none; }
    #etiqueta { width: auto; padding: 0 1; }
    ProgressBar { width: 1fr; padding: 0; }
    RichLog { height: 1fr; background: transparent; }
    #pie { height: 1; padding: 0 1; color: grey; background: $boost; }
    """

    BINDINGS = [
        Binding("m", "medir", "medir"),
        Binding("g", "generar", "generar"),
        Binding("c", "ciclo", "ciclo"),
        Binding("f", "filtro", "filtro"),
        Binding("tab", "panel(1)", "panel", priority=True),
        Binding("shift+tab", "panel(-1)", "panel", priority=True),
        Binding("1", "ir('p1')", "funciones"),
        Binding("2", "ir('p2')", "mutantes"),
        Binding("3", "ir('p3')", "pruebas"),
        Binding("4", "ir('p4')", "alertas"),
        Binding("5", "ir('p5')", "specs"),
        Binding("r", "reporte", "reporte"),
        Binding("0", "ir('detalle')", "detalle"),
        Binding("j", "mover(1)", "bajar"),
        Binding("k", "mover(-1)", "subir"),
        Binding("question_mark", "ayuda", "ayuda"),
        Binding("q", "quit", "salir"),
    ]

    def __init__(self, motor):
        super().__init__()
        self.motor = motor
        self.ocupado = False
        self.filtro = 0
        self.fsel = None
        self.filas = {p: [] for p in PANELES}
        self.claves = {p: [] for p in PANELES}
        motor.al_evento = self._evento

    def compose(self) -> ComposeResult:
        with Horizontal(id="arriba"):
            yield Static("", id="titulo")
            yield Static("sin medir", id="puntaje")
        with Horizontal(id="principal"):
            with Vertical(id="izquierda"):
                for p in ("p1", "p2", "p3", "p4", "p5"):
                    yield OptionList(id=p)
            with Vertical(id="derecha"):
                with VerticalScroll(id="detalle"):
                    yield Static("", id="cuerpo")
                with Vertical(id="registro"):
                    with Horizontal(id="tarea"):
                        yield Label("", id="etiqueta")
                        yield ProgressBar(total=1, show_eta=False, id="progreso")
                    yield RichLog(id="log", markup=False, wrap=True)
        yield Static(
            "m medir · g generar · c ciclo · f filtro · r reporte · tab panel · "
            "1-5 ir a panel · 0 detalle · ? ayuda · q salir",
            id="pie",
            markup=False,
        )

    def on_mount(self):
        carpeta = Path(self.motor.resultado.proyecto).name
        self.query_one("#titulo", Static).update(Text(f"Mutante · {carpeta}"))
        for p, t in TITULOS.items():
            self.query_one(f"#{p}").border_title = t
        self.query_one("#detalle").border_title = "\\[0] Detalle"
        self.query_one("#registro").border_title = "Registro"
        self._titulo_mutantes()
        self.query_one("#p1").focus()
        self._refrescar()
        self._lanzar("analizar")

    def _evento(self, tipo, **datos):
        self.call_from_thread(self._manejar, tipo, datos)

    def _manejar(self, tipo, datos):
        log = self.query_one("#log", RichLog)
        if tipo == "log":
            log.write(f"{datetime.now():%H:%M:%S} {datos['texto']}")
        elif tipo == "progreso":
            self.query_one("#progreso", ProgressBar).update(
                total=datos["total"] or 1, progress=datos["hecho"]
            )
            self.query_one("#etiqueta", Label).update(
                f"{datos['etapa']} {datos['hecho']}/{datos['total']}"
            )
        elif tipo == "listo":
            self._refrescar()
        elif tipo == "error":
            log.write(Text(f"{datetime.now():%H:%M:%S} {datos['texto']}", style="red"))
            self.notify(str(datos["texto"]), severity="error")

    def _lanzar(self, nombre, *args):
        if self.ocupado:
            self.notify("Ya hay una tarea en curso")
            return
        self.ocupado = True
        self.query_one("#etiqueta", Label).update("")
        self.query_one("#progreso", ProgressBar).update(total=1, progress=0)
        self.query_one("#tarea").display = True
        self._tarea(nombre, *args)

    @work(thread=True, exclusive=True)
    def _tarea(self, nombre, *args):
        try:
            getattr(self.motor, nombre)(*args)
        except Exception as e:
            self._evento("error", texto=f"{type(e).__name__}: {e}")
        finally:
            self.call_from_thread(self._fin)

    def _fin(self):
        self.ocupado = False
        self.query_one("#tarea").display = False

    def action_medir(self):
        generado = self.motor.resultado.archivos_generados
        self._lanzar("medir", "despues" if generado else "antes")

    def action_generar(self):
        self._lanzar("generar")

    def action_ciclo(self):
        self._lanzar("ciclo")

    def action_reporte(self):
        if self.ocupado:
            self.notify("Hay una tarea en curso; espera a que termine para escribir el reporte")
            return
        try:
            ruta = escribir_reporte(self.motor.resultado)
        except OSError as e:
            self.query_one("#log", RichLog).write(Text(f"No se pudo escribir el reporte: {e}", style="red"))
            return
        self.query_one("#log", RichLog).write(f"{datetime.now():%H:%M:%S} Reporte escrito: {ruta}")

    def action_filtro(self):
        self.filtro = (self.filtro + 1) % len(FILTROS)
        self._llenar_derivados()
        self._mostrar()

    def action_panel(self, paso):
        if len(self.screen_stack) > 1:
            return
        actual = self.focused.id if self.focused and self.focused.id in PANELES else "p1"
        self.action_ir(PANELES[(PANELES.index(actual) + paso) % len(PANELES)])

    def action_ir(self, panel):
        if len(self.screen_stack) == 1:
            self.query_one(f"#{panel}").focus()

    def action_mover(self, paso):
        w = self.focused
        if isinstance(w, OptionList):
            w.action_cursor_down() if paso > 0 else w.action_cursor_up()
        elif w is not None and w.id == "detalle":
            w.scroll_down() if paso > 0 else w.scroll_up()

    def action_ayuda(self):
        if len(self.screen_stack) == 1:
            self.push_screen(Ayuda())

    def _refrescar(self):
        r = self.motor.resultado
        antes, despues = puntaje(r.mutantes, "antes"), puntaje(r.mutantes, "despues")
        if antes[1] == 0 and despues[1] == 0:
            derecha = "sin medir"
        else:
            def tramo(nombre, par):
                if par[1] == 0:
                    return f"{nombre} sin medir"
                return f"{nombre} {round(100 * par[0] / par[1])} % ({par[0]}/{par[1]})"
            derecha = f"{tramo('Antes', antes)} → {tramo('Después', despues)}"
        self.query_one("#puntaje", Static).update(Text(derecha))

        filas = [None] + list(r.funciones)
        textos = [Text("Todo el proyecto")]
        ancho = min(24, max([12] + [len(f.nombre) for f in r.funciones])) + 1
        for f in r.funciones:
            muts = [m for m in r.mutantes if m.modulo == f.modulo and m.funcion == f.nombre]
            t = Text(f"{f.nombre:<{ancho}}{txt_pct(pct(muts, 'antes'))} → {txt_pct(pct(muts, 'despues'))}")
            if any(a.modulo == f.modulo and a.funcion == f.nombre for a in r.alertas):
                t.append(" ⚠", style="yellow")
            if f"{f.modulo}.{f.nombre}" in r.no_soportadas:
                t.append(" (no soportada)", style="grey50")
            textos.append(t)
        self._llenar("p1", filas, textos, lambda f: None if f is None else (f.modulo, f.nombre))
        self.fsel = self._actual("p1")
        self._llenar_derivados()
        self._mostrar()

    def _llenar_derivados(self):
        r = self.motor.resultado
        f = self.fsel

        def de_f(x):
            return f is None or (x.modulo == f.modulo and x.funcion == f.nombre)

        muts = [m for m in r.mutantes if de_f(m)]
        if self.filtro == 1:
            muts = [m for m in muts if estado_final(m) == "sobrevive"]
        elif self.filtro == 2:
            muts = [m for m in muts if m.antes == "sobrevive" and m.despues in ("detectado", "tiempo")]
        textos = []
        for m in muts:
            t = Text.assemble(icono(m), f" #{m.id:<3} L{m.linea:<3} {m.original} → {m.reemplazo}")
            if estado_final(m) == "sobrevive" and hueco(m):
                t.append(f"  {ETIQUETAS_HUECO[hueco(m)]}", style="grey62")
            textos.append(t)
        self._llenar("p2", muts, textos, lambda m: m.id)
        self._titulo_mutantes(len(muts))

        casos = [c for c in r.casos if de_f(c)]
        self._llenar("p3", casos, [Text(self._texto_caso(c)) for c in casos],
                     lambda c: (c.funcion, c.entrada))
        specs = [s for s in r.specs if f is None or s.funcion == f"{f.modulo}.{f.nombre}"]
        textos_specs = []
        for s in specs:
            color = {"✓": "green", "✗": "red", "!": "yellow"}.get(estado_spec(s), "grey50")
            textos_specs.append(Text.assemble((estado_spec(s), color), f" {llamada_spec(s)}"))
        self._llenar("p5", specs, textos_specs, lambda s: (s.funcion, s.args, s.init, s.linea))
        alertas = [a for a in r.alertas if de_f(a)]
        self._llenar("p4", alertas, [
            Text.assemble(("⚠ ", "yellow"), f"{llamada(a.funcion, a.entrada)} → {a.excepcion}")
            for a in alertas
        ], lambda a: (a.funcion, a.entrada))

    @staticmethod
    def _texto_caso(c):
        return f"{llamada(c.funcion, c.entrada)} → {c.excepcion or repr(c.salida)}"

    def _titulo_mutantes(self, n=0):
        self.query_one("#p2").border_title = f"\\[2] Mutantes · {FILTROS[self.filtro]} ({n})"

    def _llenar(self, panel, items, textos, clave):
        ol = self.query_one(f"#{panel}", OptionList)
        previa = None
        if ol.highlighted is not None and ol.highlighted < len(self.claves[panel]):
            previa = self.claves[panel][ol.highlighted]
        claves = [clave(i) for i in items]
        self.filas[panel] = items
        self.claves[panel] = claves
        ol.clear_options()
        ol.add_options([Option(t) for t in textos])
        if items:
            ol.highlighted = claves.index(previa) if previa in claves else 0

    def _actual(self, panel):
        ol = self.query_one(f"#{panel}", OptionList)
        if ol.highlighted is None or ol.highlighted >= len(self.filas[panel]):
            return None
        return self.filas[panel][ol.highlighted]

    def on_option_list_option_highlighted(self, event):
        panel = event.option_list.id
        if panel == "p1":
            nuevo = self._actual("p1")
            clave = None if nuevo is None else (nuevo.modulo, nuevo.nombre)
            previa = None if self.fsel is None else (self.fsel.modulo, self.fsel.nombre)
            if clave != previa:
                self.fsel = nuevo
                self._llenar_derivados()
        if event.option_list is self.focused:
            self._mostrar()

    def on_descendant_focus(self, event):
        self._mostrar()

    def _mostrar(self):
        w = self.focused
        if w is not None and w.id == "detalle":
            return
        panel = w.id if w is not None and w.id in ("p1", "p2", "p3", "p4", "p5") else "p1"
        item = self._actual(panel)
        r = self.motor.resultado
        if panel == "p1":
            cuerpo = self._d_resumen() if item is None else self._d_funcion(item)
        elif item is None:
            cuerpo = Text(SIN_SPECS if panel == "p5" and not r.specs else "Sin elementos en este panel.", style="grey50")
        elif panel == "p2":
            cuerpo = self._d_mutante(item)
        elif panel == "p3":
            cuerpo = self._d_caso(item)
        elif panel == "p5":
            cuerpo = self._d_spec(item)
        else:
            cuerpo = self._d_alerta(item)
        self.query_one("#cuerpo", Static).update(cuerpo)
        self.query_one("#detalle").scroll_home(animate=False)

    def _funcion(self, modulo, nombre):
        return next((f for f in self.motor.resultado.funciones if f.modulo == modulo and f.nombre == nombre), None)

    @staticmethod
    def _codigo(codigo, inicio=1, resaltar=None):
        return Syntax(codigo, "python", line_numbers=True, start_line=inicio,
                      highlight_lines=resaltar, background_color="default", word_wrap=True)

    def _mapa(self, f, mutantes):
        sintaxis = self._codigo(f.codigo, f.linea_inicio)
        rangos = sorted(puntos_de(f, mutantes), key=lambda p: (p[2] - p[0], p[3] - p[1]), reverse=True)
        for l, c, el, ec, estado, _ in rangos:
            if estado:
                sintaxis.stylize_range(COLORES_CALOR[estado], (l, c), (el, ec))
        leyenda = Text("\n")
        for estado, nombre in (("sobrevive", "sobrevive"), ("equivalente", "posible equivalente"), ("detectado", "detectado")):
            leyenda.append(" " + nombre + " ", style=COLORES_CALOR[estado])
            leyenda.append("  ")
        return Group(sintaxis, leyenda)

    def _d_resumen(self):
        r = self.motor.resultado
        a, d = puntaje(r.mutantes, "antes"), puntaje(r.mutantes, "despues")
        pa, pd = pct(r.mutantes, "antes"), pct(r.mutantes, "despues")
        grande = Text()
        grande.append("Antes ", style="bold")
        grande.append(txt_pct(pa), style=f"bold {color_pct(pa)}")
        grande.append(" → Después ", style="bold")
        grande.append(txt_pct(pd), style=f"bold {color_pct(pd)}")
        vivos = [m for m in r.mutantes if estado_final(m) == "sobrevive"]
        huecos = f"Sobreviven {len(vivos)}: " + ", ".join(
            f"{sum(hueco(m) == h for m in vivos)} {h}" for h in HUECOS
        )
        partes = [grande, Text(
            f"Detectados: antes {a[0]}/{a[1]} · después {d[0]}/{d[1]} · mutantes {len(r.mutantes)}\n"
            f"Pruebas: antes {r.pruebas_antes} · después {r.pruebas_despues}\n"
            + (huecos + "\n" if vivos else "")
        )]
        fam = Table(title="Por familia", title_justify="left", box=box.SIMPLE_HEAD)
        for c in ("Familia", "Antes", "Después"):
            fam.add_column(c)
        for nombre in FAMILIAS:
            muts = [m for m in r.mutantes if m.familia == nombre]
            if muts:
                fam.add_row(nombre, con_barra(muts, "antes"), con_barra(muts, "despues"))
        partes += [fam, Text("")]
        tab = Table(title="Por función", title_justify="left", box=box.SIMPLE_HEAD)
        for c in ("Función", "Mutantes", "Antes", "Después", "Pruebas nuevas", "Alertas"):
            tab.add_column(c)
        for f in r.funciones:
            muts = [m for m in r.mutantes if m.modulo == f.modulo and m.funcion == f.nombre]
            if muts:
                tab.add_row(
                    f.nombre, str(len(muts)), txt_pct(pct(muts, "antes")), txt_pct(pct(muts, "despues")),
                    str(sum(c.funcion == f.nombre and c.modulo == f.modulo for c in r.casos)),
                    str(sum(x.funcion == f.nombre and x.modulo == f.modulo for x in r.alertas)),
                )
        partes.append(tab)
        if r.no_soportadas:
            partes.append(Text("\nNo soportadas", style="bold"))
            partes += [Text(f"  {k}: {v}") for k, v in r.no_soportadas.items()]
        return Group(*partes)

    def _d_funcion(self, f):
        r = self.motor.resultado
        muts = [m for m in r.mutantes if m.modulo == f.modulo and m.funcion == f.nombre]
        partes = [
            Text(f"{f.modulo}.{f.nombre} · {f.archivo}, líneas {f.linea_inicio}-{f.linea_fin}\n", style="bold"),
            self._mapa(f, r.mutantes),
            Text("\nParámetros", style="bold"),
        ]
        partes += [Text(f"  {p.nombre}: {p.tipo or 'sin tipo'}" + (f" = {p.por_defecto}" if p.por_defecto else ""))
                   for p in f.parametros] or [Text("  ninguno")]
        partes.append(Text("\nCondiciones", style="bold"))
        partes += [Text(f"  L{c.linea}: {c.texto}") for c in f.condiciones] or [Text("  ninguna")]
        partes.append(Text(
            f"\nPuntaje: antes {txt_pct(pct(muts, 'antes'))} ({cuenta(muts, 'antes')}) → "
            f"después {txt_pct(pct(muts, 'despues'))} ({cuenta(muts, 'despues')})"
        ))
        return Group(*partes)

    def _d_mutante(self, m):
        f = self._funcion(m.modulo, m.funcion)
        cabecera = Text(
            f"#{m.id} · {m.archivo}, línea {m.linea} · {m.familia} · "
            f"antes: {ESTADOS[m.antes]} → ahora: {ESTADOS[m.despues]}\n",
            style="bold",
        )
        diff = Text()
        diff.append(f"@@ {m.archivo}:{m.linea} @@\n", style="cyan")
        diff.append(f"- {m.linea_original.rstrip()}\n", style="red")
        diff.append(f"+ {m.linea_mutada.rstrip()}\n", style="green")
        if hueco(m):
            diff.append(f"\nHueco: {HUECOS[hueco(m)]}\n", style="yellow")
        diff.append("\n")
        if m.posible_equivalente:
            quien = Text("Ninguna entrada candidata lo distingue: posible mutante equivalente, revisar a mano.\n",
                         style="magenta")
        else:
            quien = Text(f"Lo detecta: {m.detectado_por or 'nadie'}\n")
        partes = [cabecera, diff, quien]
        if f:
            partes.append(self._codigo(f.codigo, f.linea_inicio, {m.linea}))
        return Group(*partes)

    def _d_caso(self, c):
        r = self.motor.resultado
        salida = f"lanza {c.excepcion}" if c.excepcion else f"devuelve {c.salida!r}"
        info = Text(
            f"{llamada(c.funcion, c.entrada)}\n"
            f"Entrada: {c.entrada!r}\nSalida: {salida}\nRazón: {c.razon}\n"
            f"Mata: {', '.join(f'#{i}' for i in c.mata) or 'ninguno'}\n\n"
        )
        ruta = Path(r.proyecto) / "tests" / f"test_mutante_{c.modulo.replace('.', '_')}.py"
        if ruta.exists():
            archivo = Group(Text(f"{ruta.name}\n", style="bold"), self._codigo(ruta.read_text()))
        else:
            archivo = Text(f"El archivo {ruta.name} todavía no existe.", style="grey50")
        return Group(info, archivo)

    def _d_spec(self, s):
        r = self.motor.resultado
        partes = [Text(f"{estado_spec(s)} {llamada_spec(s)}\n", style="bold")]
        info = [f"Línea en mutante_specs.py: {s.linea}"]
        if s.init:
            info.append(f"Init: {s.init!r}")
        info += [f"Args: {s.args!r}", f"Esperado: {s.esperado!r}"]
        if s.estado is not None:
            info.append(f"Estado esperado: {s.estado!r}")
        partes.append(Text("\n".join(info) + "\n"))
        if s.error:
            partes.append(Text(f"\nError: {s.error}\n", style="yellow"))
        elif s.cumple is None:
            partes.append(Text("\nTodavía sin medir.\n", style="grey50"))
        else:
            partes.append(Text(f"\n{resultado_spec(s)}\n", style="green" if s.cumple else "red"))
        partes.append(Text("\nMutantes que mata", style="bold"))
        porid = {m.id: m for m in r.mutantes}
        matados = [porid[i] for i in s.mata if i in porid]
        partes += [Text(f"  #{m.id} L{m.linea} {m.original} → {m.reemplazo}") for m in matados] or [Text("  ninguno")]
        return Group(*partes)

    def _d_alerta(self, a):
        f = self._funcion(a.modulo, a.funcion)
        partes = [
            Text(f"⚠ {llamada(a.funcion, a.entrada)} → {a.excepcion}\n", style="bold yellow"),
            Text(a.mensaje + "\n"),
        ]
        if f:
            partes.append(self._codigo(f.codigo, f.linea_inicio))
        return Group(*partes)
