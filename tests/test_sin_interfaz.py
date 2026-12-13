import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOTAS = RAIZ / "ejemplos" / "notas"


def test_sin_interfaz_notas(tmp_path):
    destino = tmp_path / "notas"
    shutil.copytree(NOTAS, destino, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "test_mutante_*.py"))
    r = subprocess.run([sys.executable, "-m", "mutante", str(destino), "--sin-interfaz"],
                       cwd=RAIZ, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "95 %" in r.stdout
    assert "(posible equivalente)" in r.stdout
    assert "test_mutante_notas.py" in r.stdout
    assert (destino / "tests" / "test_mutante_notas.py").exists()


def _copiar_notas(tmp_path):
    destino = tmp_path / "notas"
    shutil.copytree(NOTAS, destino, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "test_mutante_*.py"))
    return destino


def _correr(args, cwd):
    entorno = {**os.environ, "PYTHONPATH": str(RAIZ)}
    return subprocess.run([sys.executable, "-m", "mutante", *args], cwd=cwd, env=entorno,
                          capture_output=True, text=True, encoding="utf-8")


def test_sin_carpeta_usa_el_directorio_actual(tmp_path):
    destino = _copiar_notas(tmp_path)
    r = _correr(["--sin-interfaz"], destino)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Especificaciones" in r.stdout
    assert (destino / "tests" / "test_mutante_notas.py").exists()


def test_reporte_sin_ruta(tmp_path):
    destino = _copiar_notas(tmp_path)
    r = _correr(["--reporte"], destino)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Reporte escrito: reporte.html" in r.stdout
    assert str(destino) not in r.stdout
    assert "Mapa de calor" in (destino / "reporte.html").read_text(encoding="utf-8")


def test_reporte_con_ruta(tmp_path):
    destino = _copiar_notas(tmp_path)
    salida = tmp_path / "informe.html"
    r = _correr([str(destino), "--reporte", str(salida)], tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert salida.exists() and not (destino / "reporte.html").exists()


def test_pyproject_declara_el_script():
    datos = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    assert datos["project"]["scripts"]["mutante"] == "mutante.__main__:main"
    assert datos["project"]["version"] == "2.0.0"
    assert datos["tool"]["setuptools"]["packages"] == ["mutante", "mutante.parser"]
    for linea in (RAIZ / "requirements.txt").read_text().split():
        assert linea in datos["project"]["dependencies"]
