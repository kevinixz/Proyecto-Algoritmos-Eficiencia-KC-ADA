"""Reparto uniforme limitado por presupuesto.

Política:
    Con N configuraciones, M instancias y presupuesto total B, se toman
    min(M, B // N) solicitudes por configuración. Todas se evalúan sobre
    el mismo prefijo del banco; el registro distingue consultas nuevas y reutilizadas.

Uso:
    Este algoritmo permite comparar el reparto uniforme con el reparto adaptativo
    usando el mismo presupuesto efectivo, sin exigir evaluar todas las M
    instancias por configuración.

Casos límite:
    - Si B es menor que N, ninguna configuración recibe consulta y la búsqueda se
      marca como incompleta.
    - Puede sobrar presupuesto por la división entera, el límite M o la caché.
      El saldo sin usar se registra y no se redistribuye.
"""

from __future__ import annotations

import time

from ..catalogo import Catalogo
from ..evaluador import EvaluadorSintetico
from ..instancias import Instancia
from ..modelos import ResultadoAlgoritmo
from ..presupuesto import RegistroPresupuesto
from .base import AlgoritmoBusqueda


class RepartoUniformeLimitado(AlgoritmoBusqueda):
    """Evaluación uniforme con número igual de consultas por configuración."""

    nombre = "reparto_uniforme_limitado"

    def buscar(
        self,
        catalogo: Catalogo,
        instancias: list[Instancia],
        evaluador: EvaluadorSintetico,
        presupuesto: RegistroPresupuesto,
        escenario: str = "sin_nombre",
        semilla: int = 0,
    ) -> ResultadoAlgoritmo:
        """Evalúa cada configuración en la misma cantidad de instancias.

        devuelve:
            Resultado con ganador, precisión estimada, consultas y sobrante.

        caso límite:
            Si B menor que N, no se consume presupuesto y no se elige ganador con
            datos. Se devuelve una búsqueda incompleta sin ganador.
        """
        if not instancias:
            raise ValueError("El reparto uniforme requiere al menos una instancia de búsqueda.")

        inicio = time.perf_counter()
        n = catalogo.total_configuraciones
        m = len(instancias)
        consultas_por_configuracion = min(m, presupuesto.presupuesto // n)

        if consultas_por_configuracion == 0:
            tiempo = time.perf_counter() - inicio
            return ResultadoAlgoritmo(
                escenario=escenario,
                familia=evaluador.familia,
                algoritmo=self.nombre,
                semilla=semilla,
                total_configuraciones=n,
                instancias_busqueda=m,
                presupuesto_busqueda=presupuesto.presupuesto,
                ganador=None,
                precision_busqueda=0.0,
                consultas_nuevas=0,
                consultas_reutilizadas=0,
                tiempo_segundos=tiempo,
                completa=False,
                detalle={
                    "consultas_por_configuracion": 0,
                    "presupuesto_no_utilizado": presupuesto.presupuesto,
                    "politica": "uniforme_limitado",
                },
            )

        muestra = instancias[:consultas_por_configuracion]
        mejor_configuracion = None
        mejor_precision = -1.0

        for configuracion in catalogo.configuraciones:
            aciertos = 0
            for instancia in muestra:
                if presupuesto.evaluar(configuracion, instancia, evaluador):
                    aciertos += 1
            precision = aciertos / len(muestra)
            if precision > mejor_precision:
                mejor_precision = precision
                mejor_configuracion = configuracion

        if mejor_configuracion is None:
            raise RuntimeError("El reparto uniforme terminó sin ganador.")

        tiempo = time.perf_counter() - inicio
        return ResultadoAlgoritmo(
            escenario=escenario,
            familia=evaluador.familia,
            algoritmo=self.nombre,
            semilla=semilla,
            total_configuraciones=n,
            instancias_busqueda=m,
            presupuesto_busqueda=presupuesto.presupuesto,
            ganador=mejor_configuracion,
            precision_busqueda=mejor_precision,
            consultas_nuevas=presupuesto.consultas_nuevas,
            consultas_reutilizadas=presupuesto.consultas_reutilizadas,
            tiempo_segundos=tiempo,
            completa=True,
            detalle={
                "consultas_por_configuracion": consultas_por_configuracion,
                "presupuesto_no_utilizado": presupuesto.presupuesto - presupuesto.consultas_nuevas,
                "politica": "uniforme_limitado",
            },
        )
