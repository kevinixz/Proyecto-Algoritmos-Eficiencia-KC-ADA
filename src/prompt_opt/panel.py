"""Generador del panel local de resultados.

El panel es una vista de solo lectura sobre los archivos que produce el
experimento. No recalcula búsquedas ni modifica resultados: lee los CSV y las
gráficas SVG, y escribe un sitio HTML que se abre sin internet y sin instalar
nada adicional.

Decisiones de diseño:
1. Se usa sólo la biblioteca estándar, igual que el resto del proyecto.
2. Las cifras se leen de los CSV; no hay valores experimentales escritos a mano.
3. El panel distingue de forma explícita el oráculo sintético del adaptador
   opcional para un modelo de lenguaje real.
"""

from __future__ import annotations

import csv
import html
import json
import shutil
from itertools import groupby
from pathlib import Path
from statistics import median

# Documentos que se enlazan desde el panel. El título y la descripción son
# metadatos de presentación; el contenido vive en cada archivo.
DOCUMENTOS = (
    ("REPRODUCIR.txt", "Reproducir el experimento", "Comandos, fuentes y alcance de los resultados."),
)

# Columnas que se muestran en el explorador de la tabla cruda. El archivo
# completo sigue disponible en resultados/ para quien necesite todas.
COLUMNAS_CRUDO = (
    "semilla",
    "algoritmo",
    "k_opciones",
    "total_configuraciones",
    "consultas_nuevas",
    "precision_busqueda",
    "precision_reservada",
    "diferencia_optimo",
    "ganador",
    "es_optimo",
)

NOMBRES_EXPERIMENTOS = {
    "crecimiento_base": "Crecimiento",
    "comparacion_presupuesto": "Igual presupuesto",
}

# Identidad visual estable: el mismo método conserva el mismo color en filtros,
# gráficos, etiquetas y explorador de datos.
ALGORITMOS_UI: dict[str, dict[str, str]] = {
    "enumeracion_uniforme": {
        "nombre": "Enumeración exacta",
        "color": "#38bdf8",
        "modulo": "enumeracion_uniforme.py",
        "formula": "Θ(N·M) con cinco categorías",
        "resumen": "Evalúa todo el catálogo en todas las instancias y sirve como referencia exacta.",
        "edicion": "Revisa el recorrido del catálogo, el conteo de aciertos y el desempate.",
    },
    "backtracking_cota_independiente": {
        "nombre": "Backtracking · cota independiente",
        "color": "#34d399",
        "modulo": "backtracking.py",
        "formula": "Peor caso: N·M consultas",
        "resumen": "Explora el árbol y poda prefijos incompatibles con las instancias sintéticas independientes.",
        "edicion": "Revisa _cota_superior y la condición de poda; la cota sólo vale para esta familia.",
    },
    "backtracking_cota_generica": {
        "nombre": "Backtracking · cota genérica",
        "color": "#fb923c",
        "modulo": "backtracking.py",
        "formula": "Peor caso: N·M consultas",
        "resumen": "Usa la cota segura 1. Es el control de peor caso cuando la cota no logra podar.",
        "edicion": "Revisa el modo generica de _cota_superior y compara nodos/hojas con la cota independiente.",
    },
    "successive_halving": {
        "nombre": "Successive Halving",
        "color": "#a78bfa",
        "modulo": "successive_halving.py",
        "formula": "O(C·Q + Σ nᵣ log nᵣ)",
        "resumen": "Filtra candidatos por rondas: aumenta la muestra y conserva la mitad con mejor puntaje.",
        "edicion": "Los parámetros muestra_inicial y factor están en __init__; el presupuesto limita rondas completas.",
    },
    "busqueda_coordenadas": {
        "nombre": "Descenso por coordenadas",
        "color": "#f472b6",
        "modulo": "busqueda_coordenadas.py",
        "formula": "O(C + I·S·C + R + C·Q), R ≤ I·C·K·s",
        "resumen": "Optimiza una categoría a la vez; puede detenerse en un óptimo local.",
        "edicion": "Ajusta maximo_iteraciones o muestra; revisa el orden de coordenadas y la regla de parada.",
    },
    "reparto_uniforme_limitado": {
        "nombre": "Reparto uniforme limitado",
        "color": "#fbbf24",
        "modulo": "reparto_uniforme.py",
        "formula": "O(C·N·q + N)",
        "resumen": "Asigna la misma muestra q a cada configuración dentro del presupuesto disponible.",
        "edicion": "Revisa el cálculo q=floor(B/N), el tratamiento del sobrante y el desempate.",
    },
    "muestreo_aleatorio": {
        "nombre": "Muestreo aleatorio",
        "color": "#8bd9b4",
        "modulo": "muestreo_aleatorio.py",
        "formula": "Q = M·min(N, floor(B/M))",
        "resumen": "Muestrea configuraciones sin reemplazo por índice y evalúa cada una sobre el lote completo. No garantiza el óptimo fuera de la muestra.",
        "edicion": "Modifica la selección de índices o el presupuesto; la semilla hace reproducible el muestreo.",
    },
}


def _leer_csv(ruta: Path) -> list[dict[str, str]]:
    """Lee un CSV y devuelve sus filas como diccionarios de texto."""
    if not ruta.exists():
        raise FileNotFoundError(
            f"No se encontró el archivo de resultados: {ruta}. "
            "Ejecuta primero el experimento."
        )
    with ruta.open(encoding="utf-8", newline="") as archivo:
        return list(csv.DictReader(archivo))


def _escapar(valor: object) -> str:
    """Escapa texto para insertarlo en HTML."""
    return html.escape(str(valor), quote=True)


def _numero(valor: object, decimales: int = 6) -> str:
    """Formatea un número de forma estable para las tablas."""
    try:
        return f"{float(valor):.{decimales}f}"
    except (TypeError, ValueError):
        return _escapar(valor)


def _entero(valor: object) -> str:
    """Formatea un entero sin decimales innecesarios."""
    try:
        return str(int(float(valor)))
    except (TypeError, ValueError):
        return _escapar(valor)


def _nombre_algoritmo(identificador: str) -> str:
    """Devuelve el nombre legible, manteniendo identificadores desconocidos."""
    datos = ALGORITMOS_UI.get(identificador)
    return datos["nombre"] if datos else identificador.replace("_", " ")


def _json_script(datos: object) -> str:
    """Serializa datos JSON para un script inline sin permitir cierre de etiqueta."""
    return json.dumps(datos, ensure_ascii=False).replace("</", "<\\/")


def _kpis(
    resumen: list[dict[str, str]],
    crudo: list[dict[str, str]],
) -> list[tuple[str, str, str]]:
    """Resume escala y cobertura experimental, sin repetir conteos de detalle."""
    crecimiento = [
        fila for fila in resumen if fila.get("experimento") == "crecimiento_base"
    ]
    filas_base = crecimiento or resumen
    tamanos = sorted({int(fila["k_opciones"]) for fila in filas_base})
    maximo_n = max(
        (int(fila["total_configuraciones"]) for fila in filas_base),
        default=0,
    )
    principales = {
        "enumeracion_uniforme",
        "backtracking_cota_independiente",
        "successive_halving",
        "busqueda_coordenadas",
    }
    semillas = {
        int(fila["semilla"])
        for fila in crudo
        if (not crecimiento or fila.get("experimento") == "crecimiento_base")
        and (fila.get("algoritmo") in principales or not crecimiento)
    }
    rango_k = f"K={tamanos[0]} a K={tamanos[-1]}" if tamanos else "Sin tamaños"
    return [
        (
            f"{maximo_n:,}".replace(",", "."),
            "mayor espacio de búsqueda",
            f"N máximo con {tamanos[-1]} opciones por categoría." if tamanos else rango_k,
        ),
        (
            str(len(tamanos)),
            "tamaños contrastados",
            rango_k + "; la dimensión que crece es N.",
        ),
        (
            str(len(semillas)),
            "semillas principales",
            "Repeticiones comunes para los métodos principales.",
        ),
    ]


def _tabla_comparacion(resumen: list[dict[str, str]]) -> str:
    """Agrupa los métodos que comparten experimento y tamaño."""
    def clave(fila: dict[str, str]) -> tuple[str, int, int]:
        return (
            fila["experimento"],
            int(fila["k_opciones"]),
            int(fila["total_configuraciones"]),
        )

    filas = sorted(resumen, key=lambda fila: (clave(fila), fila["algoritmo"]))
    partes: list[str] = []
    for (experimento, k, n), grupo in groupby(filas, key=clave):
        nombre = NOMBRES_EXPERIMENTOS.get(experimento, experimento.replace("_", " "))
        n_formateado = f"{n:,}".replace(",", ".")
        partes.append(
            f'<tbody data-experimento="{_escapar(experimento)}" data-k="{k}">'
            f'<tr class="grupo-tabla"><th colspan="6" scope="rowgroup">'
            f'{_escapar(nombre)} · K = {k} · N = {n_formateado}</th></tr>'
        )
        for fila in grupo:
            tasa = float(fila["tasa_optimo"])
            clase = "exacto" if tasa >= 0.999999 else "heuristico"
            algoritmo = fila["algoritmo"]
            color = ALGORITMOS_UI.get(algoritmo, {}).get("color", "#94a3b8")
            partes.append(
                f'<tr data-algoritmo="{_escapar(algoritmo)}">'
                f"<td><span class=\"algoritmo-chip\" style=\"--color-algoritmo:{color}\">"
                f"{_escapar(_nombre_algoritmo(algoritmo))}</span></td>"
                f"<td class=\"num\">{_escapar(fila['semillas'])}</td>"
                f"<td class=\"num\">{_numero(fila['mediana_consultas_nuevas'], 0)}</td>"
                f"<td class=\"num\">{_numero(fila['mediana_precision_busqueda'])}</td>"
                f"<td class=\"num\">{_numero(fila['mediana_diferencia_optimo'])}</td>"
                f"<td class=\"num\"><span class=\"badge {clase}\">{tasa:.3f}</span></td>"
                "</tr>"
            )
        partes.append("</tbody>")
    return "\n".join(partes)


def _datos_comparador(resumen: list[dict[str, str]]) -> list[dict[str, object]]:
    """Prepara estadísticas de cinco números para visualizaciones SVG del panel."""
    campos_box = {
        "tiempo": (
            "minimo_tiempo_segundos",
            "percentil25_tiempo_segundos",
            "mediana_tiempo_segundos",
            "percentil75_tiempo_segundos",
            "maximo_tiempo_segundos",
        ),
        "precision": (
            "minimo_precision_busqueda",
            "percentil25_precision_busqueda",
            "mediana_precision_busqueda",
            "percentil75_precision_busqueda",
            "maximo_precision_busqueda",
        ),
        "reservada": (
            "minimo_precision_reservada",
            "percentil25_precision_reservada",
            "mediana_precision_reservada",
            "percentil75_precision_reservada",
            "maximo_precision_reservada",
        ),
    }
    salida: list[dict[str, object]] = []
    for fila in resumen:
        algoritmo = str(fila.get("algoritmo", ""))
        if fila.get("experimento") != "crecimiento_base" or algoritmo not in ALGORITMOS_UI:
            continue
        metricas: dict[str, object] = {}
        for nombre, campos in campos_box.items():
            try:
                metricas[nombre] = [float(fila[campo]) for campo in campos]
            except (KeyError, TypeError, ValueError):
                metricas[nombre] = []
        metricas["consultas"] = [float(fila["mediana_consultas_nuevas"])]
        metricas["optimo"] = [float(fila["tasa_optimo"])]
        metricas["brecha"] = [float(fila["mediana_diferencia_optimo"])]
        salida.append(
            {
                "algoritmo": algoritmo,
                "nombre": _nombre_algoritmo(algoritmo),
                "color": ALGORITMOS_UI[algoritmo]["color"],
                "k": int(fila["k_opciones"]),
                "n": int(fila["total_configuraciones"]),
                "semillas": int(fila["semillas"]),
                "metricas": metricas,
            }
        )
    salida.sort(key=lambda fila: (int(fila["k"]), str(fila["algoritmo"])))
    return salida


def _seccion_comparador(resumen: list[dict[str, str]]) -> str:
    """Construye el selector para distribuciones comparativas en SVG nativo."""
    datos = _datos_comparador(resumen)
    algoritmos_presentes = sorted(
        {str(fila["algoritmo"]) for fila in datos},
        key=lambda algoritmo: _nombre_algoritmo(algoritmo),
    )
    botones = "".join(
        "<button type=\"button\" class=\"filtro-algoritmo activo\" "
        f"data-algoritmo=\"{_escapar(algoritmo)}\" aria-pressed=\"true\" "
        f"style=\"--color-algoritmo:{ALGORITMOS_UI[algoritmo]['color']}\">"
        f"<i aria-hidden=\"true\"></i>{_escapar(_nombre_algoritmo(algoritmo))}</button>"
        for algoritmo in algoritmos_presentes
    )
    return (
        "<div class=\"controles controles-grafica\">"
        "<label>Tamaño K <select id=\"grafica-k\"></select></label>"
        "<label>Distribución <select id=\"grafica-metrica\">"
        "<option value=\"precision\">Precisión de búsqueda</option>"
        "<option value=\"tiempo\">Tiempo de ejecución</option>"
        "<option value=\"reservada\">Precisión reservada</option>"
        "<option value=\"consultas\">Consultas nuevas</option>"
        "<option value=\"optimo\">Recuperación del óptimo</option>"
        "<option value=\"brecha\">Brecha frente al óptimo</option>"
        "</select></label>"
        "</div>"
        "<div class=\"leyenda-algoritmos\" id=\"filtro-algoritmos\">"
        f"{botones}</div>"
        "<div class=\"grafica-marco comparador-marco\">"
        "<div class=\"comparador-cabecera\"><div><h3 id=\"grafica-titulo\">Distribución de precisión</h3>"
        "<p id=\"grafica-ayuda\">Caja: P25–P75 · línea: mediana · bigotes: mínimo–máximo. El tamaño de muestra varía por método.</p></div>"
        "<span class=\"indicador-live\"><i></i> CSV experimental</span></div>"
        "<div id=\"grafica-distribucion\" class=\"grafica-interactiva\" role=\"img\" aria-label=\"Distribución comparativa por algoritmo\"></div>"
        "<p class=\"nota\" id=\"grafica-resumen\"></p>"
        "<div class=\"tabla-envoltura tabla-distribucion\"><table>"
        "<thead><tr><th>Algoritmo</th><th>Semillas</th><th>Mínimo</th>"
        "<th>P25</th><th>Mediana</th><th>P75</th><th>Máximo</th></tr></thead>"
        "<tbody id=\"grafica-tabla\"></tbody></table></div>"
        "</div>"
        f"<script>window.DATOS_ALGORITMOS = {_json_script(datos)};</script>"
    )


def _seccion_laboratorio() -> str:
    """Muestra cada algoritmo, su parámetro modificable y el código real."""
    raiz = Path(__file__).resolve().parents[2]
    tarjetas = []
    for indice, (identificador, info) in enumerate(ALGORITMOS_UI.items()):
        ruta = raiz / "src" / "prompt_opt" / "algoritmos" / info["modulo"]
        if not ruta.exists():
            raise FileNotFoundError(f"No se encontró el módulo del algoritmo: {ruta}")
        fuente = html.escape(ruta.read_text(encoding="utf-8"), quote=False)
        tarjetas.append(
            f"<article class=\"detalle-algoritmo\" data-algoritmo-detalle=\"{identificador}\" "
            f"style=\"--color-algoritmo:{info['color']}\""
            + ("" if indice == 0 else " hidden")
            + ">"
            "<div class=\"algoritmo-resumen\">"
            f"<span class=\"algoritmo-etiqueta\"><i></i>{_escapar(info['nombre'])}</span>"
            f"<p>{_escapar(info['resumen'])}</p>"
            "</div>"
            "<div class=\"algoritmo-ficha\">"
            f"<div><span>Complejidad</span><strong>{_escapar(info['formula'])}</strong></div>"
            f"<div><span>Punto para modificar</span><strong>{_escapar(info['edicion'])}</strong></div>"
            f"<div><span>Archivo fuente</span><strong>{_escapar(info['modulo'])}</strong></div>"
            "</div>"
            f"<p class=\"nota\">Ruta: <code>src/prompt_opt/algoritmos/{_escapar(info['modulo'])}</code>. "
            "El panel permite leer el código; para modificarlo, abre esa ruta en el editor y ejecuta las pruebas.</p>"
            f"<details class=\"visor-codigo\"><summary>Ver código fuente de {_escapar(info['modulo'])}</summary>"
            f"<pre><code>{fuente}</code></pre></details>"
            "</article>"
        )
    tabs = "".join(
        "<button type=\"button\" class=\"algoritmo-tab\" "
        f"data-algoritmo=\"{_escapar(identificador)}\" "
        f"aria-pressed=\"{'true' if indice == 0 else 'false'}\" "
        f"style=\"--color-algoritmo:{info['color']}\">"
        f"<i aria-hidden=\"true\"></i>{_escapar(info['nombre'])}</button>"
        for indice, (identificador, info) in enumerate(ALGORITMOS_UI.items())
    )
    return (
        "<div class=\"laboratorio-controles\">"
        "<label for=\"algoritmo-inspector\">Algoritmo para explorar</label>"
        "<div class=\"laboratorio-tabs\" id=\"algoritmo-inspector\">"
        f"{tabs}</div></div>"
        f"<div id=\"algoritmo-detalles\">{''.join(tarjetas)}</div>"
        "<p class=\"aviso-alcance\"><strong>Práctica de sustentación:</strong> "
        "elige un algoritmo, identifica su parámetro de modificación, cambia el módulo indicado "
        "en tu editor y ejecuta la prueba asociada. Esta vista no altera ni ejecuta el código.</p>"
        f"<script>window.ALGORITMOS_UI = {_json_script(ALGORITMOS_UI)};</script>"
    )


def _seccion_simulador() -> str:
    """Permite explorar conteos teóricos sin invocar ni simular resultados."""
    return (
        "<div class=\"simulador-intro\">"
        "<p>Prueba qué ocurre al cambiar K, M o B. Los valores son <strong>conteos teóricos</strong>; "
        "no ejecutan los algoritmos, no estiman precisión ni sustituyen una corrida experimental.</p>"
        "</div>"
        "<div class=\"controles controles-simulador\">"
        "<label>Opciones por categoría K<input id=\"sim-k\" type=\"number\" min=\"2\" max=\"10\" value=\"2\"></label>"
        "<label>Instancias de búsqueda M<input id=\"sim-m\" type=\"number\" min=\"1\" max=\"64\" value=\"8\"></label>"
        "<label>Presupuesto B<input id=\"sim-b\" type=\"number\" min=\"1\" max=\"10000000\" value=\"96\"></label>"
        "<button type=\"button\" id=\"sim-restablecer\">Restablecer escenario</button>"
        "</div>"
        "<div class=\"sim-resumen\" id=\"sim-resumen\" aria-live=\"polite\"></div>"
        "<div class=\"tabla-envoltura\"><table class=\"tabla-simulador\">"
        "<thead><tr><th>Método</th><th>Conteo teórico bajo estos parámetros</th><th>Qué representa</th></tr></thead>"
        "<tbody id=\"sim-resultados\"></tbody></table></div>"
        "<p class=\"nota\">C=5 categorías fijas. Coordenadas muestra una cota de solicitudes antes de reutilización de caché; Successive Halving sólo suma rondas completas que caben en B.</p>"
    )


def _hallazgo_presupuesto(crudo: list[dict[str, str]]) -> str:
    """Expone el resultado descriptivo del experimento con presupuesto común."""
    metodos = ("successive_halving", "reparto_uniforme_limitado")
    grupos = {
        metodo: [
            fila for fila in crudo
            if fila.get("experimento") == "comparacion_presupuesto"
            and fila.get("algoritmo") == metodo
        ]
        for metodo in metodos
    }
    if not all(grupos.values()):
        return ""
    try:
        consultas = [[int(f["consultas_nuevas"]) for f in grupos[m]] for m in metodos]
        reservada = [median(float(f["precision_reservada"]) for f in grupos[m]) for m in metodos]
        if any(f.get("es_optimo") not in {"si", "no"} for m in metodos for f in grupos[m]):
            return ""
        casos = [(len(grupos[m]), sum(f["es_optimo"] == "si" for f in grupos[m])) for m in metodos]
    except (KeyError, ValueError):
        return ""
    n_halving, h = casos[0]
    n_uniforme, u = casos[1]
    gastos = set(consultas[0] + consultas[1])
    costo = (
        f"Con <strong>{next(iter(gastos))} consultas por método</strong>, "
        if len(gastos) == 1 else ""
    )
    porcentaje = lambda v: f"{v:.1%}".replace(".0%", "%").replace(".", ",")
    if reservada[0] == reservada[1]:
        validacion = f"Ambos tuvieron <strong>{porcentaje(reservada[0])} de precisión mediana</strong> en validación."
    else:
        validacion = (
            f"En validación, la precisión mediana fue <strong>{porcentaje(reservada[0])}</strong> "
            f"para Halving y <strong>{porcentaje(reservada[1])}</strong> para reparto uniforme."
        )
    return (
        '<article class="hallazgo"><h3>Resultado principal · experimento sintético</h3>'
        f"<p>{costo}Successive Halving encontró una configuración óptima en <strong>{h} de {n_halving}</strong> "
        f"corridas y el reparto uniforme en <strong>{u} de {n_uniforme}</strong>. {validacion}</p>"
        '<p class="nota">Resultado descriptivo de estas corridas; no establece superioridad general.</p>'
        '<a href="#presupuesto">Ver comparación completa</a></article>'
    )


def _tarjetas_presupuesto(resumen: list[dict[str, str]]) -> str:
    """Resume la comparación de políticas con igual presupuesto."""
    interesados = {"reparto_uniforme_limitado", "successive_halving"}
    filas = [
        fila
        for fila in resumen
        if fila["experimento"] == "comparacion_presupuesto"
        and fila["algoritmo"] in interesados
    ]
    if not filas:
        return "<p class=\"aviso\">No hay filas de comparación de presupuesto.</p>"

    tarjetas: list[str] = []
    for fila in sorted(filas, key=lambda item: item["algoritmo"]):
        nombre = _nombre_algoritmo(fila["algoritmo"])
        color = ALGORITMOS_UI.get(fila["algoritmo"], {}).get("color", "#94a3b8")
        tarjetas.append(
            f"<article class=\"tarjeta-politica\" style=\"--color-algoritmo:{color}\">"
            f"<h3>{_escapar(nombre)}</h3>"
            "<dl>"
            f"<div><dt>Consultas</dt><dd>{_numero(fila['mediana_consultas_nuevas'], 0)}</dd></div>"
            f"<div><dt>Precisión mediana</dt><dd>{_numero(fila['mediana_precision_busqueda'])}</dd></div>"
            f"<div><dt>Diferencia al óptimo</dt><dd>{_numero(fila['mediana_diferencia_optimo'])}</dd></div>"
            f"<div><dt>Tasa de óptimo</dt><dd>{_numero(fila['tasa_optimo'], 3)}</dd></div>"
            "</dl>"
            "</article>"
        )
    return "\n".join(tarjetas)


def _galeria(graficas: list[Path], salida: Path) -> str:
    """Copia las gráficas y construye la galería con pies de foto."""
    descripciones = {
        "grafica_tiempo_por_n.svg": "Mediana de tiempo por tamaño N para enumeración, Backtracking, Successive Halving y coordenadas.",
        "grafica_tiempo_log_por_n.svg": "La misma información en escala logarítmica para comparar pendientes.",
        "grafica_consultas_por_n.svg": "Mediana de consultas nuevas por tamaño N para los cuatro métodos.",
        "grafica_contraste_teorico.svg": "Tiempo de enumeración dividido entre N por M.",
        "grafica_poda_backtracking.svg": "Ramas podadas y hojas evaluadas por Backtracking.",
        "grafica_recuperacion_optimo.svg": "Tasa de recuperación del óptimo de las dos políticas.",
        "grafica_precision_politicas.svg": "Precisión mediana de búsqueda de las dos políticas.",
    }
    carpeta = salida / "graficas"
    carpeta.mkdir(parents=True, exist_ok=True)
    figuras: list[str] = []
    for ruta in graficas:
        destino = carpeta / ruta.name
        shutil.copyfile(ruta, destino)
        pie = descripciones.get(ruta.name, "Gráfica generada por el experimento.")
        figuras.append(
            "<figure class=\"grafica\">"
            f"<img src=\"graficas/{_escapar(ruta.name)}\" alt=\"{_escapar(pie)}\" "
            f"tabindex=\"0\" role=\"button\" aria-label=\"Ampliar gráfica: {_escapar(pie)}\">"
            f"<figcaption>{_escapar(pie)}</figcaption>"
            "</figure>"
        )
    return "\n".join(figuras)


def _seccion_calendario(calendario: list[dict[str, str]]) -> str:
    """Prepara los datos del calendario para el selector interactivo."""
    if not calendario:
        return "<p class=\"aviso\">No hay calendario exportado.</p>"
    datos = [
        {
            "experimento": fila.get("experimento") or "sin_experimento",
            "semilla": int(fila["semilla"]),
            "k": int(fila["k_opciones"]),
            "ronda": int(fila["ronda"]),
            "candidatos": int(fila["candidatos_evaluados"]),
            "instancias": int(fila["instancias_nuevas"]),
            "consultas": int(fila["consultas_nuevas"]),
            "sobrevivientes": int(fila["sobrevivientes"]),
            "indices": fila["sobrevivientes_indices"],
        }
        for fila in calendario
    ]
    return (
        "<div class=\"controles\">"
        "<label>Experimento<select id=\"cal-experimento\"></select></label>"
        "<label>K <select id=\"cal-k\"></select></label>"
        "<label>Semilla<select id=\"cal-semilla\"></select></label>"
        "</div>"
        "<div class=\"tabla-envoltura\"><table id=\"cal-tabla\">"
        "<thead><tr><th>Ronda</th><th>Candidatos</th><th>Instancias nuevas</th>"
        "<th>Consultas nuevas</th><th>Sobrevivientes</th><th>Índices de sobrevivientes</th></tr></thead>"
        "<tbody></tbody></table></div>"
        f"<script>window.CALENDARIO = {_json_script(datos)};</script>"
    )


def _seccion_crudo(crudo: list[dict[str, str]]) -> str:
    """Prepara la auditoría plegable con una semilla por página."""
    columnas = COLUMNAS_CRUDO
    datos = [
        {
            columna: fila.get(columna, "")
            for columna in columnas
        }
        | {
            "experimento": fila.get("experimento", ""),
            "color": ALGORITMOS_UI.get(
                fila.get("algoritmo", ""), {"color": "#94a3b8"}
            )["color"],
            "nombre": _nombre_algoritmo(fila.get("algoritmo", "")),
        }
        for fila in crudo
    ]
    algoritmos = sorted(
        {str(fila["algoritmo"]) for fila in datos},
        key=_nombre_algoritmo,
    )
    semillas = [int(fila["semilla"]) for fila in datos if fila["semilla"]]
    k_valores = sorted({int(fila["k_opciones"]) for fila in datos if fila["k_opciones"]})
    opciones_algoritmo = "".join(
        f"<option value=\"{_escapar(algoritmo)}\">"
        f"{_escapar(_nombre_algoritmo(algoritmo))}</option>"
        for algoritmo in algoritmos
    )
    opciones_k = "".join(
        f"<option value=\"{k}\">K={k}</option>" for k in k_valores
    )
    etiquetas = (
        "Algoritmo", "Consultas", "Precisión de búsqueda", "Precisión reservada",
        "Brecha al óptimo", "Ganador", "Óptimo", "Rondas",
    )
    encabezados = "".join(f'<th scope="col">{nombre}</th>' for nombre in etiquetas)
    min_semilla = min(semillas, default=1)
    max_semilla = max(semillas, default=1)
    return (
        f"<details class=\"explorador-crudo\"><summary>Ver resultados por semilla "
        f"<span>{len(datos):,}</span></summary>"
        "<div class=\"controles controles-crudo\">"
        "<label>Algoritmo<select id=\"crudo-algoritmo\"><option value=\"\">Todos los métodos</option>"
        f"{opciones_algoritmo}</select></label>"
        "<label>Tamaño K<select id=\"crudo-k\"><option value=\"\">Todos los tamaños</option>"
        f"{opciones_k}</select></label>"
        f"<label>Desde semilla<input id=\"crudo-desde\" type=\"number\" min=\"{min_semilla}\" max=\"{max_semilla}\" value=\"{min_semilla}\"></label>"
        f"<label>Hasta semilla<input id=\"crudo-hasta\" type=\"number\" min=\"{min_semilla}\" max=\"{max_semilla}\" value=\"{max_semilla}\"></label>"
        "</div>"
        "<div class=\"crudo-resumen\"><p class=\"nota\" id=\"crudo-conteo\" aria-live=\"polite\"></p>"
        "<div class=\"paginacion\">"
        "<button type=\"button\" id=\"crudo-anterior\">← Semilla anterior</button>"
        "<span id=\"crudo-pagina\"></span>"
        "<label>Ir a semilla <select id=\"crudo-ir-semilla\"></select></label>"
        "<button type=\"button\" id=\"crudo-siguiente\">Siguiente semilla →</button>"
        "</div></div>"
        "<div class=\"tabla-envoltura\"><table id=\"crudo-tabla\">"
        f"<caption id=\"crudo-semilla\"></caption><thead><tr>{encabezados}</tr></thead></table></div>"
        f"<script>window.CRUDO = {_json_script(datos)};</script>"
        "</details>"
    )


def _lista_documentos() -> str:
    """Construye la lista enlazada de documentos técnicos."""
    filas: list[str] = []
    for archivo, titulo, descripcion in DOCUMENTOS:
        filas.append(
            "<li>"
            f"<a href=\"../documentos/{_escapar(archivo)}\">{_escapar(titulo)}</a>"
            f"<span>{_escapar(descripcion)}</span>"
            "</li>"
        )
    return "\n".join(filas)


def _grafica_contraste_teorico(
    resumen: list[dict[str, str]],
    crudo: list[dict[str, str]],
) -> str:
    """Grafica el crecimiento medido frente a un modelo lineal en N por M.

    La recta se calibra con las medianas observadas y se identifica como una
    referencia de tendencia, no como una predicción de segundos independiente.
    """
    puntos: list[tuple[int, int, float, int]] = []
    for fila in resumen:
        if (
            fila.get("experimento") != "crecimiento_base"
            or fila.get("algoritmo") != "enumeracion_uniforme"
        ):
            continue
        k = int(fila["k_opciones"])
        n = int(fila["total_configuraciones"])
        tiempo = float(fila["mediana_tiempo_segundos"])
        m_valores = {
            int(registro["instancias_busqueda"])
            for registro in crudo
            if registro.get("experimento") == "crecimiento_base"
            and registro.get("algoritmo") == "enumeracion_uniforme"
            and int(registro["k_opciones"]) == k
        }
        if len(m_valores) == 1:
            puntos.append((k, n, tiempo, m_valores.pop()))

    if len(puntos) < 2:
        return (
            "<p class=\"aviso\">Se necesitan al menos dos tamaños con "
            "tiempos medidos de enumeración para trazar el contraste teórico.</p>"
        )

    puntos.sort(key=lambda punto: punto[1])
    xs = [n * m for _, n, _, m in puntos]
    ys = [tiempo for _, _, tiempo, _ in puntos]
    # Calibrar con un único punto y contrastar el resto evita ajustar la recta
    # a todos los tiempos que luego se presentan como validación.
    factor = ys[0] / xs[0]

    ancho, alto = 900, 390
    izquierda, arriba, grafica_ancho, grafica_alto = 86, 28, 770, 270
    max_x = max(xs) * 1.05
    max_y = max(max(ys), factor * max(xs)) * 1.12

    def px(x: float) -> float:
        return izquierda + (x / max_x) * grafica_ancho

    def py(y: float) -> float:
        return arriba + grafica_alto - (y / max_y) * grafica_alto

    lineas = [
        '<svg class="grafica-teoria" viewBox="0 0 900 390" role="img" '
        'aria-labelledby="titulo-teoria descripcion-teoria" '
        'xmlns="http://www.w3.org/2000/svg">',
        '<title id="titulo-teoria">Tiempo mediano observado y crecimiento lineal O de N por M</title>',
        f'<desc id="descripcion-teoria">Puntos medidos para enumeración y línea proporcional a N por M, calibrada sólo con K={puntos[0][0]}; los tamaños mayores contrastan esa tendencia.</desc>',
        '<defs><linearGradient id="relleno-teoria" x1="0" x2="0" y1="0" y2="1">'
        '<stop offset="0%" stop-color="#22d3ee" stop-opacity=".25"/>'
        '<stop offset="100%" stop-color="#22d3ee" stop-opacity="0"/></linearGradient></defs>',
        f'<line x1="{izquierda}" y1="{arriba + grafica_alto}" x2="{izquierda + grafica_ancho}" y2="{arriba + grafica_alto}" stroke="#55708f"/>',
        f'<line x1="{izquierda}" y1="{arriba}" x2="{izquierda}" y2="{arriba + grafica_alto}" stroke="#55708f"/>',
    ]

    for fraccion in (0, 0.25, 0.5, 0.75, 1):
        y = arriba + grafica_alto * (1 - fraccion)
        valor = max_y * fraccion
        lineas.append(
            f'<line x1="{izquierda}" y1="{y:.1f}" x2="{izquierda + grafica_ancho}" '
            f'y2="{y:.1f}" stroke="#203752" stroke-dasharray="4 6"/>'
        )
        lineas.append(
            f'<text x="{izquierda - 12}" y="{y + 4:.1f}" text-anchor="end" '
            f'font-size="12" fill="#a7bfd8">{valor:.3f}</text>'
        )

    area = " ".join(
        [f"{px(xs[0]):.1f},{py(ys[0]):.1f}"]
        + [f"{px(x):.1f},{py(y):.1f}" for x, y in zip(xs, ys)]
        + [f"{px(xs[-1]):.1f},{arriba + grafica_alto}"]
    )
    lineas.append(f'<polygon points="{area}" fill="url(#relleno-teoria)"/>')
    lineas.append(
        f'<line x1="{px(0):.1f}" y1="{py(0):.1f}" '
        f'x2="{px(max_x):.1f}" y2="{py(factor * max_x):.1f}" '
        'stroke="#a78bfa" stroke-width="3" stroke-dasharray="9 7"/>'
    )
    lineas.append(
        f'<polyline points="{" ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in zip(xs, ys))}" '
        'fill="none" stroke="#22d3ee" stroke-width="3"/>'
    )
    for k, n, tiempo, m in puntos:
        x, y = px(n * m), py(tiempo)
        lineas.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="#22d3ee" '
            'stroke="white" stroke-width="2"/>'
        )
        lineas.append(
            f'<text x="{x:.1f}" y="{y - 12:.1f}" text-anchor="middle" '
            f'font-size="12" font-weight="700" fill="#a5f3fc">K={k}</text>'
        )

    lineas.extend(
        [
            f'<text x="{izquierda + grafica_ancho / 2}" y="350" text-anchor="middle" '
            'font-size="13" fill="#c6d8ed">N × M (evaluaciones configuración-instancia)</text>',
            f'<text x="20" y="{arriba + grafica_alto / 2}" text-anchor="middle" '
            'font-size="13" fill="#c6d8ed" transform="rotate(-90 20 '
            f'{arriba + grafica_alto / 2})">Tiempo mediano (segundos)</text>',
            '<line x1="570" y1="374" x2="605" y2="374" stroke="#22d3ee" stroke-width="3"/>',
            '<text x="612" y="378" font-size="12" fill="#c6d8ed">medido</text>',
            '<line x1="690" y1="374" x2="725" y2="374" stroke="#a78bfa" stroke-width="3" stroke-dasharray="8 6"/>',
            '<text x="732" y="378" font-size="12" fill="#c6d8ed">referencia O(NM)</text>',
            "</svg>",
        ]
    )
    return "\n".join(lineas)


def _seccion_teoria(
    resumen: list[dict[str, str]],
    crudo: list[dict[str, str]],
) -> str:
    """Explica el tamaño de entrada y presenta el contraste teoría-medición."""
    graficas = [
        fila
        for fila in resumen
        if fila.get("experimento") == "crecimiento_base"
        and fila.get("algoritmo") == "enumeracion_uniforme"
    ]
    valores_c = {
        int(fila["categorias"])
        for fila in crudo
        if fila.get("experimento") == "crecimiento_base"
        and fila.get("algoritmo") == "enumeracion_uniforme"
    }
    valores_m = {
        int(fila["instancias_busqueda"])
        for fila in crudo
        if fila.get("experimento") == "crecimiento_base"
        and fila.get("algoritmo") == "enumeracion_uniforme"
    }
    c = next(iter(valores_c)) if len(valores_c) == 1 else None
    m = next(iter(valores_m)) if len(valores_m) == 1 else None
    filas_ordenadas = sorted(graficas, key=lambda fila: int(fila["k_opciones"]))
    if filas_ordenadas and m:
        primer_n = int(filas_ordenadas[0]["total_configuraciones"])
        primer_tiempo = float(filas_ordenadas[0]["mediana_tiempo_segundos"])
        coste_por_evaluacion = primer_tiempo / (primer_n * m)
    else:
        coste_por_evaluacion = 0.0
    filas_tabla_formula = []
    for fila in filas_ordenadas:
        n = int(fila["total_configuraciones"])
        if m and coste_por_evaluacion:
            tiempo_referencia = n * m * coste_por_evaluacion
            desviacion = (
                float(fila["mediana_tiempo_segundos"]) / tiempo_referencia - 1
            ) * 100
            referencia_html = _numero(tiempo_referencia, 9)
            desviacion_html = f"{_numero(desviacion, 2)}%"
            evaluaciones_html = _entero(n * m)
        else:
            referencia_html = desviacion_html = evaluaciones_html = "—"
        filas_tabla_formula.append(
            f"<tr><td>K={_entero(fila['k_opciones'])}</td>"
            f"<td>{_entero(n)}</td>"
            f"<td>{evaluaciones_html}</td>"
            f"<td>{referencia_html}</td>"
            f"<td>{_numero(fila['mediana_tiempo_segundos'], 9)}</td>"
            f"<td>{desviacion_html}</td></tr>"
        )
    filas_formula = "".join(filas_tabla_formula)
    k_calibracion = filas_ordenadas[0]["k_opciones"] if filas_ordenadas else "—"
    expresion = (
        f"C={c} y M={m} fijos: T(N)=Θ(C·N·M)=Θ(N)."
        if c is not None and m is not None
        else "Para C y M fijos: T(N)=Θ(C·N·M)=Θ(N)."
    )
    return (
        "<div class=\"teoria-resumen\">"
        "<article><span class=\"teoria-paso\">01 · TAMAÑO</span>"
        "<h3>¿Qué crece?</h3>"
        "<p>En el eje de esta serie crece <strong>N</strong>, el número "
        "de configuraciones generadas por el producto de opciones. El tamaño "
        "del catálogo crece al aumentar K; C permanece fijo en el experimento.</p></article>"
        "<article><span class=\"teoria-paso\">02 · CONTEO</span>"
        "<h3>Operaciones dominantes</h3>"
        "<p>Por configuración se recorren M instancias y se comparan hasta C "
        "categorías, hasta C·M comparaciones. Repetido para N configuraciones, más "
        "la selección del mejor candidato. Con cinco categorías, <strong>T(N,M)=Θ(N·M)</strong>.</p></article>"
        "<article><span class=\"teoria-paso\">03 · CASO MEDIDO</span>"
        f"<h3>{_escapar(expresion)}</h3>"
        "<p>Como C y M se fijan, la enumeración es lineal respecto a N en este "
        "experimento. Si C crece y K se mantiene, N=K<sup>C</sup> y el costo "
        "es exponencial respecto a C. Para la codificación compacta usada, "
        "L=Θ(log K), de modo que este crecimiento también es exponencial "
        "respecto a la longitud física L.</p></article>"
        "</div>"
        "<div class=\"grafica-marco\">"
        "<h3>Predicción de crecimiento frente a tiempo real</h3>"
        "<p>La línea O(NM) se calibra sólo con el menor K "
        f"(K={_escapar(k_calibracion)}). Los demás puntos se contrastan sin reajustar "
        "la pendiente. Es una proyección de tendencia en este equipo, no una "
        "predicción universal de segundos ni una demostración formal.</p>"
        f"{_grafica_contraste_teorico(resumen, crudo)}"
        "</div>"
        "<div class=\"tabla-envoltura\"><table class=\"tabla-teoria\">"
        "<thead><tr><th>Tamaño</th><th>N configuraciones</th>"
        "<th>N × M operaciones dominantes</th><th>Tiempo de referencia (s)</th>"
        "<th>Tiempo mediano real (s)</th><th>Desviación respecto a referencia</th></tr></thead>"
        f"<tbody>{filas_formula}</tbody></table></div>"
        "<div class=\"grafica-marco\">"
        "<h3>Costos de las técnicas del proyecto</h3>"
        "<div class=\"tabla-envoltura\"><table><thead><tr><th>Método</th>"
        "<th>Tiempo de operación</th><th>Interpretación</th></tr></thead><tbody>"
        "<tr><td>Enumeración / Backtracking, peor caso</td>"
        "<td>Θ(N·M) con cinco categorías</td><td>Backtracking puede reducir nodos visitados; su peor caso explora el árbol completo.</td></tr>"
        "<tr><td>Successive Halving</td>"
        "<td>O(C·Q + Σ nᵣ log nᵣ)</td><td>Q=Σ nᵣ(sᵣ−sᵣ₋₁); incluye evaluaciones y ordenar sobrevivientes por ronda.</td></tr>"
        "<tr><td>Búsqueda por coordenadas</td>"
        "<td>O(C + I·S·C + R + C·Q)</td><td>R≤I·C·K·s solicitudes; Q≤R consultas nuevas con caché.</td></tr>"
        "<tr><td>Reparto uniforme limitado</td>"
        "<td>O(C·N·q + N)</td><td>q=min(M,⌊B/N⌋); cada configuración recibe q instancias.</td></tr>"
        "</tbody></table></div>"
        "<p class=\"nota\">Los parámetros y condiciones de estas expresiones se "
        "desarrollan paso a paso en los documentos 07 y 08. Las heurísticas no "
        "tienen una razón de aproximación universal demostrada para el evaluador arbitrario.</p>"
        "</div>"
        "<p class=\"nota\">La entrada compacta contiene la descripción de C "
        "categorías y sus opciones, más M vectores objetivo; N no se escribe "
        "en la entrada, se deriva como producto. El Word llama n a las M solicitudes. Esta serie usa N "
        "como parámetro de crecimiento experimental y también se explica el "
        "crecimiento con C. La longitud codificada L se detalla en los "
        "documentos 01 y 07.</p>"
    )


def _seccion_llm(directorio_resultados: Path) -> str:
    """Muestra el piloto real si existe; si no, explica cómo ejecutarlo.

    El panel no inventa resultados de LLM. La sección sólo presenta cifras
    cuando encuentra el JSON de metadatos y el CSV de configuraciones que deja
    una corrida real.
    """
    carpeta = directorio_resultados.parent / "resultados_llm"
    ruta_metadatos = carpeta / "piloto_llm_metadata.json"
    ruta_configuraciones = carpeta / "piloto_llm_configuraciones.csv"
    if not ruta_metadatos.exists() or not ruta_configuraciones.exists():
        return (
            "<div class=\"aviso-alcance\">"
            "<p><strong>El adaptador está implementado y probado, pero todavía no hay un piloto real ejecutado.</strong> "
            "El núcleo sintético no se sustituye: el piloto es una extensión de validez externa.</p>"
            "<p>Para ejecutarlo con un modelo local: "
            "<code>python ejecutar_piloto_llm.py --proveedor ollama --modelo &lt;modelo&gt;</code>. "
            "Con una API compatible con OpenAI: <code>--proveedor openai --modelo &lt;modelo&gt;</code> "
            "y la variable de entorno OPENAI_API_KEY.</p>"
            "</div>"
        )

    metadatos = json.loads(ruta_metadatos.read_text(encoding="utf-8"))
    filas = _leer_csv(ruta_configuraciones)
    filas.sort(
        key=lambda fila: (
            -float(fila["precision"]),
            -int(fila["aciertos"]),
            int(fila["indice"]),
        )
    )
    top = filas[:10]
    mejor = metadatos["mejor"]

    grupos_precision: dict[str, int] = {}
    for fila in filas:
        clave = f"{float(fila['precision']):.3f}"
        grupos_precision[clave] = grupos_precision.get(clave, 0) + 1
    maximo_grupo = max(grupos_precision.values(), default=1)
    barras = []
    for precision, cantidad in sorted(
        grupos_precision.items(), key=lambda par: float(par[0])
    ):
        ancho = max(3, int(100 * cantidad / maximo_grupo))
        tono = "#22d3ee" if float(precision) >= 0.875 else "#a78bfa" if float(precision) >= 0.625 else "#fb923c"
        barras.append(
            "<div class=\"barra-distribucion\">"
            f"<span class=\"barra-etiqueta\">{_escapar(precision)}</span>"
            "<div class=\"barra-fondo\">"
            f"<div class=\"barra-valor\" style=\"width:{ancho}%;background:{tono};color:{tono}\"></div></div>"
            f"<strong>{cantidad}</strong><span>configuraciones</span></div>"
        )

    tarjetas = (
        "<article class=\"kpi\">"
        f"<strong>{_escapar(metadatos['modelo'])}</strong>"
        "<span>modelo usado</span>"
        f"<small>Proveedor: {_escapar(metadatos['proveedor'])}.</small>"
        "</article>"
        "<article class=\"kpi\">"
        f"<strong>{_escapar(metadatos['preguntas'])}</strong>"
        "<span>preguntas del piloto</span>"
        "<small>Conjunto pequeño de demostración.</small>"
        "</article>"
        "<article class=\"kpi\">"
        f"<strong>{_escapar(metadatos['total_configuraciones'])}</strong>"
        "<span>configuraciones evaluadas</span>"
        "<small>Cinco categorías con dos opciones cada una.</small>"
        "</article>"
        "<article class=\"kpi\">"
        f"<strong>{_escapar(metadatos['consultas_nuevas'])}</strong>"
        "<span>consultas reales</span>"
        f"<small>Tiempo: {float(metadatos['tiempo_segundos']):.2f} segundos.</small>"
        "</article>"
        "<article class=\"kpi\">"
        f"<strong>{float(mejor['precision']):.3f}</strong>"
        "<span>precisión máxima</span>"
        f"<small>Ganador por desempate: {_escapar(mejor['identificador'])} · opciones {_escapar(mejor['opciones'])}.</small>"
        "</article>"
    )

    filas_tabla = "\n".join(
        "<tr>"
        f"<td>{_escapar(fila['identificador'])}</td>"
        f"<td>{_escapar(fila['opciones'])}</td>"
        f"<td class=\"num\">{_escapar(fila['aciertos'])}</td>"
        f"<td class=\"num\">{_numero(fila['precision'])}</td>"
        "</tr>"
        for fila in top
    )

    return (
        "<div class=\"kpis\">"
        f"{tarjetas}"
        "</div>"
        "<div class=\"grafica-marco grafica-distribucion\">"
        "<h3>Distribución de resultados entre configuraciones</h3>"
        "<p>La barra más larga representa el grupo con más configuraciones. "
        "La escala de precisión está normalizada entre grupos.</p>"
        f"{''.join(barras)}"
        "</div>"
        "<p class=\"nota\">Ranking: se muestran las 10 mejores de "
        f"{len(filas)} configuraciones evaluadas. La precisión es la proporción "
        f"de aciertos en las {_escapar(metadatos['preguntas'])} preguntas.</p>"
        "<div class=\"tabla-envoltura\"><table>"
        "<thead><tr><th>Configuración</th><th>Opciones</th><th>Aciertos</th><th>Precisión</th></tr></thead>"
        f"<tbody>{filas_tabla}</tbody></table></div>"
        "<p class=\"nota\">Este piloto depende del modelo, su versión y las preguntas elegidas. "
        "No es un benchmark ni una cota de calidad universal. El archivo de llamadas "
        "conserva cada prompt y cada respuesta para auditoría. "
        ""
        "<a href=\"../resultados_llm/piloto_llm_configuraciones.csv\">Ranking completo</a> · "
        "<a href=\"../resultados_llm/piloto_llm_llamadas.csv\">Registro de llamadas</a>.</p>"
    )


def _html(
    kpis: list[tuple[str, str, str]],
    tabla_comparacion: str,
    seccion_comparador: str,
    tarjetas_presupuesto: str,
    hallazgo_presupuesto: str,
    seccion_llm: str,
    seccion_teoria: str,
    seccion_laboratorio: str,
    seccion_simulador: str,
    galeria: str,
    seccion_calendario: str,
    seccion_crudo: str,
    documentos: str,
    total_crudo: int,
) -> str:
    """Ensambla el documento HTML completo."""
    tarjetas = "\n".join(
        "<article class=\"kpi\">"
        f"<strong>{_escapar(valor)}</strong>"
        f"<span>{_escapar(etiqueta)}</span>"
        f"<small>{_escapar(detalle)}</small>"
        "</article>"
        for valor, etiqueta, detalle in kpis
    )

    plantilla = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Panel offline de búsqueda de prompts: eficiencia teórica, tiempos medidos, comparación de algoritmos y piloto local con un modelo de lenguaje.">
<meta name="theme-color" content="#050b16">
<title>Panel de resultados — Búsqueda del prompt óptimo</title>
<style>
:root {
  color-scheme: dark;
  --tinta: #e8f3ff;
  --tenue: #a6bdd7;
  --acento: #38bdf8;
  --acento-suave: rgba(14, 116, 144, .16);
  --ambar: #fbbf24;
  --violeta: #a78bfa;
  --cian: #22d3ee;
  --rosa: #f472b6;
  --fondo: #050b16;
  --tarjeta: #0b1627;
  --borde: #1d3554;
  --resplandor: rgba(34, 211, 238, .14);
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; scroll-padding-top: 5rem; }
body {
  margin: 0;
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  color: var(--tinta);
  background:
    radial-gradient(ellipse at 16% 8%, rgba(14, 116, 144, .13), transparent 32rem),
    radial-gradient(ellipse at 88% 32%, rgba(91, 33, 182, .1), transparent 34rem),
    linear-gradient(rgba(56, 189, 248, .025) 1px, transparent 1px),
    linear-gradient(90deg, rgba(56, 189, 248, .025) 1px, transparent 1px),
    var(--fondo);
  background-size: auto, auto, 42px 42px, 42px 42px, auto;
  line-height: 1.55;
}
body::before { content: ""; position: fixed; inset: 0; pointer-events: none; z-index: -1; background: radial-gradient(circle at 50% 0%, rgba(8, 145, 178, .07), transparent 44rem); }
header.hero {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  background:
    linear-gradient(90deg, rgba(4, 10, 22, .97) 0%, rgba(4, 10, 22, .82) 38%, rgba(4, 10, 22, .2) 100%),
    url("fondo-futurista.svg") center 46% / cover,
    linear-gradient(135deg, #07152a, #102b52);
  color: #f4fbff;
  min-height: 350px;
  display: grid;
  align-items: center;
  padding: 4rem 1.5rem 3rem;
  border-bottom: 1px solid rgba(103, 232, 249, .24);
  box-shadow: 0 20px 80px rgba(3, 7, 18, .42);
}
.hero::after { content: ""; position: absolute; z-index: -1; width: 28rem; height: 28rem; right: 8%; top: 8%; border: 1px solid rgba(103, 232, 249, .16); border-radius: 50%; box-shadow: 0 0 48px rgba(34, 211, 238, .08), inset 0 0 42px rgba(59, 130, 246, .06); animation: orbit-pulse 8s ease-in-out infinite alternate; }
.hero-interno, main, footer { width: min(1200px, 100%); margin: 0 auto; }
.eyebrow { text-transform: uppercase; letter-spacing: .16em; font-size: .78rem; color: #67e8f9; margin: 0 0 .7rem; text-shadow: 0 0 18px rgba(34, 211, 238, .35); }
h1 { font-size: clamp(2.25rem, 5vw, 4.2rem); margin: 0 0 .85rem; line-height: 1.04; letter-spacing: -.035em; text-shadow: 0 5px 28px rgba(0, 0, 0, .52); }
.lead { max-width: 66ch; margin: 0; font-size: 1.06rem; color: #d5eaff; }
.badges { display: flex; flex-wrap: wrap; gap: .5rem; margin-top: 1.2rem; }
.badges span { background: rgba(8, 24, 46, .72); border: 1px solid rgba(103, 232, 249, .28); color: #c9f7ff; padding: .32rem .75rem; border-radius: 999px; font-size: .78rem; box-shadow: inset 0 0 16px rgba(34, 211, 238, .045); backdrop-filter: blur(8px); }
.flujo { display: flex; align-items: center; flex-wrap: wrap; gap: .62rem; margin-top: 1.5rem; color: #d6f7ff; font-size: .8rem; font-weight: 750; letter-spacing: .025em; }
.flujo span { padding: .48rem .78rem; border-radius: 9px; border: 1px solid rgba(103, 232, 249, .25); background: rgba(7, 22, 41, .7); box-shadow: inset 0 0 16px rgba(34,211,238,.04); backdrop-filter: blur(8px); }
.flujo b { color: #67e8f9; font-size: 1.25rem; text-shadow: 0 0 14px rgba(34, 211, 238, .7); }
nav {
  position: sticky; top: 0; z-index: 20;
  background: rgba(5, 11, 22, .88);
  border-bottom: 1px solid var(--borde);
  backdrop-filter: blur(16px);
  box-shadow: 0 8px 24px rgba(0, 0, 0, .23);
}
nav::after { content: ""; display: block; height: 2px; width: var(--progreso, 0%); background: linear-gradient(90deg, #22d3ee, #818cf8, #f472b6); box-shadow: 0 0 14px rgba(34, 211, 238, .7); transition: width .08s linear; }
.hallazgo { margin: 0 0 1.2rem; padding: clamp(1rem, 3vw, 1.5rem); border: 1px solid #307a8b; border-left: .3rem solid #67e8f9; border-radius: 12px; background: #102437; }
.hallazgo h3 { margin-top: 0; }
.hallazgo a { color: #a5f3fc; }
.paginacion { flex-wrap: wrap; }
.paginacion label { display: flex; gap: .45rem; align-items: center; }
#calendario:focus-visible { outline: 2px solid #67e8f9; outline-offset: 4px; }
nav ul { max-width: 1200px; margin: 0 auto; padding: .65rem 1.5rem; list-style: none; display: flex; gap: .45rem; overflow-x: auto; scrollbar-width: thin; }
nav a { display: block; color: var(--tenue); text-decoration: none; font-size: .84rem; white-space: nowrap; padding: .38rem .67rem; border: 1px solid transparent; border-radius: 999px; transition: color .18s, background .18s, border-color .18s; }
nav a:hover, nav a[aria-current="location"] { color: #cffafe; background: rgba(8, 145, 178, .14); border-color: rgba(103, 232, 249, .24); }
main { padding: 2.2rem 1.5rem 3.5rem; }
section { position: relative; margin-bottom: 1.5rem; padding: clamp(1.05rem, 2vw, 1.6rem); border: 1px solid rgba(56, 100, 145, .36); border-radius: 20px; background: linear-gradient(145deg, rgba(12, 26, 45, .94), rgba(8, 17, 31, .92)); box-shadow: 0 18px 44px rgba(0, 0, 0, .2), inset 0 1px rgba(255, 255, 255, .025); }
section::before { content: ""; position: absolute; left: 1.5rem; right: 1.5rem; top: 0; height: 1px; background: linear-gradient(90deg, transparent, rgba(103, 232, 249, .34), rgba(167, 139, 250, .18), transparent); }
h2 { font-size: clamp(1.3rem, 2.5vw, 1.65rem); margin: 0 0 .45rem; letter-spacing: -.015em; }
h2::before { content: "✦"; color: var(--cian); font-size: .85em; margin-right: .55rem; text-shadow: 0 0 12px rgba(34, 211, 238, .65); }
section > p.intro { color: var(--tenue); margin: 0 0 1.2rem; max-width: 82ch; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: .9rem; }
.kpi { position: relative; overflow: hidden; background: linear-gradient(145deg, rgba(16, 37, 63, .96), rgba(9, 21, 38, .98)); border: 1px solid rgba(64, 118, 165, .4); border-radius: 15px; padding: 1.05rem 1.1rem; box-shadow: 0 8px 24px rgba(0, 0, 0, .22), inset 0 1px rgba(255,255,255,.035); transition: transform .24s ease, border-color .24s ease, box-shadow .24s ease; }
.kpi::after { content: ""; position: absolute; width: 6rem; height: 6rem; right: -3rem; top: -3rem; border-radius: 50%; background: var(--resplandor); filter: blur(3px); }
.kpi:hover { transform: translateY(-5px); border-color: rgba(103, 232, 249, .63); box-shadow: 0 14px 32px rgba(0, 0, 0, .32), 0 0 22px rgba(34, 211, 238, .1); }
.kpi strong { position: relative; z-index: 1; display: block; font-size: clamp(1.55rem, 3vw, 2.05rem); line-height: 1.12; color: #67e8f9; text-shadow: 0 0 18px rgba(34, 211, 238, .2); }
.kpi:nth-child(3n+2) strong { color: #c4b5fd; text-shadow: 0 0 18px rgba(167, 139, 250, .19); }
.kpi:nth-child(3n) strong { color: #f0abfc; text-shadow: 0 0 18px rgba(232, 121, 249, .17); }
.kpi span { display: block; font-weight: 600; font-size: .92rem; }
.kpi small { position: relative; z-index: 1; color: var(--tenue); font-size: .77rem; }
.aviso-alcance {
  background: linear-gradient(110deg, rgba(8, 145, 178, .12), rgba(91, 33, 182, .08));
  border: 1px solid rgba(34, 211, 238, .25);
  border-left: 4px solid var(--cian);
  border-radius: 12px;
  padding: 1rem 1.2rem;
  margin: 1.2rem 0;
  box-shadow: 0 8px 26px rgba(0, 0, 0, .16);
}
.aviso-alcance strong { color: #67e8f9; }
.teoria-resumen { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: .9rem; margin: 1rem 0; }
.teoria-resumen article { background: linear-gradient(145deg, rgba(8, 145, 178, .12), rgba(12, 28, 48, .95)); border: 1px solid rgba(34, 211, 238, .3); border-radius: 14px; padding: 1.1rem; box-shadow: 0 8px 24px rgba(0, 0, 0, .19); }
.teoria-resumen article:nth-child(2) { background: linear-gradient(145deg, rgba(109, 40, 217, .15), rgba(12, 24, 45, .95)); border-color: rgba(167, 139, 250, .34); }
.teoria-resumen article:nth-child(3) { background: linear-gradient(145deg, rgba(217, 70, 239, .12), rgba(12, 24, 42, .95)); border-color: rgba(244, 114, 182, .31); }
.teoria-paso { color: #a5f3fc; font-size: .72rem; font-weight: 800; letter-spacing: .1em; }
.teoria-resumen h3, .grafica-marco h3 { margin: .25rem 0 .45rem; font-size: 1.05rem; }
.teoria-resumen p, .grafica-marco p { margin: 0; color: var(--tenue); font-size: .88rem; }
.grafica-marco { background: linear-gradient(145deg, rgba(11, 25, 44, .98), rgba(7, 16, 30, .98)); border: 1px solid rgba(57, 102, 151, .42); border-radius: 16px; margin: 1rem 0; padding: 1rem 1.2rem; box-shadow: 0 10px 30px rgba(0, 0, 0, .23), inset 0 1px rgba(255,255,255,.025); }
.grafica-teoria { display: block; width: 100%; height: auto; margin-top: .7rem; background: #081323; border: 1px solid rgba(56, 91, 131, .35); border-radius: 12px; }
.tabla-teoria { margin-top: .8rem; }
.barra-distribucion { display: grid; grid-template-columns: 4.5rem minmax(80px, 1fr) 2rem 8rem; align-items: center; gap: .7rem; margin: .7rem 0; font-variant-numeric: tabular-nums; }
.barra-etiqueta { font-weight: 750; color: #dbeafe; }
.barra-fondo { height: 13px; background: #1b2d46; border-radius: 99px; overflow: hidden; }
.barra-valor { height: 100%; border-radius: inherit; min-width: 3px; box-shadow: 0 0 12px currentColor; animation: barra-entrada .9s cubic-bezier(.2,.8,.2,1) both; }
.grafica-distribucion { max-width: 760px; }
.controles-grafica { align-items: end; }
.leyenda-algoritmos { display: flex; flex-wrap: wrap; gap: .45rem; margin: .8rem 0 1rem; }
.filtro-algoritmo, .algoritmo-tab { display: inline-flex; align-items: center; gap: .48rem; border: 1px solid color-mix(in srgb, var(--color-algoritmo) 42%, #19324d); border-radius: 999px; padding: .42rem .72rem; background: rgba(8, 19, 34, .72); color: #cfe5fb; font: inherit; font-size: .78rem; cursor: pointer; transition: background .18s, border-color .18s, transform .18s, opacity .18s; }
.filtro-algoritmo i, .algoritmo-tab i, .algoritmo-etiqueta i { width: .62rem; height: .62rem; flex: 0 0 .62rem; border-radius: 50%; background: var(--color-algoritmo); box-shadow: 0 0 10px color-mix(in srgb, var(--color-algoritmo) 70%, transparent); }
.filtro-algoritmo:hover, .algoritmo-tab:hover { transform: translateY(-1px); border-color: var(--color-algoritmo); }
.filtro-algoritmo:not(.activo) { opacity: .43; filter: saturate(.45); }
.filtro-algoritmo.activo, .algoritmo-tab[aria-pressed="true"] { background: color-mix(in srgb, var(--color-algoritmo) 16%, #0b1627); border-color: var(--color-algoritmo); box-shadow: 0 0 15px color-mix(in srgb, var(--color-algoritmo) 14%, transparent); }
.comparador-marco { padding: 1.15rem; }
.comparador-cabecera { display: flex; align-items: flex-start; justify-content: space-between; gap: 1rem; }
.indicador-live { display: inline-flex; align-items: center; gap: .42rem; flex: 0 0 auto; color: #8faac6; font-size: .7rem; text-transform: uppercase; letter-spacing: .08em; }
.indicador-live i { width: .48rem; height: .48rem; border-radius: 50%; background: #34d399; box-shadow: 0 0 12px #34d399; }
.grafica-interactiva { width: 100%; overflow-x: auto; margin: .5rem 0; }
.grafica-interactiva svg { display: block; width: 100%; min-width: 650px; height: auto; }
.tabla-distribucion { margin-top: .65rem; }
.tabla-distribucion th, .tabla-distribucion td { padding: .48rem .58rem; font-size: .78rem; }
.algoritmo-chip, .algoritmo-etiqueta { display: inline-flex; align-items: center; gap: .5rem; color: var(--color-algoritmo); font-weight: 730; }
.algoritmo-chip::before { content: ""; width: .58rem; height: .58rem; border-radius: 50%; background: var(--color-algoritmo); box-shadow: 0 0 9px color-mix(in srgb, var(--color-algoritmo) 65%, transparent); }
.tabla-agregada, .explorador-crudo, .galeria-originales, .visor-codigo { border: 1px solid rgba(56, 93, 133, .48); border-radius: 12px; background: rgba(7, 17, 31, .55); }
.tabla-agregada > summary, .explorador-crudo > summary, .galeria-originales > summary, .visor-codigo > summary { cursor: pointer; padding: .85rem 1rem; color: #a5e8ff; font-weight: 700; list-style: none; }
.tabla-agregada > summary::-webkit-details-marker, .explorador-crudo > summary::-webkit-details-marker, .galeria-originales > summary::-webkit-details-marker, .visor-codigo > summary::-webkit-details-marker { display: none; }
.tabla-agregada > summary::before, .explorador-crudo > summary::before, .galeria-originales > summary::before, .visor-codigo > summary::before { content: "＋"; display: inline-grid; place-items: center; width: 1.25rem; height: 1.25rem; margin-right: .5rem; border: 1px solid #35607d; border-radius: 50%; font-size: .78rem; }
.tabla-agregada[open] > summary::before, .explorador-crudo[open] > summary::before, .galeria-originales[open] > summary::before, .visor-codigo[open] > summary::before { content: "−"; }
.tabla-agregada > :not(summary), .explorador-crudo > :not(summary), .galeria-originales > :not(summary) { margin-left: 1rem; margin-right: 1rem; }
.tabla-agregada > :last-child, .explorador-crudo > :last-child, .galeria-originales > :last-child { margin-bottom: 1rem; }
.tabla-agregada[open], .explorador-crudo[open], .galeria-originales[open] { box-shadow: inset 0 0 26px rgba(34,211,238,.035); }
.laboratorio-controles { margin: .8rem 0 1rem; }
.laboratorio-controles > label { display: block; color: var(--tenue); font-size: .8rem; margin-bottom: .45rem; }
.laboratorio-tabs { display: flex; flex-wrap: wrap; gap: .45rem; }
.detalle-algoritmo { border-left: 3px solid var(--color-algoritmo); padding: 1rem 1rem 1rem 1.15rem; background: linear-gradient(110deg, color-mix(in srgb, var(--color-algoritmo) 8%, #0b1627), rgba(7,17,31,.8)); border-radius: 0 13px 13px 0; }
.algoritmo-resumen p { color: var(--tenue); margin: .4rem 0 1rem; }
.algoritmo-ficha { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px,1fr)); gap: .65rem; margin: .8rem 0; }
.algoritmo-ficha div { padding: .7rem .8rem; border: 1px solid rgba(56,93,133,.46); border-radius: 10px; background: rgba(5,13,24,.58); }
.algoritmo-ficha span { display: block; color: #7fa2c4; font-size: .68rem; text-transform: uppercase; letter-spacing: .07em; margin-bottom: .25rem; }
.algoritmo-ficha strong { display: block; color: #e2f2ff; font-size: .83rem; font-weight: 650; }
.visor-codigo { margin-top: .85rem; }
.visor-codigo > summary { padding: .65rem .8rem; font-size: .82rem; }
.visor-codigo pre { max-height: 460px; overflow: auto; margin: 0 .8rem .8rem; padding: 1rem; border: 1px solid #1c3857; border-radius: 9px; background: #030914; color: #c6e2fa; font: .76rem/1.55 "Cascadia Code", Consolas, monospace; tab-size: 4; }
.visor-codigo code { white-space: pre; }
.simulador-intro p { margin: .4rem 0 1rem; color: var(--tenue); }
.controles-simulador { align-items: end; }
.controles-simulador label { min-width: 125px; }
.controles-simulador input { width: 100%; min-width: 105px; padding: .48rem .62rem; border: 1px solid #294563; border-radius: 9px; background: #0b1a2d; color: var(--tinta); font: inherit; }
.controles-simulador button, .paginacion button { border: 1px solid #315574; border-radius: 9px; padding: .5rem .75rem; background: #10233a; color: #c9f5ff; cursor: pointer; font: inherit; font-size: .8rem; }
.controles-simulador button:hover, .paginacion button:not(:disabled):hover { border-color: #67e8f9; background: #12304a; }
.sim-resumen { display: flex; flex-wrap: wrap; gap: .55rem; margin: .8rem 0; }
.sim-pildora { border: 1px solid rgba(103,232,249,.22); border-radius: 999px; padding: .35rem .68rem; background: rgba(8,145,178,.09); color: #d3f7ff; font-size: .76rem; }
.sim-pildora strong { color: #67e8f9; font-variant-numeric: tabular-nums; }
.tabla-simulador td:first-child { color: var(--color-algoritmo); font-weight: 700; }
.crudo-resumen { display: flex; justify-content: space-between; align-items: center; gap: .8rem; flex-wrap: wrap; }
.paginacion { display: inline-flex; align-items: center; gap: .6rem; }
.paginacion span { color: var(--tenue); font-size: .78rem; font-variant-numeric: tabular-nums; }
.paginacion button:disabled { opacity: .35; cursor: not-allowed; }
.explorador-crudo .controles-crudo { margin-top: .4rem; }
.controles { display: flex; flex-wrap: wrap; gap: .8rem; margin: 1rem 0; }
.controles label { display: flex; flex-direction: column; font-size: .8rem; color: var(--tenue); gap: .3rem; }
select { font: inherit; padding: .48rem .65rem; border: 1px solid #294563; border-radius: 9px; background: #0b1a2d; color: var(--tinta); min-width: 150px; transition: border-color .18s, box-shadow .18s; }
.controles input[type="number"] { font: inherit; padding: .48rem .62rem; border: 1px solid #294563; border-radius: 9px; background: #0b1a2d; color: var(--tinta); width: 150px; }
select:focus-visible, a:focus-visible, button:focus-visible { outline: 2px solid #67e8f9; outline-offset: 3px; box-shadow: 0 0 0 4px rgba(34, 211, 238, .14); }
.tabla-envoltura { overflow-x: auto; background: rgba(7, 17, 31, .78); border: 1px solid rgba(49, 83, 120, .55); border-radius: 12px; box-shadow: inset 0 1px rgba(255,255,255,.02); }
table { border-collapse: collapse; width: 100%; font-size: .86rem; }
th, td { padding: .65rem .72rem; border-bottom: 1px solid rgba(39, 65, 94, .68); text-align: left; white-space: nowrap; }
th { background: linear-gradient(180deg, #142a44, #102138); font-size: .72rem; text-transform: uppercase; letter-spacing: .055em; color: #a5d7f4; position: sticky; top: 0; }
.grupo-tabla th { position: static; background: #162b46; color: #c2eaff; text-transform: none; letter-spacing: .015em; font-size: .82rem; }
#crudo-tabla caption { padding: .72rem; text-align: left; font-weight: 700; background: #102138; color: #c2eaff; }
tbody tr:nth-child(even) { background: rgba(20, 40, 64, .4); }
tbody tr { transition: background .15s, box-shadow .15s; }
tbody tr:hover { background: rgba(8, 145, 178, .16); box-shadow: inset 3px 0 #22d3ee; }
td.num { text-align: right; font-variant-numeric: tabular-nums; color: #c7e8ff; }
.algoritmo { font-weight: 600; }
.badge { display: inline-block; padding: .16rem .55rem; border-radius: 999px; font-size: .75rem; font-weight: 750; }
.badge.exacto { background: rgba(16, 185, 129, .17); color: #6ee7b7; border: 1px solid rgba(52, 211, 153, .32); }
.badge.heuristico { background: rgba(251, 191, 36, .13); color: #fcd34d; border: 1px solid rgba(251, 191, 36, .28); }
.politicas { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 1rem; margin-top: 1rem; }
.tarjeta-politica { background: linear-gradient(145deg, #102440, #09182b); border: 1px solid rgba(70, 120, 166, .45); border-radius: 14px; padding: 1rem 1.2rem; box-shadow: 0 8px 24px rgba(0,0,0,.22); }
.tarjeta-politica:first-child { border-top: 2px solid #22d3ee; }
.tarjeta-politica:last-child { border-top: 2px solid #a78bfa; }
.tarjeta-politica h3 { margin: 0 0 .6rem; font-size: 1rem; }
.tarjeta-politica dl { margin: 0; display: grid; gap: .35rem; }
.tarjeta-politica dl div { display: flex; justify-content: space-between; gap: 1rem; border-bottom: 1px dashed var(--borde); padding-bottom: .3rem; }
.tarjeta-politica dt { color: var(--tenue); font-size: .82rem; }
.tarjeta-politica dd { margin: 0; font-weight: 700; font-variant-numeric: tabular-nums; }
.galeria { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 1.2rem; }
.grafica { margin: 0; background: linear-gradient(145deg, #0d1d32, #091525); border: 1px solid rgba(60, 102, 146, .5); border-radius: 15px; padding: .8rem; box-shadow: 0 10px 28px rgba(0, 0, 0, .24); transition: transform .22s ease, border-color .22s ease, box-shadow .22s ease; }
.grafica:hover { transform: translateY(-4px); border-color: rgba(103, 232, 249, .6); box-shadow: 0 16px 36px rgba(0, 0, 0, .36), 0 0 18px rgba(34, 211, 238, .09); }
.grafica img { width: 100%; height: auto; display: block; background: #fff; border-radius: 6px; }
.grafica figcaption { color: #b4c8de; font-size: .8rem; margin-top: .6rem; }
.nota { color: var(--tenue); font-size: .82rem; }
.documentos { list-style: none; padding: 0; margin: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: .7rem; }
.documentos li { background: linear-gradient(145deg, #10213a, #0a1729); border: 1px solid rgba(56, 93, 133, .55); border-radius: 12px; padding: .8rem 1rem; transition: transform .2s, border-color .2s; }
.documentos li:hover { transform: translateY(-2px); border-color: rgba(103, 232, 249, .55); }
.documentos a { color: #67e8f9; font-weight: 700; text-decoration: none; }
.documentos a:hover { color: #c4b5fd; text-decoration: underline; }
.documentos span { display: block; color: var(--tenue); font-size: .8rem; }
footer { padding: 0 1.5rem 2.5rem; color: var(--tenue); font-size: .82rem; }
.reading-progress { position: fixed; z-index: 50; inset: 0 0 auto; height: 3px; background: linear-gradient(90deg,#22d3ee,#818cf8,#f472b6); transform: scaleX(0); transform-origin: left; box-shadow: 0 0 14px rgba(34,211,238,.7); pointer-events: none; }
.back-top { position: fixed; z-index: 30; right: 1.1rem; bottom: 1.1rem; width: 46px; height: 46px; border: 1px solid rgba(103,232,249,.42); border-radius: 50%; background: rgba(8,25,44,.88); color: #a5f3fc; font-size: 1.3rem; box-shadow: 0 8px 22px rgba(0,0,0,.35); cursor: pointer; opacity: 0; transform: translateY(10px); pointer-events: none; transition: opacity .2s, transform .2s, box-shadow .2s; }
.back-top.visible { opacity: 1; transform: translateY(0); pointer-events: auto; }
.back-top:hover { box-shadow: 0 0 22px rgba(34,211,238,.25); }
.reveal { opacity: 1; transform: none; }
.reveal.visible { animation: aparecer .65s cubic-bezier(.2,.7,.2,1) both; }
.kpi.reveal.visible:hover, .grafica.reveal.visible:hover { transform: translateY(-4px); }
.section-kicker { display: inline-flex; align-items: center; gap: .45rem; margin: .1rem 0 .6rem; color: #7dd3fc; text-transform: uppercase; letter-spacing: .12em; font-size: .69rem; font-weight: 800; }
.grafica img[role="button"] { cursor: zoom-in; }
.grafica img[role="button"]:focus-visible { outline: 3px solid #67e8f9; outline-offset: 3px; }
dialog#zoom-grafica { position: fixed; inset: 4vh 4vw; max-width: 1200px; max-height: 90vh; padding: 1rem; border: 1px solid rgba(103,232,249,.4); border-radius: 18px; background: #071323; color: var(--tinta); box-shadow: 0 24px 90px rgba(0,0,0,.72), 0 0 40px rgba(34,211,238,.12); }
dialog#zoom-grafica::backdrop { background: rgba(2,6,15,.82); backdrop-filter: blur(8px); }
dialog#zoom-grafica img { display: block; max-width: 100%; max-height: calc(82vh - 4rem); margin: 1.6rem auto .6rem; background: #fff; border-radius: 10px; }
dialog#zoom-grafica p { color: var(--tenue); text-align: center; font-size: .9rem; }
.cerrar-zoom { position: absolute; top: .5rem; right: .7rem; width: 38px; height: 38px; border: 1px solid #355475; border-radius: 50%; color: #c8f5ff; background: #10233a; font-size: 1.5rem; cursor: pointer; }
dialog#zoom-grafica form { position: absolute; top: .5rem; right: .5rem; margin: 0; }
@keyframes orbit-pulse { from { transform: scale(.96) rotate(-5deg); opacity: .55; } to { transform: scale(1.04) rotate(5deg); opacity: 1; } }
@keyframes barra-entrada { from { transform: scaleX(.05); transform-origin: left; opacity: .3; } to { transform: scaleX(1); transform-origin: left; opacity: 1; } }
@keyframes aparecer { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: translateY(0); } }
@media (max-width: 640px) {
  header.hero { min-height: 320px; padding: 3rem 1.15rem 2.4rem; background-position: center, 62% center, center; }
  .hero::after { right: -8rem; top: 1rem; width: 20rem; height: 20rem; }
  .flujo { gap: .35rem; font-size: .72rem; }
  .flujo span { padding: .4rem .55rem; }
  main { padding: 1rem .75rem 2.5rem; }
  section { border-radius: 15px; padding: 1rem; margin-bottom: .9rem; }
  .galeria { grid-template-columns: 1fr; }
  .barra-distribucion { grid-template-columns: 3.8rem minmax(60px, 1fr) 1.5rem 6.4rem; gap: .4rem; font-size: .78rem; }
}
@media print {
  nav { display: none; }
  body, section { background: #fff; color: #111827; }
  .kpi, .grafica-marco, .tarjeta-politica { background: #fff; color: #111827; box-shadow: none; }
  section { break-inside: avoid; }
  .grafica { break-inside: avoid; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { scroll-behavior: auto !important; animation-duration: .01ms !important; animation-iteration-count: 1 !important; transition-duration: .01ms !important; }
  .reveal, .reveal.visible { opacity: 1; transform: none; animation: none; }
}
</style>
</head>
<body>
<header class="hero">
  <div class="hero-interno">
    <p class="eyebrow">Proyecto semestral · Análisis y Diseño de Algoritmos</p>
    <h1>Búsqueda del prompt óptimo</h1>
    <p class="lead">Panel de resultados generado desde los archivos de la corrida real. Cada cifra proviene de un CSV; ninguna está escrita a mano.</p>
    <div class="badges">
      <span>Oráculo sintético reproducible</span>
      <span>Datos leídos de los CSV</span>
      <span>Piloto local con LLM ejecutado</span>
      <span>Panel offline y de solo lectura</span>
    </div>
    <div class="flujo" aria-label="Flujo del experimento">
      <span>Catálogo</span><b aria-hidden="true">›</b>
      <span>Evaluación</span><b aria-hidden="true">›</b>
      <span>Búsqueda</span><b aria-hidden="true">›</b>
      <span>Validación</span>
    </div>
  </div>
</header>
<nav aria-label="Secciones del panel">
  <ul>
    <li><a href="#resumen" data-secciones="resumen presupuesto comparacion graficas">Resultados</a></li>
    <li><a href="#alcance" data-secciones="alcance teoria llm">Método</a></li>
    <li><a href="#laboratorio" data-secciones="laboratorio simulador documentos">Sustentación</a></li>
    <li><a href="#calendario" data-secciones="calendario crudo">Auditoría</a></li>
  </ul>
</nav>
<main>
  <section id="resumen">
    <h2>Resumen de la corrida</h2>
__HALLAZGO_PRESUPUESTO__
    <p class="intro">Indicadores calculados al abrir el panel desde la tabla cruda, el resumen y el calendario. Los conteos cambian si regeneras el experimento con otra configuración.</p>
    <div class="kpis">
      __KPIS__
    </div>
  </section>

  <section id="presupuesto">
    <h2>Comparación con igual presupuesto</h2>
    <p class="intro">Las dos políticas gastan el mismo número de consultas efectivas. La referencia exacta se muestra en la tabla de distribuciones con el experimento de comparación.</p>
    <div class="politicas">
__TARJETAS_PRESUPUESTO__
    </div>
  </section>

  <section id="comparacion">
    <h2>Distribuciones por algoritmo</h2>
    <p class="intro">Explora los cinco números de cada métrica: extremos, cuartiles y mediana. Cada método mantiene el mismo color en gráficos, tablas y laboratorio.</p>
__SECCION_COMPARADOR__
    <details class="tabla-agregada">
      <summary>Ver tabla agregada completa</summary>
      <div class="controles">
        <label>Experimento <select id="filtro-experimento"><option value="">Todos</option></select></label>
        <label>Algoritmo <select id="filtro-algoritmo"><option value="">Todos</option></select></label>
        <label>K <select id="filtro-k"><option value="">Todos</option></select></label>
      </div>
      <p class="nota" id="comparacion-conteo"></p>
      <div class="tabla-envoltura">
        <table id="tabla-comparacion">
          <thead><tr>
            <th>Algoritmo</th><th>Semillas</th>
            <th>Consultas</th><th>Precisión</th><th>Diferencia al óptimo</th><th>Tasa de óptimo</th>
          </tr></thead>
          __TABLA_COMPARACION__
        </table>
      </div>
    </details>
  </section>

  <section id="graficas">
    <h2>Gráficas experimentales</h2>
    <p class="intro">La vista principal reinterpreta los CSV en gráficos interactivos. También puedes consultar y ampliar las siete figuras SVG originales.</p>
    <details class="galeria-originales">
      <summary>Abrir las siete gráficas originales del experimento</summary>
      <div class="galeria">__GALERIA__</div>
    </details>
  </section>

  <section id="alcance">
    <h2>Alcance: oráculo sintético y LLM real</h2>
    <p class="intro">Esta distinción es deliberada y conviene explicarla en la sustentación.</p>
    <div class="aviso-alcance">
      <p><strong>El núcleo usa un oráculo sintético binario.</strong> El taller permite expresamente instancias sintéticas y exige reproducibilidad sin GPU. Ese oráculo aísla el comportamiento de los algoritmos: mide consultas, poda, rondas y calidad sin el ruido, el costo y la variabilidad de un modelo de lenguaje.</p>
      <p><strong>La integración con un LLM real ya se ejecutó como extensión separada.</strong> El piloto registrado en este panel usó gemma3:4b mediante Ollama y conservó prompts y respuestas. El adaptador también admite servicios compatibles con OpenAI. Este piloto aporta validez externa limitada al modelo y al conjunto de preguntas; no reemplaza las pruebas del núcleo.</p>
      <p><strong>Por qué no se mezclan:</strong> si el oráculo cambiara a un LLM dentro del mismo experimento, los tiempos y las precisiones dejarían de ser comparables con la teoría y con las corridas ya verificadas. La comparación honesta se hace en dos planos: núcleo sintético para los algoritmos y piloto real para la validez externa.</p>
    </div>
  </section>

  <section id="teoria">
    <h2>Tamaño de entrada y eficiencia teórica</h2>
    <p class="intro">La gráfica contrasta la deducción de operaciones con tiempos medidos crecientes; separa claramente el tamaño experimental N de la codificación compacta del problema.</p>
__SECCION_TEORIA__
  </section>

  <section id="llm">
    <h2>Piloto con modelo de lenguaje real</h2>
    <p class="intro">Extensión de validez externa. No sustituye al experimento sintético ni cambia sus conclusiones; muestra el mismo flujo de búsqueda contra un modelo concreto.</p>
__SECCION_LLM__
  </section>

  <section id="laboratorio">
    <h2>Laboratorio: conoce el código</h2>
    <p class="intro">Selecciona un método para ver qué hace, qué parámetro tocar y el módulo exacto. Los fragmentos son el código del proyecto, no pseudocódigo.</p>
__SECCION_LABORATORIO__
  </section>

  <section id="simulador">
    <h2>Cambia parámetros para la sustentación</h2>
    <p class="intro">Ensaya cómo crecen las consultas al cambiar el tamaño. Es una calculadora de fórmulas, no ejecuta experimentos ni genera precisiones ficticias.</p>
__SECCION_SIMULADOR__
  </section>

  <section id="documentos">
    <h2>Documentos técnicos</h2>
    <p class="intro">Los enlaces abren los archivos Markdown del proyecto. El panel no los reemplaza: los organiza para la lectura y la sustentación.</p>
    <ul class="documentos">
__DOCUMENTOS__
    </ul>
  </section>

  <section id="calendario" tabindex="-1">
    <h2>Calendario de Successive Halving</h2>
    <p class="intro">Selecciona el experimento, el tamaño y la semilla para ver las rondas de una sola corrida.</p>
__CALENDARIO__
  </section>

  <section id="crudo">
    <h2>Auditoría de corridas individuales</h2>
    <p class="intro">Cada página compara los algoritmos de una semilla, agrupados por experimento y tamaño.</p>
__CRUDO__
  </section>
</main>
<footer>
  <p>Panel generado automáticamente desde resultados/experimento_crecimiento.csv, resultados/resumen_experimento_crecimiento.csv y resultados/calendario_successive_halving.csv. Total de corridas en el explorador: __TOTAL_CRUDO__.</p>
</footer>
<div class="reading-progress" id="reading-progress" aria-hidden="true"></div>
<button class="back-top" id="back-top" type="button" aria-label="Volver arriba" title="Volver arriba">↑</button>
<dialog id="zoom-grafica" aria-label="Vista ampliada de la gráfica">
  <form method="dialog"><button class="cerrar-zoom" aria-label="Cerrar gráfica">×</button></form>
  <img alt="">
  <p></p>
</dialog>
<script>
(function () {
  "use strict";

  // Entrada progresiva de secciones y tarjetas; sin soporte de observador,
  // todo el contenido permanece visible y accesible.
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var elementosAnimados = Array.prototype.slice.call(
    document.querySelectorAll("main section, .kpi, .grafica, .tarjeta-politica, .teoria-resumen article")
  );
  if (!reduceMotion && "IntersectionObserver" in window) {
    var observadorEntrada = new IntersectionObserver(function (entradas) {
      entradas.forEach(function (entrada) {
        if (entrada.isIntersecting) {
          entrada.target.classList.add("visible");
          observadorEntrada.unobserve(entrada.target);
        }
      });
    }, { threshold: 0.08, rootMargin: "0px 0px -30px 0px" });
    elementosAnimados.forEach(function (elemento, indice) {
      elemento.classList.add("reveal");
      elemento.style.transitionDelay = (Math.min(indice % 5, 4) * 55) + "ms";
      observadorEntrada.observe(elemento);
    });
  } else {
    elementosAnimados.forEach(function (elemento) { elemento.classList.add("visible"); });
  }

  // Barra de lectura y navegación activa según la sección visible.
  var barraLectura = document.getElementById("reading-progress");
  var botonArriba = document.getElementById("back-top");
  function actualizarLectura() {
    var recorrido = document.documentElement.scrollHeight - window.innerHeight;
    var proporcion = recorrido > 0 ? Math.min(1, window.scrollY / recorrido) : 0;
    barraLectura.style.transform = "scaleX(" + proporcion + ")";
    document.querySelector("nav").style.setProperty("--progreso", (proporcion * 100) + "%");
    botonArriba.classList.toggle("visible", window.scrollY > 480);
  }
  window.addEventListener("scroll", actualizarLectura, { passive: true });
  window.addEventListener("resize", actualizarLectura);
  actualizarLectura();
  botonArriba.addEventListener("click", function () {
    window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
  });

  var secciones = Array.prototype.slice.call(document.querySelectorAll("main section[id]"));
  var enlacesSeccion = Array.prototype.slice.call(document.querySelectorAll("nav a[href^='#']"));
  if ("IntersectionObserver" in window) {
    var observadorNav = new IntersectionObserver(function (entradas) {
      entradas.forEach(function (entrada) {
        if (!entrada.isIntersecting) { return; }
        enlacesSeccion.forEach(function (enlace) {
          if (enlace.dataset.secciones.split(" ").includes(entrada.target.id)) {
            enlace.setAttribute("aria-current", "location");
          } else {
            enlace.removeAttribute("aria-current");
          }
        });
      });
    }, { rootMargin: "-18% 0px -72% 0px" });
    secciones.forEach(function (seccion) { observadorNav.observe(seccion); });
  }

  // Galería ampliable: clic o teclado sobre cada SVG abre una vista mayor.
  var zoom = document.getElementById("zoom-grafica");
  var imagenZoom = zoom.querySelector("img");
  var pieZoom = zoom.querySelector("p");
  document.querySelectorAll(".grafica img").forEach(function (imagen) {
    function abrirZoom() {
      imagenZoom.src = imagen.src;
      imagenZoom.alt = imagen.alt;
      pieZoom.textContent = imagen.alt;
      if (typeof zoom.showModal === "function") { zoom.showModal(); }
    }
    imagen.addEventListener("click", abrirZoom);
    imagen.addEventListener("keydown", function (evento) {
      if (evento.key === "Enter" || evento.key === " ") {
        evento.preventDefault();
        abrirZoom();
      }
    });
  });
  zoom.addEventListener("click", function (evento) {
    if (evento.target === zoom) { zoom.close(); }
  });

  // Los KPI numéricos cuentan al entrar en pantalla. Los nombres de modelo y
  // texto libre se excluyen automáticamente.
  if (!reduceMotion && "IntersectionObserver" in window) {
    var observadorKpi = new IntersectionObserver(function (entradas) {
      entradas.forEach(function (entrada) {
        if (!entrada.isIntersecting) { return; }
        var cifra = entrada.target;
        var textoOriginal = cifra.textContent.trim();
        var objetivo = Number(textoOriginal.replace(/,/g, ""));
        if (!Number.isFinite(objetivo) || !textoOriginal) {
          observadorKpi.unobserve(cifra);
          return;
        }
        var decimales = (textoOriginal.split(".")[1] || "").length;
        var inicioAnimacion = performance.now();
        function contar(ahora) {
          var avance = Math.min(1, (ahora - inicioAnimacion) / 720);
          var suave = 1 - Math.pow(1 - avance, 3);
          cifra.textContent = (objetivo * suave).toFixed(decimales);
          if (avance < 1) { requestAnimationFrame(contar); }
          else { cifra.textContent = textoOriginal; }
        }
        requestAnimationFrame(contar);
        observadorKpi.unobserve(cifra);
      });
    }, { threshold: 0.6 });
    document.querySelectorAll(".kpi strong").forEach(function (cifra) {
      observadorKpi.observe(cifra);
    });
  }

  function esc(valor) {
    return String(valor)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function unicos(valores) {
    return Array.from(new Set(valores)).sort(function (a, b) {
      return a - b;
    });
  }

  function llenar(select, valores, etiqueta) {
    valores.forEach(function (valor) {
      var opcion = document.createElement("option");
      opcion.value = String(valor);
      opcion.textContent = etiqueta ? etiqueta(valor) : String(valor);
      select.appendChild(opcion);
    });
  }

  // Distribuciones SVG generadas desde los resúmenes estadísticos del CSV.
  // Las bandas muestran P25-P75; los bigotes muestran mínimo-máximo.
  var datosAlgoritmos = window.DATOS_ALGORITMOS || [];
  var selectGraficaK = document.getElementById("grafica-k");
  var selectGraficaMetrica = document.getElementById("grafica-metrica");
  var graficaDistribucion = document.getElementById("grafica-distribucion");
  var tablaDistribucion = document.getElementById("grafica-tabla");
  var resumenDistribucion = document.getElementById("grafica-resumen");
  var metricasGrafica = {
    precision: { titulo: "Precisión de búsqueda", campo: "precision", unidad: "%", factor: 100, tipo: "caja" },
    tiempo: { titulo: "Tiempo de ejecución", campo: "tiempo", unidad: "ms", factor: 1000, tipo: "caja" },
    reservada: { titulo: "Precisión reservada", campo: "reservada", unidad: "%", factor: 100, tipo: "caja" },
    consultas: { titulo: "Consultas nuevas", campo: "consultas", unidad: "consultas", factor: 1, tipo: "barra" },
    optimo: { titulo: "Recuperación del óptimo", campo: "optimo", unidad: "%", factor: 100, tipo: "barra" },
    brecha: { titulo: "Brecha frente al óptimo", campo: "brecha", unidad: "%", factor: 100, tipo: "barra" }
  };
  var algoritmosActivos = new Set(Array.from(document.querySelectorAll(".filtro-algoritmo")).map(function (b) {
    return b.dataset.algoritmo;
  }));

  function formatoGrafica(valor, metrica) {
    var escalado = valor * metrica.factor;
    var decimales = metrica.unidad === "ms" ? 3 : metrica.unidad === "consultas" ? 0 : 1;
    return escalado.toLocaleString("es-ES", { maximumFractionDigits: decimales, minimumFractionDigits: decimales }) +
      (metrica.unidad === "consultas" ? "" : " " + metrica.unidad);
  }

  function elementoSvg(nombre, atributos, texto) {
    var elemento = document.createElementNS("http://www.w3.org/2000/svg", nombre);
    Object.keys(atributos || {}).forEach(function (clave) {
      elemento.setAttribute(clave, String(atributos[clave]));
    });
    if (texto !== undefined) { elemento.textContent = texto; }
    return elemento;
  }

  function pintarDistribucion() {
    if (!selectGraficaK || !selectGraficaMetrica) { return; }
    var k = Number(selectGraficaK.value);
    var metrica = metricasGrafica[selectGraficaMetrica.value] || metricasGrafica.precision;
    var filas = datosAlgoritmos.filter(function (fila) {
      return Number(fila.k) === k && algoritmosActivos.has(fila.algoritmo);
    });
    document.getElementById("grafica-titulo").textContent = metrica.titulo + " · K=" + k;
    graficaDistribucion.replaceChildren();
    tablaDistribucion.replaceChildren();
    if (!filas.length) {
      graficaDistribucion.textContent = "Activa al menos un algoritmo para ver su distribución.";
      resumenDistribucion.textContent = "";
      return;
    }

    var valores = filas.map(function (fila) {
      var lista = fila.metricas[metrica.campo] || [];
      return metrica.tipo === "caja" ? lista.map(Number) : [Number(lista[0] || 0)];
    });
    var maximo = Math.max.apply(null, valores.map(function (lista) {
      return Math.max.apply(null, lista) * metrica.factor;
    }));
    var escalaMax = maximo > 0 ? maximo * 1.12 : 1;
    var ancho = 1040;
    var inicioGrafica = 290;
    var anchoGrafica = 690;
    var altoFila = 52;
    var arriba = 26;
    var alto = arriba + filas.length * altoFila + 48;
    var svg = elementoSvg("svg", {
      viewBox: "0 0 " + ancho + " " + alto,
      role: "img",
      "aria-label": metrica.titulo + " por algoritmo para K=" + k
    });
    var plotFin = inicioGrafica + anchoGrafica;
    function x(valor) {
      return inicioGrafica + (valor * metrica.factor / escalaMax) * anchoGrafica;
    }
    function y(indice) { return arriba + indice * altoFila + 20; }
    function tituloEstadistica(nombre, stats, semillas) {
      if (metrica.tipo === "caja") {
        return nombre + " · n=" + semillas +
          " · mín " + formatoGrafica(stats[0], metrica) +
          " · P25 " + formatoGrafica(stats[1], metrica) +
          " · med " + formatoGrafica(stats[2], metrica) +
          " · P75 " + formatoGrafica(stats[3], metrica) +
          " · máx " + formatoGrafica(stats[4], metrica);
      }
      return nombre + " · n=" + semillas + " · " + formatoGrafica(stats[0], metrica);
    }

    for (var tick = 0; tick <= 4; tick += 1) {
      var proporcion = tick / 4;
      var pos = inicioGrafica + proporcion * anchoGrafica;
      svg.appendChild(elementoSvg("line", {
        x1: pos, y1: arriba - 8, x2: pos, y2: arriba + filas.length * altoFila - 4,
        stroke: "#26415f", "stroke-dasharray": "4 6"
      }));
      svg.appendChild(elementoSvg("text", {
        x: pos, y: alto - 12, fill: "#91abc7", "font-size": "12", "text-anchor": "middle"
      }, formatoGrafica(escalaMax * proporcion / metrica.factor, metrica)));
    }

    filas.forEach(function (fila, indice) {
      var stats = (fila.metricas[metrica.campo] || []).map(Number);
      if (metrica.tipo === "caja" && stats.length !== 5) { return; }
      var centro = y(indice);
      var color = fila.color;
      var texto = tituloEstadistica(fila.nombre, stats, fila.semillas);
      svg.appendChild(elementoSvg("text", {
        x: 12, y: centro + 4, fill: color, "font-size": "13", "font-weight": "700"
      }, fila.nombre));
      svg.appendChild(elementoSvg("text", {
        x: 246, y: centro + 4, fill: "#829bb7", "font-size": "11", "text-anchor": "end"
      }, "n=" + fila.semillas));
      if (metrica.tipo === "caja") {
        svg.appendChild(elementoSvg("line", {
          x1: x(stats[0]), y1: centro, x2: x(stats[4]), y2: centro,
          stroke: color, "stroke-width": "2", "stroke-linecap": "round"
        }));
        svg.appendChild(elementoSvg("line", {
          x1: x(stats[0]), y1: centro - 6, x2: x(stats[0]), y2: centro + 6,
          stroke: color, "stroke-width": "2"
        }));
        svg.appendChild(elementoSvg("line", {
          x1: x(stats[4]), y1: centro - 6, x2: x(stats[4]), y2: centro + 6,
          stroke: color, "stroke-width": "2"
        }));
        var caja = elementoSvg("rect", {
          x: x(stats[1]), y: centro - 10, width: Math.max(2, x(stats[3]) - x(stats[1])),
          height: 20, rx: 5, fill: color, "fill-opacity": ".25", stroke: color, "stroke-width": "1.5"
        });
        caja.appendChild(elementoSvg("title", {}, texto));
        svg.appendChild(caja);
        var mediana = elementoSvg("line", {
          x1: x(stats[2]), y1: centro - 12, x2: x(stats[2]), y2: centro + 12,
          stroke: "#f8fbff", "stroke-width": "2.5"
        });
        mediana.appendChild(elementoSvg("title", {}, texto));
        svg.appendChild(mediana);
      } else {
        var barra = elementoSvg("rect", {
          x: inicioGrafica, y: centro - 8, width: Math.max(2, x(stats[0]) - inicioGrafica),
          height: 16, rx: 8, fill: color, "fill-opacity": ".8"
        });
        barra.appendChild(elementoSvg("title", {}, texto));
        svg.appendChild(barra);
        svg.appendChild(elementoSvg("circle", {
          cx: x(stats[0]), cy: centro, r: 5, fill: "#f8fbff", stroke: color, "stroke-width": "2"
        }));
      }
      var grupo = elementoSvg("g", { class: "marca-dato" });
      grupo.appendChild(elementoSvg("title", {}, texto));
      svg.appendChild(grupo);

      var tr = document.createElement("tr");
      tr.innerHTML =
        '<td><span class="algoritmo-chip" style="--color-algoritmo:' + esc(color) + '">' +
          esc(fila.nombre) + '</span></td>' +
        '<td class="num">' + esc(fila.semillas) + '</td>' +
        (metrica.tipo === "caja"
          ? stats.map(function (valor) { return '<td class="num">' + esc(formatoGrafica(valor, metrica)) + '</td>'; }).join("")
          : '<td class="num">—</td><td class="num">—</td><td class="num">' +
            esc(formatoGrafica(stats[0], metrica)) +
            '</td><td class="num">—</td><td class="num">—</td>');
      tablaDistribucion.appendChild(tr);
    });
    graficaDistribucion.appendChild(svg);
    resumenDistribucion.textContent = filas.length + " métodos · K=" + k +
      " · tamaño experimental N=" + filas[0].n +
      (metrica.tipo === "caja"
        ? " · cada caja resume mínimo, P25, mediana, P75 y máximo."
        : " · barras para la mediana por método.");
  }

  if (selectGraficaK && datosAlgoritmos.length) {
    llenar(selectGraficaK, unicos(datosAlgoritmos.map(function (fila) { return Number(fila.k); })),
      function (valor) { return "K=" + valor; });
    selectGraficaK.value = String(Math.min.apply(null, datosAlgoritmos.map(function (fila) { return Number(fila.k); })));
    selectGraficaK.addEventListener("change", pintarDistribucion);
    selectGraficaMetrica.addEventListener("change", pintarDistribucion);
    document.querySelectorAll(".filtro-algoritmo").forEach(function (boton) {
      boton.addEventListener("click", function () {
        var id = boton.dataset.algoritmo;
        if (algoritmosActivos.has(id)) { algoritmosActivos.delete(id); }
        else { algoritmosActivos.add(id); }
        boton.classList.toggle("activo", algoritmosActivos.has(id));
        boton.setAttribute("aria-pressed", String(algoritmosActivos.has(id)));
        pintarDistribucion();
      });
    });
    pintarDistribucion();
  }

  // Selector de código: el panel muestra el módulo real asociado al algoritmo.
  var tabsAlgoritmo = document.querySelectorAll(".algoritmo-tab");
  var detallesAlgoritmo = document.querySelectorAll("[data-algoritmo-detalle]");
  tabsAlgoritmo.forEach(function (boton) {
    boton.addEventListener("click", function () {
      var id = boton.dataset.algoritmo;
      tabsAlgoritmo.forEach(function (otro) {
        otro.setAttribute("aria-pressed", String(otro === boton));
      });
      detallesAlgoritmo.forEach(function (detalle) {
        detalle.hidden = detalle.dataset.algoritmoDetalle !== id;
      });
    });
  });

  // Simulador de conteos teóricos: no ejecuta el evaluador.
  var simK = document.getElementById("sim-k");
  var simM = document.getElementById("sim-m");
  var simB = document.getElementById("sim-b");
  var simResultados = document.getElementById("sim-resultados");
  var simResumen = document.getElementById("sim-resumen");
  var categoriasFijas = 5;
  function formatoEntero(valor) {
    return Math.round(valor).toLocaleString("es-ES");
  }
  function simularConteos() {
    if (!simK || !simM || !simB) { return; }
    var k = Math.max(2, Math.min(10, Number(simK.value) || 2));
    var m = Math.max(1, Math.min(64, Number(simM.value) || 1));
    var presupuesto = Math.max(1, Math.min(10000000, Number(simB.value) || 1));
    simK.value = k; simM.value = m; simB.value = presupuesto;
    var n = Math.pow(k, categoriasFijas);
    var exactas = n * m;
    var coordenadas = 10 * categoriasFijas * k * m;
    var qUniforme = Math.min(m, Math.floor(presupuesto / n));
    var uniforme = n * qUniforme;
    var usadosSH = 0;
    var sobrevivientes = n;
    var muestraActual = 0;
    var rondasSH = 0;
    while (muestraActual < m && sobrevivientes > 1) {
      var objetivo = Math.min(m, muestraActual === 0 ? 1 : muestraActual * 2);
      if (objetivo <= muestraActual) { break; }
      var consultasRonda = sobrevivientes * (objetivo - muestraActual);
      if (usadosSH + consultasRonda > presupuesto) { break; }
      usadosSH += consultasRonda;
      sobrevivientes = Math.max(1, Math.ceil(sobrevivientes / 2));
      muestraActual = objetivo;
      rondasSH += 1;
    }
    var filas = [
      ["enumeracion_uniforme", exactas, "N·M evaluaciones; referencia exacta."],
      ["backtracking_cota_independiente", exactas, "Peor caso de consultas; la poda puede reducirlo."],
      ["backtracking_cota_generica", exactas, "Peor caso sin poda útil."],
      ["successive_halving", usadosSH, rondasSH + " rondas completas; sin estimar calidad."],
      ["busqueda_coordenadas", coordenadas, "Cota de solicitudes; la caché reduce consultas nuevas."],
      ["reparto_uniforme_limitado", uniforme, "q=" + qUniforme + " por configuración; usa " + formatoEntero(presupuesto - uniforme) + " consultas menos que B."]
    ];
    simResultados.replaceChildren();
    filas.forEach(function (fila) {
      var info = window.ALGORITMOS_UI ? window.ALGORITMOS_UI[fila[0]] : null;
      var color = info ? info.color : "#94a3b8";
      var nombre = info ? info.nombre : fila[0];
      var tr = document.createElement("tr");
      tr.innerHTML =
        '<td><span class="algoritmo-chip" style="--color-algoritmo:' + color + '">' + esc(nombre) + '</span></td>' +
        '<td class="num">' + esc(formatoEntero(fila[1])) + '</td>' +
        '<td>' + esc(fila[2]) + '</td>';
      simResultados.appendChild(tr);
    });
    simResumen.innerHTML =
      '<span class="sim-pildora">C = <strong>5</strong></span>' +
      '<span class="sim-pildora">N = K⁵ = <strong>' + esc(formatoEntero(n)) + '</strong></span>' +
      '<span class="sim-pildora">N·M exactas = <strong>' + esc(formatoEntero(exactas)) + '</strong></span>' +
      '<span class="sim-pildora">Presupuesto B = <strong>' + esc(formatoEntero(presupuesto)) + '</strong></span>';
  }
  [simK, simM, simB].forEach(function (campo) {
    if (campo) { campo.addEventListener("input", simularConteos); }
  });
  var botonRestablecerSimulador = document.getElementById("sim-restablecer");
  if (botonRestablecerSimulador) {
    botonRestablecerSimulador.addEventListener("click", function () {
      simK.value = "2"; simM.value = "8"; simB.value = "96";
      simularConteos();
    });
  }
  simularConteos();

  var nombresExperimentos = __NOMBRES_EXPERIMENTOS__;

  function nombreExperimento(experimento) {
    return Object.hasOwn(nombresExperimentos, experimento)
      ? nombresExperimentos[experimento] : experimento.replace(/_/g, " ");
  }

  // Filtros de la tabla de comparación.
  var gruposComparacion = Array.from(document.querySelectorAll("#tabla-comparacion tbody")).map(function (grupo) {
    return { elemento: grupo, filas: Array.from(grupo.querySelectorAll("tr[data-algoritmo]")) };
  });
  var filas = gruposComparacion.flatMap(function (grupo) { return grupo.filas; });
  var filtroExperimento = document.getElementById("filtro-experimento");
  var filtroAlgoritmo = document.getElementById("filtro-algoritmo");
  var filtroK = document.getElementById("filtro-k");
  var conteo = document.getElementById("comparacion-conteo");

  var experimentosComparacion = gruposComparacion.map(function (grupo) { return grupo.elemento.dataset.experimento; });
  llenar(filtroExperimento, Array.from(new Set(experimentosComparacion)), nombreExperimento);
  llenar(filtroAlgoritmo, Array.from(new Set(filas.map(function (fila) { return fila.dataset.algoritmo; }))).sort(),
    function (algoritmo) {
      var info = (window.ALGORITMOS_UI || {})[algoritmo];
      return info ? info.nombre : algoritmo;
    });
  llenar(filtroK, unicos(gruposComparacion.map(function (grupo) { return Number(grupo.elemento.dataset.k); })),
    function (valor) { return "K=" + valor; });

  function aplicarFiltros() {
    var visibles = 0;
    gruposComparacion.forEach(function (grupo) {
      var datos = grupo.elemento.dataset;
      var coincideGrupo = (!filtroExperimento.value || datos.experimento === filtroExperimento.value) &&
        (!filtroK.value || datos.k === filtroK.value);
      var visiblesGrupo = 0;
      grupo.filas.forEach(function (fila) {
        var coincide = coincideGrupo && (!filtroAlgoritmo.value || fila.dataset.algoritmo === filtroAlgoritmo.value);
        fila.hidden = !coincide;
        if (coincide) { visiblesGrupo += 1; }
      });
      grupo.elemento.hidden = visiblesGrupo === 0;
      visibles += visiblesGrupo;
    });
    conteo.textContent = "Mostrando " + visibles + " de " + filas.length + " filas resumidas.";
  }

  [filtroExperimento, filtroAlgoritmo, filtroK].forEach(function (select) {
    select.addEventListener("change", aplicarFiltros);
  });
  aplicarFiltros();

  // Calendario interactivo.
  var calendario = window.CALENDARIO || [];
  if (calendario.length) {
    var calExperimento = document.getElementById("cal-experimento");
    var calSemilla = document.getElementById("cal-semilla");
    var calK = document.getElementById("cal-k");
    var calCuerpo = document.querySelector("#cal-tabla tbody");
    llenar(calExperimento, Array.from(new Set(calendario.map(function (fila) { return fila.experimento; }))),
      nombreExperimento);

    function recargarCalendario(select, valores) {
      var anterior = Number(select.value);
      select.replaceChildren();
      llenar(select, valores);
      if (valores.includes(anterior)) { select.value = String(anterior); }
    }

    var pintarCalendario = function () {
      var semilla = Number(calSemilla.value);
      var k = Number(calK.value);
      calCuerpo.replaceChildren();
      calendario
        .filter(function (fila) {
          return fila.experimento === calExperimento.value && fila.semilla === semilla && fila.k === k;
        })
        .sort(function (a, b) { return a.ronda - b.ronda; })
        .forEach(function (fila) {
          var indices = fila.indices.length > 60 ? fila.indices.slice(0, 60) + "…" : fila.indices;
          var tr = document.createElement("tr");
          tr.innerHTML =
            '<td>' + fila.ronda + '</td>' +
            '<td class="num">' + fila.candidatos + '</td>' +
            '<td class="num">' + fila.instancias + '</td>' +
            '<td class="num">' + fila.consultas + '</td>' +
            '<td class="num">' + fila.sobrevivientes + '</td>' +
            '<td>' + esc(indices) + '</td>';
          calCuerpo.appendChild(tr);
        });
    };

    var cambiarTamanoCalendario = function () {
      var semillas = calendario.filter(function (fila) {
        return fila.experimento === calExperimento.value && fila.k === Number(calK.value);
      }).map(function (fila) { return fila.semilla; });
      recargarCalendario(calSemilla, unicos(semillas));
      pintarCalendario();
    };

    var cambiarExperimentoCalendario = function () {
      var tamanos = calendario.filter(function (fila) {
        return fila.experimento === calExperimento.value;
      }).map(function (fila) { return fila.k; });
      recargarCalendario(calK, unicos(tamanos));
      cambiarTamanoCalendario();
    };

    calExperimento.addEventListener("change", cambiarExperimentoCalendario);
    calK.addEventListener("change", cambiarTamanoCalendario);
    calSemilla.addEventListener("change", pintarCalendario);
    cambiarExperimentoCalendario();
  }

  // Explorador de la tabla cruda.
  var crudo = window.CRUDO || [];
  var crudoAlgoritmo = document.getElementById("crudo-algoritmo");
  var crudoK = document.getElementById("crudo-k");
  var crudoDesde = document.getElementById("crudo-desde");
  var crudoHasta = document.getElementById("crudo-hasta");
  var crudoTabla = document.getElementById("crudo-tabla");
  var crudoSemilla = document.getElementById("crudo-semilla");
  var crudoConteo = document.getElementById("crudo-conteo");
  var crudoPaginaTexto = document.getElementById("crudo-pagina");
  var crudoAnterior = document.getElementById("crudo-anterior");
  var crudoSiguiente = document.getElementById("crudo-siguiente");
  var crudoIrSemilla = document.getElementById("crudo-ir-semilla");
  var semillasCrudo = [];
  function claveCalendario(experimento, k, semilla) {
    return JSON.stringify([experimento, Number(k), Number(semilla)]);
  }
  var llavesCalendario = new Set(calendario.map(function (fila) {
    return claveCalendario(fila.experimento, fila.k, fila.semilla);
  }));
  var paginaCrudo = 0;

  function pintarCrudo() {
    var desde = Number(crudoDesde.value);
    var hasta = Number(crudoHasta.value);
    var filtradas = crudo.filter(function (fila) {
      return (!crudoAlgoritmo.value || fila.algoritmo === crudoAlgoritmo.value) &&
        (!crudoK.value || String(fila.k_opciones) === crudoK.value) &&
        Number(fila.semilla) >= desde && Number(fila.semilla) <= hasta;
    });
    var semillas = unicos(filtradas.map(function (fila) { return Number(fila.semilla); }));
    paginaCrudo = Math.min(paginaCrudo, Math.max(semillas.length - 1, 0));
    var semilla = semillas[paginaCrudo];
    if (semillas.join(",") !== semillasCrudo.join(",")) {
      crudoIrSemilla.replaceChildren();
      llenar(crudoIrSemilla, semillas);
      semillasCrudo = semillas;
    }
    crudoIrSemilla.disabled = semillas.length === 0;
    crudoIrSemilla.value = semillas.length ? String(semilla) : "";
    var grupos = new Map();
    filtradas.filter(function (fila) { return Number(fila.semilla) === semilla; })
      .sort(function (a, b) {
        return a.experimento.localeCompare(b.experimento) ||
          Number(a.k_opciones) - Number(b.k_opciones) ||
          Number(a.total_configuraciones) - Number(b.total_configuraciones) ||
          a.nombre.localeCompare(b.nombre);
      })
      .forEach(function (fila) {
        var clave = JSON.stringify([fila.experimento, fila.k_opciones, fila.total_configuraciones]);
        if (!grupos.has(clave)) { grupos.set(clave, []); }
        grupos.get(clave).push(fila);
      });

    Array.from(crudoTabla.tBodies).forEach(function (grupo) { grupo.remove(); });
    grupos.forEach(function (filasGrupo) {
      var primera = filasGrupo[0];
      var grupo = crudoTabla.createTBody();
      var titulo = grupo.insertRow();
      titulo.className = "grupo-tabla";
      titulo.innerHTML = '<th scope="rowgroup" colspan="8">' + esc(nombreExperimento(primera.experimento)) +
        ' · K = ' + esc(primera.k_opciones) + ' · N = ' + esc(primera.total_configuraciones) + '</th>';
      filasGrupo.forEach(function (fila) {
        var tr = grupo.insertRow();
        tr.innerHTML =
          '<td><span class="algoritmo-chip" style="--color-algoritmo:' + esc(fila.color) + '">' + esc(fila.nombre) + '</span></td>' +
          '<td class="num">' + esc(fila.consultas_nuevas) + '</td>' +
          '<td class="num">' + esc(fila.precision_busqueda) + '</td>' +
          '<td class="num">' + esc(fila.precision_reservada) + '</td>' +
          '<td class="num">' + esc(fila.diferencia_optimo) + '</td>' +
          '<td>' + esc(fila.ganador) + '</td>' +
          '<td>' + esc(fila.es_optimo) + '</td><td></td>';
        var clave = claveCalendario(fila.experimento, fila.k_opciones, fila.semilla);
        if (fila.algoritmo === "successive_halving" && llavesCalendario.has(clave)) {
          var boton = document.createElement("button");
          boton.type = "button";
          boton.textContent = "Ver sus rondas";
          boton.setAttribute("aria-label", "Ver rondas de Halving: " + nombreExperimento(fila.experimento) +
            ", K=" + fila.k_opciones + ", semilla " + fila.semilla);
          boton.addEventListener("click", function () {
            calExperimento.value = fila.experimento;
            cambiarExperimentoCalendario();
            calK.value = String(fila.k_opciones);
            cambiarTamanoCalendario();
            calSemilla.value = String(fila.semilla);
            pintarCalendario();
            var destino = document.getElementById("calendario");
            destino.focus({preventScroll: true});
            destino.scrollIntoView({behavior: reduceMotion ? "auto" : "smooth", block: "start"});
          });
          tr.lastElementChild.appendChild(boton);
        } else {
          tr.lastElementChild.textContent = "—";
        }
      });
    });
    crudoTabla.hidden = semillas.length === 0;
    crudoSemilla.textContent = semillas.length ? "Semilla " + semilla : "";
    crudoConteo.textContent = semillas.length
      ? formatoEntero(filtradas.length) + " corridas en " + semillas.length + (semillas.length === 1 ? " semilla." : " semillas.")
      : "No hay corridas con estos filtros.";
    crudoPaginaTexto.textContent = semillas.length ? (paginaCrudo + 1) + " de " + semillas.length : "";
    crudoAnterior.disabled = paginaCrudo === 0;
    crudoSiguiente.disabled = paginaCrudo >= semillas.length - 1;
  }

  [crudoAlgoritmo, crudoK, crudoDesde, crudoHasta].forEach(function (control) {
    control.addEventListener("input", function () { paginaCrudo = 0; pintarCrudo(); });
    control.addEventListener("change", function () { paginaCrudo = 0; pintarCrudo(); });
  });
  crudoIrSemilla.addEventListener("change", function () {
    var indice = semillasCrudo.indexOf(Number(crudoIrSemilla.value));
    if (indice >= 0) {
      paginaCrudo = indice;
      pintarCrudo();
    }
  });
  crudoAnterior.addEventListener("click", function () {
    paginaCrudo = Math.max(0, paginaCrudo - 1);
    pintarCrudo();
  });
  crudoSiguiente.addEventListener("click", function () {
    paginaCrudo += 1;
    pintarCrudo();
  });
  pintarCrudo();
})();
</script>
</body>
</html>
"""
    return (
        plantilla.replace("__KPIS__", tarjetas)
        .replace("__HALLAZGO_PRESUPUESTO__", hallazgo_presupuesto)
        .replace("__TABLA_COMPARACION__", tabla_comparacion)
        .replace("__SECCION_COMPARADOR__", seccion_comparador)
        .replace("__TARJETAS_PRESUPUESTO__", tarjetas_presupuesto)
        .replace("__SECCION_LLM__", seccion_llm)
        .replace("__SECCION_TEORIA__", seccion_teoria)
        .replace("__SECCION_LABORATORIO__", seccion_laboratorio)
        .replace("__SECCION_SIMULADOR__", seccion_simulador)
        .replace("__GALERIA__", galeria)
        .replace("__CALENDARIO__", seccion_calendario)
        .replace("__CRUDO__", seccion_crudo)
        .replace("__DOCUMENTOS__", documentos)
        .replace("__TOTAL_CRUDO__", str(total_crudo))
        .replace("__NOMBRES_EXPERIMENTOS__", _json_script(NOMBRES_EXPERIMENTOS))
    )


def generar_panel(
    directorio_resultados: str | Path = "resultados",
    directorio_salida: str | Path = "panel",
) -> Path:
    """Genera el panel completo y devuelve la ruta del HTML principal.

    parámetros:
        directorio_resultados: Carpeta con los CSV y la subcarpeta de gráficas.
        directorio_salida: Carpeta donde se escribe el panel.

    errores:
        Si falta algún archivo obligatorio, se informa la ruta concreta para que
        el usuario sepa qué ejecutar antes de abrir el panel.
    """
    resultados = Path(directorio_resultados)
    salida = Path(directorio_salida)
    salida.mkdir(parents=True, exist_ok=True)
    ilustracion = Path(__file__).resolve().parents[2] / "recursos" / "fondo-futurista.svg"
    if not ilustracion.exists():
        raise FileNotFoundError(
            f"No se encontró la ilustración local del panel: {ilustracion}."
        )
    shutil.copyfile(ilustracion, salida / "fondo-futurista.svg")

    resumen = _leer_csv(resultados / "resumen_experimento_crecimiento.csv")
    crudo = _leer_csv(resultados / "experimento_crecimiento.csv")
    calendario = _leer_csv(resultados / "calendario_successive_halving.csv")

    carpeta_graficas = resultados / "graficas"
    graficas = sorted(carpeta_graficas.glob("*.svg"))
    if not graficas:
        raise FileNotFoundError(
            f"No se encontraron gráficas SVG en {carpeta_graficas}. "
            "Ejecuta primero el experimento."
        )

    kpis = _kpis(resumen, crudo)
    contenido = _html(
        kpis=kpis,
        tabla_comparacion=_tabla_comparacion(resumen),
        seccion_comparador=_seccion_comparador(resumen),
        tarjetas_presupuesto=_tarjetas_presupuesto(resumen),
        hallazgo_presupuesto=_hallazgo_presupuesto(crudo),
        seccion_llm=_seccion_llm(resultados),
        seccion_teoria=_seccion_teoria(resumen, crudo),
        seccion_laboratorio=_seccion_laboratorio(),
        seccion_simulador=_seccion_simulador(),
        galeria=_galeria(graficas, salida),
        seccion_calendario=_seccion_calendario(calendario),
        seccion_crudo=_seccion_crudo(crudo),
        documentos=_lista_documentos(),
        total_crudo=len(crudo),
    )

    ruta_html = salida / "index.html"
    ruta_html.write_text(contenido, encoding="utf-8")
    return ruta_html
