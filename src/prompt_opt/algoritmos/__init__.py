"""Registro de algoritmos disponibles.

Agregar un algoritmo nuevo requiere:
1. Implementar la clase heredando de AlgoritmoBusqueda.
2. Agregar pruebas de correctitud, presupuesto y casos límite.
3. Documentar su conteo de consultas y operaciones.
4. Incluirlo en este registro.
"""

from .base import AlgoritmoBusqueda
from .backtracking import Backtracking
from .busqueda_coordenadas import BusquedaCoordenadas
from .enumeracion_uniforme import EnumeracionUniforme
from .reparto_uniforme import RepartoUniformeLimitado
from .successive_halving import SuccessiveHalving
from .muestreo_aleatorio import MuestreoAleatorio
from .ucb1 import UCB1
from .poblacion import BusquedaHaz, AlgoritmoGenetico

# El nombre del archivo de escenario coincide con la clave de este registro.
ALGORITMOS = {
    BusquedaHaz.nombre: BusquedaHaz,
    AlgoritmoGenetico.nombre: AlgoritmoGenetico,
    UCB1.nombre: UCB1,
    MuestreoAleatorio.nombre: MuestreoAleatorio,
    EnumeracionUniforme.nombre: EnumeracionUniforme,
    "backtracking_cota_independiente": lambda: Backtracking("independiente"),
    "backtracking_cota_generica": lambda: Backtracking("generica"),
    SuccessiveHalving.nombre: SuccessiveHalving,
    BusquedaCoordenadas.nombre: BusquedaCoordenadas,
    RepartoUniformeLimitado.nombre: RepartoUniformeLimitado,
}


def obtener_algoritmo(nombre: str) -> AlgoritmoBusqueda:
    """Devuelve una instancia nueva del algoritmo solicitado.

    Crear una instancia nueva evita que un algoritmo guarde estado entre
    ejecuciones o entre pruebas.
    """
    if nombre not in ALGORITMOS:
        permitidos = ", ".join(ALGORITMOS)
        raise ValueError(f"El algoritmo '{nombre}' no existe. Permitidos: {permitidos}.")
    return ALGORITMOS[nombre]()
