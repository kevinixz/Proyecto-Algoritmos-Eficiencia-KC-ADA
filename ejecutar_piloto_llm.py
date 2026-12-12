"""Punto de entrada del piloto opcional con un modelo de lenguaje real.

Ejemplos de uso:
    python ejecutar_piloto_llm.py --proveedor ollama --modelo llama3.2:1b
    python ejecutar_piloto_llm.py --proveedor openai --modelo gpt-4o-mini

El piloto no reemplaza al experimento sintético. Sirve para comprobar el flujo
completo contra un modelo real y para comparar configuraciones en un conjunto
pequeño de preguntas.
"""

from pathlib import Path
import argparse
import sys

CARPETA_RAIZ = Path(__file__).resolve().parent
CARPETA_FUENTE = CARPETA_RAIZ / "src"
if str(CARPETA_FUENTE) not in sys.path:
    sys.path.insert(0, str(CARPETA_FUENTE))

from prompt_opt.llm import (
    PREGUNTAS_DEMO,
    ClienteOllama,
    ClienteOpenAICompatible,
    ejecutar_piloto_llm,
    exportar_piloto_llm,
)


def _argumentos() -> argparse.Namespace:
    analizador = argparse.ArgumentParser(
        description="Piloto de búsqueda de prompts contra un modelo de lenguaje."
    )
    analizador.add_argument(
        "--proveedor",
        choices=("ollama", "openai"),
        required=True,
        help="Servicio que se usará para las respuestas.",
    )
    analizador.add_argument(
        "--modelo",
        required=True,
        help="Nombre exacto del modelo, por ejemplo llama3.2:1b o gpt-4o-mini.",
    )
    analizador.add_argument(
        "--base-url",
        default=None,
        help="URL base opcional. Por omisión se usa la del proveedor.",
    )
    analizador.add_argument(
        "--preguntas",
        type=int,
        default=len(PREGUNTAS_DEMO),
        help=f"Cantidad de preguntas del conjunto de demostración (máximo {len(PREGUNTAS_DEMO)}).",
    )
    analizador.add_argument(
        "--presupuesto",
        type=int,
        default=None,
        help="Consultas máximas. Por omisión se usa el total requerido por la enumeración.",
    )
    analizador.add_argument(
        "--salida",
        default="resultados_llm",
        help="Carpeta de salida del piloto.",
    )
    return analizador.parse_args()


def main() -> int:
    argumentos = _argumentos()
    if argumentos.preguntas < 1 or argumentos.preguntas > len(PREGUNTAS_DEMO):
        print(
            f"La cantidad de preguntas debe estar entre 1 y {len(PREGUNTAS_DEMO)}.",
            file=sys.stderr,
        )
        return 2

    preguntas = PREGUNTAS_DEMO[: argumentos.preguntas]

    try:
        if argumentos.proveedor == "ollama":
            cliente = ClienteOllama(
                argumentos.modelo,
                base_url=argumentos.base_url or "http://localhost:11434",
            )
        else:
            cliente = ClienteOpenAICompatible(
                argumentos.modelo,
                base_url=argumentos.base_url or "https://api.openai.com/v1",
            )
    except ValueError as error:
        print(f"No se puede iniciar el cliente: {error}", file=sys.stderr)
        return 2

    try:
        resultado = ejecutar_piloto_llm(
            cliente,
            preguntas=preguntas,
            presupuesto=argumentos.presupuesto,
        )
    except (RuntimeError, ValueError) as error:
        print(f"El piloto no pudo completarse: {error}", file=sys.stderr)
        return 1

    rutas = exportar_piloto_llm(resultado, argumentos.salida)
    mejor = resultado["mejor"]
    print(f"Proveedor: {resultado['proveedor']}")
    print(f"Modelo: {resultado['modelo']}")
    print(f"Preguntas: {resultado['preguntas']}")
    print(f"Consultas nuevas: {resultado['consultas_nuevas']}")
    print(f"Mejor configuración: {mejor['identificador']}")
    print(f"Opciones: {mejor['opciones']}")
    print(f"Precisión: {float(mejor['precision']):.6f}")
    print("Archivos generados:")
    for ruta in rutas:
        print(f"- {ruta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
