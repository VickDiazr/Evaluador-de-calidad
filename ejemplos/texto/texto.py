def saludo(idioma: str) -> str:
    if idioma == "es":
        return "Hola"
    if idioma == "en":
        return "Hello"
    return "?"


def digitos(n: int) -> int:
    if n < 0:
        n = -n
    cuenta = 1
    while n >= 10:
        n = n // 10
        cuenta += 1
    return cuenta


def primero(numeros: list[int]) -> int:
    return numeros[0]
