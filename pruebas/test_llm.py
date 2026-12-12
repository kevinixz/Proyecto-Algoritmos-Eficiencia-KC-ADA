"""Pruebas del adaptador opcional para modelos de lenguaje.

Verifican que:
- El prompt se construye desde las cinco categorías del catálogo.
- La comparación de respuestas tolera tildes y puntuación sin aceptar prefijos.
- Los clientes HTTP hablan el contrato correcto con un servidor local simulado.
- El piloto cuenta consultas, elige un ganador y exporta evidencia auditable.
- Sin credenciales no se inventa una llamada: se informa el error.
"""

import contexto
contexto.agregar_ruta_fuente()

import csv
import json
import os
import tempfile
import threading
import unittest
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from prompt_opt.catalogo import construir_catalogo
from prompt_opt.llm import (
    PLANTILLAS,
    PREGUNTAS_DEMO,
    ClienteFijo,
    ClienteOllama,
    ClienteOpenAICompatible,
    EvaluadorLLM,
    coincide,
    construir_prompt,
    ejecutar_piloto_llm,
    exportar_piloto_llm,
    normalizar_texto,
)


class _Manejador(BaseHTTPRequestHandler):
    """Servidor mínimo que imita a OpenAI y a Ollama para las pruebas."""

    def do_POST(self):
        largo = int(self.headers.get("Content-Length", "0"))
        cuerpo = json.loads(self.rfile.read(largo).decode("utf-8"))
        self.server.registro.append(
            {
                "ruta": self.path,
                "cuerpo": cuerpo,
                "autorizacion": self.headers.get("Authorization"),
            }
        )
        if self.path.endswith("/chat/completions"):
            respuesta = {"choices": [{"message": {"content": "4"}}]}
        elif self.path.endswith("/api/generate"):
            respuesta = {"response": "4"}
        else:
            self.send_error(404)
            return
        datos = json.dumps(respuesta).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def log_message(self, *args):
        """Silencia el registro del servidor durante las pruebas."""


class PruebasAdaptadorLLM(unittest.TestCase):
    def setUp(self):
        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), _Manejador)
        self.servidor.registro = []
        self.hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)
        self.hilo.start()
        self.base = f"http://127.0.0.1:{self.servidor.server_address[1]}"

    def tearDown(self):
        self.servidor.shutdown()
        self.servidor.server_close()
        self.hilo.join(timeout=5)

    def test_normalizacion_tolera_tildes_y_puntuacion(self):
        self.assertEqual(normalizar_texto("  París.  "), "paris")
        self.assertEqual(normalizar_texto("La   respuesta"), "la respuesta")

    def test_coincidencia_exige_palabra_completa(self):
        self.assertTrue(coincide("La respuesta es París.", "Paris"))
        self.assertTrue(coincide("4", "4"))
        self.assertFalse(coincide("14", "4"))
        self.assertFalse(coincide("", "4"))

    def test_prompt_incluye_las_cinco_categorias(self):
        catalogo = construir_catalogo((2, 2, 2, 2, 2))
        configuracion = catalogo.configuraciones[0]
        prompt = construir_prompt(configuracion, "¿Cuánto es 2 + 2?")
        for nombre in ("Rol", "Estrategia", "Formato", "Verificación", "Recordatorio"):
            self.assertIn(PLANTILLAS[nombre][0], prompt)
        self.assertIn("Pregunta: ¿Cuánto es 2 + 2?", prompt)
        self.assertTrue(prompt.endswith("Respuesta:"))

    def test_prompt_rechaza_opcion_sin_plantilla(self):
        catalogo = construir_catalogo((3, 2, 2, 2, 2))
        configuracion = catalogo.configuraciones[0]
        with self.assertRaisesRegex(ValueError, "no tiene plantilla"):
            construir_prompt(replace(configuracion, opciones=(2, 0, 0, 0, 0)), "x")

    def test_evaluador_registra_prompt_y_respuesta(self):
        catalogo = construir_catalogo((2, 2, 2, 2, 2))
        evaluador = EvaluadorLLM(ClienteFijo("4"))
        acierto = evaluador.acierta(catalogo.configuraciones[0], PREGUNTAS_DEMO[0])
        self.assertTrue(acierto)
        self.assertEqual(len(evaluador.llamadas), 1)
        llamada = evaluador.llamadas[0]
        self.assertEqual(llamada["respuesta_modelo"], "4")
        self.assertEqual(llamada["acierto"], "si")
        self.assertIn("Pregunta:", llamada["prompt"])

    def test_cliente_openai_habla_con_servidor_compatible(self):
        cliente = ClienteOpenAICompatible(
            "modelo-prueba",
            base_url=f"{self.base}/v1",
            api_key="clave-prueba",
        )
        self.assertEqual(cliente.completar("hola"), "4")
        registro = self.servidor.registro[-1]
        self.assertEqual(registro["ruta"], "/v1/chat/completions")
        self.assertEqual(registro["cuerpo"]["model"], "modelo-prueba")
        self.assertEqual(registro["cuerpo"]["messages"][0]["content"], "hola")
        self.assertEqual(registro["cuerpo"]["max_tokens"], 64)
        self.assertEqual(registro["autorizacion"], "Bearer clave-prueba")

    def test_cliente_ollama_habla_con_servidor_local(self):
        cliente = ClienteOllama("modelo-prueba", base_url=self.base)
        self.assertEqual(cliente.completar("hola"), "4")
        registro = self.servidor.registro[-1]
        self.assertEqual(registro["ruta"], "/api/generate")
        self.assertEqual(registro["cuerpo"]["model"], "modelo-prueba")
        self.assertEqual(registro["cuerpo"]["prompt"], "hola")
        self.assertFalse(registro["cuerpo"]["stream"])
        self.assertEqual(registro["cuerpo"]["options"]["temperature"], 0)
        self.assertEqual(registro["cuerpo"]["options"]["num_predict"], 64)

    def test_cliente_openai_sin_clave_falla_con_mensaje_claro(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "OPENAI_API_KEY"):
                ClienteOpenAICompatible("modelo-prueba")

    def test_piloto_cuenta_consultas_y_desempata_por_indice(self):
        resultado = ejecutar_piloto_llm(
            ClienteFijo("4"),
            preguntas=PREGUNTAS_DEMO[:2],
        )
        self.assertEqual(resultado["total_configuraciones"], 32)
        self.assertEqual(resultado["consultas_nuevas"], 64)
        self.assertEqual(resultado["consultas_reutilizadas"], 0)
        self.assertEqual(len(resultado["filas"]), 32)
        self.assertEqual(len(resultado["llamadas"]), 64)
        self.assertEqual(resultado["mejor"]["identificador"], "C000000")
        self.assertAlmostEqual(resultado["mejor"]["precision"], 0.5)

    def test_piloto_rechaza_presupuesto_insuficiente(self):
        with self.assertRaisesRegex(ValueError, "insuficiente"):
            ejecutar_piloto_llm(
                ClienteFijo("4"),
                preguntas=PREGUNTAS_DEMO[:2],
                presupuesto=1,
            )

    def test_exportacion_del_piloto_es_auditable(self):
        with tempfile.TemporaryDirectory() as temporal:
            resultado = ejecutar_piloto_llm(
                ClienteFijo("4"),
                preguntas=PREGUNTAS_DEMO[:1],
            )
            rutas = exportar_piloto_llm(resultado, temporal)
            self.assertEqual(len(rutas), 4)
            for ruta in rutas:
                self.assertTrue(Path(ruta).exists())

            with Path(rutas[0]).open(encoding="utf-8", newline="") as archivo:
                filas = list(csv.DictReader(archivo))
            self.assertEqual(len(filas), 32)
            self.assertEqual(filas[0]["identificador"], "C000000")
            self.assertEqual(filas[0]["precision"], "1.000000")

            with Path(rutas[1]).open(encoding="utf-8", newline="") as archivo:
                llamadas = list(csv.DictReader(archivo))
            self.assertEqual(len(llamadas), 32)
            self.assertIn("prompt", llamadas[0])

            resumen = Path(rutas[2]).read_text(encoding="utf-8")
            self.assertIn("Mejor configuración", resumen)
            self.assertIn("C000000", resumen)
            self.assertIn("No sustituye", resumen)

            metadatos = json.loads(Path(rutas[3]).read_text(encoding="utf-8"))
            self.assertEqual(metadatos["proveedor"], "fijo")
            self.assertEqual(metadatos["total_configuraciones"], 32)
            self.assertEqual(metadatos["mejor"]["identificador"], "C000000")


if __name__ == "__main__":
    unittest.main()
