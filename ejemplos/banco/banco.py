class Cuenta:
    def __init__(self, titular: str, saldo: float = 0.0):
        if saldo < 0:
            raise ValueError("saldo inicial negativo")
        self.titular = titular
        self.saldo = saldo
        self.movimientos = 0

    def depositar(self, monto: float) -> float:
        if monto <= 0:
            raise ValueError("monto inválido")
        self.saldo += monto
        self.movimientos += 1
        return self.saldo

    def retirar(self, monto: float) -> float:
        if monto <= 0 or monto > self.saldo:
            raise ValueError("retiro inválido")
        self.saldo -= monto
        self.movimientos += 1
        return self.saldo

    def es_vip(self) -> bool:
        return self.saldo >= 1000


def cobrar_cuotas(monto: float, cuotas: int) -> tuple[float, float]:
    if cuotas <= 1:
        return (monto, 0.0)
    tasa = 0.02
    if cuotas > 12:
        tasa = 0.03
    interes = round(monto * tasa * cuotas, 2)
    return (round(monto + interes, 2), interes)


def saldo_total(cuentas: dict[str, float], minimo: float = 0.0) -> float:
    total = 0.0
    for nombre in cuentas:
        if cuentas[nombre] > minimo:
            total += cuentas[nombre]
    return total


def resumen(movimientos: list[float]) -> tuple[float, float]:
    def suma(signo: int) -> float:
        return sum(m for m in movimientos if m * signo > 0)

    return (suma(1), -suma(-1))


def ultimo(movimientos: list[float], defecto: float | None = None) -> float | None:
    if len(movimientos) == 0:
        return defecto
    return movimientos[len(movimientos) - 1]
