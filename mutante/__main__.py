import argparse
import sys
from pathlib import Path

from mutante.modelo import puntaje


def _linea_puntaje(r, momento):
    buenos, total = puntaje(r.mutantes, momento)
    if not total:
        return "sin medir"
    return f"{round(100 * buenos / total)} % ({buenos}/{total})"


def resumen(r):
    lineas = [
        "",
        "Resumen",
        f"Puntaje antes: {_linea_puntaje(r, 'antes')}",
        f"Puntaje después: {_linea_puntaje(r, 'despues')}",
        f"Pruebas antes: {r.pruebas_antes}",
        f"Pruebas después: {r.pruebas_despues}",
        "",
        "Mutantes que sobreviven",
    ]
    vivos = [m for m in r.mutantes if (m.despues or m.antes) == "sobrevive"]
    for m in vivos:
        extra = " (posible equivalente)" if m.posible_equivalente else ""
        lineas.append(f"  #{m.id} {m.funcion} L{m.linea}: {m.original} → {m.reemplazo}{extra}")
    if not vivos:
        lineas.append("  ninguno")
    lineas += ["", "Alertas"]
    for a in r.alertas:
        entrada = ", ".join(repr(x) for x in a.entrada)
        lineas.append(f"  {a.funcion}({entrada}) → {a.excepcion}: {a.mensaje}")
    if not r.alertas:
        lineas.append("  ninguna")
    lineas += ["", "Funciones no soportadas"]
    lineas += [f"  {k}: {v}" for k, v in r.no_soportadas.items()] or ["  ninguna"]
    lineas += ["", "Archivos generados"]
    lineas += [f"  {a}" for a in r.archivos_generados] or ["  ninguno"]
    return "\n".join(lineas)


def sin_interfaz(motor):
    hubo_error = []

    def evento(tipo, **datos):
        if tipo == "log":
            print(datos["texto"], flush=True)
        elif tipo == "error":
            hubo_error.append(True)
            print(f"Error: {datos['texto']}", flush=True)

    motor.al_evento = evento
    motor.ciclo()
    print(resumen(motor.resultado))
    return 1 if hubo_error else 0


def main():
    p = argparse.ArgumentParser(prog="mutante")
    p.add_argument("carpeta")
    p.add_argument("--hilos", type=int)
    p.add_argument("--tiempo", type=float)
    p.add_argument("--sin-interfaz", action="store_true")
    args = p.parse_args()
    carpeta = Path(args.carpeta)
    if not carpeta.is_dir():
        print(f"mutante: la carpeta no existe: {carpeta}", file=sys.stderr)
        sys.exit(2)
    from mutante.motor import Motor

    motor = Motor(carpeta, hilos=args.hilos, tiempo=args.tiempo)
    if args.sin_interfaz:
        sys.exit(sin_interfaz(motor))
    from mutante.tui import MutanteApp

    MutanteApp(motor).run()


if __name__ == "__main__":
    main()
