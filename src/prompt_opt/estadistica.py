"""Funciones estadísticas sencillas para el resumen experimental.

El proyecto usa la biblioteca estándar. Este módulo concentra el cálculo de
percentiles y de los cinco números que acompañan a cada mediana:

    mínimo, percentil 25, mediana, percentil 75 y máximo.

La interpolación es lineal entre observaciones ordenadas. Con pocos datos, esa
regla es fácil de explicar y de reproducir a mano, y coincide con la convención
más extendida para percentiles muestrales.
"""

from __future__ import annotations

from statistics import median


def percentil(valores: list[float], proporcion: float) -> float:
    """Calcula un percentil con interpolación lineal.

    parámetros:
        valores: Observaciones de una métrica. No necesitan estar ordenadas.
        proporcion: Valor entre cero y uno. Por ejemplo, 0.25 es el percentil 25.

    devuelve:
        El percentil solicitado. Si la lista está vacía, devuelve cero para que
        el resumen no falle por falta de datos.

    caso límite:
        Una proporción fuera del intervalo cerrado de cero a uno genera un error
        claro, porque indicaría un uso incorrecto de la función.
    """
    if proporcion < 0.0 or proporcion > 1.0:
        raise ValueError("La proporción del percentil debe estar entre cero y uno.")
    if not valores:
        return 0.0

    ordenados = sorted(float(valor) for valor in valores)
    if len(ordenados) == 1:
        return ordenados[0]

    posicion = proporcion * (len(ordenados) - 1)
    inferior = int(posicion)
    superior = min(inferior + 1, len(ordenados) - 1)
    fraccion = posicion - inferior
    return ordenados[inferior] + (ordenados[superior] - ordenados[inferior]) * fraccion


def cinco_numeros(valores: list[float]) -> dict[str, float]:
    """Devuelve mínimo, percentiles 25 y 75, mediana y máximo.

    parámetros:
        valores: Observaciones de una métrica.

    devuelve:
        Un diccionario con las claves ``minimo``, ``percentil25``, ``mediana``,
        ``percentil75`` y ``maximo``. Una lista vacía produce ceros.
    """
    if not valores:
        return {
            "minimo": 0.0,
            "percentil25": 0.0,
            "mediana": 0.0,
            "percentil75": 0.0,
            "maximo": 0.0,
        }

    return {
        "minimo": min(valores),
        "percentil25": percentil(valores, 0.25),
        "mediana": float(median(valores)),
        "percentil75": percentil(valores, 0.75),
        "maximo": max(valores),
    }
