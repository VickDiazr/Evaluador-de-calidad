from functools import wraps
from pathlib import Path

from mutante.analisis import analizar_proyecto, leer_specs
from mutante.ejecutor import cobertura, medir_base, probar_mutantes
from mutante.generador import generar
from mutante.modelo import Resultado, puntaje
from mutante.oraculo import vincular


def _seguro(metodo):
    @wraps(metodo)
    def envoltura(self, *args):
        try:
            return metodo(self, *args)
        except Exception as e:
            self.al_evento("error", texto=f"{type(e).__name__}: {e}")
            return False

    return envoltura


class Motor:
    def __init__(self, proyecto, hilos=None, tiempo=None):
        self.hilos = hilos
        self.tiempo = tiempo
        self.resultado = Resultado(proyecto=str(Path(proyecto).resolve()))
        self.al_evento = lambda tipo, **datos: None

    @_seguro
    def analizar(self):
        r = self.resultado
        r.funciones, r.mutantes, r.no_soportadas = analizar_proyecto(r.proyecto)
        archivos = len({f.archivo for f in r.funciones})
        palabra = "archivo" if archivos == 1 else "archivos"
        self.al_evento("log", texto=f"{archivos} {palabra}, {len(r.funciones)} funciones, {len(r.mutantes)} mutantes")
        r.specs = leer_specs(r.proyecto)
        vincular(r.specs, r.funciones)
        self.al_evento("log", texto=f"{len(r.specs)} especificaciones en mutante_specs.py")
        for s in r.specs:
            if s.error:
                self.al_evento("log", texto=f"Especificación de la línea {s.linea}: {s.error}")
        self.al_evento("listo", etapa="analizar")
        return True

    @_seguro
    def medir(self, momento):
        r = self.resultado
        if not r.funciones and not r.mutantes and not self.analizar():
            return False
        try:
            segundos, cantidad = medir_base(r.proyecto, sin_generadas=(momento == "antes"))
        except RuntimeError as e:
            self.al_evento("error", texto=str(e))
            return False
        limite = self.tiempo or max(5.0, 3 * segundos)
        if momento == "antes":
            pendientes = r.mutantes
        else:
            pendientes = []
            for m in r.mutantes:
                if m.antes in ("detectado", "tiempo"):
                    m.despues = m.antes
                else:
                    pendientes.append(m)
        nombre = "después" if momento == "despues" else momento
        etapa = f"Midiendo ({nombre})"
        probar_mutantes(r.proyecto, pendientes, momento, limite, self.hilos,
                        lambda hecho, total: self.al_evento("progreso", etapa=etapa, hecho=hecho, total=total),
                        sin_generadas=(momento == "antes"))
        setattr(r, f"pruebas_{momento}", cantidad)
        self._huecos(momento)
        buenos, total = puntaje(r.mutantes, momento)
        porcentaje = round(100 * buenos / total) if total else 0
        self.al_evento("log", texto=f"Puntaje {nombre}: {porcentaje} % ({buenos}/{total})")
        self.al_evento("listo", etapa=f"medir_{momento}")
        return True

    def _huecos(self, momento):
        r = self.resultado
        vivos = [m for m in r.mutantes if getattr(m, momento) == "sobrevive"]
        for m in r.mutantes:
            setattr(m, f"hueco_{momento}", None)
        if not vivos:
            return
        cubiertas = cobertura(r.proyecto, sin_generadas=(momento == "antes"))
        sin = 0
        for m in vivos:
            descubierta = m.linea not in cubiertas.get(m.archivo, ())
            sin += descubierta
            setattr(m, f"hueco_{momento}", "sin cobertura" if descubierta else "sin assert")
        self.al_evento("log", texto=f"Huecos: {sin} sin cobertura, {len(vivos) - sin} sin assert")

    @_seguro
    def generar(self):
        r = self.resultado
        if not r.funciones and not r.mutantes and not self.analizar():
            return False
        r.casos, r.alertas, r.archivos_generados = [], [], []
        for s in r.specs:
            s.cumple, s.obtenido, s.mata = None, None, []
        casos, alertas, archivos, no_soportadas = generar(
            r.proyecto, r.funciones, r.mutantes, 2.0,
            lambda hecho, total: self.al_evento("progreso", etapa="Generando pruebas", hecho=hecho, total=total),
            r.specs)
        incumplen = sum(s.cumple is False for s in r.specs)
        if r.specs:
            self.al_evento("log", texto=f"Especificaciones que no se cumplen: {incumplen} de {len(r.specs)}")
        r.casos, r.alertas, r.archivos_generados = casos, alertas, archivos
        r.no_soportadas.update(no_soportadas)
        for f in r.funciones:
            cantidad = sum(c.modulo == f.modulo and c.funcion == f.nombre for c in casos)
            self.al_evento("log", texto=f"{f.modulo}.{f.nombre}: {cantidad} {'caso' if cantidad == 1 else 'casos'}")
        for archivo in archivos:
            self.al_evento("log", texto=f"Archivo escrito: {archivo}")
        self.al_evento("listo", etapa="generar")
        return True

    @_seguro
    def ciclo(self):
        r = self.resultado
        if not self.analizar():
            return False
        return self.medir("antes") and self.generar() and self.medir("despues")
