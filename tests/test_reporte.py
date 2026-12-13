import re

import pytest

from motor_falso import MotorFalso
from mutante.modelo import Funcion, Mutante, Resultado
from mutante.reporte import escribir_reporte, puntos_de


@pytest.fixture
def resultado(tmp_path):
    motor = MotorFalso(tmp_path, pausa=0)
    motor.ciclo()
    return motor.resultado


def test_escribe_en_la_carpeta_del_proyecto(resultado, tmp_path):
    ruta = escribir_reporte(resultado)
    assert ruta == tmp_path / "reporte.html"
    assert ruta.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")


def test_ruta_explicita(resultado, tmp_path):
    ruta = escribir_reporte(resultado, tmp_path / "salida" / "otro.html")
    assert ruta.exists() and ruta.name == "otro.html"


def test_autocontenido(resultado):
    html = escribir_reporte(resultado).read_text(encoding="utf-8")
    assert not re.search(r"(src|href)\s*=\s*[\"']?https?://", html)
    assert "<script" not in html and "@import" not in html and "<link" not in html


def test_secciones(resultado):
    html = escribir_reporte(resultado).read_text(encoding="utf-8")
    for identificador in ("puntaje", "funciones", "familias", "sobrevivientes", "alertas", "specs", "mapa"):
        assert f'id="{identificador}"' in html
    assert "50 %" in html and "95 %" in html
    assert "posible equivalente" in html
    assert "línea cubierta, pero ningún assert distingue el resultado" in html
    assert "ZeroDivisionError" in html
    assert "no cumple: " not in html and "no cumple" in html


def test_colores(resultado):
    html = escribir_reporte(resultado).read_text(encoding="utf-8")
    assert 'class="cifra medio"' in html
    assert 'class="cifra ok"' in html
    assert "c-sobrevive" in html
    assert "c-detectado" in html and "c-equivalente" in html


def test_mapa_de_calor_con_tooltip(resultado):
    html = escribir_reporte(resultado).read_text(encoding="utf-8")
    assert re.search(r'<span class="c-[a-z]+" title="[^"]*#10 &gt;= → &gt;: detectado', html)


def test_escapa_html(resultado):
    html = escribir_reporte(resultado).read_text(encoding="utf-8")
    assert "&lt;" in html
    assert not re.search(r"<(?![/!a-zA-Z])", html)
    assert "→ &gt;=" in html


def test_sin_specs_ni_mutantes(tmp_path):
    r = Resultado(proyecto=str(tmp_path))
    html = escribir_reporte(r).read_text(encoding="utf-8")
    assert 'id="specs"' not in html
    assert "Ningún mutante sobrevive." in html


def test_anidada_no_se_dibuja_aparte(tmp_path):
    codigo = "def a(x):\n    def b(y):\n        return y + 1\n    return b(x)\n"
    contenedora = Funcion("m.py", "m", "a", 1, 4, codigo)
    anidada = Funcion("m.py", "m", "a.b", 2, 3, "    def b(y):\n        return y + 1", tipo="anidada")
    mutante = Mutante(
        id=1, archivo="m.py", modulo="m", funcion="a.b", linea=3, columna=18, familia="aritmetico",
        original="+", reemplazo="-", linea_original="        return y + 1",
        linea_mutada="        return y - 1", codigo="", antes="sobrevive",
    )
    r = Resultado(proyecto=str(tmp_path), funciones=[contenedora, anidada], mutantes=[mutante])
    html = escribir_reporte(r).read_text(encoding="utf-8")
    mapa = html[html.index('id="mapa"'):]
    assert mapa.count('<div class="funcion">') == 1
    assert 'class="c-sobrevive"' in mapa
    assert len(puntos_de(contenedora, r.mutantes)) == 1


def test_huecos_antes_de_generar(tmp_path):
    motor = MotorFalso(tmp_path, pausa=0)
    motor.analizar()
    motor.medir("antes")
    html = escribir_reporte(motor.resultado).read_text(encoding="utf-8")
    assert "línea no cubierta por ninguna prueba" in html
    assert "línea cubierta, pero ningún assert distingue el resultado" in html
    assert 'class="cifra na"' in html


@pytest.mark.parametrize("valor, clase", [(80, "ok"), (79, "medio"), (50, "medio"), (49, "mal"), (None, "na")])
def test_umbrales_de_color(valor, clase):
    from mutante.reporte import clase_pct

    assert clase_pct(valor) == clase


def test_cabecera_sin_ruta_absoluta(resultado, tmp_path):
    html = escribir_reporte(resultado).read_text(encoding="utf-8")
    assert str(tmp_path) not in html
    assert tmp_path.name in html
