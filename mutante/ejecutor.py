import ast
import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

CORREDOR = Path(__file__).with_name("corredor.py")
PATRONES = ("__pycache__", ".pytest_cache", ".venv", "venv", ".git", ".mypy_cache", "*.pyc")
IGNORAR = shutil.ignore_patterns(*PATRONES)
IGNORAR_GENERADAS = shutil.ignore_patterns(*PATRONES, "test_mutante_*.py")


@contextmanager
def copia_temporal(raiz, reemplazos=None, sin_generadas=False):
    carpeta = Path(tempfile.mkdtemp(prefix="mutante_"))
    try:
        shutil.copytree(raiz, carpeta, ignore=IGNORAR_GENERADAS if sin_generadas else IGNORAR, dirs_exist_ok=True)
        for ruta, codigo in (reemplazos or {}).items():
            destino = carpeta / ruta
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(codigo, encoding="utf-8")
        yield carpeta
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)


def _matar(proc):
    try:
        if os.name == "posix":
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
    except (ProcessLookupError, PermissionError, OSError):
        pass


def _lanzar(comando, carpeta, entorno=None, **extra):
    if os.name == "posix":
        extra["start_new_session"] = True
    return subprocess.Popen(comando, cwd=carpeta, env=entorno, text=True, encoding="utf-8", errors="replace", **extra)


def correr_pytest(carpeta, tiempo=None, rutas=None):
    entorno = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0"}
    comando = [sys.executable, "-m", "pytest", "-x", "-q", "-rfE", "-p", "no:cacheprovider", *(rutas or [])]
    proc = _lanzar(comando, carpeta, entorno, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    try:
        salida, _ = proc.communicate(timeout=tiempo)
    except subprocess.TimeoutExpired:
        _matar(proc)
        proc.communicate()
        return "tiempo", []
    if proc.returncode in (0, 5):
        return "pasa", []
    ids = []
    for linea in salida.splitlines():
        if linea.startswith(("FAILED ", "ERROR ")):
            ids.append(linea.split(" ", 1)[1].split(" - ")[0].strip())
    return "falla", ids


def medir_base(raiz, sin_generadas=False):
    with copia_temporal(raiz, sin_generadas=sin_generadas) as carpeta:
        inicio = time.perf_counter()
        estado, ids = correr_pytest(carpeta)
        segundos = time.perf_counter() - inicio
        if estado != "pasa":
            raise RuntimeError("Las pruebas originales fallan: " + ", ".join(ids))
        r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
                           cwd=carpeta, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        cantidad = sum("::" in l for l in r.stdout.splitlines())
    return segundos, cantidad


def probar_mutantes(raiz, mutantes, momento, tiempo, hilos=None, al_avanzar=None, sin_generadas=False):
    total = len(mutantes)
    cerrojo = threading.Lock()
    hechos = [0]
    estados = {"pasa": "sobrevive", "falla": "detectado", "tiempo": "tiempo"}

    def probar(m):
        with copia_temporal(raiz, {m.archivo: m.codigo}, sin_generadas) as carpeta:
            estado, ids = correr_pytest(carpeta, tiempo)
        setattr(m, momento, estados[estado])
        if estado == "falla" and ids:
            m.detectado_por = ids[0]
        with cerrojo:
            hechos[0] += 1
            actual = hechos[0]
        if al_avanzar:
            al_avanzar(actual, total)

    with ThreadPoolExecutor(max_workers=hilos or os.cpu_count()) as pool:
        list(pool.map(probar, mutantes))


def _vacio(**extra):
    return {"salida": None, "repr": None, "comparable": False, "excepcion": None, "lineas": [], "estado": None, "tiempo_agotado": False, **extra}


def _resultado(r):
    res = _vacio(repr=r["repr"], excepcion=r["excepcion"], lineas=r["lineas"])
    if r.get("estado") is not None:
        try:
            res["estado"] = ast.literal_eval(r["estado"])
        except (ValueError, SyntaxError, MemoryError, RecursionError):
            pass
    if r["repr"] is not None:
        try:
            res["salida"] = ast.literal_eval(r["repr"])
            res["comparable"] = True
        except (ValueError, SyntaxError, MemoryError, RecursionError):
            pass
    return res


def _leer(flujo, cola):
    for linea in flujo:
        cola.put(linea)
    cola.put(None)


def ejecutar_funcion(raiz, modulo, funcion, entradas, reemplazos=None, tiempo=2.0, tipo="funcion", n_init=0):
    resultados = [None] * len(entradas)
    pendientes = list(range(len(entradas)))
    with copia_temporal(raiz, reemplazos) as carpeta:
        while pendientes:
            proc = _lanzar([sys.executable, str(CORREDOR)], carpeta, None,
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            cola = queue.Queue()
            threading.Thread(target=_leer, args=(proc.stdout, cola), daemon=True).start()
            try:
                proc.stdin.write(json.dumps({"modulo": modulo, "funcion": funcion, "tipo": tipo, "n_init": n_init,
                                             "entradas": [repr(entradas[i]) for i in pendientes]}))
                proc.stdin.close()
            except OSError:
                pass
            hecho = 0
            fallo = False
            try:
                for k, idx in enumerate(pendientes):
                    try:
                        linea = cola.get(timeout=tiempo)
                    except queue.Empty:
                        linea = ""
                    if linea:
                        datos = json.loads(linea)
                        if "error" in datos:
                            raise RuntimeError(datos["error"])
                        resultados[idx] = _resultado(datos)
                        hecho = k + 1
                    else:
                        resultados[idx] = _vacio(tiempo_agotado=True, excepcion=None if linea == "" else "ProcesoTerminado")
                        hecho = k + 1
                        fallo = True
                        break
            finally:
                _matar(proc)
                proc.wait()
            pendientes = pendientes[hecho:] if fallo else []
    return resultados


def cobertura(raiz, sin_generadas=False):
    plugin = Path(__file__).with_name("cobertura_pytest.py")
    with copia_temporal(raiz, sin_generadas=sin_generadas) as carpeta:
        shutil.copy(plugin, carpeta / "_mutante_cobertura.py")
        salida = carpeta / "_mutante_cobertura.json"
        entorno = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0",
                   "MUTANTE_COBERTURA": str(salida),
                   "PYTHONPATH": os.pathsep.join(filter(None, [str(carpeta), os.environ.get("PYTHONPATH", "")]))}
        comando = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "_mutante_cobertura"]
        proc = _lanzar(comando, carpeta, entorno, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        try:
            proc.communicate(timeout=300)
        except subprocess.TimeoutExpired:
            _matar(proc)
            proc.communicate()
            return {}
        if not salida.exists():
            return {}
        datos = json.loads(salida.read_text(encoding="utf-8"))
    return {k: set(v) for k, v in datos.items()}
