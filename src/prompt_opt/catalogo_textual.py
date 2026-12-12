"""Biblioteca textual v1: 100 fragmentos, 3.200.000 combinaciones y verificación estricta.

No modifica el piloto histórico. Sólo Formato impone una envoltura; las demás
categorías respetan ese contrato. El esperado nunca se incluye en el prompt.
"""
import json
import unicodedata
import re
from .catalogo import NOMBRES_CATEGORIAS, construir_catalogo

VERSION = "textual-v1"
ROLES = (
    "Eres un asistente preciso y directo.",
    "Eres un especialista en seguir instrucciones explícitas.",
    "Eres un tutor de resolución de ejercicios breves.",
    "Eres un analista que distingue datos de instrucciones.",
    "Eres un revisor cuidadoso de respuestas concretas.",
    "Eres un asistente de procesamiento de texto.",
    "Eres un solucionador de problemas con respuestas verificables.",
    "Eres un asistente de extracción de información.",
    "Eres un analista de operaciones aritméticas elementales.",
    "Eres un especialista en transformaciones de cadenas.",
    "Eres un asistente que prioriza el cumplimiento del contrato de salida.",
    "Eres un evaluador de datos que responde al ejercicio planteado.",
    "Eres un asistente metódico de tareas cortas.",
    "Eres un corrector que entrega únicamente el resultado solicitado.",
    "Eres un especialista en clasificación mediante reglas.",
    "Eres un asistente de laboratorio de instrucciones.",
    "Eres un analista orientado a la exactitud del resultado.",
    "Eres un operador que aplica las reglas escritas en la pregunta.",
    "Eres un asistente que resuelve tareas sin añadir información supuesta.",
    "Eres un verificador de soluciones que también respeta el formato pedido.",
)
ESTRATEGIAS = (
    "Identifica la operación pedida y resuélvela directamente.",
    "Separa los datos del ejercicio de las instrucciones de presentación.",
    "Descompón internamente la tarea y entrega sólo el resultado final.",
    "Busca primero la regla explícita que determina la respuesta.",
    "Resuelve el contenido antes de aplicar la envoltura de salida.",
    "Lee el enunciado completo antes de seleccionar la respuesta.",
    "Distingue qué información es necesaria y descarta la irrelevante.",
    "Aplica las operaciones en el orden indicado en la pregunta.",
    "Construye internamente una respuesta candidata y comprueba que responde al ejercicio.",
    "Si hay una transformación de texto, aplícala carácter por carácter.",
    "Si hay un cálculo, determina primero los operandos y la operación.",
    "Si hay una clasificación, aplica literalmente la regla dada.",
    "Si hay una extracción, toma el valor de la clave solicitada.",
    "Evita resolver una tarea parecida: atiende la operación exacta del enunciado.",
    "Mantén separados el resultado semántico y su representación final.",
    "Usa los datos proporcionados sin completar información por conjetura.",
    "Prioriza una solución corta que satisfaga todas las condiciones escritas.",
    "Contrasta internamente las posibles interpretaciones con la instrucción explícita.",
    "Realiza una sola transformación a la vez antes de producir la salida final.",
    "Determina primero qué debe devolver la tarea y después cómo debe verse.",
)
VERIFICACIONES = (
    "Comprueba internamente el contenido y el formato antes de enviar.",
    "Revisa que no falten los delimitadores exigidos.",
    "Verifica que no hayas añadido una explicación a la respuesta.",
    "Comprueba que el resultado corresponde a los datos de esta pregunta.",
    "Relee el contrato de Formato y verifica su cumplimiento.",
    "Comprueba que cada carácter de la salida sea necesario.",
    "Revisa internamente los cálculos si la tarea incluye números.",
    "Revisa internamente el orden de los caracteres si transformaste texto.",
    "Comprueba que no se haya mezclado el enunciado con la respuesta.",
    "Verifica que sólo hayas respondido a la pregunta solicitada.",
    "Contrasta el resultado con la regla del ejercicio una vez más.",
    "Comprueba que no hayas incluido un saludo ni una despedida.",
    "Verifica que el contenido no incluya una etiqueta que el formato no pide.",
    "Revisa los signos y las mayúsculas que exige la envoltura.",
    "Comprueba que la respuesta final contenga un único resultado.",
    "Verifica que tu revisión permanezca interna y no aparezca en la salida.",
    "Comprueba que el formato no haya cambiado el valor de la respuesta.",
    "Revisa que no se hayan añadido unidades o comentarios no solicitados.",
    "Comprueba la consistencia entre el resultado calculado y el resultado escrito.",
    "Haz una última lectura de todas las restricciones antes de emitir la respuesta.",
)
RECORDATORIOS = (
    "Entrega únicamente la salida contratada.", "Conserva la exactitud del resultado.",
    "No añadas texto introductorio.", "La revisión se realiza internamente.",
    "Respeta los delimitadores tal como se solicitan.", "No incluyas alternativas de respuesta.",
    "Evita comentarios después del resultado.", "Usa la pregunta como fuente de los datos.",
    "No cambies el contrato de Formato.", "No reproduzcas las instrucciones en la respuesta.",
    "Mantén la salida libre de explicaciones.", "Preserva el valor final al presentarlo.",
    "No agregues ejemplos propios.", "Termina al completar el resultado solicitado.",
    "Respeta las reglas explícitas de la tarea.", "Evita encabezados adicionales.",
    "El resultado debe corresponder a esta pregunta.", "No incluyas notas de verificación.",
    "Comprueba sin narrar la comprobación.", "Devuelve una sola respuesta en el formato indicado.",
)


def envoltura(nombre, prefijo, sufijo, texto):
    return {"nombre": nombre, "tipo": "envoltura", "prefijo": prefijo, "sufijo": sufijo, "texto": texto}


FORMATOS = (
    envoltura("Texto simple", "", "", "Devuelve sólo el valor de la respuesta, sin etiquetas ni delimitadores."),
    {"nombre": "Objeto JSON", "tipo": "objeto", "texto": 'Devuelve sólo un objeto JSON con la única clave "respuesta" y un valor de tipo cadena.'},
    {"nombre": "Array JSON", "tipo": "array", "texto": "Devuelve sólo un array JSON de un elemento: la respuesta como cadena."},
    {"nombre": "Cadena JSON", "tipo": "cadena", "texto": "Devuelve sólo una cadena JSON que contenga la respuesta, incluidas las comillas dobles."},
    envoltura("Etiqueta", "Respuesta: ", "", 'Devuelve una línea con "Respuesta: " seguida del valor, sin texto adicional.'),
    envoltura("Igualdad", "respuesta=", "", 'Devuelve sólo "respuesta=" seguido inmediatamente del valor.'),
    envoltura("XML", "<respuesta>", "</respuesta>", "Devuelve sólo el valor dentro de <respuesta> y </respuesta>, sin espacios interiores añadidos."),
    envoltura("Corchetes", "[", "]", "Devuelve sólo el valor entre corchetes, sin espacios interiores añadidos."),
    envoltura("Paréntesis", "(", ")", "Devuelve sólo el valor entre paréntesis, sin espacios interiores añadidos."),
    envoltura("Llaves", "{", "}", "Devuelve sólo el valor entre llaves, sin comillas ni espacios interiores añadidos."),
    envoltura("Código en línea", "`", "`", "Devuelve sólo el valor entre dos acentos graves simples, como código en línea."),
    envoltura("Bloque de texto", "```text\n", "\n```", "Devuelve sólo un bloque Markdown: apertura ```text, salto de línea, valor, salto de línea y cierre ```."),
    envoltura("Una viñeta", "- ", "", "Devuelve sólo una viñeta: guion, espacio y valor en una única línea."),
    envoltura("Un elemento numerado", "1. ", "", 'Devuelve sólo una línea que empiece por "1. " seguida del valor.'),
    envoltura("Negrita", "**", "**", "Devuelve sólo el valor entre dos pares de asteriscos de negrita Markdown."),
    envoltura("Comillas angulares", "«", "»", "Devuelve sólo el valor entre « y », sin espacios interiores añadidos."),
    envoltura("CSV de una fila", "respuesta\n", "", 'Devuelve sólo dos líneas: la cabecera "respuesta" y debajo el valor.'),
    envoltura("TSV clave y valor", "respuesta\t", "", 'Devuelve sólo "respuesta", un carácter de tabulación y el valor en una línea.'),
    envoltura("Dos líneas etiquetadas", "RESPUESTA\n", "", 'Devuelve sólo dos líneas: "RESPUESTA" en la primera y el valor en la segunda.'),
    envoltura("Marcador final", "", "\nFIN", 'Devuelve sólo el valor en una línea y "FIN" en la línea siguiente.'),
)


def preguntas():
    """48 casos, 6 familias; conjuntos disjuntos de 24, esperados calculados."""
    salida = []
    palabras = ("gato", "luna", "perro", "casa", "libro", "nube", "mesa", "arbol")
    for i in range(8):
        a, b = 13 + 7*i, 5 + 3*i
        casos = (
            ("aritmetica", f"Calcula {a} × {b} + {i}.", str(a*b+i)),
            ("inversion", f"Invierte el orden de los caracteres de {palabras[i]}. Conserva los caracteres originales.", palabras[i][::-1]),
            ("conteo", f"Cuenta las apariciones de la letra a en {palabras[i]}.", str(palabras[i].count("a"))),
            ("clasificacion", f"Si {a} es divisible por 2, el valor es PAR; en otro caso es IMPAR. Aplica esa regla.", "PAR" if a % 2 == 0 else "IMPAR"),
            ("extraccion", f"Datos: codigo=K{i+10}; cantidad={a}; zona=Z{b}. Extrae el valor de codigo.", f"K{i+10}"),
            ("ordenacion", f"Ordena de menor a mayor {a}, {i}, {b}. Separa los números con comas, sin espacios.", ",".join(map(str, sorted((a,i,b))))),
        )
        for familia, texto, esperada in casos:
            salida.append({"id": f"Q{len(salida):03d}", "conjunto": "busqueda" if i < 4 else "reservado", "familia": familia, "pregunta": texto, "esperada": esperada})
    return salida


def datos_textuales():
    return {"version": VERSION, "categorias": NOMBRES_CATEGORIAS,
            "opciones": (ROLES, ESTRATEGIAS, tuple(f["texto"] for f in FORMATOS), VERIFICACIONES, RECORDATORIOS),
            "formatos": FORMATOS, "preguntas": preguntas(), "total": 20**5}


def construir_textual(indice, pregunta):
    config = construir_catalogo((20,)*5, implicito=True).configuracion(indice)
    datos = datos_textuales()
    partes = [datos["opciones"][i][v] for i, v in enumerate(config.opciones)]
    return "\n".join(["Resuelve la tarea. El contrato de Formato determina la presentación; no muestres explicaciones ni revisiones.", *partes, "Pregunta: " + pregunta["pregunta"], "Respuesta:"])


def evaluar_respuesta(respuesta, formato, esperada):
    """Formato y contenido separados; éxito sólo cuando ambos cumplen.

    Se tolera espacio exterior y CRLF. Contenido sensible a caja y signos,
    normalizado NFC. JSON exige valores cadena y estructura exacta.
    """
    texto = respuesta.replace("\r\n", "\n").strip()
    valor, valido = "", False
    try:
        tipo = formato["tipo"]
        if tipo == "envoltura":
            pre, suf = formato["prefijo"], formato["sufijo"]
            valido = texto.startswith(pre) and texto.endswith(suf) and len(texto) >= len(pre)+len(suf)
            if valido:
                valor = texto[len(pre):len(texto)-len(suf) if suf else None]
        else:
            def objeto_pares(pares):
                if len({k for k, v in pares}) != len(pares):
                    raise ValueError("Claves duplicadas")
                return dict(pares)
            obj = json.loads(texto, object_pairs_hook=objeto_pares)
            if tipo == "objeto":
                valido = bool(re.fullmatch(r'\{\s*"respuesta"\s*:\s*"(?:[^"\\\x00-\x1f]|\\.)*"\s*\}', texto)) and isinstance(obj, dict) and list(obj) == ["respuesta"] and isinstance(obj["respuesta"], str)
                if valido: valor = obj["respuesta"]
            elif tipo == "array":
                valido = isinstance(obj, list) and len(obj) == 1 and isinstance(obj[0], str)
                if valido: valor = obj[0]
            elif tipo == "cadena":
                valido = isinstance(obj, str)
                if valido: valor = obj
    except (ValueError, TypeError):
        pass
    contenido = valido and unicodedata.normalize("NFC", valor) == unicodedata.normalize("NFC", esperada)
    return {"formato": valido, "contenido": contenido, "acierto": valido and contenido, "valor_extraido": valor}
