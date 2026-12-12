"""Búsquedas de caja negra sobre el producto cartesiano con un lote fijo por candidato."""
import random
from time import perf_counter

from .base import AlgoritmoBusqueda
from ..indices import indice_lexicografico
from ..modelos import ResultadoAlgoritmo
from ..presupuesto import PresupuestoInsuficienteError


class LotePoblacion:
    def __init__(self, catalogo, preguntas, evaluador, registro, semilla):
        self.catalogo = catalogo
        self.preguntas = preguntas
        self.evaluador = evaluador
        self.registro = registro
        self.rng = random.Random(semilla)
        self.puntos = {}
        self.mejor = None
        self.etapas = []
        self.n = catalogo.total_configuraciones
        self.limite = min(self.n, registro.consultas_disponibles // len(preguntas))

    def medir(self, i):
        if i not in self.puntos:
            candidato = self.catalogo.configuracion(i)
            self.puntos[i] = sum(self.registro.evaluar(candidato, x, self.evaluador)
                                 for x in self.preguntas)
            if self.mejor is None or (-self.puntos[i], i) < (-self.puntos[self.mejor], self.mejor):
                self.mejor = i
        return self.puntos[i]

    def ordenar(self, indices):
        return sorted(indices, key=lambda i: (-self.puntos[i], i))

    def etapa(self, tipo, propuestas, activos, **detalle):
        self.etapas.append(dict(tipo=tipo, propuestas=propuestas, activos=self.ordenar(activos),
                                mejor=self.mejor, consultas=self.registro.consultas_nuevas,
                                **detalle))

    def inedito(self):
        # Rechazo en espacios dispersos; recorrido acotado cuando quedan pocas opciones.
        for _ in range(32):
            i = self.rng.randrange(self.n)
            if i not in self.puntos:
                return i
        faltan = self.n - len(self.puntos)
        ordinal = self.rng.randrange(faltan)
        for i in range(self.n):
            if i not in self.puntos:
                if ordinal == 0:
                    return i
                ordinal -= 1


class BusquedaPoblacional(AlgoritmoBusqueda):
    def __init__(self, muestra=None):
        if muestra is not None and muestra < 1:
            raise ValueError("La muestra debe ser positiva.")
        self.muestra = muestra

    def buscar(self, catalogo, instancias, evaluador, presupuesto, escenario="sin_nombre", semilla=0):
        inicio = perf_counter()
        s = self.muestra or len(instancias)
        if not 1 <= s <= len(instancias):
            raise ValueError("La muestra debe caber en el lote de búsqueda.")
        lote = LotePoblacion(catalogo, instancias[:s], evaluador, presupuesto, semilla)
        if lote.limite == 0:
            raise PresupuestoInsuficienteError("Se requiere presupuesto para puntuar un candidato.")
        self.evolucionar(lote)
        ganador = lote.mejor
        return ResultadoAlgoritmo(
            escenario, evaluador.familia, self.nombre, semilla, lote.n, len(instancias),
            presupuesto.presupuesto, catalogo.configuracion(ganador), lote.puntos[ganador] / s,
            presupuesto.consultas_nuevas, presupuesto.consultas_reutilizadas, perf_counter() - inicio,
            True, dict(muestra=s, puntos=lote.puntos, etapas=lote.etapas,
                       catalogo_completo=len(lote.puntos) == lote.n,
                       parametros=self.parametros(), instancias_evaluadas_ganador=s))


class BusquedaHaz(BusquedaPoblacional):
    nombre = "busqueda_haz"

    def __init__(self, ancho=4, muestra=None):
        super().__init__(muestra)
        if ancho < 1:
            raise ValueError("El ancho del haz debe ser positivo.")
        self.ancho = ancho

    def parametros(self):
        return {"ancho": self.ancho}

    def evolucionar(self, lote):
        ancho = min(self.ancho, lote.limite)
        haz = [0, *lote.rng.sample(range(1, lote.n), ancho - 1)]
        for i in haz:
            lote.medir(i)
        lote.etapa("Inicio", [{"id": i} for i in haz], haz)
        bases = lote.catalogo.opciones_por_categoria
        while len(lote.puntos) < lote.limite:
            vecinos = {}
            for padre in haz:
                genes = lote.catalogo.configuracion(padre).opciones
                for j, k in enumerate(bases):
                    for alelo in range(k):
                        if alelo != genes[j]:
                            i = indice_lexicografico(bases, (*genes[:j], alelo, *genes[j+1:]))
                            vecinos.setdefault(i, []).append([padre, j])
            nuevos = sorted(vecinos.keys() - lote.puntos.keys())
            if not nuevos:
                # Otra cuenca permite mantener el gasto pareado tras agotar el vecindario.
                haz = []
                for _ in range(min(ancho, lote.limite - len(lote.puntos))):
                    i = lote.inedito()
                    lote.medir(i)
                    haz.append(i)
                lote.etapa("Reinicio del haz", [{"id": i} for i in haz], haz)
                continue
            cupo = min(len(nuevos), lote.limite - len(lote.puntos))
            admitidos = lote.rng.sample(nuevos, cupo) if cupo < len(nuevos) else nuevos
            for i in admitidos:
                lote.medir(i)
            ranking = lote.ordenar(set(haz) | (vecinos.keys() & lote.puntos.keys()))
            haz = ranking[:ancho]
            lote.etapa("Expansión", [{"id": i, "origen": vecinos[i]} for i in admitidos],
                       haz, ranking=ranking, pendientes=len(nuevos)-cupo)


class AlgoritmoGenetico(BusquedaPoblacional):
    nombre = "genetico"

    def __init__(self, poblacion=16, torneo=3, mutacion=0.2, elite=2, cruce=True, muestra=None):
        super().__init__(muestra)
        if poblacion < 1 or torneo < 1 or not 0 <= mutacion <= 1 or not 0 <= elite < poblacion:
            raise ValueError("Revisa población, torneo, mutación y élite.")
        self.poblacion, self.torneo, self.mutacion = poblacion, torneo, mutacion
        self.elite, self.cruce = elite, cruce

    def parametros(self):
        return dict(poblacion=self.poblacion, torneo=self.torneo, mutacion=self.mutacion,
                    elite=self.elite, cruce=self.cruce)

    def hijo(self, lote, activos):
        torneos = [lote.rng.sample(activos, min(self.torneo, len(activos))) for _ in range(2)]
        padres = [lote.ordenar(t)[0] for t in torneos]
        cromosomas = [lote.catalogo.configuracion(p).opciones for p in padres]
        bases = lote.catalogo.opciones_por_categoria
        cruce = [cromosomas[lote.rng.randrange(2) if self.cruce else 0][j] for j in range(len(bases))]
        genes, cambios = cruce.copy(), []
        for j, k in enumerate(bases):
            if k > 1 and lote.rng.random() < self.mutacion:
                alelo = lote.rng.randrange(k - 1)
                genes[j] = alelo + (alelo >= cruce[j])
                cambios.append([j, cruce[j], genes[j]])
        return dict(id=indice_lexicografico(bases, tuple(genes)), torneos=torneos, padres=padres,
                    cruce=cruce, mutaciones=cambios)

    def evolucionar(self, lote):
        p = min(self.poblacion, lote.limite)
        activos = lote.rng.sample(range(lote.n), p)
        for i in activos:
            lote.medir(i)
        lote.etapa("Inicio", [{"id": i} for i in activos], activos)
        while len(lote.puntos) < lote.limite:
            elite = lote.ordenar(activos)[:self.elite]
            siguientes = elite.copy()
            propuestas, duplicados = [], 0
            inicio = len(lote.puntos)
            while len(siguientes) < p and len(lote.puntos) < lote.limite:
                propuesta = self.hijo(lote, activos)
                i = propuesta["id"]
                if i in siguientes:
                    duplicados += 1
                    if duplicados < 5 * p:
                        continue
                    i = lote.inedito()
                    propuesta = {"id": i, "inmigrante": True}
                propuesta["reutilizado"] = i in lote.puntos
                lote.medir(i)
                siguientes.append(i)
                propuestas.append(propuesta)
                duplicados = 0
            # Una población reciclada puede formar un ciclo aun con individuos distintos.
            if len(lote.puntos) == inicio:
                i = lote.inedito()
                lote.medir(i)
                siguientes[-1] = i
                propuestas.append({"id": i, "inmigrante": True})
            activos = siguientes
            lote.etapa("Generación", propuestas, activos, elite=elite)
