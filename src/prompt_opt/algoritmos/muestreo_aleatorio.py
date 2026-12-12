"""Referencia heurística con memoria O(B): muestrea índices sin reemplazo."""
import random
import time

from .base import AlgoritmoBusqueda
from ..modelos import ResultadoAlgoritmo
from ..presupuesto import PresupuestoInsuficienteError


class MuestreoAleatorio(AlgoritmoBusqueda):
    nombre = "muestreo_aleatorio"

    def buscar(self, catalogo, instancias, evaluador, presupuesto,
               escenario="sin_nombre", semilla=0):
        if not instancias:
            raise ValueError("El muestreo requiere instancias.")
        inicio = time.perf_counter()
        m, n = len(instancias), catalogo.total_configuraciones
        cantidad = min(n, presupuesto.consultas_disponibles // m)
        if not cantidad:
            raise PresupuestoInsuficienteError("Se necesita presupuesto para un candidato completo.")
        indices = random.Random(semilla).sample(range(n), cantidad)
        ganador, mejor = None, -1
        for indice in indices:
            candidato = catalogo.configuracion(indice)
            aciertos = sum(presupuesto.evaluar(candidato, i, evaluador) for i in instancias)
            if aciertos > mejor or (aciertos == mejor and indice < ganador.indice):
                ganador, mejor = candidato, aciertos
        return ResultadoAlgoritmo(
            escenario, evaluador.familia, self.nombre, semilla, n, m,
            presupuesto.presupuesto, ganador, mejor / m, presupuesto.consultas_nuevas,
            presupuesto.consultas_reutilizadas, time.perf_counter() - inicio, True,
            {"candidatos_muestreados": cantidad, "catalogo_completo": cantidad == n},
        )
