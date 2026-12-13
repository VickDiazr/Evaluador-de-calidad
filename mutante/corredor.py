import ast
import importlib
import io
import json
import os
import sys


def main():
    real = sys.stdout
    sys.path.insert(0, os.getcwd())
    datos = json.loads(sys.stdin.read())
    try:
        fn = getattr(importlib.import_module(datos["modulo"]), datos["funcion"])
    except BaseException as e:
        real.write(json.dumps({"error": type(e).__name__ + ": " + str(e)}) + "\n")
        real.flush()
        return
    codigo = fn.__code__
    for i, texto in enumerate(datos["entradas"]):
        lineas = set()

        def local(frame, evento, arg):
            if evento == "line":
                lineas.add(frame.f_lineno)
            return local

        def global_(frame, evento, arg):
            return local if frame.f_code is codigo else None

        valor = excepcion = None
        sys.stdout = sys.stderr = io.StringIO()
        try:
            args = ast.literal_eval(texto)
            sys.settrace(global_)
            try:
                valor = repr(fn(*args))
            finally:
                sys.settrace(None)
        except KeyboardInterrupt:
            raise
        except BaseException as e:
            excepcion = type(e).__name__
        finally:
            sys.stdout, sys.stderr = real, sys.__stderr__
        real.write(json.dumps({"i": i, "repr": valor, "excepcion": excepcion, "lineas": sorted(lineas)}) + "\n")
        real.flush()


main()
