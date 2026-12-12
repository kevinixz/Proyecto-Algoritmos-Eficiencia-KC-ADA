"""Punto de entrada para el experimento de crecimiento.

Este archivo mantiene la ejecución local y evita configurar rutas de importación
manualmente. El experimento usa el archivo de parámetros en configuracion.
"""

from pathlib import Path
import sys

CARPETA_RAIZ = Path(__file__).resolve().parent
CARPETA_FUENTE = CARPETA_RAIZ / "src"
if str(CARPETA_FUENTE) not in sys.path:
    sys.path.insert(0, str(CARPETA_FUENTE))

from prompt_opt.experimentos import ejecutar_experimento

if __name__ == "__main__":
    ruta_configuracion = (
        sys.argv[1] if len(sys.argv) > 1 else "configuracion/experimento_crecimiento.json"
    )
    carpeta_resultados = sys.argv[2] if len(sys.argv) > 2 else "resultados"
    crudo, resumen, graficas = ejecutar_experimento(ruta_configuracion, carpeta_resultados)

    print(f"Tabla cruda: {crudo}")
    print(f"Tabla resumida: {resumen}")
    print("Gráficas generadas:")
    for grafica in graficas:
        print(f"- {grafica}")
