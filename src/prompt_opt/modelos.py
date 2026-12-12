"""Modelos de datos compartidos del proyecto.

Este módulo define las estructuras mínimas que usan el catálogo, el generador
de instancias, el evaluador, el presupuesto y los algoritmos de búsqueda.

Ubicación en el flujo general:
    configuración -> catálogo -> instancias -> evaluador -> algoritmo -> resultado

La decisión de usar clases de datos inmutables busca dos cosas:
1. Evitar que un componente modifique por accidente los datos de otro.
2. Que los valores usados en las pruebas y en los reportes sean fáciles de leer.
"""

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class Categoria:
    """Una categoría instruccional del prompt.

    Por ejemplo: Rol, Estrategia, Formato, Verificación o Recordatorio.

    atributos:
        nombre: Nombre legible de la categoría.
        total_opciones: Número de opciones disponibles. Debe ser mayor o igual a uno.
    """

    nombre: str
    total_opciones: int


@dataclass(frozen=True)
class Configuracion:
    """Una configuración completa de prompt.

    Una configuración elige exactamente una opción por categoría. El índice de
    cada opción se guarda en una tupla en el mismo orden que las categorías.

    atributos:
        indice: Posición de la configuración en el orden lexicográfico del catálogo.
        identificador: Nombre corto usado en reportes, por ejemplo C000001.
        opciones: Tupla con el índice elegido en cada categoría.
    """

    indice: int
    identificador: str
    opciones: tuple[int, ...]


@dataclass(frozen=True)
class Instancia:
    """Una instancia sintética de prueba.

    En independiente se compara todo el vector objetivo. En por_categoria solo
    se compara la posición dada por el índice de instancia módulo el total de categorías.

    atributos:
        indice: Posición de la instancia dentro de su conjunto.
        conjunto: "busqueda" o "reservado". Se usa para evitar confusiones entre
            los datos con los que se elige el ganador y los datos de validación.
        objetivos: Tupla con la opción objetivo de cada categoría.
        familia: Familia sintética usada al generar la instancia.
    """

    indice: int
    conjunto: str
    objetivos: tuple[int, ...]
    familia: str


@dataclass(frozen=True)
class Escenario:
    """Parámetros de una corrida.

    Este objeto se construye desde el archivo de escenario y se valida antes de
    usarlo. Todos los algoritmos reciben el mismo escenario para que las
    comparaciones sean justas.

    atributos:
        nombre: Nombre corto del escenario.
        semilla: Controla la generación reproducible de instancias.
        familia: Familia sintética, "independiente" o "por_categoria".
        opciones_por_categoria: Cantidad de opciones de cada categoría.
        instancias_busqueda: Tamaño del conjunto usado para elegir el ganador.
        instancias_reservadas: Tamaño del conjunto usado después de elegir.
        presupuesto_busqueda: Número máximo de consultas nuevas durante la búsqueda.
        algoritmo: Nombre del algoritmo que se debe ejecutar.
    """

    nombre: str
    semilla: int
    familia: str
    opciones_por_categoria: tuple[int, ...]
    instancias_busqueda: int
    instancias_reservadas: int
    presupuesto_busqueda: int
    algoritmo: str


@dataclass
class ResultadoAlgoritmo:
    """Resultado estándar devuelto por cualquier algoritmo de búsqueda.

    Todos los algoritmos deben llenar estos campos. Así el exportador no necesita
    conocer los detalles internos de cada estrategia.

    atributos:
        escenario: Nombre del escenario ejecutado.
        familia: Familia de instancias.
        algoritmo: Nombre del algoritmo.
        semilla: Semilla usada.
        total_configuraciones: Valor de N.
        instancias_busqueda: Valor de M.
        presupuesto_busqueda: Presupuesto B de búsqueda.
        ganador: Configuración seleccionada, si hay una. Una parada por saldo puede devolver ganador.
        precision_busqueda: Proporción de aciertos del ganador en las solicitudes usadas para puntuarlo.
        consultas_nuevas: Consultas nuevas consumidas en búsqueda.
        consultas_reutilizadas: Consultas repetidas atendidas desde la caché.
        tiempo_segundos: Tiempo medido con un reloj de alta resolución.
        completa: Verdadero si el algoritmo terminó su política completa.
        detalle: Métricas propias del algoritmo, por ejemplo nodos o rondas.
    """

    escenario: str
    familia: str
    algoritmo: str
    semilla: int
    total_configuraciones: int
    instancias_busqueda: int
    presupuesto_busqueda: int
    ganador: Optional[Configuracion]
    precision_busqueda: float
    consultas_nuevas: int
    consultas_reutilizadas: int
    tiempo_segundos: float
    completa: bool
    detalle: dict[str, Any] = field(default_factory=dict)


@dataclass
class ResultadoEjecucion:
    """Resultado de una corrida completa, incluida la validación reservada.

    La búsqueda usa el presupuesto B. La evaluación del conjunto reservado se
    hace después y se contabiliza por separado, porque no participa en la
    selección del ganador.
    """

    escenario: str
    familia: str
    algoritmo: str
    semilla: int
    categorias: int
    opciones_maximas: int
    total_configuraciones: int
    instancias_busqueda: int
    instancias_reservadas: int
    presupuesto_busqueda: int
    ganador: Optional[Configuracion]
    precision_busqueda: float
    precision_reservada: float
    consultas_nuevas: int
    consultas_reutilizadas: int
    consultas_reservadas: int
    tiempo_segundos: float
    completa: bool
    estado: str
    mensaje: str
    detalle: dict[str, Any] = field(default_factory=dict)
