from dataclasses import dataclass, field

FAMILIAS = (
    "relacional", "aritmetico", "logico", "constante", "retorno", "asignacion",
    "sentencia", "indice", "argumentos",
)
TIPOS_FUNCION = ("funcion", "anidada", "metodo", "estatico", "de_clase", "constructor")
HUECOS = {"sin cobertura": "línea no cubierta por ninguna prueba", "sin assert": "línea cubierta, pero ningún assert distingue el resultado"}


@dataclass
class Parametro:
    nombre: str
    tipo: str | None = None
    por_defecto: str | None = None


@dataclass
class Condicion:
    linea: int
    texto: str
    operador: str
    parametro: str | None = None
    literal: object = None


@dataclass
class Funcion:
    archivo: str
    modulo: str
    nombre: str
    linea_inicio: int
    linea_fin: int
    codigo: str
    parametros: list[Parametro] = field(default_factory=list)
    condiciones: list[Condicion] = field(default_factory=list)
    excepciones_propias: list[str] = field(default_factory=list)
    tipo: str = "funcion"
    clase: str | None = None
    constructor: "Funcion | None" = None
    no_soportada: str | None = None


@dataclass
class Mutante:
    id: int
    archivo: str
    modulo: str
    funcion: str
    linea: int
    columna: int
    familia: str
    original: str
    reemplazo: str
    linea_original: str
    linea_mutada: str
    codigo: str
    antes: str | None = None
    despues: str | None = None
    detectado_por: str | None = None
    posible_equivalente: bool = False
    hueco_antes: str | None = None
    hueco_despues: str | None = None


@dataclass
class Caso:
    modulo: str
    funcion: str
    entrada: tuple
    salida: object = None
    excepcion: str | None = None
    razon: str = ""
    mata: list[int] = field(default_factory=list)
    estado: dict | None = None
    spec: int | None = None
    incumple: str | None = None


@dataclass
class Alerta:
    modulo: str
    funcion: str
    entrada: tuple
    excepcion: str
    mensaje: str


@dataclass
class Spec:
    funcion: str
    args: tuple
    esperado: object
    linea: int
    init: tuple = ()
    estado: dict | None = None
    cumple: bool | None = None
    obtenido: str | None = None
    mata: list[int] = field(default_factory=list)
    error: str | None = None


@dataclass
class Resultado:
    proyecto: str
    funciones: list[Funcion] = field(default_factory=list)
    mutantes: list[Mutante] = field(default_factory=list)
    casos: list[Caso] = field(default_factory=list)
    alertas: list[Alerta] = field(default_factory=list)
    no_soportadas: dict[str, str] = field(default_factory=dict)
    archivos_generados: list[str] = field(default_factory=list)
    specs: list[Spec] = field(default_factory=list)
    pruebas_antes: int = 0
    pruebas_despues: int = 0


class NoSoportada(Exception):
    pass


def puntaje(mutantes: list[Mutante], momento: str) -> tuple[int, int]:
    estados = [getattr(m, momento) for m in mutantes if getattr(m, momento)]
    return sum(e != "sobrevive" for e in estados), len(estados)


def estado_final(m: Mutante) -> str | None:
    return m.despues or m.antes


def hueco(m: Mutante) -> str | None:
    return m.hueco_despues if m.despues else m.hueco_antes


def fin_de(m: Mutante) -> tuple[int, int]:
    partes = m.original.split("\n")
    if len(partes) == 1:
        return m.linea, m.columna + len(m.original)
    return m.linea + len(partes) - 1, len(partes[-1]) + 1


def puntos(mutantes: list[Mutante]) -> dict[tuple, list[Mutante]]:
    grupos = {}
    for m in mutantes:
        grupos.setdefault((m.archivo, m.linea, m.columna, m.original), []).append(m)
    return grupos


def calor(mutantes: list[Mutante]) -> str | None:
    estados = [estado_final(m) for m in mutantes]
    if any(e == "sobrevive" and not m.posible_equivalente for e, m in zip(estados, mutantes)):
        return "sobrevive"
    if "sobrevive" in estados:
        return "equivalente"
    if estados and all(e in ("detectado", "tiempo") for e in estados):
        return "detectado"
    return None
