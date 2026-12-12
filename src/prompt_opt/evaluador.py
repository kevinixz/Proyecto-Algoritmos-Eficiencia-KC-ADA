"""Evaluador sintético binario.

El evaluador no conoce los algoritmos ni el presupuesto. Su única responsabilidad
es responder si una configuración resuelve una instancia.

Familia independiente:
    La configuración acierta si coincide con el vector objetivo de la instancia
    en todas las categorías. Es una evaluación todo o nada.
"""

from __future__ import annotations

from .modelos import Configuracion, Instancia


class EvaluadorSintetico:
    """Evaluador determinista para instancias sintéticas.

    La clase no guarda resultados. La caché de consultas vive en el registro de
    presupuesto, para que la contabilidad y la reutilización queden en un solo
    lugar.
    """

    def __init__(self, familia: str):
        """Inicializa el evaluador.

        parámetros:
            familia: Familia sintética. Se admite coincidencia completa o por categoría.

        caso límite:
            Una familia no implementada genera un error inmediato. Así no se
            pueden mezclar instancias de una familia con la regla de otra.
        """
        if familia not in ("independiente", "por_categoria"):
            raise ValueError(
                f"La familia '{familia}' no está implementada en el evaluador inicial."
            )
        self.familia = familia

    def acierta(self, configuracion: Configuracion, instancia: Instancia) -> bool:
        """Indica si una configuración resuelve completamente una instancia.

        parámetros:
            configuracion: Configuración candidata.
            instancia: Instancia sintética.

        devuelve:
            Coincidencia completa en independiente, o de la posición activa en por_categoria.

        regla todo o nada:
            En la familia independiente, si una sola categoría difiere, el resultado es falso. Cumplir cuatro
            de cinco categorías no es suficiente.
        """
        if instancia.familia != self.familia:
            raise ValueError(
                "La instancia pertenece a otra familia y no puede evaluarse con este evaluador."
            )
        if len(configuracion.opciones) != len(instancia.objetivos):
            raise ValueError(
                "La configuración y la instancia tienen cantidades distintas de categorías."
            )

        if self.familia == "por_categoria":
            posicion = instancia.indice % len(configuracion.opciones)
            return configuracion.opciones[posicion] == instancia.objetivos[posicion]
        return configuracion.opciones == instancia.objetivos

    def precision(self, resultados: list[bool]) -> float:
        """Calcula la proporción de aciertos.

        parámetros:
            resultados: Lista de resultados binarios.

        caso límite:
            Una lista vacía devuelve cero y no genera una división por cero.
        """
        if not resultados:
            return 0.0
        return sum(1 for resultado in resultados if resultado) / len(resultados)
