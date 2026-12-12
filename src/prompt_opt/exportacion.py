"""Exportación de resultados a archivos legibles y auditables.

Este módulo no calcula métricas. Su responsabilidad es escribir exactamente los
datos entregados por la ejecución, sin editarlos ni inventar valores faltantes.

Archivos generados:
    - Una tabla en formato CSV para análisis posterior.
    - Un resumen en Markdown para lectura humana.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from .modelos import ResultadoEjecucion


# El orden de las columnas es fijo. Cambiarlo es seguro, pero debe hacerse junto
# con la prueba de integridad de resultados y la documentación de arquitectura.
CAMPOS_CSV = (    "escenario",
    "familia",
    "algoritmo",
    "semilla",
    "categorias",
    "opciones_maximas",
    "total_configuraciones",
    "instancias_busqueda",
    "instancias_reservadas",
    "presupuesto_busqueda",
    "ganador",
    "precision_busqueda",
    "precision_reservada",
    "consultas_nuevas",
    "consultas_reutilizadas",
    "consultas_reservadas",
    "tiempo_segundos",
    "completa",
    "estado",
    "modo_cota",
    "nodos_visitados",
    "hojas_evaluadas",
    "ramas_podadas",
    "consultas_evitadas",
    "operaciones_cota",
    "rondas_ejecutadas",
    "instancias_evaluadas_ganador",
    "iteraciones_coordenadas",
    "cambios_coordenadas",
    "tamano_muestra",
    "consultas_por_configuracion",
    "presupuesto_no_utilizado",
)


# Etiquetas legibles para las métricas internas. Sólo se escriben las claves que
# el algoritmo realmente reporta; así un resumen de enumeración no muestra
# rondas ni iteraciones en cero.
METRICAS_RESUMEN = (
    ("Modo de cota", "modo_cota"),
    ("Nodos visitados", "nodos_visitados"),
    ("Hojas evaluadas", "hojas_evaluadas"),
    ("Ramas podadas", "ramas_podadas"),
    ("Consultas evitadas por poda", "consultas_evitadas"),
    ("Operaciones de cota", "operaciones_cota"),
    ("Rondas de Successive Halving", "rondas_ejecutadas"),
    ("Instancias evaluadas del ganador", "instancias_evaluadas_ganador"),
    ("Muestra inicial de la primera ronda", "muestra_inicial"),
    ("Factor de crecimiento de la muestra", "factor"),
    ("Iteraciones de búsqueda por coordenadas", "iteraciones_coordenadas"),
    ("Cambios de coordenadas", "cambios_coordenadas"),
    ("Tamaño de muestra por evaluación", "tamano_muestra"),
    ("Evaluaciones totales de la búsqueda local", "evaluaciones_totales"),
    ("Consultas por configuración en reparto uniforme", "consultas_por_configuracion"),
    ("Presupuesto no utilizado", "presupuesto_no_utilizado"),
    ("Consultas requeridas por la política", "consultas_requeridas"),
    ("Política de reparto", "politica"),
)


def _nombre_seguro(nombre: str) -> str:
    """Convierte un nombre de escenario en un nombre de archivo seguro.

    Los espacios y signos se reemplazan por guiones bajos. Esto evita rutas
    problemáticas sin cambiar el nombre visible dentro de los reportes.
    """
    return re.sub(r"[^A-Za-z0-9_-]+", "_", nombre).strip("_") or "escenario"


def fila_desde_resultado(resultado: ResultadoEjecucion) -> dict[str, object]:
    """Convierte un resultado en la fila que se escribe en la tabla CSV.

    caso límite:
        Si no hay ganador, se escribe el texto "sin_ganador" en lugar de dejar un
        campo vacío. Así la tabla sigue siendo explícita.
    """
    return {
        "escenario": resultado.escenario,
        "familia": resultado.familia,
        "algoritmo": resultado.algoritmo,
        "semilla": resultado.semilla,
        "categorias": resultado.categorias,
        "opciones_maximas": resultado.opciones_maximas,
        "total_configuraciones": resultado.total_configuraciones,
        "instancias_busqueda": resultado.instancias_busqueda,
        "instancias_reservadas": resultado.instancias_reservadas,
        "presupuesto_busqueda": resultado.presupuesto_busqueda,
        "ganador": resultado.ganador.identificador if resultado.ganador else "sin_ganador",
        "precision_busqueda": f"{resultado.precision_busqueda:.6f}" if resultado.ganador else "",
        "precision_reservada": f"{resultado.precision_reservada:.6f}" if resultado.consultas_reservadas else "",
        "consultas_nuevas": resultado.consultas_nuevas,
        "consultas_reutilizadas": resultado.consultas_reutilizadas,
        "consultas_reservadas": resultado.consultas_reservadas,
        "tiempo_segundos": f"{resultado.tiempo_segundos:.6f}",
        "completa": "si" if resultado.completa else "no",
        "estado": resultado.estado,
        "modo_cota": str(resultado.detalle.get("modo_cota", "no_aplica")),
        "nodos_visitados": resultado.detalle.get("nodos_visitados", 0),
        "hojas_evaluadas": resultado.detalle.get("hojas_evaluadas", 0),
        "ramas_podadas": resultado.detalle.get("ramas_podadas", 0),
        "consultas_evitadas": resultado.detalle.get("consultas_evitadas", 0),
        "operaciones_cota": resultado.detalle.get("operaciones_cota", 0),
        "rondas_ejecutadas": resultado.detalle.get("rondas_ejecutadas", 0),
        "instancias_evaluadas_ganador": resultado.detalle.get(
            "instancias_evaluadas_ganador", 0
        ),
        "iteraciones_coordenadas": resultado.detalle.get("iteraciones_coordenadas", 0),
        "cambios_coordenadas": resultado.detalle.get("cambios_coordenadas", 0),
        "tamano_muestra": resultado.detalle.get("tamano_muestra", 0),
        "consultas_por_configuracion": resultado.detalle.get(
            "consultas_por_configuracion", 0
        ),
        "presupuesto_no_utilizado": resultado.detalle.get("presupuesto_no_utilizado", 0),
    }


def exportar_csv(resultado: ResultadoEjecucion, carpeta: str | Path) -> Path:
    """Escribe la fila de resultado en un archivo CSV.

    parámetros:
        resultado: Resultado de una ejecución completa.
        carpeta: Carpeta de salida. Se crea si no existe.

    devuelve:
        Ruta del archivo CSV generado.
    """
    carpeta_salida = Path(carpeta)
    carpeta_salida.mkdir(parents=True, exist_ok=True)
    ruta = carpeta_salida / f"resultados_{_nombre_seguro(resultado.escenario)}.csv"

    with ruta.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=CAMPOS_CSV)
        escritor.writeheader()
        escritor.writerow(fila_desde_resultado(resultado))

    return ruta


def exportar_resumen(resultado: ResultadoEjecucion, carpeta: str | Path) -> Path:
    """Escribe un resumen técnico en lenguaje natural.

    El resumen no sustituye al informe final. Su propósito es verificar una
    corrida concreta sin abrir el código.
    """
    carpeta_salida = Path(carpeta)
    carpeta_salida.mkdir(parents=True, exist_ok=True)
    ruta = carpeta_salida / f"resumen_{_nombre_seguro(resultado.escenario)}.md"

    ganador = resultado.ganador.identificador if resultado.ganador else "sin_ganador"
    opciones = ", ".join(str(opcion) for opcion in (resultado.ganador.opciones if resultado.ganador else ()))
    completa = "sí" if resultado.completa else "no"

    lineas_metricas = [
        f"- {etiqueta}: {resultado.detalle[clave]}."
        for etiqueta, clave in METRICAS_RESUMEN
        if clave in resultado.detalle
    ]
    if not lineas_metricas:
        lineas_metricas = [
            "- No aplica: este algoritmo no reporta métricas internas adicionales."
        ]

    contenido = [
        f"# Resumen de la ejecución: {resultado.escenario}",
        "",
        "## Estado",
        "",
        f"- Estado: {resultado.estado}.",
        f"- Búsqueda completa: {completa}.",
        f"- Mensaje: {resultado.mensaje}",
        "",
        "## Parámetros",
        "",
        f"- Familia de instancias: {resultado.familia}.",
        f"- Algoritmo: {resultado.algoritmo}.",
        f"- Semilla: {resultado.semilla}.",
        f"- Categorías: {resultado.categorias}.",
        f"- Opciones máximas por categoría: {resultado.opciones_maximas}.",
        f"- Configuraciones N: {resultado.total_configuraciones}.",
        f"- Instancias de búsqueda M: {resultado.instancias_busqueda}.",
        f"- Instancias reservadas H: {resultado.instancias_reservadas}.",
        f"- Presupuesto de búsqueda B: {resultado.presupuesto_busqueda}.",
        "",
        "## Resultado",
        "",
        f"- Ganador: {ganador}.",
        f"- Opciones del ganador: {opciones if opciones else 'no aplica'}.",
        f"- Precisión de búsqueda: {resultado.precision_busqueda:.6f}." if resultado.ganador else "- Precisión de búsqueda sin medir.",
        f"- Precisión reservada: {resultado.precision_reservada:.6f}." if resultado.consultas_reservadas else "- Precisión reservada sin medir.",
        f"- Consultas nuevas de búsqueda: {resultado.consultas_nuevas}.",
        f"- Consultas reutilizadas: {resultado.consultas_reutilizadas}.",
        f"- Consultas reservadas: {resultado.consultas_reservadas}.",
        f"- Tiempo de búsqueda: {resultado.tiempo_segundos:.6f} segundos.",
        "",
        "## Métricas del algoritmo",
        "",
        *lineas_metricas,
        "",
        "## Lectura del resultado",
        "",
        "La precisión de búsqueda se usa para elegir el ganador. La precisión",
        "reservada se calcula después de la elección y no influye en la decisión.",
        "El tiempo puede variar entre corridas; el ganador, la precisión y el número",
        "de consultas deben mantenerse cuando la semilla y el escenario no cambian.",
    ]

    ruta.write_text("\n".join(contenido) + "\n", encoding="utf-8")
    return ruta


def exportar_resultado(
    resultado: ResultadoEjecucion,
    carpeta: str | Path,
) -> tuple[Path, Path]:
    """Escribe la tabla CSV y el resumen de una ejecución.

    devuelve:
        Rutas del archivo CSV y del resumen, en ese orden.
    """
    ruta_csv = exportar_csv(resultado, carpeta)
    ruta_resumen = exportar_resumen(resultado, carpeta)
    return ruta_csv, ruta_resumen
