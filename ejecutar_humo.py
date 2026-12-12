"""Punto de entrada simple para la corrida de humo del proyecto.

Este archivo existe para que no sea necesario instalar el paquete ni configurar
rutas de importación manualmente. El programa sigue siendo local y aislado.
"""

from pathlib import Path
import sys

# Se agrega la carpeta src a la ruta de importación. Es la única decisión técnica
# de este archivo; el resto del trabajo lo hace el módulo de ejecución.
CARPETA_RAIZ = Path(__file__).resolve().parent
CARPETA_FUENTE = CARPETA_RAIZ / "src"
if str(CARPETA_FUENTE) not in sys.path:
    sys.path.insert(0, str(CARPETA_FUENTE))

from prompt_opt.ejecucion import main

if __name__ == "__main__":
    raise SystemExit(main())
