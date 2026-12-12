"""Construye la edición local Traza en panel-v2 a partir de los resultados del proyecto."""
from pathlib import Path
import sys
import json
from html import escape
from ejecutar_auditoria_word import METODOS, resumen_familia

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))
from prompt_opt.mapa import datos_mapa
from prompt_opt.catalogo_textual import datos_textuales
from prompt_opt.panel import _datos_comparador, _json_script, _leer_csv, generar_panel
from panel_comparacion_ollama import cuadro_ollama, visor_evolucion
from panel_deduccion import deduccion_html
from generar_analisis_renglones import html_todos


def cuadro_word(resultados):
    filas = _leer_csv(resultados / "auditoria_word" / "corridas.csv")
    partes = ['<section id="eficiencia"><h2>Eficiencia en el caso del taller</h2>',
              '<p>3.840 configuraciones y 150 solicitudes de búsqueda. Las columnas muestran medianas de cinco '
              'semillas. Óptimos cuenta las semillas en las que el ganador alcanzó el máximo del lote.</p>']
    for familia, titulo in (("por_categoria", "Una categoría por solicitud"),
                           ("independiente", "Coincidencia de las cinco instrucciones")):
        partes.append(f'<article class="card"><h3>{titulo}</h3><div class="scroll"><table><thead><tr>')
        for etiqueta in ("Método", "Límite B", "Consultas", "Ahorro", "Hojas", "Tiempo (ms)",
                         "Aciertos /150", "Reserva /150", "Óptimos /5"):
            partes.append(f'<th scope="col">{etiqueta}</th>')
        partes.append("</tr></thead><tbody>")
        for nombre, *valores in resumen_familia(filas, familia):
            partes.append(f'<tr><th scope="row">{escape(nombre)}</th>' +
                          "".join(f"<td>{escape(str(v))}</td>" for v in valores) + "</tr>")
        partes.append("</tbody></table></div></article>")
    archivo = resultados / "auditoria_word" / "evoluciones.json"
    series = json.loads(archivo.read_text(encoding="utf-8"))
    for serie in series:
        metodo = "Genético" if serie["metodo"] == "genetico" else "Haz"
        familia = "Por categoría" if serie["familia"] == "por_categoria" else "Tupla completa"
        serie["titulo"] = f'{metodo} · {familia} · semilla {serie["semilla"]}'
    partes.append(visor_evolucion(series))
    partes.append('<p>Haz, genético, Halving pareado, uniforme y UCB1 gastan 30.720 consultas cada uno. La reserva usa otras '
                  '150 solicitudes después de la selección. El ahorro toma como referencia las 576.000 consultas '
                  'de enumeración. 0/5 en Óptimos significa que hubo un ganador en cada semilla y su puntuación quedó '
                  'por debajo de la referencia exacta en las cinco. En la familia por categoría, las medianas '
                  'de Halving pareado, uniforme y UCB1 fueron 43, 31 y 29 aciertos frente a un óptimo mediano de 48/150.'
                  '</p><a href="../resultados/auditoria_word/tiempo.svg">Tiempo frente a solicitudes</a> · '
                  '<a href="../resultados/auditoria_word/corridas.csv">Descargar mediciones</a>')
    if (resultados / "auditoria_word" / "contraste_operaciones.csv").is_file():
        partes.append(
            '<article class="card" id="conteo-operaciones"><h3>De los renglones a la función de eficiencia</h3>'
            '<p>En Backtracking genérico, la semilla 2026 del taller visitó 4.421 nodos. '
            'El bucle de cada hoja recorrió 150 solicitudes. Las 3.840 hojas sumaron 576.000 consultas. '
            'El recorrido estructural hizo 1.800 consultas y 633.480 comparaciones de opciones al calcular cotas.</p>'
            '<ul><li>Una consulta nueva revisa la caché, evalúa y escribe el resultado.</li>'
            '<li>En el simulador por categoría, cada evaluación calcula un módulo, lee dos opciones y las compara.</li>'
            '<li>Al finalizar una hoja, el algoritmo divide los aciertos entre el tamaño del lote.</li></ul>'
            '<p><a href="#deduccion-todos">Deducciones y revisión de requisitos</a> · '
            '<a href="../resultados/auditoria_word/operaciones_por_renglon.csv">Conteo por método, archivo y renglón</a> · '
            '<a href="../resultados/auditoria_word/contraste_operaciones.csv">Datos de los cinco tamaños</a></p>'
            '<p>Las gráficas comparan el factor de crecimiento del tiempo con el de consultas nuevas, '
            'reutilizaciones y comparaciones de cota, tomando n=30 como base.</p>')
        for metodo, nombre in METODOS.items():
            grafica = f"contraste_{metodo}.svg"
            if (resultados / "auditoria_word" / grafica).is_file():
                partes.append(f'<details><summary>{escape(nombre)}</summary><img loading="lazy" '
                              f'src="../resultados/auditoria_word/{grafica}" '
                              f'alt="{escape(nombre)}. Tiempo y trabajo contado en cinco tamaños"></details>')
        partes.append("</article>")
    partes.append("</section>")
    return "".join(partes)


def generar():
    recursos = RAIZ / "recursos" / "panel-v2"
    salida = RAIZ / "panel-v2"
    resultados = RAIZ / "resultados"
    def leer(nombre):
        return (recursos / nombre).read_text(encoding="utf-8")

    # El cuaderno reutiliza los controles, las tablas por semilla y el simulador.
    base = generar_panel(resultados, salida)
    cuaderno = base.read_text(encoding="utf-8")
    inicio = cuaderno.index('<header class="hero">')
    fin = cuaderno.index("</header>", inicio) + len("</header>")
    cabecera = '<header class="portada-cuaderno"><a href="index.html">Traza / Resumen</a><h1>Cuaderno de análisis</h1><p>Resultados, métodos y evidencia por corrida.</p></header>'
    cuaderno = cuaderno[:inicio] + cabecera + cuaderno[fin:]
    cuaderno = cuaderno.replace("</head>", "<style>" + leer("cuaderno.css") + "</style></head>")
    cuaderno = cuaderno.replace("<title>Panel de resultados — Búsqueda del prompt óptimo</title>", "<title>Cuaderno de análisis · Traza</title>")
    scripts_editor = leer("taller.js") + "\n" + leer("variantes.js")
    cuaderno = cuaderno.replace("</body>", "<script>" + scripts_editor + "</script></body>")
    cuaderno = cuaderno.replace("El panel permite leer el código; para modificarlo, abre esa ruta en el editor y ejecuta las pruebas.", "Abre el editor de variantes para trabajar sobre una copia de este módulo.")
    cuaderno = cuaderno.replace("cambia el módulo indicado en tu editor y ejecuta la prueba asociada. Esta vista no altera ni ejecuta el código.", "edita una copia y compara su resultado con la referencia usando la misma semilla.")
    (salida / "cuaderno.html").write_text(cuaderno, encoding="utf-8")

    filas = _leer_csv(resultados / "experimento_crecimiento.csv")
    series = _datos_comparador(_leer_csv(resultados / "resumen_experimento_crecimiento.csv"))
    politicas = {}
    for metodo in ("successive_halving", "reparto_uniforme_limitado"):
        grupo = [f for f in filas if f["experimento"] == "comparacion_presupuesto" and f["algoritmo"] == metodo]
        if grupo:
            politicas[metodo] = {
                "optimos": sum(f["es_optimo"] == "si" for f in grupo),
                "corridas": len(grupo),
                "consultas": sorted({int(f["consultas_nuevas"]) for f in grupo}),
            }
    datos = {"mapa": datos_mapa(), "series": series, "politicas": politicas, "corridas": len(filas),
             "semillas": len({f["semilla"] for f in filas if f["experimento"] == "crecimiento_base"})}
    registro = RAIZ / "resultados_llm" / "piloto_llm_llamadas.csv"
    ejemplos = {}
    for llamada in _leer_csv(registro) if registro.is_file() else []:
        ejemplos.setdefault(llamada["pregunta"], {})[llamada["configuracion"]] = {
            campo: llamada[campo] for campo in ("prompt", "respuesta_modelo", "respuesta_esperada", "acierto")
        }
    datos["ejemplos"] = ejemplos
    escala = resultados / "escala.json"
    if not escala.exists():
        raise FileNotFoundError("Ejecuta primero: python ejecutar_escala.py")
    datos["escala"] = json.loads(escala.read_text(encoding="utf-8"))
    datos["textual"] = datos_textuales()
    biblioteca = RAIZ / "resultados_textuales"
    biblioteca.mkdir(exist_ok=True)
    (biblioteca / "catalogo_v1.json").write_text(json.dumps(datos["textual"],ensure_ascii=False,indent=2),encoding="utf-8")
    ensayo = biblioteca / "ensayo_real_v1" / "resumen_ensayo.json"
    if ensayo.is_file():
        resumen = json.loads(ensayo.read_text(encoding="utf-8"))
        llamadas = ensayo.parent / resumen["llamadas"]
        registros = [json.loads(linea) for linea in llamadas.read_text(encoding="utf-8").splitlines()] if llamadas.is_file() else []
        datos["textual_real"] = {"resumen": resumen, "registros": registros}
    backtracking = biblioteca / "backtracking_real_v1" / "resumen_ensayo.json"
    if backtracking.is_file():
        resumen = json.loads(backtracking.read_text(encoding="utf-8"))
        llamadas = backtracking.parent / resumen["llamadas"]
        registros = [json.loads(linea) for linea in llamadas.read_text(encoding="utf-8").splitlines()] if llamadas.is_file() else []
        datos["textual_backtracking"] = {"resumen": resumen, "registros": registros}
    pagina = leer("inicio.html").replace("__ESTILO__", leer("inicio.css") + "\n" + leer("escala.css"))
    comparacion = cuadro_ollama(biblioteca)
    pagina = pagina.replace("__EFICIENCIA__", cuadro_word(resultados) + comparacion)
    pagina = pagina.replace("</main>", html_todos(RAIZ) + deduccion_html(RAIZ) + "</main>")
    pagina = pagina.replace('<a href="#eficiencia">Eficiencia</a>',
                            '<a href="#eficiencia">Eficiencia</a><a href="#deduccion-todos">Deducción</a>')
    if comparacion:
        pagina = pagina.replace('<a href="#eficiencia">Eficiencia</a>',
                                '<a href="#eficiencia">Eficiencia</a><a href="#comparacion-ollama">Ollama</a>')
    pagina = pagina.replace("__ESCALA__", leer("escala.html") + leer("textual.html"))
    pagina = pagina.replace("__DATOS__", _json_script(datos)).replace("__SCRIPT__", leer("inicio.js") + "\n" + leer("taller.js") + "\n" + leer("ensayos.js") + "\n" + leer("mapa.js") + "\n" + leer("escala.js") + "\n" + leer("textual.js"))
    pagina = pagina.replace("</body>", "<script>" + leer("evolucion.js") + "</script></body>")
    base.write_text(pagina, encoding="utf-8")
    return base


if __name__ == "__main__":
    print(generar())

