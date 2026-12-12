"""Contrato común para los algoritmos de búsqueda.

Todos los algoritmos deben aceptar los mismos datos y devolver el mismo tipo de
resultado. Esto permite compararlos sin cambiar el evaluador, el presupuesto ni
el exportador.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..catalogo import Catalogo
from ..evaluador import EvaluadorSintetico
from ..instancias import Instancia
from ..modelos import ResultadoAlgoritmo
from ..presupuesto import RegistroPresupuesto


class AlgoritmoBusqueda(ABC):
    """Interfaz base de un algoritmo de búsqueda."""

    nombre: str = "base"

    @abstractmethod
    def buscar(
        self,
        catalogo: Catalogo,
        instancias: list[Instancia],
        evaluador: EvaluadorSintetico,
        presupuesto: RegistroPresupuesto,
        escenario: str,
        semilla: int,
    ) -> ResultadoAlgoritmo:
        """Ejecuta la búsqueda y devuelve un resultado estándar.

        parámetros:
            catalogo: Configuraciones candidatas.
            instancias: Instancias de búsqueda. Nunca incluye el conjunto reservado.
            evaluador: Evaluador sintético.
            presupuesto: Registro que contabiliza las consultas nuevas.
            escenario: Nombre del escenario para el reporte.
            semilla: Semilla usada para generar las instancias de búsqueda.
        """
