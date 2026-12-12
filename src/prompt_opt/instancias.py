"""Generación reproducible de instancias sintéticas.

Este módulo crea dos conjuntos separados:

1. Conjunto de búsqueda: los algoritmos pueden usarlo para elegir un ganador.
2. Conjunto reservado: se usa después de la elección para validar al ganador.

La separación evita que un algoritmo elija usando los datos con los que será
evaluado. Esta regla es parte del protocolo de comparación justa.
"""

from __future__ import annotations

import random

from .modelos import Escenario, Instancia


class GeneradorInstancias:
    """Generador de instancias para una familia sintética.

    Cada instancia recibe su propio generador pseudoaleatorio derivado de la
    semilla global. Esto permite regenerar una instancia concreta sin depender
    del orden de ejecución de las demás.
    """

    def __init__(self, semilla: int, familia: str):
        """Inicializa el generador.

        parámetros:
            semilla: Semilla global del escenario.
            familia: Etiqueta del evaluador, "independiente" o "por_categoria".
        """
        self.semilla = semilla
        self.familia = familia

    def _generar_una(
        self,
        conjunto: str,
        indice: int,
        opciones_por_categoria: tuple[int, ...],
    ) -> Instancia:
        """Genera los objetivos de una instancia y conserva la etiqueta de familia.

        Genera una opción objetivo por categoría para ambas familias. El evaluador
        comprueba todas en independiente y solo la posición activa en por_categoria.

        parámetros:
            conjunto: "busqueda" o "reservado".
            indice: Posición de la instancia dentro de su conjunto.
            opciones_por_categoria: Opciones disponibles en cada categoría.
        """
        # La semilla local incluye conjunto, familia e índice. Así, la instancia 0
        # de búsqueda y la instancia 0 del conjunto reservado no comparten estado.
        semilla_local = f"{self.semilla}:{conjunto}:{self.familia}:{indice}"
        generador = random.Random(semilla_local)

        objetivos = tuple(
            generador.randrange(total_opciones)
            for total_opciones in opciones_por_categoria
        )
        return Instancia(indice, conjunto, objetivos, self.familia)

    def generar(
        self,
        conjunto: str,
        cantidad: int,
        opciones_por_categoria: tuple[int, ...],
    ) -> list[Instancia]:
        """Genera una lista de instancias.

        parámetros:
            conjunto: Conjunto al que pertenecen las instancias.
            cantidad: Número de instancias requeridas.
            opciones_por_categoria: Opciones disponibles por categoría.

        caso límite:
            Una cantidad negativa o opciones vacías genera un error claro.
        """
        if conjunto not in ("busqueda", "reservado"):
            raise ValueError("El conjunto debe ser 'busqueda' o 'reservado'.")
        if cantidad < 0:
            raise ValueError("La cantidad de instancias no puede ser negativa.")
        if not opciones_por_categoria:
            raise ValueError("Se requieren opciones por categoría para generar instancias.")

        return [
            self._generar_una(conjunto, indice, opciones_por_categoria)
            for indice in range(cantidad)
        ]


def generar_conjuntos(escenario: Escenario) -> tuple[list[Instancia], list[Instancia]]:
    """Genera los conjuntos de búsqueda y reservado de un escenario.

    devuelve:
        Una tupla con la lista de búsqueda y la lista reservada.

    regla:
        Ningún algoritmo de búsqueda debe recibir la segunda lista.
    """
    generador = GeneradorInstancias(escenario.semilla, escenario.familia)
    busqueda = generador.generar(
        "busqueda",
        escenario.instancias_busqueda,
        escenario.opciones_por_categoria,
    )
    reservado = generador.generar(
        "reservado",
        escenario.instancias_reservadas,
        escenario.opciones_por_categoria,
    )
    return busqueda, reservado
