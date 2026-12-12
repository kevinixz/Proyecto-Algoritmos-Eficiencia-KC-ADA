"""Búsqueda local por descenso de coordenadas.

Mecánica:
    Parte de una configuración inicial. En cada pasada recorre las categorías en
    orden. Para la categoría actual, fija las demás decisiones y evalúa todas sus
    opciones sobre la misma muestra de instancias. Conserva la opción con mejor
    precisión y continúa con la siguiente categoría.

Convergencia:
    El algoritmo se detiene cuando una pasada completa no cambia la configuración
    o cuando alcanza el límite de iteraciones. Si se detiene por límite, el
    resultado se marca como incompleto para no confundir convergencia con parada
    forzada.

Riesgo documentado:
    El método puede quedar en un óptimo local cuando la mejora requiere cambiar
    dos o más categorías al mismo tiempo. El documento de heurísticas incluye un
    ejemplo exacto de ese caso.
"""

from __future__ import annotations

import time

from ..catalogo import Catalogo
from ..evaluador import EvaluadorSintetico
from ..indices import indice_lexicografico, pesos_lexicograficos
from ..instancias import Instancia
from ..modelos import ResultadoAlgoritmo
from ..presupuesto import RegistroPresupuesto
from .base import AlgoritmoBusqueda


class BusquedaCoordenadas(AlgoritmoBusqueda):
    """Descenso de coordenadas sobre la tupla de categorías."""

    nombre = "busqueda_coordenadas"

    def __init__(self, maximo_iteraciones: int = 10, muestra: int | None = None):
        """Inicializa la búsqueda local.

        parámetros:
            maximo_iteraciones: Número máximo de pasadas completas.
            muestra: Número de instancias usadas en cada evaluación. Si es None,
                se usa la muestra completa M.

        caso límite:
            Un límite menor que uno o una muestra menor que uno generan error.
        """
        if maximo_iteraciones < 1:
            raise ValueError("El límite de iteraciones debe ser mayor o igual que uno.")
        if muestra is not None and muestra < 1:
            raise ValueError("La muestra debe ser mayor o igual que uno.")
        self.maximo_iteraciones = maximo_iteraciones
        self.muestra_configurada = muestra

    def buscar(
        self,
        catalogo: Catalogo,
        instancias: list[Instancia],
        evaluador: EvaluadorSintetico,
        presupuesto: RegistroPresupuesto,
        escenario: str = "sin_nombre",
        semilla: int = 0,
    ) -> ResultadoAlgoritmo:
        """Ejecuta la búsqueda local y devuelve el ganador alcanzado.

        caso límite:
            Si el presupuesto se agota antes de completar una evaluación, el
            registro lanza un error controlado. La política no supera B.
        """
        if not instancias:
            raise ValueError("La búsqueda por coordenadas requiere al menos una instancia.")

        inicio = time.perf_counter()
        muestra = self.muestra_configurada or len(instancias)
        if muestra > len(instancias):
            raise ValueError("La muestra no puede superar el número de instancias disponibles.")

        muestra_instancias = instancias[:muestra]
        opciones_por_categoria = catalogo.opciones_por_categoria
        pesos_indice = pesos_lexicograficos(opciones_por_categoria)
        actual = catalogo.configuracion(0)
        precision_actual: float | None = None
        iteraciones = 0
        cambios_totales = 0
        evaluaciones_totales = 0
        convergio = False
        detalle_pasadas: list[dict[str, int]] = []

        for numero_iteracion in range(1, self.maximo_iteraciones + 1):
            iteraciones = numero_iteracion
            configuracion_al_inicio = actual
            cambios_en_pasada = 0
            evaluaciones_en_pasada = 0

            for posicion, total_opciones in enumerate(opciones_por_categoria):
                mejor_opcion = actual.opciones[posicion]
                mejor_precision = -1.0

                for opcion in range(total_opciones):
                    opciones = list(actual.opciones)
                    opciones[posicion] = opcion
                    # El índice se calcula de forma directa con los pesos ya
                    # precomputados; no se recorre el catálogo.
                    indice = indice_lexicografico(
                        opciones_por_categoria, tuple(opciones), pesos_indice
                    )
                    candidato = catalogo.configuracion(indice)

                    aciertos = 0
                    for instancia in muestra_instancias:
                        if presupuesto.evaluar(candidato, instancia, evaluador):
                            aciertos += 1
                    evaluaciones_totales += len(muestra_instancias)
                    evaluaciones_en_pasada += len(muestra_instancias)
                    precision = aciertos / len(muestra_instancias)

                    # La comparación estricta conserva la opción con menor índice
                    # en caso de empate. El orden del ciclo ya es creciente.
                    if precision > mejor_precision:
                        mejor_precision = precision
                        mejor_opcion = opcion

                    if candidato.opciones == actual.opciones:
                        # La opción actual define la precisión de referencia de la
                        # coordenada. En pasadas posteriores la caché la reutiliza.
                        precision_actual = precision

                if mejor_opcion != actual.opciones[posicion]:
                    opciones = list(actual.opciones)
                    opciones[posicion] = mejor_opcion
                    indice = indice_lexicografico(
                        opciones_por_categoria, tuple(opciones), pesos_indice
                    )
                    actual = catalogo.configuracion(indice)
                    precision_actual = mejor_precision
                    cambios_en_pasada += 1

            detalle_pasadas.append(
                {
                    "iteracion": numero_iteracion,
                    "cambios": cambios_en_pasada,
                    "evaluaciones": evaluaciones_en_pasada,
                }
            )
            cambios_totales += cambios_en_pasada

            if cambios_en_pasada == 0:
                convergio = True
                break

            if actual == configuracion_al_inicio:
                # Defensivo: sin cambios netos no hay razón para seguir.
                convergio = True
                break

        if precision_actual is None:
            raise RuntimeError("La búsqueda por coordenadas no calculó la precisión actual.")

        tiempo = time.perf_counter() - inicio
        return ResultadoAlgoritmo(
            escenario=escenario,
            familia=evaluador.familia,
            algoritmo=self.nombre,
            semilla=semilla,
            total_configuraciones=catalogo.total_configuraciones,
            instancias_busqueda=len(instancias),
            presupuesto_busqueda=presupuesto.presupuesto,
            ganador=actual,
            precision_busqueda=precision_actual,
            consultas_nuevas=presupuesto.consultas_nuevas,
            consultas_reutilizadas=presupuesto.consultas_reutilizadas,
            tiempo_segundos=tiempo,
            completa=convergio,
            detalle={
                "iteraciones_coordenadas": iteraciones,
                "cambios_coordenadas": cambios_totales,
                "tamano_muestra": muestra,
                "evaluaciones_totales": evaluaciones_totales,
                "pasadas": detalle_pasadas,
            },
        )

