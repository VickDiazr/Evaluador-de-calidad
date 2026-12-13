import asyncio
import functools
import io

import pytest
from rich.console import Console
from rich.syntax import Syntax
from textual.widgets import OptionList, Static

from motor_falso import MotorFalso
from mutante.tui import MutanteApp

TAM = (160, 45)


def sync(fn):
    @functools.wraps(fn)
    def envoltura(*a, **k):
        asyncio.run(fn(*a, **k))

    return envoltura


def texto(widget):
    consola = Console(file=io.StringIO(), width=140, force_terminal=False)
    consola.print(widget.content)
    return consola.file.getvalue()


def filas(app, panel):
    ol = app.query_one(f"#{panel}", OptionList)
    return [ol.get_option_at_index(i).prompt.plain for i in range(ol.option_count)]


async def esperar(app, pilot):
    await pilot.pause()
    await app.workers.wait_for_complete()
    await pilot.pause()


async def ciclo(app, pilot):
    await esperar(app, pilot)
    await pilot.press("c")
    await esperar(app, pilot)


@pytest.fixture
def app(tmp_path):
    return MutanteApp(MotorFalso(tmp_path))


@sync
async def test_barra_tras_ciclo(app):
    async with app.run_test(size=TAM) as pilot:
        await ciclo(app, pilot)
        barra = app.query_one("#puntaje", Static).content.plain
        assert "50 %" in barra and "95 %" in barra


@sync
async def test_filtro_sobreviven(app):
    async with app.run_test(size=TAM) as pilot:
        await ciclo(app, pilot)
        await pilot.press("2")
        assert len(filas(app, "p2")) == 22
        await pilot.press("f")
        assert len(filas(app, "p2")) == 1
        assert "#19" in filas(app, "p2")[0]
        assert "Sobreviven (1)" in app.query_one("#p2").border_title
        await pilot.press("f")
        assert len(filas(app, "p2")) == 10


@sync
async def test_detalle_mutante_10(app):
    async with app.run_test(size=TAM) as pilot:
        await ciclo(app, pilot)
        await pilot.press("2")
        for _ in range(9):
            await pilot.press("j")
        await pilot.pause()
        assert "if nota > 3.0:" in texto(app.query_one("#cuerpo", Static))
        cuerpo = texto(app.query_one("#cuerpo", Static))
        assert "test_estado[3.0-aprobado]" in cuerpo
        assert any(l.strip().lstrip("❱❯ ").startswith("4 ") and "if nota >= 3.0:" in l for l in cuerpo.splitlines())
        assert "def promedio" not in cuerpo and "def mejor" not in cuerpo


@sync
async def test_panel_alertas(app):
    async with app.run_test(size=TAM) as pilot:
        await ciclo(app, pilot)
        assert filas(app, "p4") == ["⚠ promedio([]) → ZeroDivisionError"]
        await pilot.press("4")
        await pilot.pause()
        assert "puede ser un error" in texto(app.query_one("#cuerpo", Static)).lower().replace("\n", " ")


@sync
async def test_filtro_por_funcion(app):
    async with app.run_test(size=TAM) as pilot:
        await ciclo(app, pilot)
        await pilot.press("j", "j", "j")
        await pilot.pause()
        assert len(filas(app, "p2")) == 4
        assert filas(app, "p3") == ["mejor(-1.0, -1.0) → -1.0"]


@sync
async def test_caso_muestra_archivo(app):
    async with app.run_test(size=TAM) as pilot:
        await ciclo(app, pilot)
        await pilot.press("3")
        await pilot.pause()
        cuerpo = texto(app.query_one("#cuerpo", Static))
        assert "#4, #5" in cuerpo and "def test_estado" in cuerpo


@sync
async def test_ciclo_doble_no_solapa(app):
    async with app.run_test(size=TAM) as pilot:
        await esperar(app, pilot)
        app.action_ciclo()
        app.action_ciclo()
        await esperar(app, pilot)
        assert app.motor.ciclos_iniciados == 1


@sync
async def test_ayuda(app):
    async with app.run_test(size=TAM) as pilot:
        await pilot.press("question_mark")
        assert len(app.screen_stack) == 2
        await pilot.press("escape")
        assert len(app.screen_stack) == 1


@sync
async def test_resumen_flecha_y_barras(app):
    async with app.run_test(size=TAM) as pilot:
        await ciclo(app, pilot)
        await pilot.press("1")
        await pilot.pause()
        cuerpo = texto(app.query_one("#cuerpo", Static))
        assert "Antes 50 % → Después 95 %" in cuerpo
        assert any("░" in l and "/" in l and "█" in l for l in cuerpo.splitlines())


@sync
async def test_panel_especificaciones(app):
    async with app.run_test(size=TAM) as pilot:
        await ciclo(app, pilot)
        assert filas(app, "p5") == [
            "✓ notas.estado(3.0) → 'aprobado'",
            "✗ notas.promedio([4.0, 5.0]) → 4.0",
            "! notas.mejor(1.0) → 1.0",
        ]
        await pilot.press("5")
        await pilot.pause()
        cuerpo = texto(app.query_one("#cuerpo", Static))
        assert "Línea en mutante_specs.py: 1" in cuerpo and "#10" in cuerpo and "#12" in cuerpo
        await pilot.press("j")
        await pilot.pause()
        assert "no cumple: esperado 4.0, obtuvo 4.5" in texto(app.query_one("#cuerpo", Static))
        await pilot.press("j")
        await pilot.pause()
        assert "el argumento 2 no es un literal" in texto(app.query_one("#cuerpo", Static))


@sync
async def test_specs_filtradas_por_funcion(app):
    async with app.run_test(size=TAM) as pilot:
        await ciclo(app, pilot)
        await pilot.press("j", "j", "j")
        await pilot.pause()
        assert filas(app, "p5") == ["! notas.mejor(1.0) → 1.0"]


@sync
async def test_sin_specs(app):
    async with app.run_test(size=TAM) as pilot:
        await esperar(app, pilot)
        app.motor.resultado.specs = []
        app._refrescar()
        await pilot.press("5")
        await pilot.pause()
        assert "No hay mutante_specs.py" in texto(app.query_one("#cuerpo", Static))


@sync
async def test_tecla_reporte(app, tmp_path):
    async with app.run_test(size=TAM) as pilot:
        await ciclo(app, pilot)
        await pilot.press("r")
        await pilot.pause()
        assert (tmp_path / "reporte.html").exists()
        log = "".join(l.text for l in app.query_one("#log").lines)
        assert "Reporte escrito: " in log and "reporte.html" in log


@sync
async def test_reporte_con_tarea_en_curso(app, tmp_path):
    async with app.run_test(size=TAM) as pilot:
        await esperar(app, pilot)
        app.ocupado = True
        await pilot.press("r")
        await pilot.pause()
        assert not (tmp_path / "reporte.html").exists()
        app.ocupado = False


@sync
async def test_etiquetas_de_hueco(app):
    async with app.run_test(size=TAM) as pilot:
        await esperar(app, pilot)
        app.motor.al_evento = None
        app.motor.medir("antes")
        app._refrescar()
        await pilot.press("2")
        await pilot.pause()
        lista = filas(app, "p2")
        assert any("#1 " in f and f.endswith("sin cubrir") for f in lista)
        assert any("#6 " in f and f.endswith("sin assert") for f in lista)
        assert not any("#2 " in f and "sin " in f for f in lista)


@sync
async def test_diff_y_hueco_del_mutante(app):
    async with app.run_test(size=TAM) as pilot:
        await ciclo(app, pilot)
        await pilot.press("2", "f")
        await pilot.pause()
        cuerpo = texto(app.query_one("#cuerpo", Static))
        assert "@@ notas.py:14 @@" in cuerpo
        assert "-     if a > b:" in cuerpo and "+     if a >= b:" in cuerpo
        assert "Hueco: línea cubierta, pero ningún assert distingue el resultado" in cuerpo


@sync
async def test_resumen_con_huecos(app):
    async with app.run_test(size=TAM) as pilot:
        await esperar(app, pilot)
        app.motor.al_evento = None
        app.motor.medir("antes")
        app._refrescar()
        await pilot.press("1")
        await pilot.pause()
        assert "Sobreviven 11: 3 sin cobertura, 8 sin assert" in texto(app.query_one("#cuerpo", Static))


@sync
async def test_mapa_de_calor_estiliza_los_puntos(app):
    async with app.run_test(size=TAM) as pilot:
        await ciclo(app, pilot)
        await pilot.press("j")
        await pilot.pause()
        sintaxis = app.query_one("#cuerpo", Static).content.renderables[1].renderables[0]
        assert isinstance(sintaxis, Syntax)
        assert len(sintaxis._stylized_ranges) == 9
        estilos = {str(r.style) for r in sintaxis._stylized_ranges}
        assert estilos == {"on #1f5f2f"}
        app.motor.resultado.mutantes[9].despues = "sobrevive"
        app._mostrar()
        sintaxis = app.query_one("#cuerpo", Static).content.renderables[1].renderables[0]
        assert {str(r.style) for r in sintaxis._stylized_ranges} == {"on #1f5f2f", "on #7a1f1f"}


@sync
async def test_mapa_cubre_la_funcion_seleccionada(app):
    async with app.run_test(size=TAM) as pilot:
        await ciclo(app, pilot)
        await pilot.press("j", "j", "j")
        await pilot.pause()
        sintaxis = app.query_one("#cuerpo", Static).content.renderables[1].renderables[0]
        consola = Console(file=io.StringIO(), width=100, force_terminal=True, color_system="truecolor")
        consola.print(sintaxis)
        assert "\x1b[" in consola.file.getvalue()
        assert sorted(r.start[0] for r in sintaxis._stylized_ranges) == [2, 3, 4]
