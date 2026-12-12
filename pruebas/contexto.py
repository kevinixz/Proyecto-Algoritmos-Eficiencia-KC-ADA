"""Preparación de rutas para las pruebas.

Las pruebas se ejecutan desde la carpeta del proyecto. Este módulo agrega la
carpeta src a la ruta de importación, de modo que no es necesario instalar el
paquete ni usar variables de entorno.
"""

from pathlib import Path
import sys

CARPETA_RAIZ = Path(__file__).resolve().parents[1]
CARPETA_FUENTE = CARPETA_RAIZ / "src"


def agregar_ruta_fuente() -> None:
    """Agrega la carpeta src a sys.path si todavía no está."""
    if str(CARPETA_FUENTE) not in sys.path:
        sys.path.insert(0, str(CARPETA_FUENTE))


agregar_ruta_fuente()
