"""Coordinación de una corrida completa del proyecto.

Este módulo une todas las piezas: escenario, catálogo, instancias, evaluador,
presupuesto, algoritmo, validación reservada y exportación.

Regla de conjuntos:
    El conjunto reservado nunca se entrega al algoritmo durante la búsqueda.
    Después de elegir el ganador, se evalúa y se contabiliza por separado.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from .algoritmos import obtener_algoritmo
from .catalogo import construir_catalogo
from .configuracion import cargar_escenario
from .evaluador import EvaluadorSintetico
from .exportacion import exportar_resultado
from .instancias import generar_conjuntos
from .modelos import ResultadoEjecucion
from .presupuesto import PresupuestoAgotadoError, PresupuestoInsuficienteError, RegistroPresupuesto


def ejecutar_escenario(
    ruta_escenario: str | Path,
    carpeta_resultados: str | Path = "resultados",
) -> ResultadoEjecucion:
    """Ejecuta un escenario completo y exporta sus resultados.

    parámetros:
        ruta_escenario: Ruta del archivo JSON con los parámetros.
        carpeta_resultados: Carpeta donde se escriben la tabla y el resumen.

    devuelve:
        Un ResultadoEjecucion con el estado final de la corrida.

    caso límite:
        Si el presupuesto no alcanza para la política del algoritmo, se devuelve
        un resultado con estado "presupuesto_insuficiente" y se exporta la razón.
        Se conservan las consultas efectivamente consumidas antes de la parada.
    """
    escenario = cargar_escenario(ruta_escenario)
    catalogo = construir_catalogo(escenario.opciones_por_categoria)
    busqueda, reservado = generar_conjuntos(escenario)
    evaluador = EvaluadorSintetico(escenario.familia)
    presupuesto = RegistroPresupuesto(escenario.presupuesto_busqueda)
    algoritmo = obtener_algoritmo(escenario.algoritmo)

    inicio = time.perf_counter()
    try:
        resultado_algoritmo = algoritmo.buscar(
            catalogo=catalogo,
            instancias=busqueda,
            evaluador=evaluador,
            presupuesto=presupuesto,
            escenario=escenario.nombre,
            semilla=escenario.semilla,
        )
        if resultado_algoritmo.ganador is None:
            raise PresupuestoInsuficienteError("El presupuesto no permite seleccionar un candidato evaluado.")
    except (PresupuestoInsuficienteError, PresupuestoAgotadoError) as error:
        # La política de esta versión es no ejecutar una enumeración incompleta.
        # Así el reporte nunca presenta un ganador como si la búsqueda fuera exacta.
        resultado = ResultadoEjecucion(
            escenario=escenario.nombre,
            familia=escenario.familia,
            algoritmo=escenario.algoritmo,
            semilla=escenario.semilla,
            categorias=len(catalogo.categorias),
            opciones_maximas=max(escenario.opciones_por_categoria),
            total_configuraciones=catalogo.total_configuraciones,
            instancias_busqueda=escenario.instancias_busqueda,
            instancias_reservadas=escenario.instancias_reservadas,
            presupuesto_busqueda=escenario.presupuesto_busqueda,
            ganador=None,
            precision_busqueda=0.0,
            precision_reservada=0.0,
            consultas_nuevas=presupuesto.consultas_nuevas,
            consultas_reutilizadas=presupuesto.consultas_reutilizadas,
            consultas_reservadas=0,
            tiempo_segundos=time.perf_counter() - inicio,
            completa=False,
            estado="presupuesto_insuficiente",
            mensaje=str(error),
        )
        exportar_resultado(resultado, carpeta_resultados)
        return resultado

    # La evaluación reservada se hace después de la selección. No usa el
    # presupuesto de búsqueda, pero se cuenta para que el reporte sea transparente.
    ganador = resultado_algoritmo.ganador
    if ganador is None:
        raise RuntimeError("El algoritmo terminó sin ganador, lo que indica un error interno.")

    aciertos_reservados = sum(
        1 for instancia in reservado if evaluador.acierta(ganador, instancia)
    )
    precision_reservada = (
        aciertos_reservados / len(reservado) if reservado else 0.0
    )

    resultado = ResultadoEjecucion(
        escenario=escenario.nombre,
        familia=escenario.familia,
        algoritmo=resultado_algoritmo.algoritmo,
        semilla=escenario.semilla,
        categorias=len(catalogo.categorias),
        opciones_maximas=max(escenario.opciones_por_categoria),
        total_configuraciones=catalogo.total_configuraciones,
        instancias_busqueda=escenario.instancias_busqueda,
        instancias_reservadas=escenario.instancias_reservadas,
        presupuesto_busqueda=escenario.presupuesto_busqueda,
        ganador=ganador,
        precision_busqueda=resultado_algoritmo.precision_busqueda,
        precision_reservada=precision_reservada,
        consultas_nuevas=resultado_algoritmo.consultas_nuevas,
        consultas_reutilizadas=resultado_algoritmo.consultas_reutilizadas,
        consultas_reservadas=len(reservado),
        tiempo_segundos=resultado_algoritmo.tiempo_segundos,
        completa=resultado_algoritmo.completa,
        estado="completada" if resultado_algoritmo.completa else "busqueda_incompleta",
        mensaje=(
            "La búsqueda terminó y el ganador fue evaluado en el conjunto reservado."
            if resultado_algoritmo.completa
            else "La búsqueda se detuvo por presupuesto o límite de iteraciones; el ganador es la mejor solución disponible, no un óptimo garantizado."
        ),
        detalle=resultado_algoritmo.detalle,
    )

    exportar_resultado(resultado, carpeta_resultados)
    return resultado


def _construir_parser() -> argparse.ArgumentParser:
    """Construye el lector de opciones de la ejecución.

    Las rutas tienen valores predeterminados para que una corrida básica no
    requiera argumentos opcionales.
    """
    parser = argparse.ArgumentParser(
        description="Ejecuta un escenario de búsqueda de configuraciones de prompts."
    )
    parser.add_argument(
        "--escenario",
        default="configuracion/escenario_humo.json",
        help="Ruta del archivo JSON con los parámetros del escenario.",
    )
    parser.add_argument(
        "--resultados",
        default="resultados",
        help="Carpeta donde se escriben la tabla y el resumen.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada del programa.

    devuelve:
        Cero si la corrida terminó correctamente y dos si el presupuesto fue
        insuficiente. Cualquier otro error se propaga para no ocultar la causa.
    """
    argumentos = _construir_parser().parse_args(argv)
    resultado = ejecutar_escenario(argumentos.escenario, argumentos.resultados)

    print(f"Estado: {resultado.estado}")
    print(f"Escenario: {resultado.escenario}")
    print(f"Mensaje: {resultado.mensaje}")
    if resultado.ganador:
        print(f"Ganador: {resultado.ganador.identificador}")
        print(f"Precision de búsqueda: {resultado.precision_busqueda:.6f}")
        print(f"Precision reservada: {resultado.precision_reservada:.6f}")
    print(f"Consultas nuevas: {resultado.consultas_nuevas}")
    print(f"Consultas reservadas: {resultado.consultas_reservadas}")

    return 0 if resultado.estado == "completada" else 2
