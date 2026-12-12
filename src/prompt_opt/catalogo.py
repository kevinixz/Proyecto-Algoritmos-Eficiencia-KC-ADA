"""Construcción del catálogo de categorías y configuraciones.

Este módulo materializa el espacio de búsqueda N a partir de una descripción
compacta: una lista de categorías y la cantidad de opciones de cada una.

Relación matemática:
    N es el producto de las cantidades de opciones de las categorías.

Ejemplo:
    Con cinco categorías y dos opciones cada una, N es 2*2*2*2*2 = 32.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from collections.abc import Sequence
from math import prod
from operator import index

from .modelos import Categoria, Configuracion

# Nombres fijos del proyecto. Cambiarlos aquí afecta reportes y documentación,
# por lo que cualquier cambio debe actualizarse también en los documentos.
NOMBRES_CATEGORIAS = (
    "Rol",
    "Estrategia",
    "Formato",
    "Verificación",
    "Recordatorio",
)


@dataclass(frozen=True)
class Catalogo:
    """Catálogo validado de categorías y configuraciones.

    atributos:
        categorias: Tupla ordenada con las categorías.
        configuraciones: Todas las configuraciones posibles, en orden lexicográfico.
    """

    categorias: tuple[Categoria, ...]
    configuraciones: Sequence[Configuracion]

    @property
    def total_configuraciones(self) -> int:
        """Devuelve N, el número total de configuraciones."""
        return len(self.configuraciones)

    @property
    def opciones_por_categoria(self) -> tuple[int, ...]:
        """Devuelve la cantidad de opciones de cada categoría, en orden."""
        return tuple(categoria.total_opciones for categoria in self.categorias)

    def configuracion(self, indice: int) -> Configuracion:
        """Devuelve la configuración en una posición dada.

        caso límite:
            Un índice fuera de rango genera un error claro, porque suele indicar
            que un algoritmo guardó un índice de otra versión del catálogo.
        """
        if indice < 0 or indice >= len(self.configuraciones):
            raise IndexError(
                f"El índice de configuración {indice} está fuera del catálogo "
                f"con {len(self.configuraciones)} elementos."
            )
        return self.configuraciones[indice]


class ConfiguracionesImplicitas(Sequence):
    """Producto cartesiano indexable sin almacenar N objetos; acceso O(C)."""

    def __init__(self, opciones):
        self.opciones = tuple(opciones)
        self.total = prod(self.opciones)

    def __len__(self):
        return self.total

    def __getitem__(self, indice):
        if isinstance(indice, slice):
            return tuple(self[i] for i in range(*indice.indices(self.total)))
        indice = index(indice)
        if indice < 0:
            indice += self.total
        if not 0 <= indice < self.total:
            raise IndexError("Configuración fuera del catálogo.")
        resto = indice
        opciones = []
        for base in reversed(self.opciones):
            resto, opcion = divmod(resto, base)
            opciones.append(opcion)
        return Configuracion(indice, f"C{indice:06d}", tuple(reversed(opciones)))


def construir_catalogo(opciones_por_categoria: tuple[int, ...], *, implicito: bool = False) -> Catalogo:
    """Construye el catálogo y todas sus configuraciones.

    parámetros:
        opciones_por_categoria: Cantidad de opciones por categoría. La longitud
            define el número de categorías C.

    devuelve:
        Un catálogo con configuraciones únicas en orden lexicográfico.

    supuestos:
        - Hay al menos una categoría.
        - Cada categoría tiene al menos una opción.
        - Los índices de opciones empiezan en cero.
    """
    if not opciones_por_categoria:
        raise ValueError("El catálogo debe tener al menos una categoría.")

    if len(opciones_por_categoria) != len(NOMBRES_CATEGORIAS):
        raise ValueError(
            "Esta versión del proyecto usa cinco categorías. "
            f"Se recibieron {len(opciones_por_categoria)}."
        )

    categorias: list[Categoria] = []
    for posicion, total_opciones in enumerate(opciones_por_categoria):
        if isinstance(total_opciones, bool) or not isinstance(total_opciones, int):
            raise ValueError(
                f"La categoría {NOMBRES_CATEGORIAS[posicion]} debe tener un número entero de opciones."
            )
        if total_opciones < 1:
            raise ValueError(
                f"La categoría {NOMBRES_CATEGORIAS[posicion]} debe tener al menos una opción."
            )
        categorias.append(Categoria(NOMBRES_CATEGORIAS[posicion], total_opciones))

    if implicito:
        return Catalogo(tuple(categorias), ConfiguracionesImplicitas(opciones_por_categoria))

    # El producto cartesiano genera una tupla de opciones por cada configuración.
    # El orden de los rangos es el orden de las categorías, por lo que el orden
    # resultante es lexicográfico y estable.
    combinaciones = product(*(range(categoria.total_opciones) for categoria in categorias))

    configuraciones: list[Configuracion] = []
    for indice, opciones in enumerate(combinaciones):
        # El identificador usa seis dígitos para escenarios grandes sin hacerlo ilegible.
        identificador = f"C{indice:06d}"
        configuraciones.append(Configuracion(indice, identificador, tuple(opciones)))

    # Esta validación es barata y detecta errores graves de generación. El
    # producto cartesiano no genera duplicados, pero la verificación protege
    # cambios futuros del catálogo.
    vistas = {configuracion.opciones for configuracion in configuraciones}
    if len(vistas) != len(configuraciones):
        raise RuntimeError("El catálogo generó configuraciones duplicadas.")

    return Catalogo(tuple(categorias), tuple(configuraciones))
