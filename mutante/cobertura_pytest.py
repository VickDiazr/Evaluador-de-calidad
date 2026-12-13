import json
import os
import sys
import threading

_vistas = set()
_raiz = os.path.realpath(os.getcwd()) + os.sep
_propio = os.path.realpath(__file__)
_cache = {}


def _propio_del_proyecto(nombre):
    if nombre not in _cache:
        real = os.path.realpath(nombre)
        _cache[nombre] = real.startswith(_raiz) and real != _propio
    return _cache[nombre]


def _local(frame, evento, arg):
    if evento == "line":
        _vistas.add((frame.f_code.co_filename, frame.f_lineno))
    return _local


def _global(frame, evento, arg):
    return _local if _propio_del_proyecto(frame.f_code.co_filename) else None


def pytest_configure(config):
    sys.settrace(_global)
    threading.settrace(_global)


def pytest_unconfigure(config):
    sys.settrace(None)
    threading.settrace(None)
    datos = {}
    for archivo, linea in _vistas:
        relativa = os.path.relpath(os.path.realpath(archivo), _raiz).replace(os.sep, "/")
        datos.setdefault(relativa, set()).add(linea)
    with open(os.environ["MUTANTE_COBERTURA"], "w", encoding="utf-8") as f:
        json.dump({k: sorted(v) for k, v in datos.items()}, f)
