"""Adaptador opcional para evaluar configuraciones de prompt con un LLM real.

Este módulo no forma parte del núcleo sintético y no altera sus resultados. Su
responsabilidad es tender un puente explícito entre el catálogo de cinco
categorías y un modelo de lenguaje:

1. Traduce una configuración a un prompt completo.
2. Llama a un cliente (Ollama, API compatible con OpenAI o un doble de prueba).
3. Convierte la respuesta en un acierto binario.
4. Cuenta cada llamada con el mismo RegistroPresupuesto del núcleo.

Decisiones de honestidad:
- El piloto con LLM no se presenta como evidencia de los algoritmos sintéticos.
- Si no hay modelo ni credenciales, no se inventan respuestas: se informa.
- La temperatura se fija en cero para reducir variabilidad, pero no se promete
  reproducibilidad perfecta: un modelo real puede cambiar entre versiones.
"""

from __future__ import annotations

import csv
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from .catalogo import NOMBRES_CATEGORIAS, construir_catalogo
from .modelos import Configuracion
from .presupuesto import RegistroPresupuesto

# Plantillas para la versión de dos opciones por categoría. El índice de cada
# opción coincide con el que usa el catálogo. Si se cambia K, deben agregarse
# plantillas en el mismo orden.
PLANTILLAS: dict[str, tuple[str, ...]] = {
    "Rol": (
        "Eres un asistente preciso y directo.",
        "Eres un profesor que explica con claridad.",
    ),
    "Estrategia": (
        "Responde sin explicar el razonamiento.",
        "Piensa paso a paso y luego responde.",
    ),
    "Formato": (
        "Responde en una sola línea.",
        "Responde en una lista numerada.",
    ),
    "Verificación": (
        "Revisa tu respuesta antes de enviarla.",
        "No agregues ninguna revisión adicional.",
    ),
    "Recordatorio": (
        "Sé breve.",
        "Sé exacto.",
    ),
}


@dataclass(frozen=True)
class PreguntaLLM:
    """Una pregunta del piloto real.

    Conserva los campos que el RegistroPresupuesto necesita para cachear
    (conjunto e índice) y agrega el texto y la respuesta esperada.

    atributos:
        indice: Posición dentro del conjunto.
        conjunto: "busqueda" o "reservado".
        pregunta: Texto que se envía al modelo.
        respuesta_esperada: Respuesta correcta, comparada con normalización.
        familia: Etiqueta de familia; por omisión "llm".
    """

    indice: int
    conjunto: str
    pregunta: str
    respuesta_esperada: str
    familia: str = "llm"


# Conjunto mínimo de preguntas para un piloto de demostración. No es un
# benchmark: sirve para mostrar el flujo completo y para comparar configuraciones
# con un modelo concreto. Cada pregunta pide una respuesta corta y verificable.
#
# La primera versión usaba solo preguntas fáciles. Con gemma3:4b todas las
# configuraciones empataron en precisión 1.0 y el piloto no discriminó. Esta
# versión conserva dos anclas fáciles y agrega preguntas de dificultad media,
# elegidas tras un sondeo previo, para que la comparación tenga sentido.
PREGUNTAS_DEMO: tuple[PreguntaLLM, ...] = (
    PreguntaLLM(0, "busqueda", "¿Cuánto es 2 + 2? Responde solo con el número.", "4"),
    PreguntaLLM(1, "busqueda", "¿Cuánto es 7 × 3? Responde solo con el número.", "21"),
    PreguntaLLM(2, "busqueda", "Escribe la palabra 'perro' al revés, solo la palabra.", "orrep"),
    PreguntaLLM(3, "busqueda", "Escribe la palabra 'casa' al revés, solo la palabra.", "asac"),
    PreguntaLLM(4, "busqueda", "¿Cuál es el número romano para 49? Responde solo con el número romano.", "XLIX"),
    PreguntaLLM(5, "busqueda", "¿Cuánto es 13 × 17? Responde solo con el número.", "221"),
    PreguntaLLM(6, "busqueda", "¿Cuál es el océano más grande? Responde solo con el nombre.", "Pacífico"),
    PreguntaLLM(7, "busqueda", "¿Cuántos días tiene una semana? Responde solo con el número.", "7"),
)


def normalizar_texto(texto: object) -> str:
    """Normaliza una respuesta para compararla sin depender de tildes ni signos.

    pasos:
        1. Separa las tildes con NFKD y elimina los caracteres combinantes.
        2. Pasa a minúsculas.
        3. Reemplaza signos por espacios y colapsa espacios repetidos.
    """
    descompuesto = unicodedata.normalize("NFKD", str(texto))
    sin_tildes = "".join(caracter for caracter in descompuesto if not unicodedata.combining(caracter))
    minusculas = sin_tildes.lower()
    limpio = re.sub(r"[^\w\s]", " ", minusculas)
    return " ".join(limpio.split())


def coincide(respuesta: object, esperada: object) -> bool:
    """Indica si una respuesta contiene la esperada como palabra completa.

    La comparación tolera tildes, mayúsculas y puntuación. Exigir palabra
    completa evita que "14" cuente como acierto de "4". La regla es deliberada:
    un modelo real suele agregar palabras como "La respuesta es 4".
    """
    esperada_normalizada = normalizar_texto(esperada)
    if not esperada_normalizada:
        return False
    respuesta_normalizada = normalizar_texto(respuesta)
    patron = rf"\b{re.escape(esperada_normalizada)}\b"
    return re.search(patron, respuesta_normalizada) is not None


def construir_prompt(
    configuracion: Configuracion,
    pregunta: str,
    plantillas: dict[str, tuple[str, ...]] | None = None,
) -> str:
    """Construye el prompt completo para una configuración y una pregunta.

    errores:
        Una categoría sin plantilla o una opción fuera de rango se rechaza con
        un mensaje claro. No se sustituye por una plantilla vacía en silencio.
    """
    plantillas = plantillas or PLANTILLAS
    partes: list[str] = []
    for nombre, opcion in zip(NOMBRES_CATEGORIAS, configuracion.opciones):
        opciones = plantillas.get(nombre)
        if opciones is None:
            raise ValueError(f"No hay plantillas para la categoría '{nombre}'.")
        if opcion < 0 or opcion >= len(opciones):
            raise ValueError(
                f"La opción {opcion} de '{nombre}' no tiene plantilla. "
                f"Hay {len(opciones)} opciones definidas."
            )
        partes.append(opciones[opcion])
    partes.append(f"Pregunta: {pregunta}")
    partes.append("Respuesta:")
    return "\n".join(partes)


class EvaluadorLLM:
    """Evaluador binario que usa un cliente de modelo de lenguaje.

    Guarda un registro de llamadas para auditoría. Ese registro permite revisar
    qué prompt recibió el modelo, qué respondió y si la respuesta se consideró
    correcta. No se usa para elegir el ganador: la elección usa sólo el booleano.
    """

    familia = "llm"

    def __init__(
        self,
        cliente: "ClienteLLM",
        plantillas: dict[str, tuple[str, ...]] | None = None,
    ):
        self.cliente = cliente
        self.plantillas = plantillas or PLANTILLAS
        self.llamadas: list[dict[str, object]] = []

    def acierta(self, configuracion: Configuracion, pregunta: PreguntaLLM) -> bool:
        """Envía el prompt al modelo y compara la respuesta con la esperada."""
        prompt = construir_prompt(configuracion, pregunta.pregunta, self.plantillas)
        respuesta = self.cliente.completar(prompt)
        acierto = coincide(respuesta, pregunta.respuesta_esperada)
        self.llamadas.append(
            {
                "configuracion": configuracion.identificador,
                "opciones": " ".join(str(opcion) for opcion in configuracion.opciones),
                "pregunta": pregunta.pregunta,
                "respuesta_esperada": pregunta.respuesta_esperada,
                "respuesta_modelo": respuesta,
                "acierto": "si" if acierto else "no",
                "prompt": prompt,
            }
        )
        return acierto


class ClienteLLM:
    """Interfaz mínima que debe cumplir un cliente de modelo."""

    nombre = "cliente"
    modelo = "desconocido"

    def completar(self, prompt: str) -> str:  # pragma: no cover - interfaz
        raise NotImplementedError


class ClienteFijo(ClienteLLM):
    """Cliente determinista para pruebas y demostraciones del adaptador.

    No es un modelo: devuelve siempre la misma respuesta. Se usa para verificar
    la contabilidad y la exportación sin red y sin credenciales.
    """

    nombre = "fijo"

    def __init__(self, respuesta: str):
        self.respuesta = respuesta

    def completar(self, prompt: str) -> str:
        return self.respuesta


class ClienteOpenAICompatible(ClienteLLM):
    """Cliente para servicios con el formato de chat de OpenAI.

    Funciona con OpenAI y con servidores locales que expongan el mismo contrato,
    por ejemplo LM Studio. La clave se lee de OPENAI_API_KEY si no se pasa.
    """

    nombre = "openai_compatible"

    def __init__(
        self,
        modelo: str,
        base_url: str = "https://api.openai.com/v1",
        api_key: str | None = None,
        timeout: float = 120.0,
        max_tokens: int = 64,
    ):
        self.modelo = modelo
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")
        if not self.api_key:
            raise ValueError(
                "Falta la clave del servicio. Define OPENAI_API_KEY o pasa api_key. "
                "Sin credenciales no se puede llamar a un modelo real."
            )
        self.timeout = timeout
        self.max_tokens = max_tokens

    def completar(self, prompt: str) -> str:
        cuerpo = {
            "model": self.modelo,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "max_tokens": self.max_tokens,
        }
        solicitud = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(cuerpo).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(solicitud, timeout=self.timeout) as respuesta:
                datos = json.loads(respuesta.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detalle = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"El servicio respondió {error.code}: {detalle[:300]}"
            ) from error
        except urllib.error.URLError as error:
            raise RuntimeError(
                f"No se pudo conectar con {self.base_url}: {error.reason}"
            ) from error
        try:
            return datos["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise RuntimeError(
                "La respuesta del servicio no tiene el formato esperado "
                "choices[0].message.content."
            ) from error


class ClienteOllama(ClienteLLM):
    """Cliente para un servidor local de Ollama.

    No requiere clave. El modelo debe estar descargado y el servidor activo.
    """

    nombre = "ollama"

    def __init__(
        self,
        modelo: str,
        base_url: str = "http://localhost:11434",
        timeout: float = 180.0,
        max_tokens: int = 64,
    ):
        self.modelo = modelo
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_tokens = max_tokens

    def completar(self, prompt: str) -> str:
        return self.generar(prompt)["response"]

    def generar(self, prompt: str, *, opciones: dict | None = None) -> dict:
        """Devuelve el texto y la telemetría de la misma inferencia."""
        cuerpo = {
            "model": self.modelo,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0, "num_predict": self.max_tokens, **(opciones or {})},
        }
        solicitud = urllib.request.Request(
            f"{self.base_url}/api/generate",
            data=json.dumps(cuerpo).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(solicitud, timeout=self.timeout) as respuesta:
                datos = json.loads(respuesta.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detalle = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Ollama respondió {error.code}: {detalle[:300]}"
            ) from error
        except urllib.error.URLError as error:
            raise RuntimeError(
                f"No se pudo conectar con Ollama en {self.base_url}: {error.reason}. "
                "Inicia el servidor con 'ollama serve' y descarga un modelo."
            ) from error
        if not isinstance(datos, dict) or not isinstance(datos.get("response"), str):
            raise RuntimeError("La respuesta de Ollama no tiene el campo 'response'.")
        return datos


def ejecutar_piloto_llm(
    cliente: ClienteLLM,
    preguntas: Iterable[PreguntaLLM] | None = None,
    presupuesto: int | None = None,
    nombre: str = "piloto_llm",
    semilla: int = 0,
) -> dict[str, object]:
    """Ejecuta una enumeración completa de configuraciones contra un LLM.

    El piloto usa el mismo catálogo de cinco categorías y el mismo
    RegistroPresupuesto del núcleo. No modifica ni sustituye el experimento
    sintético: produce un archivo separado para validez externa.

    devuelve:
        Un diccionario con metadatos, ranking por configuración, mejor
        configuración y registro de llamadas.
    """
    preguntas = list(preguntas if preguntas is not None else PREGUNTAS_DEMO)
    if not preguntas:
        raise ValueError("El piloto necesita al menos una pregunta.")

    catalogo = construir_catalogo((2, 2, 2, 2, 2))
    consultas_requeridas = catalogo.total_configuraciones * len(preguntas)
    presupuesto = consultas_requeridas if presupuesto is None else int(presupuesto)
    if presupuesto < consultas_requeridas:
        raise ValueError(
            f"El presupuesto {presupuesto} es insuficiente. "
            f"La enumeración del piloto requiere {consultas_requeridas} consultas."
        )

    evaluador = EvaluadorLLM(cliente)
    registro = RegistroPresupuesto(presupuesto)
    inicio = time.perf_counter()
    filas: list[dict[str, object]] = []

    for configuracion in catalogo.configuraciones:
        aciertos = sum(
            1
            for pregunta in preguntas
            if registro.evaluar(configuracion, pregunta, evaluador)
        )
        filas.append(
            {
                "indice": configuracion.indice,
                "identificador": configuracion.identificador,
                "opciones": " ".join(str(opcion) for opcion in configuracion.opciones),
                "aciertos": aciertos,
                "precision": aciertos / len(preguntas),
            }
        )

    tiempo = time.perf_counter() - inicio
    # Empate: se conserva la configuración de menor índice, igual que el
    # desempate lexicográfico del núcleo.
    mejor = max(filas, key=lambda fila: (float(fila["precision"]), -int(fila["indice"])))

    return {
        "nombre": nombre,
        "semilla": semilla,
        "proveedor": getattr(cliente, "nombre", type(cliente).__name__),
        "modelo": getattr(cliente, "modelo", "desconocido"),
        "preguntas": len(preguntas),
        "total_configuraciones": catalogo.total_configuraciones,
        "presupuesto": presupuesto,
        "consultas_nuevas": registro.consultas_nuevas,
        "consultas_reutilizadas": registro.consultas_reutilizadas,
        "tiempo_segundos": tiempo,
        "mejor": mejor,
        "filas": filas,
        "llamadas": evaluador.llamadas,
    }


def exportar_piloto_llm(resultado: dict[str, object], carpeta: str | Path) -> tuple[Path, Path, Path, Path]:
    """Exporta el ranking, las llamadas, un resumen y los metadatos del piloto.

    devuelve:
        Rutas del CSV de configuraciones, el CSV de llamadas, el resumen y el
        JSON de metadatos.
    """
    salida = Path(carpeta)
    salida.mkdir(parents=True, exist_ok=True)

    ruta_configuraciones = salida / "piloto_llm_configuraciones.csv"
    with ruta_configuraciones.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(
            archivo,
            fieldnames=("indice", "identificador", "opciones", "aciertos", "precision"),
        )
        escritor.writeheader()
        for fila in resultado["filas"]:
            escritor.writerow(
                {
                    **fila,
                    "precision": f"{float(fila['precision']):.6f}",
                }
            )

    ruta_llamadas = salida / "piloto_llm_llamadas.csv"
    with ruta_llamadas.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(
            archivo,
            fieldnames=(
                "configuracion",
                "opciones",
                "pregunta",
                "respuesta_esperada",
                "respuesta_modelo",
                "acierto",
                "prompt",
            ),
        )
        escritor.writeheader()
        escritor.writerows(resultado["llamadas"])

    mejor = resultado["mejor"]
    ruta_resumen = salida / "piloto_llm_resumen.md"
    contenido = [
        "# Resumen del piloto con modelo de lenguaje",
        "",
        "Este piloto es una extensión de validez externa. No sustituye al",
        "experimento sintético ni cambia sus conclusiones.",
        "",
        "## Configuración",
        "",
        f"- Nombre: {resultado['nombre']}.",
        f"- Proveedor: {resultado['proveedor']}.",
        f"- Modelo: {resultado['modelo']}.",
        f"- Preguntas: {resultado['preguntas']}.",
        f"- Configuraciones: {resultado['total_configuraciones']}.",
        f"- Presupuesto: {resultado['presupuesto']} consultas.",
        f"- Consultas nuevas: {resultado['consultas_nuevas']}.",
        f"- Consultas reutilizadas: {resultado['consultas_reutilizadas']}.",
        f"- Tiempo: {float(resultado['tiempo_segundos']):.3f} segundos.",
        "",
        "## Mejor configuración",
        "",
        f"- Identificador: {mejor['identificador']}.",
        f"- Opciones: {mejor['opciones']}.",
        f"- Aciertos: {mejor['aciertos']} de {resultado['preguntas']}.",
        f"- Precisión: {float(mejor['precision']):.6f}.",
        "",
        "## Advertencia de lectura",
        "",
        "La precisión de este piloto depende del modelo, de la versión y de las",
        "preguntas elegidas. No es una cota de calidad universal ni una garantía",
        "de que la configuración funcione con otro modelo. El archivo de llamadas",
        "conserva el prompt y la respuesta para auditoría.",
    ]
    ruta_resumen.write_text("\n".join(contenido) + "\n", encoding="utf-8")

    ruta_metadatos = salida / "piloto_llm_metadata.json"
    metadatos = {
        "nombre": resultado["nombre"],
        "proveedor": resultado["proveedor"],
        "modelo": resultado["modelo"],
        "preguntas": resultado["preguntas"],
        "total_configuraciones": resultado["total_configuraciones"],
        "presupuesto": resultado["presupuesto"],
        "consultas_nuevas": resultado["consultas_nuevas"],
        "consultas_reutilizadas": resultado["consultas_reutilizadas"],
        "tiempo_segundos": resultado["tiempo_segundos"],
        "mejor": mejor,
    }
    ruta_metadatos.write_text(
        json.dumps(metadatos, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    return ruta_configuraciones, ruta_llamadas, ruta_resumen, ruta_metadatos
