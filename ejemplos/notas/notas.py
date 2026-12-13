def estado(nota: float) -> str:
    if nota < 0 or nota > 5:
        raise ValueError("nota fuera de rango")
    if nota >= 3.0:
        return "aprobado"
    return "reprobado"


def promedio(notas: list[float]) -> float:
    return sum(notas) / len(notas)


def mejor(a: float, b: float) -> float:
    if a > b:
        return a
    return b
