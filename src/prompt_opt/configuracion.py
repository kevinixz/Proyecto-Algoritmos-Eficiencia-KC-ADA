"""Carga y validación del escenario de ejecución.

El archivo de escenario es el lugar recomendado para hacer cambios manuales de
parámetros como semilla, número de instancias, presupuesto y opciones.

Este módulo no ejecuta algoritmos. Su única responsabilidad es convertir un
archivo legible en un objeto Escenario válido y claro.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .modelos import Escenario


# Campos obligatorios del archivo de escenario. Si falta uno, el error menciona
# exactamente cuál campo falta, para que el usuario no tenga que adivinar.
CAMPOS_REQUERIDOS = (
    "nombre",
    "semilla",
    "familia",
    "opciones_por_categoria",
    "instancias_busqueda",
    "instancias_reservadas",
    "presupuesto_busqueda",
    "algoritmo",
)

# Familias permitidas en esta versión. Agregar una familia nueva requiere definir
# su generador, su evaluador y sus pruebas antes de incluirla aquí.
FAMILIAS_PERMITIDAS = ("independiente", "por_categoria")

# Algoritmos disponibles. Cada uno debe tener pruebas de correctitud, presupuesto
# y deducción documentada antes de entrar en esta lista.
ALGORITMOS_PERMITIDOS = (
    "enumeracion_uniforme",
    "backtracking_cota_independiente",
    "backtracking_cota_generica",
    "successive_halving",
    "busqueda_coordenadas",
    "reparto_uniforme_limitado",
    "muestreo_aleatorio",
    "ucb1",
    "busqueda_haz",
    "genetico",
)


def _entero_no_negativo(valor: Any, campo: str) -> int:
    """Convierte un valor a entero mayor o igual que cero.

    Se usa para semilla, instancias y presupuesto. Un valor inválido genera un
    mensaje con el nombre del campo, porque los errores genéricos dificultan la
    modificación manual del escenario.
    """
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise ValueError(f"El campo '{campo}' debe ser un número entero.")
    if valor < 0:
        raise ValueError(f"El campo '{campo}' no puede ser negativo.")
    return valor


def _entero_positivo(valor: Any, campo: str) -> int:
    """Convierte un valor a entero mayor que cero."""
    resultado = _entero_no_negativo(valor, campo)
    if resultado == 0:
        raise ValueError(f"El campo '{campo}' debe ser mayor que cero.")
    return resultado


def escenario_desde_diccionario(datos: dict[str, Any]) -> Escenario:
    """Construye un escenario validado desde un diccionario.

    parámetros:
        datos: Diccionario con los campos del archivo de escenario.

    devuelve:
        Un objeto Escenario listo para usarse.

    casos límite:
        - Campo faltante.
        - Opción de categoría en cero.
        - Familia o algoritmo no implementado.
        - Número de instancias o presupuesto inválido.
    """
    if not isinstance(datos, dict):
        raise ValueError("El escenario debe ser un objeto con campos nombrados.")

    faltantes = [campo for campo in CAMPOS_REQUERIDOS if campo not in datos]
    if faltantes:
        raise ValueError(f"Faltan campos en el escenario: {', '.join(faltantes)}")

    nombre = datos["nombre"]
    if not isinstance(nombre, str) or not nombre.strip():
        raise ValueError("El campo 'nombre' debe ser un texto no vacío.")

    semilla = _entero_no_negativo(datos["semilla"], "semilla")
    instancias_busqueda = _entero_positivo(
        datos["instancias_busqueda"], "instancias_busqueda"
    )
    instancias_reservadas = _entero_no_negativo(
        datos["instancias_reservadas"], "instancias_reservadas"
    )
    presupuesto = _entero_no_negativo(
        datos["presupuesto_busqueda"], "presupuesto_busqueda"
    )

    familia = datos["familia"]
    if not isinstance(familia, str) or familia not in FAMILIAS_PERMITIDAS:
        permitidas = ", ".join(FAMILIAS_PERMITIDAS)
        raise ValueError(f"La familia '{familia}' no está implementada. Permitidas: {permitidas}.")

    algoritmo = datos["algoritmo"]
    if not isinstance(algoritmo, str) or algoritmo not in ALGORITMOS_PERMITIDOS:
        permitidos = ", ".join(ALGORITMOS_PERMITIDOS)
        raise ValueError(f"El algoritmo '{algoritmo}' no está implementado. Permitidos: {permitidos}.")

    opciones_crudas = datos["opciones_por_categoria"]
    if not isinstance(opciones_crudas, list) or not opciones_crudas:
        raise ValueError("El campo 'opciones_por_categoria' debe ser una lista no vacía.")

    opciones = tuple(
        _entero_positivo(opcion, f"opciones_por_categoria[{posicion}]")
        for posicion, opcion in enumerate(opciones_crudas)
    )

    return Escenario(
        nombre=nombre.strip(),
        semilla=semilla,
        familia=familia,
        opciones_por_categoria=opciones,
        instancias_busqueda=instancias_busqueda,
        instancias_reservadas=instancias_reservadas,
        presupuesto_busqueda=presupuesto,
        algoritmo=algoritmo,
    )


def cargar_escenario(ruta: str | Path) -> Escenario:
    """Carga un escenario desde un archivo JSON.

    parámetros:
        ruta: Ruta del archivo de escenario.

    devuelve:
        Un objeto Escenario validado.

    caso límite:
        Si el archivo no existe o no tiene formato válido, el error indica la ruta.
    """
    ruta_archivo = Path(ruta)
    if not ruta_archivo.is_file():
        raise FileNotFoundError(f"No se encontró el archivo de escenario: {ruta_archivo}")

    try:
        # utf-8-sig acepta archivos con o sin marca de orden de bytes. Algunos
        # editores de Windows agregan esa marca al guardar JSON, y rechazarla
        # dificultaría modificaciones manuales sin aportar rigor técnico.
        with ruta_archivo.open("r", encoding="utf-8-sig") as archivo:
            datos = json.load(archivo)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"El archivo de escenario no tiene un formato JSON válido: {ruta_archivo}. "
            f"Detalle: {error.msg} en la línea {error.lineno}."
        ) from error

    return escenario_desde_diccionario(datos)
