"""Registro y control del presupuesto de consultas.

Este módulo es la única puerta de entrada para consumir presupuesto. Los
algoritmos no llaman directamente al evaluador durante la búsqueda; piden la
evaluación al registro. Así ningún método puede olvidar contabilizar una
consulta.

Contabilidad:
    - Consulta nueva: pareja configuración-instancia evaluada por primera vez.
    - Consulta reutilizada: pareja ya conocida, atendida desde la caché.
"""

from __future__ import annotations

from .evaluador import EvaluadorSintetico
from .modelos import Configuracion, Instancia


class PresupuestoAgotadoError(RuntimeError):
    """Se intentó hacer una consulta nueva sin presupuesto disponible."""


class PresupuestoInsuficienteError(RuntimeError):
    """El algoritmo necesita más consultas que el presupuesto B disponible.

    Este error se lanza antes de comenzar la búsqueda, cuando el algoritmo sabe
    cuántas consultas necesita. Así no se consume presupuesto en una corrida que
    no puede terminar correctamente.
    """


class RegistroPresupuesto:
    """Control del presupuesto de búsqueda de un algoritmo.

    atributos:
        presupuesto: Valor B. Puede ser cero, pero entonces ninguna consulta nueva
            está permitida.
        consultas_nuevas: Número de consultas nuevas consumidas.
        consultas_reutilizadas: Número de consultas atendidas desde la caché.
        cache: Diccionario con resultados ya conocidos.
    """

    def __init__(self, presupuesto: int):
        """Inicializa el registro.

        caso límite:
            Un presupuesto negativo se rechaza de inmediato.
        """
        if presupuesto < 0:
            raise ValueError("El presupuesto no puede ser negativo.")
        self.presupuesto = presupuesto
        self.consultas_nuevas = 0
        self.consultas_reutilizadas = 0
        self.cache: dict[tuple[str, int, int], bool] = {}

    @property
    def consultas_disponibles(self) -> int:
        """Devuelve cuántas consultas nuevas pueden hacerse todavía."""
        return max(0, self.presupuesto - self.consultas_nuevas)

    def puede_evaluar(self, cantidad: int = 1) -> bool:
        """Indica si hay presupuesto para una cantidad de consultas nuevas.

        parámetros:
            cantidad: Número de consultas nuevas que se quieren autorizar.
        """
        return cantidad <= self.consultas_disponibles

    def evaluar(
        self,
        configuracion: Configuracion,
        instancia: Instancia,
        evaluador: EvaluadorSintetico,
    ) -> bool:
        """Evalúa una pareja configuración-instancia y contabiliza la consulta.

        Si la pareja ya fue evaluada en esta corrida, se reutiliza el resultado y
        no se consume presupuesto nuevo.

        parámetros:
            configuracion: Configuración candidata.
            instancia: Instancia de búsqueda.
            evaluador: Evaluador sintético.

        devuelve:
            El resultado binario del evaluador.

        caso límite:
            Si no hay presupuesto disponible se lanza PresupuestoAgotadoError.
        """
        # El conjunto entra en la llave para que la instancia 0 de búsqueda y la
        # instancia 0 del conjunto reservado no se confundan.
        llave = (instancia.conjunto, instancia.indice, configuracion.indice)

        if llave in self.cache:
            self.consultas_reutilizadas += 1
            return self.cache[llave]

        if not self.puede_evaluar():
            raise PresupuestoAgotadoError(
                f"No hay presupuesto para la consulta nueva de la configuración "
                f"{configuracion.identificador} con la instancia {instancia.indice}. "
                f"Presupuesto: {self.presupuesto}; consumidas: {self.consultas_nuevas}."
            )

        resultado = evaluador.acierta(configuracion, instancia)
        self.consultas_nuevas += 1
        self.cache[llave] = resultado
        return resultado
