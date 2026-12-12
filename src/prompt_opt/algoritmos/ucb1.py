"""UCB1 para un banco finito. Cada brazo observa el mismo orden de instancias."""
from heapq import heappop, heappush
from math import log, sqrt
from time import perf_counter

from .base import AlgoritmoBusqueda
from ..modelos import ResultadoAlgoritmo
from ..presupuesto import PresupuestoInsuficienteError


class UCB1(AlgoritmoBusqueda):
    nombre = "ucb1"

    def buscar(self, catalogo, instancias, evaluador, presupuesto,
               escenario="sin_nombre", semilla=0):
        inicio = perf_counter()
        n, m = catalogo.total_configuraciones, len(instancias)
        if not m:
            raise ValueError("UCB1 requiere instancias.")
        limite = min(n*m, presupuesto.consultas_disponibles)
        if limite < n:
            raise PresupuestoInsuficienteError("UCB1 requiere una observación inicial por brazo.")
        visitas = [0] * n
        aciertos = [0] * n
        grupos = {}

        def observar(i):
            pregunta = instancias[visitas[i]]
            aciertos[i] += presupuesto.evaluar(catalogo.configuracion(i), pregunta, evaluador)
            visitas[i] += 1
            if visitas[i] < m:
                heappush(grupos.setdefault(visitas[i], []), (-aciertos[i], i))

        for i in range(n):
            observar(i)
        for t in range(n + 1, limite + 1):
            bono = 2 * log(t)
            # Dentro de un grupo, el bono es idéntico. Su raíz maximiza la media.
            def prioridad(v):
                negativo, i = grupos[v][0]
                return -negativo/v + sqrt(bono/v), -i

            v = max(grupos, key=prioridad)
            _, i = heappop(grupos[v])
            if not grupos[v]:
                del grupos[v]
            observar(i)
        i = max(range(n), key=lambda j: (aciertos[j]/visitas[j], -j))
        return ResultadoAlgoritmo(
            escenario, evaluador.familia, self.nombre, semilla, n, m, presupuesto.presupuesto,
            catalogo.configuracion(i), aciertos[i]/visitas[i], presupuesto.consultas_nuevas,
            presupuesto.consultas_reutilizadas, perf_counter()-inicio, True,
            {"instancias_evaluadas_ganador": visitas[i], "catalogo_completo": limite == n*m})
