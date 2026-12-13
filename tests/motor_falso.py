import time
from pathlib import Path

from mutante.modelo import Alerta, Caso, Condicion, Funcion, Mutante, Parametro, Resultado, Spec

FUENTE = Path(__file__).resolve().parent.parent / "ejemplos" / "notas" / "notas.py"

MUTANTES = [
    (1, 2, "relacional", "<", "<="), (2, 2, "relacional", "<", ">="),
    (3, 2, "constante", "0", "1"), (4, 2, "constante", "0", "-1"),
    (5, 2, "logico", "or", "and"), (6, 2, "relacional", ">", ">="),
    (7, 2, "relacional", ">", "<="), (8, 2, "constante", "5", "6"),
    (9, 2, "constante", "5", "4"), (10, 4, "relacional", ">=", ">"),
    (11, 4, "relacional", ">=", "<"), (12, 4, "constante", "3.0", "4.0"),
    (13, 4, "constante", "3.0", "2.0"), (14, 5, "retorno", '"aprobado"', "None"),
    (15, 6, "retorno", '"reprobado"', "None"),
    (16, 10, "retorno", "sum(notas) / len(notas)", "None"),
    (17, 10, "aritmetico", "/", "*"), (18, 10, "aritmetico", "/", "//"),
    (19, 14, "relacional", ">", ">="), (20, 14, "relacional", ">", "<="),
    (21, 15, "retorno", "a", "None"), (22, 16, "retorno", "b", "None"),
]
DETECTADOS_ANTES = {2, 7, 9, 11, 14, 15, 16, 17, 18, 20, 21}
SIN_COBERTURA = {1, 3, 4}

CASOS = [
    ("estado", (-1.0,), None, "ValueError", "frontera de nota < 0", [4, 5]),
    ("estado", (0.0,), "reprobado", None, "frontera de nota < 0", [1, 3]),
    ("estado", (2.99,), "reprobado", None, "frontera de nota >= 3.0", [13]),
    ("estado", (3.0,), "aprobado", None, "frontera de nota >= 3.0", [10, 12]),
    ("estado", (5.0,), "aprobado", None, "frontera de nota > 5", [6]),
    ("estado", (5.01,), None, "ValueError", "frontera de nota > 5", [8]),
    ("mejor", (-1.0, -1.0), -1.0, None, "mata un mutante sobreviviente", [22]),
]

PRUEBA = '''import pytest

from notas import estado, mejor


@pytest.mark.parametrize("nota, esperado", [
    (0.0, "reprobado"),
    (2.99, "reprobado"),
    (3.0, "aprobado"),
    (5.0, "aprobado"),
])
def test_estado(nota, esperado):
    assert estado(nota) == esperado


@pytest.mark.parametrize("nota", [
    -1.0,
    5.01,
])
def test_estado_valueerror(nota):
    with pytest.raises(ValueError):
        estado(nota)


@pytest.mark.parametrize("a, b, esperado", [
    (-1.0, -1.0, -1.0),
])
def test_mejor(a, b, esperado):
    assert mejor(a, b) == pytest.approx(esperado)
'''


class MotorFalso:
    def __init__(self, proyecto: Path, pausa: float = 0.005):
        self.proyecto = Path(proyecto)
        self.pausa = pausa
        self.resultado = Resultado(proyecto=str(self.proyecto))
        self.al_evento = None
        self.ciclos_iniciados = 0

    def _evento(self, tipo, **datos):
        if self.al_evento:
            self.al_evento(tipo, **datos)

    def analizar(self):
        lineas = FUENTE.read_text().splitlines()

        def fun(nombre, ini, fin, params, conds, exc):
            return Funcion(
                archivo="notas.py", modulo="notas", nombre=nombre,
                linea_inicio=ini, linea_fin=fin,
                codigo="\n".join(lineas[ini - 1:fin]), parametros=params,
                condiciones=conds, excepciones_propias=exc,
            )

        funciones = [
            fun("estado", 1, 6, [Parametro("nota", "float")], [
                Condicion(2, "nota < 0", "<", "nota", 0),
                Condicion(2, "nota > 5", ">", "nota", 5),
                Condicion(4, "nota >= 3.0", ">=", "nota", 3.0),
            ], ["ValueError"]),
            fun("promedio", 9, 10, [Parametro("notas", "list[float]")], [], []),
            fun("mejor", 13, 16, [Parametro("a", "float"), Parametro("b", "float")],
                [Condicion(14, "a > b", ">")], []),
        ]
        mutantes = []
        for id_, linea, familia, orig, rep in MUTANTES:
            original = lineas[linea - 1]
            mutada = original.replace(orig, rep, 1)
            funcion = next(f for f in funciones if f.linea_inicio <= linea <= f.linea_fin)
            mutantes.append(Mutante(
                id=id_, archivo="notas.py", modulo="notas", funcion=funcion.nombre,
                linea=linea, columna=original.find(orig) + 1, familia=familia,
                original=orig, reemplazo=rep, linea_original=original,
                linea_mutada=mutada, codigo="\n".join(lineas[:linea - 1] + [mutada] + lineas[linea:]) + "\n",
            ))
        self.resultado.funciones = funciones
        self.resultado.mutantes = mutantes
        self.resultado.specs = [
            Spec("notas.estado", (3.0,), "aprobado", 1),
            Spec("notas.promedio", ([4.0, 5.0],), 4.0, 2),
            Spec("notas.mejor", (1.0,), 1.0, 3, error="el argumento 2 no es un literal"),
        ]
        self._evento("log", texto="Analizando notas.py")
        self._evento("progreso", etapa="Analizando", hecho=1, total=1)
        self._evento("log", texto="3 funciones y 22 mutantes")
        self._evento("listo", etapa="analizar")

    def medir(self, momento):
        mutantes = self.resultado.mutantes
        self._evento("log", texto=f"Midiendo ({momento}) con pytest")
        for i, m in enumerate(mutantes, 1):
            time.sleep(self.pausa)
            if momento == "antes":
                detectado = m.id in DETECTADOS_ANTES
                m.antes = "detectado" if detectado else "sobrevive"
                m.detectado_por = "tests/test_notas.py::test_estado" if detectado else None
                m.hueco_antes = None if detectado else "sin cobertura" if m.id in SIN_COBERTURA else "sin assert"
            else:
                m.despues = "sobrevive" if m.id == 19 else "detectado"
                m.posible_equivalente = m.id == 19
                m.hueco_despues = "sin assert" if m.id == 19 else None
                if m.id == 10:
                    m.detectado_por = "tests/test_mutante_notas.py::test_estado[3.0-aprobado]"
                elif m.despues == "detectado" and m.detectado_por is None:
                    m.detectado_por = "tests/test_mutante_notas.py::test_estado"
            self._evento("progreso", etapa=f"Midiendo ({momento})", hecho=i, total=len(mutantes))
        if momento == "antes":
            primera, segunda, _ = self.resultado.specs
            primera.cumple, primera.obtenido, primera.mata = True, "'aprobado'", [10, 12]
            segunda.cumple, segunda.obtenido = False, "4.5"
            self.resultado.pruebas_antes = 4
        else:
            self.resultado.pruebas_despues = 11
        self._evento("log", texto=f"Medición {momento} terminada")
        self._evento("listo", etapa=f"medir_{momento}")

    def generar(self):
        self._evento("log", texto="Generando pruebas en las fronteras")
        r = self.resultado
        r.casos = [
            Caso("notas", f, e, s, x, razon, list(mata))
            for f, e, s, x, razon, mata in CASOS
        ]
        r.alertas = [Alerta(
            "notas", "promedio", ([],), "ZeroDivisionError",
            "promedio([]) lanza ZeroDivisionError y la función no la lanza a propósito. "
            "Puede ser un error del programa.",
        )]
        destino = self.proyecto / "tests" / "test_mutante_notas.py"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(PRUEBA)
        r.archivos_generados = [str(destino)]
        for i in range(1, len(CASOS) + 1):
            time.sleep(self.pausa)
            self._evento("progreso", etapa="Generando", hecho=i, total=len(CASOS))
        self._evento("log", texto=f"{len(CASOS)} casos generados")
        self._evento("listo", etapa="generar")

    def ciclo(self):
        self.ciclos_iniciados += 1
        if not self.resultado.funciones:
            self.analizar()
        self.medir("antes")
        self.generar()
        self.medir("despues")
