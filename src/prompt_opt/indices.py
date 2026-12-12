"""Cálculo compartido del índice lexicográfico de una configuración.

El catálogo genera las configuraciones como un producto cartesiano. Por eso el
índice de una tupla de opciones se puede calcular de forma directa, sin recorrer
la lista de configuraciones.

Relación con el catálogo:
    Si las categorías tienen k_0, k_1, ..., k_(C-1) opciones, la opción de la
    posición j ocupa bloques de tamaño k_(j+1) por ... por k_(C-1). El índice es
    la suma de cada opción multiplicada por el tamaño de su bloque.

Este módulo concentra el cálculo para que Backtracking y búsqueda por
coordenadas usen exactamente la misma regla. Los pesos de los bloques se pueden
precomputar una vez por búsqueda; así el costo por configuración es lineal en el
número de categorías C y no cuadrático.
"""

from __future__ import annotations


def pesos_lexicograficos(opciones_por_categoria: tuple[int, ...]) -> tuple[int, ...]:
    """Devuelve el peso de cada posición en el índice lexicográfico.

    parámetros:
        opciones_por_categoria: Cantidad de opciones de cada categoría.

    devuelve:
        Una tupla con el tamaño del bloque de cada posición. El último peso es
        siempre uno.

    costo:
        Lineal en el número de categorías C.

    caso límite:
        Una categoría con cero opciones no describe un catálogo válido y genera
        un error claro.
    """
    if not opciones_por_categoria:
        raise ValueError("El cálculo del índice requiere al menos una categoría.")
    if any(total < 1 for total in opciones_por_categoria):
        raise ValueError("Cada categoría debe tener al menos una opción.")

    pesos = [1] * len(opciones_por_categoria)
    for posicion in range(len(opciones_por_categoria) - 2, -1, -1):
        pesos[posicion] = pesos[posicion + 1] * opciones_por_categoria[posicion + 1]
    return tuple(pesos)


def indice_lexicografico(
    opciones_por_categoria: tuple[int, ...],
    opciones: tuple[int, ...],
    pesos: tuple[int, ...] | None = None,
) -> int:
    """Calcula el índice de una configuración completa.

    parámetros:
        opciones_por_categoria: Cantidad de opciones de cada categoría.
        opciones: Opción elegida en cada categoría.
        pesos: Pesos precomputados con ``pesos_lexicograficos``. Si se omite, se
            calculan dentro de la llamada.

    devuelve:
        El índice que la configuración ocupa en el catálogo lexicográfico.

    costo:
        Lineal en C cuando los pesos se reciben precomputados. El cálculo interno
        de pesos también es lineal en C.

    caso límite:
        Una tupla con longitud distinta a la del catálogo o una opción fuera de
        rango genera un error claro para no producir índices inválidos.
    """
    if len(opciones) != len(opciones_por_categoria):
        raise ValueError("La configuración no tiene una opción por categoría.")

    if pesos is None:
        pesos = pesos_lexicograficos(opciones_por_categoria)
    elif len(pesos) != len(opciones_por_categoria):
        raise ValueError("Los pesos no corresponden al número de categorías.")

    indice = 0
    for posicion, opcion in enumerate(opciones):
        if opcion < 0 or opcion >= opciones_por_categoria[posicion]:
            raise ValueError("La configuración contiene una opción fuera de rango.")
        indice += opcion * pesos[posicion]
    return indice
