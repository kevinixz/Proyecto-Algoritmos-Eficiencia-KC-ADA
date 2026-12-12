"""Backtracking con poda por cota superior admisible.

El algoritmo recorre el árbol de decisiones de las categorías. Cada nivel del
árbol elige la opción de una categoría y cada hoja es una configuración completa.

Cotas implementadas:

1. Cota independiente:
   Usa los vectores objetivo de la familia sintética independiente. Si una
   opción ya elegida difiere del objetivo de una instancia, ninguna configuración
   restante de ese subárbol puede acertar esa instancia. La cota cuenta las instancias
   que todavía no fueron descartadas y las divide entre M.

2. Cota genérica:
   No usa información interna del evaluador. La precisión máxima posible de
   cualquier subárbol es uno. Es más débil, pero es válida para cualquier
   evaluador binario.

La poda usa la comparación "cota <= mejor precisión actual". Como el recorrido
es en orden lexicográfico, una rama con cota igual no puede reemplazar al mejor
ya encontrado: sólo podría empatar con un índice mayor. Por eso la poda también
respeta el desempate del catálogo.
"""

from __future__ import annotations

import time

from ..catalogo import Catalogo
from ..evaluador import EvaluadorSintetico
from ..indices import indice_lexicografico, pesos_lexicograficos
from ..instancias import Instancia
from ..modelos import ResultadoAlgoritmo
from ..presupuesto import RegistroPresupuesto, PresupuestoAgotadoError
from .base import AlgoritmoBusqueda


class Backtracking(AlgoritmoBusqueda):
    """Búsqueda exacta por ramificación y poda."""

    def __init__(self, modo_cota: str = "independiente", registrar_podas: bool = False, permitir_incompleta: bool = False):
        """Inicializa el algoritmo con un modo de cota.

        parámetros:
            modo_cota: "independiente" o "generica".

        caso límite:
            Otro valor genera un error inmediato para evitar configurar una
            cota no definida.
        """
        if modo_cota not in ("independiente", "generica"):
            raise ValueError("El modo de cota debe ser 'independiente' o 'generica'.")
        self.modo_cota = modo_cota
        self.registrar_podas = registrar_podas
        self.permitir_incompleta = permitir_incompleta
        self.nombre = (
            "backtracking_cota_independiente"
            if modo_cota == "independiente"
            else "backtracking_cota_generica"
        )

    def _cota_superior(
        self,
        prefijo: tuple[int, ...],
        instancias: list[Instancia],
    ) -> tuple[float, int]:
        """Calcula una cota superior de precisión para un subárbol.

        parámetros:
            prefijo: Opciones ya fijadas, en orden de categorías.
            instancias: Instancias de búsqueda.

        devuelve:
            Una pareja con la cota superior y el número de comparaciones usadas.

        correctitud de la cota independiente:
            Una instancia ya descartada no puede volver a acertarse en el
            subárbol. Las instancias no descartadas podrían acertar con alguna
            completion, por lo que cuentan como uno. Por tanto la cota nunca
            subestima la mejor precisión alcanzable.

        correctitud de la cota genérica:
            Ninguna precisión puede superar uno, así que la cota es válida para
            cualquier evaluador binario.
        """
        if self.modo_cota == "generica":
            # Una cota por subárbol no depende del prefijo. No se realizan
            # comparaciones con los objetivos en este modo.
            return 1.0, 0

        compatibles = 0
        comparaciones = 0
        for instancia in instancias:
            descartada = False
            posiciones = (range(len(prefijo)) if instancia.familia == "independiente"
                          else (instancia.indice % len(instancia.objetivos),))
            for posicion in posiciones:
                if posicion >= len(prefijo):
                    continue
                opcion = prefijo[posicion]
                comparaciones += 1
                if opcion != instancia.objetivos[posicion]:
                    descartada = True
                    break
            if not descartada:
                compatibles += 1

        if not instancias:
            return 0.0, comparaciones

        return compatibles / len(instancias), comparaciones

    def _hojas_restantes(
        self,
        catalogo: Catalogo,
        profundidad: int,
    ) -> int:
        """Calcula cuántas hojas completas hay bajo un nodo.

        Se usa para estimar las consultas evitadas cuando se poda una rama.
        """
        if profundidad >= len(catalogo.opciones_por_categoria):
            return 1
        producto = 1
        for total_opciones in catalogo.opciones_por_categoria[profundidad:]:
            producto *= total_opciones
        return producto

    def buscar(
        self,
        catalogo: Catalogo,
        instancias: list[Instancia],
        evaluador: EvaluadorSintetico,
        presupuesto: RegistroPresupuesto,
        escenario: str = "sin_nombre",
        semilla: int = 0,
    ) -> ResultadoAlgoritmo:
        """Ejecuta Backtracking con poda y devuelve métricas exactas.

        parámetros:
            catalogo: Catálogo con categorías y opciones.
            instancias: Instancias de búsqueda.
            evaluador: Evaluador sintético.
            presupuesto: Registro de consultas.
            escenario: Nombre del escenario.
            semilla: Semilla usada en la generación de instancias.

        devuelve:
            Resultado con ganador, precisión, consultas, nodos y podas.

        caso límite:
            El presupuesto puede ser menor que N*M. Si la poda permite terminar,
            la búsqueda es exacta; si no, el registro lanza un error controlado.
        """
        if not instancias:
            raise ValueError("Backtracking requiere al menos una instancia de búsqueda.")
        if any(instancia.familia != evaluador.familia for instancia in instancias):
            raise ValueError("Las instancias no coinciden con la familia del evaluador.")
        if evaluador.familia not in ("independiente", "por_categoria") and self.modo_cota == "independiente":
            raise ValueError("La cota independiente requiere una familia sintética con objetivos explícitos.")

        if self.modo_cota == "independiente" and getattr(evaluador.acierta, "__func__", None) is not EvaluadorSintetico.acierta:
            raise ValueError("La cota estructural requiere la regla probada del evaluador sintético. Use la cota genérica para otra regla.")

        inicio = time.perf_counter()
        opciones_por_categoria = catalogo.opciones_por_categoria
        cantidad_categorias = len(opciones_por_categoria)
        # Los pesos se calculan una sola vez. Así el índice de cada hoja cuesta
        # O(C) y no vuelve a multiplicar los bloques en cada visita.
        pesos_indice = pesos_lexicograficos(opciones_por_categoria)

        mejor_configuracion = None
        mejor_precision = -1.0

        # Contadores del recorrido: nodos, hojas, podas, consultas evitadas
        # y operaciones de cálculo de la cota superior.
        nodos_visitados = 0
        hojas_evaluadas = 0
        ramas_podadas = 0
        consultas_evitadas = 0
        operaciones_cota = 0
        prefijos_podados = []
        eventos = []
        total_eventos = 0

        def evento(tipo, prefijo, **extra):
            nonlocal total_eventos
            if not self.registrar_podas: return
            total_eventos += 1
            if len(eventos) < 5000:
                eventos.append(dict(tipo=tipo, prefijo=prefijo, consultas=presupuesto.consultas_nuevas, **extra))

        def recorrer(prefijo: tuple[int, ...]) -> None:
            """Explora el subárbol cuyo prefijo de opciones ya está fijado.

            La función es interna porque necesita modificar los mejores valores
            y las métricas sin exponer ese estado fuera del algoritmo.
            """
            nonlocal mejor_configuracion, mejor_precision, nodos_visitados
            nonlocal hojas_evaluadas, ramas_podadas, consultas_evitadas, operaciones_cota

            nodos_visitados += 1
            profundidad = len(prefijo)
            cota, comparaciones = self._cota_superior(prefijo, instancias)
            operaciones_cota += comparaciones

            if cota <= mejor_precision:
                # La rama no puede superar al mejor actual. En caso de empate,
                # sus hojas tendrían índice lexicográfico mayor y no reemplazarían
                # al ganador ya encontrado, por lo que la poda es segura.
                evento("poda", prefijo, cota=cota, mejor=mejor_precision, hojas=self._hojas_restantes(catalogo, profundidad))
                ramas_podadas += 1
                if self.registrar_podas:
                    prefijos_podados.append(prefijo)
                consultas_evitadas += self._hojas_restantes(catalogo, profundidad) * len(instancias)
                return

            if profundidad == cantidad_categorias:
                # El prefijo ya tiene una opción por categoría, es una hoja.
                indice = indice_lexicografico(opciones_por_categoria, prefijo, pesos_indice)
                configuracion = catalogo.configuracion(indice)
                if self.permitir_incompleta and presupuesto.consultas_disponibles < len(instancias):
                    evento("limite", prefijo, mejor=mejor_precision)
                    raise PresupuestoAgotadoError("Sin presupuesto para una hoja completa")
                aciertos = 0
                for instancia in instancias:
                    if presupuesto.evaluar(configuracion, instancia, evaluador):
                        aciertos += 1

                precision = aciertos / len(instancias)
                hojas_evaluadas += 1

                evento("evaluacion", prefijo, precision=precision, mejor=mejor_precision, mejora=precision > mejor_precision)
                if precision > mejor_precision:
                    mejor_precision = precision
                    mejor_configuracion = configuracion
                return

            evento("expansion", prefijo, cota=cota, mejor=mejor_precision)
            total_opciones = opciones_por_categoria[profundidad]
            for opcion in range(total_opciones):
                recorrer(prefijo + (opcion,))

        completa = True
        try:
            recorrer(())
        except PresupuestoAgotadoError:
            if not self.permitir_incompleta or mejor_configuracion is None: raise
            completa = False
        tiempo = time.perf_counter() - inicio

        if mejor_configuracion is None:
            raise RuntimeError("Backtracking terminó sin ganador, lo que indica un error interno.")

        return ResultadoAlgoritmo(
            escenario=escenario,
            familia=evaluador.familia,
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
            completa=completa,
            detalle={
                "modo_cota": self.modo_cota,
                "nodos_visitados": nodos_visitados,
                "hojas_evaluadas": hojas_evaluadas,
                "ramas_podadas": ramas_podadas,
                "consultas_evitadas": consultas_evitadas,
                "operaciones_cota": operaciones_cota,
                "prefijos_podados": prefijos_podados,
                "eventos": eventos, "total_eventos": total_eventos,
            },
        )


def mejor_indice_para_prefijo(catalogo: Catalogo, prefijo: tuple[int, ...]) -> int:
    """Devuelve el índice lexicográfico de una configuración completa.

    Esta función conserva el nombre público usado por las pruebas y por el
    módulo de Backtracking. El cálculo real vive en ``prompt_opt.indices`` para
    que la búsqueda por coordenadas use exactamente la misma regla.

    Ejemplo con opciones (2,2,2,2,2):
        El prefijo (1,0,0,0,0) tiene índice 16.
    """
    if len(prefijo) != len(catalogo.opciones_por_categoria):
        raise ValueError("El prefijo no corresponde a una configuración completa.")

    return indice_lexicografico(catalogo.opciones_por_categoria, prefijo)
