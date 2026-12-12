"""Punto de entrada del panel local de resultados.

Uso:
    python generar_panel.py [carpeta_resultados] [carpeta_salida]

Por omisión lee resultados/ y escribe panel/. No requiere servidor ni internet.
"""

from pathlib import Path
import sys

CARPETA_RAIZ = Path(__file__).resolve().parent
CARPETA_FUENTE = CARPETA_RAIZ / "src"
if str(CARPETA_FUENTE) not in sys.path:
    sys.path.insert(0, str(CARPETA_FUENTE))

from prompt_opt.panel import generar_panel

if __name__ == "__main__":
    carpeta_resultados = sys.argv[1] if len(sys.argv) > 1 else "resultados"
    carpeta_salida = sys.argv[2] if len(sys.argv) > 2 else "panel"
    ruta = generar_panel(carpeta_resultados, carpeta_salida)
    print(f"Panel generado: {ruta}")
    print("Ábrelo con doble clic o desde el navegador; no necesita servidor.")
