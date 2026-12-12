"""Ejecución del experimento de crecimiento y comparación de presupuesto.

El experimento tiene dos partes:

1. Crecimiento:
   Cinco valores de K generan cinco tamaños N. Para cada tamaño se ejecutan la
   enumeración exhaustiva, Backtracking con cota independiente, Successive
   Halving y búsqueda por coordenadas. Se usan treinta semillas por tamaño.

2. Comparación de presupuesto:
   Con N igual a 32 y presupuesto efectivo de 96 consultas se comparan el
   reparto uniforme limitado y Successive Halving durante treinta semillas,
   usando la enumeración exhaustiva como referencia exacta.

El experimento escribe:
- Una tabla cruda con todas las corridas.
- Una tabla resumida con medianas y tasa de recuperación del óptimo.
- Gráficas SVG de tiempo, consultas, poda y calidad.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import median
from typing import Any

from .algoritmos import obtener_algoritmo
from .catalogo import construir_catalogo
from .estadistica import cinco_numeros
from .evaluador import EvaluadorSintetico
from .graficas import graficar_barras, graficar_lineas, mediana
from .instancias import GeneradorInstancias
from .modelos import Configuracion, ResultadoAlgoritmo
from .presupuesto import RegistroPresupuesto


CAMPOS_EXPERIMENTO = (
    "experimento",
    "algoritmo",
    "semilla",
    "k_opciones",
    "categorias",
    "total_configuraciones",
    "instancias_busqueda",
    "instancias_reservadas",
    "presupuesto_busqueda",
    "consultas_nuevas",
    "consultas_reutilizadas",
    "tiempo_segundos",
    "precision_busqueda",
    "precision_reservada",
    "precision_optimo",
    "diferencia_optimo",
    "ganador",
    "es_optimo",
    "completa",
    "modo_cota",
    "nodos_visitados",
    "hojas_evaluadas",
    "ramas_podadas",
    "consultas_evitadas",
    "rondas_ejecutadas",
    "iteraciones_coordenadas",
)

CAMPOS_RESUMEN = (
    "experimento",
    "algoritmo",
    "k_opciones",
    "total_configuraciones",
    "semillas",
    "mediana_tiempo_segundos",
    "minimo_tiempo_segundos",
    "percentil25_tiempo_segundos",
    "percentil75_tiempo_segundos",
    "maximo_tiempo_segundos",
    "mediana_consultas_nuevas",
    "mediana_precision_busqueda",
    "minimo_precision_busqueda",
    "percentil25_precision_busqueda",
    "percentil75_precision_busqueda",
    "maximo_precision_busqueda",
    "mediana_precision_reservada",
    "minimo_precision_reservada",
    "percentil25_precision_reservada",
    "percentil75_precision_reservada",
    "maximo_precision_reservada",
    "mediana_diferencia_optimo",
    "tasa_optimo",
)

CAMPOS_CALENDARIO = (
    "experimento",
    "semilla",
    "k_opciones",
    "categorias",
    "total_configuraciones",
    "ronda",
    "candidatos_evaluados",
    "instancias_nuevas",
    "consultas_nuevas",
    "sobrevivientes",
    "sobrevivientes_indices",
)


def _cargar_configuracion(ruta: str | Path) -> dict[str, Any]:
    """Carga y valida el archivo JSON del experimento."""
    ruta_archivo = Path(ruta)
    if not ruta_archivo.is_file():
        raise FileNotFoundError(f"No se encontró el archivo de experimento: {ruta_archivo}")

    with ruta_archivo.open("r", encoding="utf-8-sig") as archivo:
        datos = json.load(archivo)

    campos = (
        "nombre",
        "familia",
        "categorias",
        "opciones_por_categoria",
        "instancias_busqueda",
        "instancias_reservadas",
        "semillas",
        "semillas_peor_cota",
        "algoritmo_referencia",
        "algoritmo_exacto_poda",
        "algoritmo_peor_cota",
        "algoritmos_heuristicas",
        "comparacion_presupuesto",
    )
    faltantes = [campo for campo in campos if campo not in datos]
    if faltantes:
        raise ValueError(f"Faltan campos del experimento: {', '.join(faltantes)}")
    return datos


def _precision_en_lote(
    ganador: Configuracion,
    instancias: list,
    evaluador: EvaluadorSintetico,
) -> float:
    """Mide la precisión de auditoría fuera del presupuesto y tiempo de búsqueda."""
    if not instancias:
        return 0.0
    aciertos = sum(1 for instancia in instancias if evaluador.acierta(ganador, instancia))
    return aciertos / len(instancias)


def _filas_calendario(
    resultado: ResultadoAlgoritmo,
    experimento: str,
    semilla: int,
    k_opciones: int,
    categorias: int,
) -> list[dict[str, object]]:
    """Convierte el detalle por rondas de Successive Halving en filas auditables.

    Sólo produce filas si el resultado contiene la clave ``rondas``. Así la misma
    función puede llamarse para cualquier algoritmo sin inventar calendarios.
    """
    rondas = resultado.detalle.get("rondas")
    if not isinstance(rondas, list):
        return []

    filas: list[dict[str, object]] = []
    for ronda in rondas:
        if not isinstance(ronda, dict):
            continue
        indices = ronda.get("sobrevivientes_indices", [])
        filas.append(
            {
                "experimento": experimento,
                "semilla": semilla,
                "k_opciones": k_opciones,
                "categorias": categorias,
                "total_configuraciones": resultado.total_configuraciones,
                "ronda": ronda.get("ronda", 0),
                "candidatos_evaluados": ronda.get("candidatos_evaluados", 0),
                "instancias_nuevas": ronda.get("instancias_nuevas", 0),
                "consultas_nuevas": ronda.get("consultas_nuevas", 0),
                "sobrevivientes": ronda.get("sobrevivientes", 0),
                "sobrevivientes_indices": ";".join(str(indice) for indice in indices),
            }
        )
    return filas


def _fila(
    experimento: str,
    resultado: ResultadoAlgoritmo,
    semilla: int,
    k_opciones: int,
    categorias: int,
    instancias_reservadas: int,
    precision_reservada: float,
    precision_optimo: float,
    precision_busqueda_completa: float,
    calendario: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    """Convierte un resultado de algoritmo en una fila del experimento."""
    ganador = resultado.ganador
    if ganador is None:
        raise RuntimeError("Un resultado de experimento no puede quedar sin ganador.")

    if calendario is not None:
        calendario.extend(
            _filas_calendario(resultado, experimento, semilla, k_opciones, categorias)
        )

    detalle = resultado.detalle
    diferencia = float(precision_optimo) - precision_busqueda_completa
    if diferencia < 0:
        raise ValueError("El ganador supera la referencia exacta en el mismo lote.")
    return {
        "experimento": experimento,
        "algoritmo": resultado.algoritmo,
        "semilla": semilla,
        "k_opciones": k_opciones,
        "categorias": categorias,
        "total_configuraciones": resultado.total_configuraciones,
        "instancias_busqueda": resultado.instancias_busqueda,
        "instancias_reservadas": instancias_reservadas,
        "presupuesto_busqueda": resultado.presupuesto_busqueda,
        "consultas_nuevas": resultado.consultas_nuevas,
        "consultas_reutilizadas": resultado.consultas_reutilizadas,
        "tiempo_segundos": f"{resultado.tiempo_segundos:.9f}",
        "precision_busqueda": f"{precision_busqueda_completa:.6f}",
        "precision_reservada": f"{precision_reservada:.6f}",
        "precision_optimo": f"{float(precision_optimo):.6f}",
        "diferencia_optimo": f"{diferencia:.6f}",
        "ganador": ganador.identificador,
        "es_optimo": "si" if diferencia == 0.0 else "no",
        "completa": "si" if resultado.completa else "no",
        "modo_cota": detalle.get("modo_cota", "no_aplica"),
        "nodos_visitados": detalle.get("nodos_visitados", 0),
        "hojas_evaluadas": detalle.get("hojas_evaluadas", 0),
        "ramas_podadas": detalle.get("ramas_podadas", 0),
        "consultas_evitadas": detalle.get("consultas_evitadas", 0),
        "rondas_ejecutadas": detalle.get("rondas_ejecutadas", 0),
        "iteraciones_coordenadas": detalle.get("iteraciones_coordenadas", 0),
    }


def _ejecutar_algoritmo(
    nombre: str,
    catalogo,
    busqueda,
    evaluador,
    presupuesto,
    semilla: int,
    escenario: str,
) -> ResultadoAlgoritmo:
    """Ejecuta un algoritmo con la interfaz común del proyecto."""
    algoritmo = obtener_algoritmo(nombre)
    return algoritmo.buscar(
        catalogo=catalogo,
        instancias=busqueda,
        evaluador=evaluador,
        presupuesto=presupuesto,
        escenario=escenario,
        semilla=semilla,
    )


def ejecutar_experimento(
    ruta_configuracion: str | Path,
    carpeta_resultados: str | Path = "resultados",
) -> tuple[Path, Path, list[Path]]:
    """Ejecuta el experimento completo y genera tablas y gráficas.

    devuelve:
        Rutas del archivo crudo, del resumen y de las gráficas generadas.
    """
    configuracion = _cargar_configuracion(ruta_configuracion)
    carpeta = Path(carpeta_resultados)
    carpeta.mkdir(parents=True, exist_ok=True)
    carpeta_graficas = carpeta / "graficas"
    carpeta_graficas.mkdir(parents=True, exist_ok=True)

    filas: list[dict[str, object]] = []
    calendario: list[dict[str, object]] = []
    familia = str(configuracion["familia"])
    categorias = int(configuracion["categorias"])
    m_crecimiento = int(configuracion["instancias_busqueda"])
    h_crecimiento = int(configuracion["instancias_reservadas"])
    semillas = [int(semilla) for semilla in configuracion["semillas"]]
    semillas_peor = {int(semilla) for semilla in configuracion["semillas_peor_cota"]}
    nombre_experimento = str(configuracion["nombre"])

    for k_opciones in configuracion["opciones_por_categoria"]:
        k = int(k_opciones)
        opciones = tuple(k for _ in range(categorias))
        catalogo = construir_catalogo(opciones)
        n = catalogo.total_configuraciones
        presupuesto_maximo = n * m_crecimiento

        for semilla in semillas:
            generador = GeneradorInstancias(semilla, familia)
            busqueda = generador.generar("busqueda", m_crecimiento, opciones)
            reservadas = generador.generar("reservado", h_crecimiento, opciones)
            evaluador = EvaluadorSintetico(familia)

            registro = RegistroPresupuesto(presupuesto_maximo)
            referencia = _ejecutar_algoritmo(
                str(configuracion["algoritmo_referencia"]),
                catalogo,
                busqueda,
                evaluador,
                registro,
                semilla,
                nombre_experimento,
            )
            if referencia.ganador is None:
                raise RuntimeError("La referencia exacta no devolvió ganador.")
            ganador_optimo = referencia.ganador

            filas.append(
                _fila(
                    nombre_experimento,
                    referencia,
                    semilla,
                    k,
                    categorias,
                    h_crecimiento,
                    _precision_en_lote(ganador_optimo, reservadas, evaluador),
                    referencia.precision_busqueda,
                    referencia.precision_busqueda,
                    calendario,
                )
            )

            nombre_poda = str(configuracion["algoritmo_exacto_poda"])
            registro_poda = RegistroPresupuesto(presupuesto_maximo)
            resultado_poda = _ejecutar_algoritmo(
                nombre_poda, catalogo, busqueda, evaluador, registro_poda, semilla, nombre_experimento
            )
            if resultado_poda.ganador is None:
                raise RuntimeError("Backtracking no devolvió ganador.")
            filas.append(
                _fila(
                    nombre_experimento,
                    resultado_poda,
                    semilla,
                    k,
                    categorias,
                    h_crecimiento,
                    _precision_en_lote(resultado_poda.ganador, reservadas, evaluador),
                    referencia.precision_busqueda,
                    _precision_en_lote(resultado_poda.ganador, busqueda, evaluador),
                    calendario,
                )
            )

            for nombre_heuristica in configuracion["algoritmos_heuristicas"]:
                registro_heuristica = RegistroPresupuesto(presupuesto_maximo)
                resultado_heuristica = _ejecutar_algoritmo(
                    str(nombre_heuristica),
                    catalogo,
                    busqueda,
                    evaluador,
                    registro_heuristica,
                    semilla,
                    nombre_experimento,
                )
                if resultado_heuristica.ganador is None:
                    raise RuntimeError(f"{nombre_heuristica} no devolvió ganador.")
                filas.append(
                    _fila(
                        nombre_experimento,
                        resultado_heuristica,
                        semilla,
                        k,
                        categorias,
                        h_crecimiento,
                        _precision_en_lote(resultado_heuristica.ganador, reservadas, evaluador),
                        referencia.precision_busqueda,
                        _precision_en_lote(resultado_heuristica.ganador, busqueda, evaluador),
                        calendario,
                    )
                )

            if semilla in semillas_peor:
                registro_peor = RegistroPresupuesto(presupuesto_maximo)
                resultado_peor = _ejecutar_algoritmo(
                    str(configuracion["algoritmo_peor_cota"]),
                    catalogo,
                    busqueda,
                    evaluador,
                    registro_peor,
                    semilla,
                    nombre_experimento,
                )
                if resultado_peor.ganador is None:
                    raise RuntimeError("La cota genérica no devolvió ganador.")
                filas.append(
                    _fila(
                        nombre_experimento,
                        resultado_peor,
                        semilla,
                        k,
                        categorias,
                        h_crecimiento,
                        _precision_en_lote(resultado_peor.ganador, reservadas, evaluador),
                        referencia.precision_busqueda,
                        _precision_en_lote(resultado_peor.ganador, busqueda, evaluador),
                        calendario,
                    )
                )

    comparacion = configuracion["comparacion_presupuesto"]
    k_comparacion = int(comparacion["opciones_por_categoria"])
    opciones_comparacion = tuple(k_comparacion for _ in range(categorias))
    m_comparacion = int(comparacion["instancias_busqueda"])
    h_comparacion = int(comparacion["instancias_reservadas"])
    presupuesto_comparacion = int(comparacion["presupuesto_busqueda"])
    nombre_uniforme = str(comparacion["algoritmo_uniforme"])
    nombre_adaptativo = str(comparacion["algoritmo_adaptativo"])

    for semilla in semillas:
        generador = GeneradorInstancias(semilla, familia)
        busqueda = generador.generar("busqueda", m_comparacion, opciones_comparacion)
        reservadas = generador.generar("reservado", h_comparacion, opciones_comparacion)
        evaluador = EvaluadorSintetico(familia)
        catalogo = construir_catalogo(opciones_comparacion)

        registro_referencia = RegistroPresupuesto(catalogo.total_configuraciones * m_comparacion)
        referencia = _ejecutar_algoritmo(
            str(configuracion["algoritmo_referencia"]),
            catalogo,
            busqueda,
            evaluador,
            registro_referencia,
            semilla,
            "comparacion_presupuesto",
        )
        if referencia.ganador is None:
            raise RuntimeError("La referencia de comparación no devolvió ganador.")
        ganador_optimo = referencia.ganador
        filas.append(
            _fila(
                "comparacion_presupuesto",
                referencia,
                semilla,
                k_comparacion,
                categorias,
                h_comparacion,
                _precision_en_lote(ganador_optimo, reservadas, evaluador),
                referencia.precision_busqueda,
                referencia.precision_busqueda,
                calendario,
            )
        )

        for nombre_politica in (nombre_uniforme, nombre_adaptativo):
            registro_politica = RegistroPresupuesto(presupuesto_comparacion)
            resultado_politica = _ejecutar_algoritmo(
                nombre_politica,
                catalogo,
                busqueda,
                evaluador,
                registro_politica,
                semilla,
                "comparacion_presupuesto",
            )
            if resultado_politica.ganador is None:
                raise RuntimeError(f"La política {nombre_politica} no devolvió ganador.")
            filas.append(
                _fila(
                    "comparacion_presupuesto",
                    resultado_politica,
                    semilla,
                    k_comparacion,
                    categorias,
                    h_comparacion,
                    _precision_en_lote(resultado_politica.ganador, reservadas, evaluador),
                    referencia.precision_busqueda,
                    _precision_en_lote(resultado_politica.ganador, busqueda, evaluador),
                    calendario,
                )
            )

    ruta_crudo = carpeta / "experimento_crecimiento.csv"
    with ruta_crudo.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=CAMPOS_EXPERIMENTO)
        escritor.writeheader()
        escritor.writerows(filas)

    resumen = _resumir(filas)
    ruta_resumen = carpeta / "resumen_experimento_crecimiento.csv"
    with ruta_resumen.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=CAMPOS_RESUMEN)
        escritor.writeheader()
        escritor.writerows(resumen)

    rutas_graficas = _generar_graficas(
        resumen,
        filas,
        carpeta_graficas,
        [int(k) for k in configuracion["opciones_por_categoria"]],
        m_crecimiento,
        categorias,
    )

    ruta_calendario = carpeta / "calendario_successive_halving.csv"
    with ruta_calendario.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=CAMPOS_CALENDARIO)
        escritor.writeheader()
        escritor.writerows(calendario)

    return ruta_crudo, ruta_resumen, rutas_graficas


def _resumir(filas: list[dict[str, object]]) -> list[dict[str, object]]:
    """Calcula medianas, dispersión y tasa de óptimo por experimento, algoritmo y tamaño.

    Cada grupo reúne las semillas de un mismo experimento, algoritmo y K. Junto a
    la mediana se guardan mínimo, percentiles 25 y 75 y máximo. Así el lector
    puede juzgar la variabilidad sin abrir la tabla cruda.
    """
    grupos: dict[tuple[str, str, int], list[dict[str, object]]] = defaultdict(list)
    for fila in filas:
        clave = (
            str(fila["experimento"]),
            str(fila["algoritmo"]),
            int(fila["k_opciones"]),
        )
        grupos[clave].append(fila)

    resumen: list[dict[str, object]] = []
    for (experimento, algoritmo, k), grupo in sorted(
        grupos.items(), key=lambda item: (item[0][0], item[0][2], item[0][1])
    ):
        tiempos = [float(fila["tiempo_segundos"]) for fila in grupo]
        consultas = [int(fila["consultas_nuevas"]) for fila in grupo]
        precisiones = [float(fila["precision_busqueda"]) for fila in grupo]
        reservadas = [float(fila["precision_reservada"]) for fila in grupo]
        diferencias = [float(fila.get("diferencia_optimo", 0.0)) for fila in grupo]
        optimos = [fila["es_optimo"] == "si" for fila in grupo]

        dispersion_tiempo = cinco_numeros(tiempos)
        dispersion_precision = cinco_numeros(precisiones)
        dispersion_reservada = cinco_numeros(reservadas)

        resumen.append(
            {
                "experimento": experimento,
                "algoritmo": algoritmo,
                "k_opciones": k,
                "total_configuraciones": int(grupo[0]["total_configuraciones"]),
                "semillas": len(grupo),
                "mediana_tiempo_segundos": f"{dispersion_tiempo['mediana']:.9f}",
                "minimo_tiempo_segundos": f"{dispersion_tiempo['minimo']:.9f}",
                "percentil25_tiempo_segundos": f"{dispersion_tiempo['percentil25']:.9f}",
                "percentil75_tiempo_segundos": f"{dispersion_tiempo['percentil75']:.9f}",
                "maximo_tiempo_segundos": f"{dispersion_tiempo['maximo']:.9f}",
                "mediana_consultas_nuevas": mediana(consultas),
                "mediana_precision_busqueda": f"{dispersion_precision['mediana']:.6f}",
                "minimo_precision_busqueda": f"{dispersion_precision['minimo']:.6f}",
                "percentil25_precision_busqueda": f"{dispersion_precision['percentil25']:.6f}",
                "percentil75_precision_busqueda": f"{dispersion_precision['percentil75']:.6f}",
                "maximo_precision_busqueda": f"{dispersion_precision['maximo']:.6f}",
                "mediana_precision_reservada": f"{dispersion_reservada['mediana']:.6f}",
                "minimo_precision_reservada": f"{dispersion_reservada['minimo']:.6f}",
                "percentil25_precision_reservada": f"{dispersion_reservada['percentil25']:.6f}",
                "percentil75_precision_reservada": f"{dispersion_reservada['percentil75']:.6f}",
                "maximo_precision_reservada": f"{dispersion_reservada['maximo']:.6f}",
                "mediana_diferencia_optimo": f"{mediana(diferencias):.6f}",
                "tasa_optimo": f"{sum(optimos) / len(optimos):.6f}",
            }
        )
    return resumen


def _serie(
    resumen: list[dict[str, object]],
    experimento: str,
    algoritmo: str,
    campo: str,
    k_valores: list[int],
) -> list[float]:
    """Extrae una serie ordenada por K desde la tabla resumida."""
    valores: list[float] = []
    for k in k_valores:
        coincidencia = [
            fila for fila in resumen
            if fila["experimento"] == experimento
            and fila["algoritmo"] == algoritmo
            and int(fila["k_opciones"]) == k
        ]
        if not coincidencia:
            raise RuntimeError(f"Falta el resumen de {algoritmo} con K={k}.")
        valores.append(float(coincidencia[0][campo]))
    return valores


def _n_para_k(resumen: list[dict[str, object]], k: int) -> int:
    """Devuelve N para un valor de K leyendo la tabla resumida."""
    for fila in resumen:
        if int(fila["k_opciones"]) == k:
            return int(fila["total_configuraciones"])
    raise RuntimeError(f"No hay datos para obtener N con K={k}.")


def _generar_graficas(
    resumen: list[dict[str, object]],
    filas: list[dict[str, object]],
    carpeta: Path,
    k_valores: list[int],
    m_crecimiento: int,
    categorias: int,
) -> list[Path]:
    """Genera las gráficas obligatorias del experimento.

    parámetros:
        resumen: Tabla agregada por experimento, algoritmo y K.
        filas: Tabla cruda, usada para las medianas de poda.
        carpeta: Carpeta de salida de las gráficas.
        k_valores: Valores de K definidos en la configuración.
        m_crecimiento: Número de instancias de búsqueda del crecimiento.
        categorias: Número de categorías del catálogo.

    Las etiquetas de N y los cocientes teóricos se derivan de la configuración y
    de la tabla resumida, no de constantes del código.
    """
    n_por_k = {k: _n_para_k(resumen, k) for k in k_valores}
    etiquetas_n = [f"N={n_por_k[k]}" for k in k_valores]
    rutas: list[Path] = []

    series_tiempo = [
        {
            "nombre": "Enumeración",
            "valores": _serie(resumen, "crecimiento_base", "enumeracion_uniforme", "mediana_tiempo_segundos", k_valores),
        },
        {
            "nombre": "Backtracking",
            "valores": _serie(resumen, "crecimiento_base", "backtracking_cota_independiente", "mediana_tiempo_segundos", k_valores),
        },
        {
            "nombre": "Successive Halving",
            "valores": _serie(resumen, "crecimiento_base", "successive_halving", "mediana_tiempo_segundos", k_valores),
        },
        {
            "nombre": "Coordenadas",
            "valores": _serie(resumen, "crecimiento_base", "busqueda_coordenadas", "mediana_tiempo_segundos", k_valores),
        },
    ]
    rutas.append(
        graficar_lineas(
            carpeta / "grafica_tiempo_por_n.svg",
            "Mediana de tiempo por tamaño N",
            "Tamaño del espacio de configuraciones",
            "Tiempo en segundos",
            etiquetas_n,
            series_tiempo,
        )
    )

    # Representación logarítmica opcional. Ayuda a comparar pendientes cuando
    # varias series difieren en órdenes de magnitud; no sustituye a la escala
    # lineal ni a la tabla de dispersión.
    rutas.append(
        graficar_lineas(
            carpeta / "grafica_tiempo_log_por_n.svg",
            "Mediana de tiempo por tamaño N en escala logarítmica",
            "Tamaño del espacio de configuraciones",
            "Tiempo en segundos (escala logarítmica)",
            etiquetas_n,
            series_tiempo,
            escala_y="logaritmica",
        )
    )

    series_consultas = [
        {
            "nombre": "Enumeración",
            "valores": _serie(resumen, "crecimiento_base", "enumeracion_uniforme", "mediana_consultas_nuevas", k_valores),
        },
        {
            "nombre": "Backtracking",
            "valores": _serie(resumen, "crecimiento_base", "backtracking_cota_independiente", "mediana_consultas_nuevas", k_valores),
        },
        {
            "nombre": "Successive Halving",
            "valores": _serie(resumen, "crecimiento_base", "successive_halving", "mediana_consultas_nuevas", k_valores),
        },
        {
            "nombre": "Coordenadas",
            "valores": _serie(resumen, "crecimiento_base", "busqueda_coordenadas", "mediana_consultas_nuevas", k_valores),
        },
    ]
    rutas.append(
        graficar_lineas(
            carpeta / "grafica_consultas_por_n.svg",
            "Mediana de consultas nuevas por tamaño N",
            "Tamaño del espacio de configuraciones",
            "Consultas nuevas",
            etiquetas_n,
            series_consultas,
        )
    )

    # Contraste teórico: tiempo dividido entre N*M. Si el conteo dominante es
    # correcto, el cociente debería cambiar poco respecto a un crecimiento muy
    # superior al lineal en N*M.
    valores_ratio: list[float] = []
    for k in k_valores:
        n = n_por_k[k]
        fila = [
            item for item in resumen
            if item["experimento"] == "crecimiento_base"
            and item["algoritmo"] == "enumeracion_uniforme"
            and int(item["k_opciones"]) == k
        ][0]
        valores_ratio.append(float(fila["mediana_tiempo_segundos"]) / (n * m_crecimiento))
    rutas.append(
        graficar_lineas(
            carpeta / "grafica_contraste_teorico.svg",
            "Tiempo dividido entre N por M",
            "Tamaño del espacio de configuraciones",
            "Cociente de tiempo normalizado",
            etiquetas_n,
            [{"nombre": "Enumeración normalizada", "valores": valores_ratio}],
        )
    )

    series_poda = [
        {
            "nombre": "Ramas podadas",
            "valores": _serie_poda_desde_filas(filas, "ramas_podadas", k_valores),
        },
        {
            "nombre": "Hojas evaluadas",
            "valores": _serie_poda_desde_filas(filas, "hojas_evaluadas", k_valores),
        },
    ]
    rutas.append(
        graficar_lineas(
            carpeta / "grafica_poda_backtracking.svg",
            "Poda de Backtracking por tamaño N",
            "Tamaño del espacio de configuraciones",
            "Cantidad mediana",
            etiquetas_n,
            series_poda,
        )
    )

    # Las políticas son categorías, no puntos de una escala continua. Por eso se
    # comparan con barras y no con una línea que sugeriría un orden inexistente.
    politicas = ["Uniforme limitado", "Successive Halving"]
    valores_optimo = [
        _valor_comparacion(resumen, "reparto_uniforme_limitado", "tasa_optimo"),
        _valor_comparacion(resumen, "successive_halving", "tasa_optimo"),
    ]
    rutas.append(
        graficar_barras(
            carpeta / "grafica_recuperacion_optimo.svg",
            "Tasa de recuperación del óptimo con 96 consultas",
            "Proporción de óptimos recuperados",
            "Política de presupuesto",
            politicas,
            valores_optimo,
        )
    )

    valores_precision = [
        _valor_comparacion(resumen, "reparto_uniforme_limitado", "mediana_precision_busqueda"),
        _valor_comparacion(resumen, "successive_halving", "mediana_precision_busqueda"),
    ]
    rutas.append(
        graficar_barras(
            carpeta / "grafica_precision_politicas.svg",
            "Mediana de precisión de búsqueda con 96 consultas",
            "Precisión de búsqueda",
            "Política de presupuesto",
            politicas,
            valores_precision,
        )
    )

    return rutas


def _serie_poda_desde_filas(
    filas: list[dict[str, object]],
    campo: str,
    k_valores: list[int],
) -> list[float]:
    """Calcula la mediana de una métrica de poda por tamaño."""
    valores: list[float] = []
    for k in k_valores:
        grupo = [
            int(fila[campo])
            for fila in filas
            if fila["experimento"] == "crecimiento_base"
            and fila["algoritmo"] == "backtracking_cota_independiente"
            and int(fila["k_opciones"]) == k
        ]
        if not grupo:
            raise RuntimeError(f"No hay datos de poda para K={k}.")
        valores.append(float(median(grupo)))
    return valores


def _valor_comparacion(
    resumen: list[dict[str, object]],
    algoritmo: str,
    campo: str,
) -> float:
    """Devuelve el valor resumido de la comparación de presupuesto."""
    coincidencia = [
        fila for fila in resumen
        if fila["experimento"] == "comparacion_presupuesto"
        and fila["algoritmo"] == algoritmo
    ]
    if not coincidencia:
        raise RuntimeError(f"Falta el resumen de comparación para {algoritmo}.")
    return float(coincidencia[0][campo])
