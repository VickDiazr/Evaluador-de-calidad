def descuento(edad: int, total: float) -> float:
    if total < 0:
        raise ValueError("total negativo")
    if edad >= 60:
        return total * 0.8
    if edad < 18 and total > 100:
        return total * 0.9
    return total


def envio(peso: float, express: bool) -> int:
    if peso <= 1:
        tarifa = 5000
    elif peso <= 5:
        tarifa = 9000
    else:
        tarifa = 15000
    if express:
        tarifa += 4000
    return tarifa
