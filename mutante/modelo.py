from dataclasses import dataclass, field

FAMILIAS = ("relacional", "aritmetico", "logico", "constante", "retorno", "asignacion")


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


@dataclass
class Caso:
    modulo: str
    funcion: str
    entrada: tuple
    salida: object = None
    excepcion: str | None = None
    razon: str = ""
    mata: list[int] = field(default_factory=list)


@dataclass
class Alerta:
    modulo: str
    funcion: str
    entrada: tuple
    excepcion: str
    mensaje: str


@dataclass
class Resultado:
    proyecto: str
    funciones: list[Funcion] = field(default_factory=list)
    mutantes: list[Mutante] = field(default_factory=list)
    casos: list[Caso] = field(default_factory=list)
    alertas: list[Alerta] = field(default_factory=list)
    no_soportadas: dict[str, str] = field(default_factory=dict)
    archivos_generados: list[str] = field(default_factory=list)
    pruebas_antes: int = 0
    pruebas_despues: int = 0


class NoSoportada(Exception):
    pass


def puntaje(mutantes: list[Mutante], momento: str) -> tuple[int, int]:
    estados = [getattr(m, momento) for m in mutantes if getattr(m, momento)]
    return sum(e != "sobrevive" for e in estados), len(estados)
