"""Pruebas del panel local de resultados.

Verifican que el panel:
- Se genera desde los archivos reales del experimento.
- Copia las gráficas y conserva los enlaces a los documentos.
- Toma las cifras de los CSV y no de valores escritos en el código.
- Falla con un mensaje claro cuando faltan resultados.
"""

import contexto
contexto.agregar_ruta_fuente()

import csv
import json
import tempfile
import unittest
from pathlib import Path

from prompt_opt.panel import _escapar, generar_panel
from pruebas.contexto import CARPETA_RAIZ


class PruebasPanel(unittest.TestCase):
    def test_panel_real_se_genera_con_graficas_y_secciones(self):
        """El panel se construye desde los resultados verificados del proyecto."""
        with tempfile.TemporaryDirectory() as temporal:
            salida = Path(temporal) / "panel"
            ruta = generar_panel(CARPETA_RAIZ / "resultados", salida)
            contenido = ruta.read_text(encoding="utf-8")

            self.assertTrue(ruta.exists())
            self.assertIn("Búsqueda del prompt óptimo", contenido)
            self.assertIn("Distribuciones por algoritmo", contenido)
            self.assertIn("Calendario de Successive Halving", contenido)
            self.assertIn("Auditoría de corridas individuales", contenido)
            self.assertIn("Piloto con modelo de lenguaje real", contenido)
            self.assertIn("Laboratorio: conoce el código", contenido)
            self.assertIn("Cambia parámetros para la sustentación", contenido)
            self.assertIn("window.DATOS_ALGORITMOS", contenido)
            self.assertIn("window.ALGORITMOS_UI", contenido)
            self.assertIn("reparto_uniforme.py", contenido)
            self.assertIn("crudo-siguiente", contenido)
            self.assertIn("Flujo del experimento", contenido)
            self.assertIn("reading-progress", contenido)
            self.assertIn("zoom-grafica", contenido)
            self.assertIn("prefers-reduced-motion", contenido)
            self.assertIn("--fondo: #050b16", contenido)
            self.assertIn("Tamaño de entrada y eficiencia teórica", contenido)
            self.assertIn("id=\"titulo-teoria\"", contenido)
            self.assertIn("T(N,M)=Θ(N·M)", contenido)
            self.assertIn("Tiempo de referencia (s)", contenido)
            self.assertIn("Desviación respecto a referencia", contenido)
            self.assertIn("Datos leídos de los CSV", contenido)
            self.assertIn("window.CALENDARIO", contenido)
            self.assertIn("window.CRUDO", contenido)

            copiadas = sorted((salida / "graficas").glob("*.svg"))
            self.assertEqual(len(copiadas), 7)
            self.assertTrue((salida / "fondo-futurista.svg").exists())
            self.assertIn("grafica_tiempo_log_por_n.svg", {r.name for r in copiadas})
            grafica_tiempo = (salida / "graficas" / "grafica_tiempo_por_n.svg").read_text(
                encoding="utf-8"
            )
            self.assertIn("Successive Halving", grafica_tiempo)

    def test_panel_toma_las_cifras_de_los_csv(self):
        """Con datos sintéticos propios, el panel refleja esos valores."""
        with tempfile.TemporaryDirectory() as temporal:
            resultados = Path(temporal) / "resultados"
            graficas = resultados / "graficas"
            graficas.mkdir(parents=True)

            resumen = resultados / "resumen_experimento_crecimiento.csv"
            with resumen.open("w", encoding="utf-8", newline="") as archivo:
                escritor = csv.DictWriter(
                    archivo,
                    fieldnames=[
                        "experimento", "algoritmo", "k_opciones", "total_configuraciones",
                        "semillas", "mediana_consultas_nuevas", "mediana_precision_busqueda",
                        "mediana_diferencia_optimo", "tasa_optimo",
                    ],
                )
                escritor.writeheader()
                escritor.writerow({
                    "experimento": "prueba", "algoritmo": "metodo_prueba", "k_opciones": 7,
                    "total_configuraciones": 987654, "semillas": 3,
                    "mediana_consultas_nuevas": 123, "mediana_precision_busqueda": 0.5,
                    "mediana_diferencia_optimo": 0.25, "tasa_optimo": 0.5,
                })

            crudo = resultados / "experimento_crecimiento.csv"
            with crudo.open("w", encoding="utf-8", newline="") as archivo:
                escritor = csv.DictWriter(
                    archivo,
                    fieldnames=[
                        "experimento", "semilla", "algoritmo", "k_opciones", "total_configuraciones",
                        "presupuesto_busqueda", "consultas_nuevas", "precision_busqueda",
                        "precision_reservada", "diferencia_optimo", "ganador",
                        "es_optimo", "completa",
                    ],
                )
                escritor.writeheader()
                for semilla in (1, 2):
                    escritor.writerow({
                        "experimento": "comparacion_presupuesto",
                        "semilla": semilla,
                        "algoritmo": "reparto_uniforme_limitado",
                        "k_opciones": 7,
                        "total_configuraciones": 987654,
                        "presupuesto_busqueda": 456,
                        "consultas_nuevas": 123,
                        "precision_busqueda": "0.500000",
                        "precision_reservada": "0.250000",
                        "diferencia_optimo": "0.250000",
                        "ganador": "C000001",
                        "es_optimo": "no",
                        "completa": "si",
                    })
                escritor.writerow({
                    "experimento": "prueba",
                    "semilla": 1,
                    "algoritmo": "metodo_prueba",
                    "k_opciones": 7,
                    "total_configuraciones": 987654,
                    "presupuesto_busqueda": 999,
                    "consultas_nuevas": 123,
                    "precision_busqueda": "0.500000",
                    "precision_reservada": "0.250000",
                    "diferencia_optimo": "0.250000",
                    "ganador": "C000001",
                    "es_optimo": "no",
                    "completa": "si",
                })

            calendario = resultados / "calendario_successive_halving.csv"
            with calendario.open("w", encoding="utf-8", newline="") as archivo:
                escritor = csv.DictWriter(
                    archivo,
                    fieldnames=[
                        "semilla", "k_opciones", "ronda", "candidatos_evaluados",
                        "instancias_nuevas", "consultas_nuevas", "sobrevivientes",
                        "sobrevivientes_indices",
                    ],
                )
                escritor.writeheader()
                escritor.writerow({
                    "semilla": 1, "k_opciones": 7, "ronda": 1, "candidatos_evaluados": 10,
                    "instancias_nuevas": 2, "consultas_nuevas": 20, "sobrevivientes": 5,
                    "sobrevivientes_indices": "0;2",
                })

            (graficas / "grafica_prueba.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg"></svg>', encoding="utf-8"
            )

            ruta = generar_panel(resultados, Path(temporal) / "panel")
            contenido = ruta.read_text(encoding="utf-8")

            self.assertIn("987654", contenido)
            self.assertIn("metodo_prueba", contenido)
            self.assertIn("<strong>987.654</strong><span>mayor espacio de búsqueda</span>", contenido)
            self.assertIn("<strong>1</strong><span>tamaños contrastados</span>", contenido)
            self.assertIn("<strong>2</strong><span>semillas principales</span>", contenido)
            self.assertIn("456", contenido)
            self.assertTrue((Path(temporal) / "panel" / "graficas" / "grafica_prueba.svg").exists())

    def test_panel_muestra_piloto_llm_si_existe(self):
        """Si hay un piloto real, el panel muestra su modelo y su ganador."""
        with tempfile.TemporaryDirectory() as temporal:
            base = Path(temporal)
            resultados = base / "resultados"
            graficas = resultados / "graficas"
            graficas.mkdir(parents=True)

            with (resultados / "resumen_experimento_crecimiento.csv").open(
                "w", encoding="utf-8", newline=""
            ) as archivo:
                escritor = csv.DictWriter(
                    archivo,
                    fieldnames=[
                        "experimento", "algoritmo", "k_opciones", "total_configuraciones",
                        "semillas", "mediana_consultas_nuevas", "mediana_precision_busqueda",
                        "mediana_diferencia_optimo", "tasa_optimo",
                    ],
                )
                escritor.writeheader()
                escritor.writerow({
                    "experimento": "prueba", "algoritmo": "metodo", "k_opciones": 2,
                    "total_configuraciones": 32, "semillas": 1,
                    "mediana_consultas_nuevas": 10, "mediana_precision_busqueda": 0.5,
                    "mediana_diferencia_optimo": 0.1, "tasa_optimo": 0.5,
                })

            with (resultados / "experimento_crecimiento.csv").open(
                "w", encoding="utf-8", newline=""
            ) as archivo:
                escritor = csv.DictWriter(
                    archivo,
                    fieldnames=["experimento", "semilla", "algoritmo", "k_opciones", "presupuesto_busqueda"],
                )
                escritor.writeheader()
                escritor.writerow({
                    "experimento": "prueba", "semilla": 1, "algoritmo": "metodo",
                    "k_opciones": 2, "presupuesto_busqueda": 10,
                })

            with (resultados / "calendario_successive_halving.csv").open(
                "w", encoding="utf-8", newline=""
            ) as archivo:
                escritor = csv.DictWriter(
                    archivo,
                    fieldnames=[
                        "semilla", "k_opciones", "ronda", "candidatos_evaluados",
                        "instancias_nuevas", "consultas_nuevas", "sobrevivientes",
                        "sobrevivientes_indices",
                    ],
                )
                escritor.writeheader()
                escritor.writerow({
                    "semilla": 1, "k_opciones": 2, "ronda": 1, "candidatos_evaluados": 2,
                    "instancias_nuevas": 1, "consultas_nuevas": 2, "sobrevivientes": 1,
                    "sobrevivientes_indices": "0",
                })

            (graficas / "grafica.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg"></svg>', encoding="utf-8"
            )

            llm = base / "resultados_llm"
            llm.mkdir()
            (llm / "piloto_llm_metadata.json").write_text(
                json.dumps({
                    "proveedor": "ollama",
                    "modelo": "modelo-prueba-llm",
                    "preguntas": 2,
                    "total_configuraciones": 32,
                    "presupuesto": 64,
                    "consultas_nuevas": 64,
                    "consultas_reutilizadas": 0,
                    "tiempo_segundos": 1.5,
                    "mejor": {
                        "identificador": "C000007",
                        "opciones": "0 0 0 1 1",
                        "aciertos": 2,
                        "precision": 1.0,
                    },
                }),
                encoding="utf-8",
            )
            with (llm / "piloto_llm_configuraciones.csv").open(
                "w", encoding="utf-8", newline=""
            ) as archivo:
                escritor = csv.DictWriter(
                    archivo,
                    fieldnames=["indice", "identificador", "opciones", "aciertos", "precision"],
                )
                escritor.writeheader()
                escritor.writerow({
                    "indice": 7, "identificador": "C000007", "opciones": "0 0 0 1 1",
                    "aciertos": 2, "precision": "1.000000",
                })
                escritor.writerow({
                    "indice": 0, "identificador": "C000000", "opciones": "0 0 0 0 0",
                    "aciertos": 1, "precision": "0.500000",
                })

            ruta = generar_panel(resultados, base / "panel")
            contenido = ruta.read_text(encoding="utf-8")
            self.assertIn("modelo-prueba-llm", contenido)
            self.assertIn("C000007", contenido)
            self.assertIn("1.000000", contenido)
            self.assertIn("Distribución de resultados entre configuraciones", contenido)
            self.assertNotIn("todavía no hay un piloto real ejecutado", contenido)

    def test_panel_sin_resultados_falla_con_mensaje_claro(self):
        """Si no se ejecutó el experimento, el error debe decir qué hacer."""
        with tempfile.TemporaryDirectory() as temporal:
            with self.assertRaisesRegex(FileNotFoundError, "Ejecuta primero el experimento"):
                generar_panel(Path(temporal) / "inexistente", Path(temporal) / "panel")

    def test_panel_sin_graficas_falla_con_mensaje_claro(self):
        """Un resumen sin gráficas no debe producir un panel incompleto en silencio."""
        with tempfile.TemporaryDirectory() as temporal:
            resultados = Path(temporal) / "resultados"
            resultados.mkdir()
            for nombre in (
                "resumen_experimento_crecimiento.csv",
                "experimento_crecimiento.csv",
                "calendario_successive_halving.csv",
            ):
                (resultados / nombre).write_text("", encoding="utf-8")
            with self.assertRaisesRegex(FileNotFoundError, "gráficas SVG"):
                generar_panel(resultados, Path(temporal) / "panel")

    def test_escapar_neutraliza_etiquetas(self):
        """El contenido insertado en HTML se escapa para no romper la página."""
        self.assertEqual(_escapar("<script>"), "&lt;script&gt;")
        self.assertIn("&quot;", _escapar('a"b'))


if __name__ == "__main__":
    unittest.main()
