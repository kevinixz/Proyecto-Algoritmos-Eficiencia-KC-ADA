"""Vistas de las decisiones y respuestas guardadas en la comparación con Ollama."""
import json
from html import escape


def visor_evolucion(series):
    datos = json.dumps(series, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return ('<div class="evolucion"><h4>Evolución de la búsqueda</h4>'
            '<label data-selector>Corrida <select></select></label>'
            '<div class="ev-nav"><button type="button" data-antes>Anterior</button>'
            '<label>Etapa <input type="range" min="0" step="1" value="0"></label>'
            '<button type="button" data-despues>Siguiente</button></div>'
            '<p data-resumen role="status"></p><p data-parametros></p>'
            '<h5>Candidatos conservados</h5><div data-activos></div>'
            '<details><summary>Por qué se conservaron o descartaron</summary><div data-decisiones></div></details>'
            f'<script type="application/json">{datos}</script></div>')


def candidato(indice):
    return f"Brazo {indice + 1}"


def tabla(encabezados, filas):
    titulos = "".join(f'<th scope="col">{escape(titulo)}</th>' for titulo in encabezados)
    cuerpo = "".join("<tr>" + "".join(f"<td>{escape(str(celda))}</td>" for celda in fila) + "</tr>"
                     for fila in filas)
    return f'<div class="scroll"><table><thead><tr>{titulos}</tr></thead><tbody>{cuerpo}</tbody></table></div>'


def respuesta_html(registro, descripcion=""):
    pregunta, evaluacion = registro["pregunta"], registro["evaluacion"]
    if evaluacion["acierto"]:
        criterio, clase = "Acierto", "exito"
    elif not evaluacion["formato"]:
        criterio, clase = "Formato inválido", "fallo"
    else:
        criterio, clase = "Contenido incorrecto", "fallo"
    texto = escape(registro["respuesta"]) or "(vacía)"
    razon = escape(str(registro.get("done_reason") or "sin dato"))
    return (
        f'<details class="inferencia" data-candidato="{registro["candidato"]}" data-pregunta="{escape(pregunta["id"])}"><summary>'
        f'{escape(descripcion)} {escape(pregunta["id"])} · {candidato(registro["candidato"])} · '
        f'<span class="{clase}">{criterio}</span></summary>'
        f'<p>{escape(pregunta["pregunta"])}<br>Contrato de formato: {escape(registro["formato"])}. '
        f'Valor esperado: {escape(pregunta["esperada"])}.</p><pre>{texto}</pre>'
        f'<p class="nota">Fin de inferencia: {razon}. Tokens de entrada: {registro["prompt_eval_count"]}. '
        f'Tokens de salida: {registro["eval_count"]}.</p>'
        f'<details><summary>Ver prompt exacto</summary><pre>{escape(registro["prompt"])}</pre></details></details>'
    )


def metodo_html(metodo, registros):
    ganador = metodo["ganador"]
    rondas = metodo["rondas"]
    filas = []
    for i, (aciertos, medidas) in enumerate(zip(metodo["aciertos"], metodo["medidas"])):
        corte = next((r["ronda"] for r in rondas if i not in r["sobrevivientes_indices"]), None)
        estado = ("Sin evaluar" if not medidas else "Ganador" if i == ganador else f"Descartado en ronda {corte}" if corte else
                  "Empató en media" if i in metodo["empatados"] else "Menor media")
        filas.append((candidato(i), f"{aciertos}/{medidas}" if medidas else "—",
                      f"{100 * aciertos / medidas:.0f} %" if medidas else "—", estado))
    motivo = (f"{candidato(ganador)} obtuvo la mayor media entre los candidatos elegibles.")
    if rondas and metodo.get("completa", True):
        motivo = f"{candidato(ganador)} llegó al final con el mayor puntaje acumulado entre los finalistas."
    elif rondas:
        motivo = f"{candidato(ganador)} fue primero al cerrar la última ronda que cabía en el presupuesto."
    if len(metodo["empatados"]) > 1:
        motivo += f" Empataron {len(metodo['empatados'])} candidatos elegibles. Se eligió el de menor índice."
    pasos = []
    for i, paso in enumerate(metodo["pasos"], 1):
        nota = f"{i}. {paso['motivo']} Acumulado {paso['aciertos']}/{paso['medidas']}."
        pasos.append(respuesta_html(registros[paso["llamada"]], nota))
    reserva = "".join(respuesta_html(registros[id]) for id in metodo["reserva"])
    resumen_rondas = ""
    if rondas:
        resumen_rondas = tabla(("Ronda", "Evaluados", "Consultas nuevas", "Conservados en orden"),
                               [(r["ronda"], r["candidatos_evaluados"], r["consultas_nuevas"],
                                 ", ".join(map(candidato, r["sobrevivientes_indices"]))) for r in rondas])
    evolucion = ""
    ancla = ""
    if metodo.get("etapas"):
        clave = "haz" if "ancho" in metodo["parametros"] else "genetico"
        ancla = f' id="ollama-{clave}-{len(metodo["pasos"])}"'
        puntos = {i: valor for i, valor in enumerate(metodo["aciertos"]) if metodo["medidas"][i]}
        mediciones = [registros[p["llamada"]] for p in metodo["pasos"]]
        evolucion = visor_evolucion([dict(titulo=metodo["nombre"], etapas=metodo["etapas"],
            parametros=metodo["parametros"], puntos=puntos, muestra=metodo["medidas"][ganador],
            brazos=True, identificadores={r["candidato"]: r["indice_textual"] for r in mediciones})])
    return (f'<article class="card"{ancla}><h3>{escape(metodo["nombre"])}</h3><p>{motivo}</p>' + evolucion
            + tabla(("Candidato", "Aciertos vistos", "Media", "Resultado de la política"), filas)
            + resumen_rondas + '<details data-busqueda><summary>Ver respuestas y decisiones de búsqueda</summary>'
            + "".join(pasos) + '</details><details><summary>Ver respuestas reservadas del ganador</summary>'
            + reserva + "</details></article>")


def resumen_metodos(metodos, r, registros, optimo):
    filas = []
    for metodo in metodos:
        i = metodo["ganador"]
        reserva = sum(registros[id]["evaluacion"]["acierto"] for id in metodo["reserva"])
        filas.append((metodo["nombre"], candidato(i), len(metodo["pasos"]),
                      f'{metodo["aciertos"][i]}/{metodo["medidas"][i]}',
                      f'{r["referencia"][i]}/{len(r["busqueda"])}', f'{reserva}/{len(r["reserva"])}',
                      optimo - r["referencia"][i], f'{metodo["tokens_entrada"]} / {metodo["tokens_salida"]}'))
    return tabla(("Método", "Ganador", "Consultas", "Aciertos vistos", "Búsqueda completa", "Reserva",
                  "Brecha en aciertos", "Tokens entrada / salida"), filas)


def cuadro_ollama(biblioteca):
    ruta = biblioteca / "comparacion_ollama_v1" / "resultado.json"
    if not ruta.is_file():
        return ""
    r = json.loads(ruta.read_text(encoding="utf-8"))
    registros = r["respuestas"]
    optimo = max(r["referencia"])
    brazos = []
    for i, valor in enumerate(r["referencia"]):
        respuestas = [registros[f"{i}/{id}"] for id in r["busqueda"]]
        dato = respuestas[0]
        brazos.append(f"<details><summary>{candidato(i)} · C{dato['indice_textual']:06d} · "
                      f"{escape(dato['formato'])} · {valor}/{len(r['busqueda'])}</summary>"
                      + "".join(map(respuesta_html, respuestas)) + "</details>")
    sensibilidad = r.get("sensibilidad_24", [])
    extra = ""
    if sensibilidad:
        extra = ('<details><summary>Comparar las políticas con 24 consultas</summary>'
                 '<p>Ensayo de sensibilidad sobre el mismo banco. Halving empieza con dos preguntas y completa '
                 'dos rondas. Uniforme entrega tres preguntas a cada candidato. UCB1 distribuye las 24 de una en una.</p>'
                 + resumen_metodos(sensibilidad, r, registros, optimo)
                 + "".join(metodo_html(m, registros) for m in sensibilidad) + "</details>")
    return (
        '<section id="comparacion-ollama" aria-labelledby="titulo-comparacion-ollama">'
        '<div class="section-title"><h2 id="titulo-comparacion-ollama">Comparación con Ollama</h2></div>'
        f'<p>{escape(r["modelo"])} · {len(r["referencia"])} candidatos · {len(r["busqueda"])} preguntas de búsqueda '
        f'· {r["presupuesto_por_metodo"]} consultas por método · {len(r["reserva"])} preguntas reservadas.</p>'
        + resumen_metodos(r["metodos"], r, registros, optimo)
        + ('<p><a href="#ollama-haz-16">Ver las expansiones del haz</a> · '
           '<a href="#ollama-genetico-16">Ver torneos y generaciones</a></p>'
           if any(m.get("etapas") for m in r["metodos"]) else '')
        + f'<p class="nota">La referencia completa se midió después de elegir los ganadores. El máximo del microlote fue '
        f'{optimo}/{len(r["busqueda"])}. Los métodos sólo vieron sus propias consultas. Una respuesta compartida se '
        f'genera una vez y cuenta contra el presupuesto de cada política que la solicita. Se guardaron {len(registros)} '
        'inferencias únicas, incluida la validación.</p>'
        + "".join(metodo_html(metodo, registros) for metodo in r["metodos"])
        + extra
        + '<article class="card"><h3>Todas las configuraciones</h3><p>Abre una configuración para ver su referencia '
        'completa, los fallos y el texto enviado al modelo.</p>' + "".join(brazos) + "</article>"
        '<p><a href="../resultados_textuales/comparacion_ollama_v1/resultado.json">Datos y trazas en JSON</a></p>'
        '</section>'
    )
