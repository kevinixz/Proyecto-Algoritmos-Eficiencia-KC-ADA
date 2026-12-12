"""Construye una única evidencia de costos para el informe y la vista HTML."""
import ast
import csv
import hashlib
import json
from collections import Counter
from html import escape

from analisis_renglones import METODOS, RAIZ, REGLAS

FUENTE = RAIZ / "src/prompt_opt"
SALIDA = RAIZ / "resultados/auditoria_word"
DOCUMENTO = RAIZ / "recursos/panel-v2/pasos_deduccion.json"
NOMBRES_PERFIL = {
    "Enumeración exhaustiva": "Enumeración", "Backtracking con cota genérica": "BT genérico",
    "Backtracking con cota estructural": "BT estructural", "Halving con presupuesto pareado": "Halving pareado",
    "Búsqueda por coordenadas": "Coordenadas", "Reparto uniforme": "Uniforme",
    "Muestreo sin reemplazo": "Aleatorio", "Successive Halving": "Halving",
    "Algoritmo genético": "Genético",
}


def tabla_fuente(archivo, metodo, perfil, fuente):
    ruta = FUENTE / ("algoritmos" if archivo not in ("presupuesto.py", "indices.py", "evaluador.py") else "") / archivo
    texto = ruta.read_text(encoding="utf-8")
    fuente[ruta.relative_to(RAIZ).as_posix()] = hashlib.sha256(texto.encode()).hexdigest()
    arbol = ast.parse(texto)
    nodos = list(ast.walk(arbol))
    documentacion = set()
    declaraciones = set()
    continuaciones = {}
    sentencias = {}
    funciones_anidadas = set()
    for exterior in nodos:
        if isinstance(exterior, ast.FunctionDef):
            for interior in ast.walk(exterior):
                if isinstance(interior, ast.FunctionDef) and interior is not exterior:
                    funciones_anidadas.add(interior.lineno)
    for nodo in nodos:
        if isinstance(nodo, ast.Expr) and isinstance(nodo.value, ast.Constant) and isinstance(nodo.value.value, str):
            documentacion.update(range(nodo.lineno, nodo.end_lineno + 1))
        elif isinstance(nodo, (ast.FunctionDef, ast.ClassDef)):
            declaraciones.update(range(nodo.lineno, nodo.body[0].lineno))
            if nodo.lineno in funciones_anidadas:
                declaraciones.discard(nodo.lineno)
                sentencias[nodo.lineno] = nodo
        elif isinstance(nodo, (ast.Import, ast.ImportFrom, ast.Nonlocal, ast.Pass)):
            declaraciones.update(range(nodo.lineno, nodo.end_lineno + 1))
        elif isinstance(nodo, ast.stmt):
            sentencias[nodo.lineno] = nodo
            if not isinstance(nodo, (ast.If, ast.For, ast.While, ast.Try)):
                for linea in range(nodo.lineno+1, nodo.end_lineno+1):
                    continuaciones[linea] = nodo.lineno
    # Se documenta la política elegida con sus auxiliares heredados.
    excluir = set()
    if archivo == "poblacion.py":
        clase_ajena = "AlgoritmoGenetico" if metodo == "busqueda_haz" else "BusquedaHaz"
        for nodo in arbol.body:
            if isinstance(nodo, ast.ClassDef) and nodo.name == clase_ajena:
                excluir.update(range(nodo.lineno, nodo.end_lineno+1))
    filas = []
    for numero, codigo in enumerate(texto.splitlines(), 1):
        if not codigo.strip() or numero in excluir:
            continue
        observado = perfil.get((archivo, numero), 0) if metodo != "auxiliares" else "Ver CSV por método"
        if numero in documentacion or codigo.lstrip().startswith("#"):
            continue  # Documentación sin operaciones. El archivo completo se enlaza en la vista.
        if numero in declaraciones or numero not in sentencias and numero not in continuaciones:
            costo, frecuencia, explicacion = "0 durante buscar", "Declaración o estructura", "Preparación al cargar el módulo o estructura sintáctica."
        elif numero in continuaciones:
            costo, frecuencia, explicacion = "Incluido en L" + str(continuaciones[numero]), "Misma sentencia", "Continuación. Su costo se cuenta al inicio de la sentencia."
        else:
            reglas = [r for r in REGLAS[archivo] if r[0] <= numero <= r[1]]
            if not reglas:
                # Las constantes de clase son preparación de módulo.
                if codigo.startswith("    nombre"):
                    costo, frecuencia, explicacion = "0 durante buscar", "Al cargar módulo", "Nombre de la política."
                else:
                    raise ValueError(f"Falta justificar {archivo}:{numero} {codigo}")
            else:
                _, _, costo, frecuencia, explicacion = reglas[-1]
                if isinstance(sentencias[numero], ast.Raise):
                    frecuencia = "Sólo si se cumple la condición de error"
                if archivo == "backtracking.py":
                    if metodo == "backtracking_cota_generica" and 91 <= numero <= 111:
                        frecuencia = "0 en esta variante"
                    if metodo == "backtracking_cota_independiente" and numero == 89:
                        frecuencia = "0 en esta variante"
        contribucion = "Desarrollada en el paso a paso"
        if costo.startswith("O("):
            contribucion = f"Frecuencia × {costo}"
        elif costo.startswith(("0", "Incluido")):
            contribucion = costo
        filas.append(dict(linea=numero, codigo=codigo, costo=costo, frecuencia=frecuencia,
                          contribucion=contribucion, explicacion=explicacion, instrucciones=observado))
    return dict(archivo=str(ruta.relative_to(RAIZ)).replace("\\", "/"), filas=filas)


def construir():
    fuentes = {}
    perfiles = {}
    ruta_perfil = SALIDA / "operaciones_por_renglon.csv"
    with ruta_perfil.open(encoding="utf-8-sig", newline="") as archivo:
        for fila in csv.DictReader(archivo):
            fuente = fila["Archivo"].replace("\\", "/").split("/")[-1]
            ruta_codigo = RAIZ / fila["Archivo"].replace("\\", "/")
            lineas = ruta_codigo.read_text(encoding="utf-8").splitlines()
            if lineas[int(fila["Línea"])-1].strip() != fila["Código"]:
                raise ValueError("El perfil ya no corresponde al código. Regenera el conteo y revisa las anotaciones.")
            perfiles.setdefault(fila["Método"], Counter())[fuente, int(fila["Línea"])] += int(fila["Veces"])
    pasos = json.loads(DOCUMENTO.read_text(encoding="utf-8"))
    intro, capitulos = pasos["introduccion"], pasos["metodos"]
    metodos = []
    for clave, titulo, archivo in METODOS:
        perfil = perfiles.get(NOMBRES_PERFIL.get(titulo, titulo), {})
        tabla = tabla_fuente(archivo, clave, perfil, fuentes)
        metodos.append(dict(id=clave, titulo=titulo, pasos=capitulos[titulo].strip(), tablas=[tabla]))
    auxiliares = [tabla_fuente(a, "auxiliares", {}, fuentes) for a in ("presupuesto.py", "indices.py", "evaluador.py")]
    datos = dict(introduccion=intro, metodos=metodos, auxiliares=auxiliares, fuentes_sha256=fuentes)
    (SALIDA / "analisis_renglones.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return datos


ENCABEZADOS = ("Línea", "Código", "Costo por entrada", "Frecuencia", "Contribución",
               "Justificación", "Instrucciones del perfil")
CAMPOS = ("linea", "codigo", "costo", "frecuencia", "contribucion", "explicacion", "instrucciones")


def tabla_markdown(tabla):
    filas = [f"### {tabla['archivo']}", "", "| " + " | ".join(ENCABEZADOS) + " |",
             "| " + " | ".join("---" for _ in CAMPOS) + " |"]
    for fila in tabla["filas"]:
        valores = [escape(str(fila[c])).replace("|", "&#124;") for c in CAMPOS]
        valores[1] = "<code>" + valores[1] + "</code>"
        filas.append("| " + " | ".join(valores) + " |")
    return "\n".join(filas)


def tabla_html(tabla):
    filas = []
    for fila in tabla["filas"]:
        celdas = [escape(str(fila[c])) for c in CAMPOS]
        celdas[1] = "<code>" + celdas[1] + "</code>"
        filas.append("<tr>" + "".join("<td>" + c + "</td>" for c in celdas) + "</tr>")
    return (f'<p><a href="../{escape(tabla["archivo"])}">Abrir archivo completo</a></p>'
            '<div class="scroll"><table><thead><tr>' + "".join("<th>" + h + "</th>" for h in ENCABEZADOS)
            + "</tr></thead><tbody>" + "".join(filas) + "</tbody></table></div>")


def html_todos(raiz):
    datos = json.loads((raiz / "resultados/auditoria_word/analisis_renglones.json").read_text(encoding="utf-8"))
    for ruta, huella in datos["fuentes_sha256"].items():
        actual = hashlib.sha256((raiz / ruta.replace("\\", "/")).read_text(encoding="utf-8").encode()).hexdigest()
        if actual != huella:
            raise ValueError("Regenera y revisa la anotación del código que cambió: " + ruta)
    partes = ['<section id="deduccion-todos" class="card"><h2>Todos los algoritmos, renglón por renglón</h2>',
              '<p>Escoge un método, lee la suma paso a paso y abre su tabla de código. '
              'La frecuencia multiplicada por el costo produce la contribución de cada sentencia. '
              'Las instrucciones observadas corresponden al ensayo pequeño de 32 configuraciones y ocho preguntas.</p>',
              '<label for="metodo-deduccion">Algoritmo</label> <select id="metodo-deduccion">']
    partes.extend(f'<option value="{m["id"]}">{escape(m["titulo"])}</option>' for m in datos["metodos"])
    partes.append("</select>")
    for i, metodo in enumerate(datos["metodos"]):
        partes.append(f'<article data-deduccion="{metodo["id"]}"' + (" hidden" if i else "") + ">")
        partes.append("<h3>" + escape(metodo["titulo"]) + "</h3>")
        partes.extend("<p>" + escape(p) + "</p>" for p in metodo["pasos"].split("\n\n"))
        partes.append("<details><summary>Ver cada renglón, costo y frecuencia</summary>")
        partes.extend(tabla_html(t) for t in metodo["tablas"])
        partes.append("</details></article>")
    partes.append('<details><summary>Registro, cálculo de índices y evaluador compartidos</summary>'
                  '<p>Estos costos están incluidos en las llamadas de los algoritmos. '
                  'Las frecuencias por llamada permiten sustituirlos en la fórmula sin duplicar trabajo.</p>')
    partes.extend(tabla_html(t) for t in datos["auxiliares"])
    partes.append('</details><p><a href="../resultados/auditoria_word/operaciones_por_renglon.csv">'
                  'Descargar el perfil de operaciones (CSV)</a></p></section>'
                  '<script>document.getElementById("metodo-deduccion").addEventListener("change", function () {'
                  'document.querySelectorAll("[data-deduccion]").forEach(a => {a.hidden = a.dataset.deduccion !== this.value;});'
                  '});</script>')
    return "".join(partes)


if __name__ == "__main__":
    datos = construir()
    print(f'{len(datos["metodos"])} métodos con código anotado.')
