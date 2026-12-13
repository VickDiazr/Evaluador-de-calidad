import shutil
import subprocess
import sys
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
