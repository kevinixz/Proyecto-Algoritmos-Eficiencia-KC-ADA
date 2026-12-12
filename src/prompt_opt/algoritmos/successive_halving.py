"""Successive Halving: eliminación por rondas con muestra creciente.

Mecánica:
    En cada ronda se evalúa a los sobrevivientes sobre una muestra de instancias.
    Se conserva la mejor mitad. La muestra se multiplica por un factor
    configurable, 2 por defecto, hasta el tamaño del banco.

Decisiones de esta implementación:
    - La evaluación es acumulativa: si una configuración ya fue evaluada en una
      instancia, no se vuelve a contar como consulta nueva.
    - El tamaño de muestra se limita a M.
    - Si el número de sobrevivientes no es par, se conserva el techo de la mitad.
    - Los empates se resuelven por menor índice de configuración.
    - Si el presupuesto no alcanza para completar la siguiente ronda, la búsqueda
      se detiene y se marca como incompleta, sin superar B.

No se afirma que el método tenga una razón de aproximación universal para
evaluadores arbitrarios. Su calidad se mide experimentalmente y se compara con
la referencia exacta cuando es viable.
"""

from __future__ import annotations

import time

from ..catalogo import Catalogo
from ..evaluador import EvaluadorSintetico
from ..instancias import Instancia
from ..modelos import ResultadoAlgoritmo
from ..presupuesto import RegistroPresupuesto
from .base import AlgoritmoBusqueda


class SuccessiveHalving(AlgoritmoBusqueda):
    """Búsqueda por rondas con presupuesto controlado."""

    nombre = "successive_halving"

    def __init__(self, muestra_inicial: int = 1, factor: int = 2):
        """Inicializa el calendario de rondas.

        parámetros:
            muestra_inicial: Número de instancias evaluadas por configuración en
                la primera ronda.
            factor: Multiplicador del tamaño de muestra. Por defecto, 2.

        caso límite:
            Una muestra inicial menor que uno o un factor menor que dos generan
            error, porque no describen un calendario de eliminación creciente.
        """
        if muestra_inicial < 1:
            raise ValueError("La muestra inicial debe ser mayor o igual que uno.")
        if factor < 2:
            raise ValueError("El factor de crecimiento debe ser mayor o igual que dos.")
        self.muestra_inicial = muestra_inicial
        self.factor = factor

    def buscar(
        self,
        catalogo: Catalogo,
        instancias: list[Instancia],
        evaluador: EvaluadorSintetico,
        presupuesto: RegistroPresupuesto,
        escenario: str = "sin_nombre",
        semilla: int = 0,
    ) -> ResultadoAlgoritmo:
        """Ejecuta las rondas de eliminación y selecciona un ganador.

        devuelve:
            Resultado con ganador, precisión estimada, consultas y detalle por ronda.

        caso límite:
            Si el saldo impide la primera ronda, ganador=None, precisión 0.0 y
            completa=False. En rondas posteriores, conserva el mejor superviviente y completa=False.
        """
        if not instancias:
            raise ValueError("Successive Halving requiere al menos una instancia de búsqueda.")

        inicio = time.perf_counter()
        n = catalogo.total_configuraciones
        m = len(instancias)
        sobrevivientes = list(catalogo.configuraciones)
        aciertos = {configuracion.indice: 0 for configuracion in sobrevivientes}
        muestra_actual = 0
        rondas_ejecutadas = 0
        detalle_por_ronda: list[dict[str, int]] = []
        completa = False

        while True:
            # Calendario: la muestra crece y nunca supera M.
            muestra_objetivo = min(m, max(self.muestra_inicial, muestra_actual * self.factor))
            if rondas_ejecutadas == 0:
                muestra_objetivo = min(m, self.muestra_inicial)

            if muestra_objetivo <= muestra_actual and len(sobrevivientes) <= 1:
                # Ya queda un candidato y no hay información nueva que obtener.
                completa = True
                break

            if muestra_objetivo <= muestra_actual and len(sobrevivientes) > 1:
                # La muestra ya cubre todas las instancias disponibles. No se
                # pueden obtener nuevas distinciones, así que se elige el mejor
                # actual y el calendario termina de forma controlada.
                completa = True
                break

            nuevas_instancias = instancias[muestra_actual:muestra_objetivo]
            requeridas = len(sobrevivientes) * len(nuevas_instancias)

            if not presupuesto.puede_evaluar(requeridas):
                # La política no consume consultas parciales de una ronda que no
                # puede terminar. Así el presupuesto nunca se supera.
                break

            for configuracion in sobrevivientes:
                for instancia in nuevas_instancias:
                    if presupuesto.evaluar(configuracion, instancia, evaluador):
                        aciertos[configuracion.indice] += 1

            sobrevivientes.sort(key=lambda config: (-aciertos[config.indice], config.indice))

            candidatos_evaluados = len(sobrevivientes)
            cantidad_sobrevivientes = max(1, (len(sobrevivientes) + 1) // 2)
            sobrevivientes = sobrevivientes[:cantidad_sobrevivientes]

            detalle_por_ronda.append(
                {
                    "ronda": rondas_ejecutadas + 1,
                    "candidatos_evaluados": candidatos_evaluados,
                    "instancias_nuevas": len(nuevas_instancias),
                    "consultas_nuevas": requeridas,
                    "sobrevivientes": len(sobrevivientes),
                    "sobrevivientes_indices": [
                        configuracion.indice for configuracion in sobrevivientes
                    ],
                }
            )
            rondas_ejecutadas += 1
            muestra_actual = muestra_objetivo

            if len(sobrevivientes) == 1:
                completa = True
                break

        if not sobrevivientes:
            raise RuntimeError("Successive Halving terminó sin sobrevivientes.")

        # El ganador es el primer sobreviviente tras el orden determinista.
        ganador = sobrevivientes[0] if muestra_actual else None
        precision_estimada = aciertos[ganador.indice] / muestra_actual if muestra_actual else 0.0

        tiempo = time.perf_counter() - inicio
        return ResultadoAlgoritmo(
            escenario=escenario,
            familia=evaluador.familia,
            algoritmo=self.nombre,
            semilla=semilla,
            total_configuraciones=n,
            instancias_busqueda=m,
            presupuesto_busqueda=presupuesto.presupuesto,
            ganador=ganador,
            precision_busqueda=precision_estimada,
            consultas_nuevas=presupuesto.consultas_nuevas,
            consultas_reutilizadas=presupuesto.consultas_reutilizadas,
            tiempo_segundos=tiempo,
            completa=completa,
            detalle={
                "rondas_ejecutadas": rondas_ejecutadas,
                "instancias_evaluadas_ganador": muestra_actual,
                "muestra_inicial": self.muestra_inicial,
                "factor": self.factor,
                "rondas": detalle_por_ronda,
            },
        )

