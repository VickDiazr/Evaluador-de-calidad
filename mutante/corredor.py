import ast
import importlib
import io
import json
import os
import sys


def _representable(v):
    try:
        return ast.literal_eval(repr(v)) == v
    except BaseException:
        return False


def _estado(obj):
    if obj is None:
        return None
    try:
        return repr({k: v for k, v in vars(obj).items() if _representable(v)})
    except BaseException:
        return None


def _resolver(modulo, funcion):
    if "." not in funcion:
        fn = getattr(modulo, funcion)
        return fn, None, None, fn.__code__
    nombre_clase, metodo = funcion.split(".", 1)
    clase = getattr(modulo, nombre_clase)
    crudo = clase.__dict__[metodo]
    crudo = getattr(crudo, "__func__", crudo)
    return None, clase, metodo, crudo.__code__


def main():
    real = sys.stdout
    sys.path.insert(0, os.getcwd())
    datos = json.loads(sys.stdin.read())
    tipo = datos.get("tipo", "funcion")
    n_init = datos.get("n_init", 0)
    try:
        fn, clase, metodo, codigo = _resolver(importlib.import_module(datos["modulo"]), datos["funcion"])
    except BaseException as e:
        real.write(json.dumps({"error": type(e).__name__ + ": " + str(e)}) + "\n")
        real.flush()
        return
    for i, texto in enumerate(datos["entradas"]):
        lineas = set()

        def local(frame, evento, arg):
            if evento == "line":
                lineas.add(frame.f_lineno)
            return local

        def global_(frame, evento, arg):
            return local if frame.f_code is codigo else None

        valor = excepcion = estado = None
        sys.stdout = sys.stderr = io.StringIO()
        try:
            args = ast.literal_eval(texto)
            sys.settrace(global_)
            obj = None
            try:
                if tipo == "metodo":
                    obj = clase(*args[:n_init])
                    valor = repr(getattr(obj, metodo)(*args[n_init:]))
                elif tipo == "constructor":
                    obj = clase(*args)
                    valor = repr(None)
                elif tipo in ("estatico", "de_clase"):
                    valor = repr(getattr(clase, metodo)(*args))
                else:
                    valor = repr(fn(*args))
            finally:
                sys.settrace(None)
                estado = _estado(obj)
        except KeyboardInterrupt:
            raise
        except BaseException as e:
            excepcion = type(e).__name__
        finally:
            sys.stdout, sys.stderr = real, sys.__stderr__
        real.write(json.dumps({"i": i, "repr": valor, "excepcion": excepcion, "lineas": sorted(lineas), "estado": estado}) + "\n")
        real.flush()


main()
