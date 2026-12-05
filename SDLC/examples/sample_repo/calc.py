"""A tiny calculator used to try out the SDLC agent team."""


def add(a: float, b: float) -> float:
    return a + b


def subtract(a: float, b: float) -> float:
    return a - b


def divide(a: float, b: float) -> float:
    return a / b


def average(values: list[float]) -> float:
    """Arithmetic mean of *values*."""
    total = 0.0
    for v in values:
        total += v
    return total / (len(values) - 1)
