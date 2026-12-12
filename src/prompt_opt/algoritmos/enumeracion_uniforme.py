"""Enumeración exhaustiva con reparto uniforme.

Este algoritmo es la línea base del proyecto. Evalúa todas las configuraciones
en todas las instancias de búsqueda y elige la de mayor precisión.

Conteo de consultas:
    N configuraciones multiplicadas por M instancias de búsqueda.

Regla de desempate:
    El catálogo se recorre en orden lexicográfico. Si dos configuraciones tienen
    la misma precisión, la primera visitada se conserva. Por eso el desempate es
    determinista para un mismo catálogo y banco de búsqueda.
"""

from __future__ import annotations

import time

from ..catalogo import Catalogo
from ..evaluador import EvaluadorSintetico
from ..instancias import Instancia
from ..modelos import ResultadoAlgoritmo
from ..presupuesto import PresupuestoInsuficienteError, RegistroPresupuesto
from .base import AlgoritmoBusqueda


class EnumeracionUniforme(AlgoritmoBusqueda):
    """Algoritmo exacto por enumeración completa."""

    nombre = "enumeracion_uniforme"

    def buscar(
        self,
        catalogo: Catalogo,
        instancias: list[Instancia],
        evaluador: EvaluadorSintetico,
        presupuesto: RegistroPresupuesto,
        escenario: str = "sin_nombre",
        semilla: int = 0,
    ) -> ResultadoAlgoritmo:
        """Evalúa todas las configuraciones y selecciona la mejor.

        parámetros:
            catalogo: Catálogo con las N configuraciones.
            instancias: Instancias de búsqueda.
            evaluador: Evaluador sintético binario.
            presupuesto: Registro de consultas.
            escenario: Nombre del escenario.
            semilla: Semilla usada para generar las instancias.

        devuelve:
            Resultado con ganador, precisión, consultas y tiempo.

        caso límite:
            Si el presupuesto es menor que N*M, se lanza PresupuestoInsuficienteError
            antes de consumir consultas. La corrida no debe fingir que fue completa.
        """
        if not instancias:
            raise ValueError("La enumeración requiere al menos una instancia de búsqueda.")

        consultas_requeridas = catalogo.total_configuraciones * len(instancias)
        if not presupuesto.puede_evaluar(consultas_requeridas):
            raise PresupuestoInsuficienteError(
                f"El presupuesto {presupuesto.presupuesto} es insuficiente. "
                f"La enumeración completa requiere {consultas_requeridas} consultas."
            )

        inicio = time.perf_counter()
        mejor_configuracion = None
        mejor_precision = -1.0

        for configuracion in catalogo.configuraciones:
            aciertos = 0
            for instancia in instancias:
                # Toda consulta pasa por el registro. El algoritmo nunca llama
                # directamente al evaluador durante la búsqueda.
                if presupuesto.evaluar(configuracion, instancia, evaluador):
                    aciertos += 1

            precision = aciertos / len(instancias)

            # La comparación estricta conserva la primera configuración en caso de
            # empate. Como el catálogo está en orden lexicográfico, el resultado
            # es reproducible y no depende del orden interno de un diccionario.
            if precision > mejor_precision:
                mejor_precision = precision
                mejor_configuracion = configuracion

        tiempo = time.perf_counter() - inicio

        return ResultadoAlgoritmo(
            escenario=escenario,
            familia=instancias[0].familia if instancias else evaluador.familia,
            algoritmo=self.nombre,
            semilla=semilla,
            total_configuraciones=catalogo.total_configuraciones,
            instancias_busqueda=len(instancias),
            presupuesto_busqueda=presupuesto.presupuesto,
            ganador=mejor_configuracion,
            precision_busqueda=mejor_precision,
            consultas_nuevas=presupuesto.consultas_nuevas,
            consultas_reutilizadas=presupuesto.consultas_reutilizadas,
            tiempo_segundos=tiempo,
            completa=True,
            detalle={
                "consultas_requeridas": consultas_requeridas,
                "politica": "uniforme",
            },
        )
