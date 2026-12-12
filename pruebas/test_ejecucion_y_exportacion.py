"""Pruebas de integración: corrida completa y exportación.

Verifican los requisitos BI-06, BI-09 y EX-06:
- El escenario base produce N=32, M=16, H=16 y B=512.
- La búsqueda usa exactamente 512 consultas nuevas.
- El ganador se evalúa en el conjunto reservado.
- Los archivos de resultados contienen las columnas esperadas.
- Dos corridas iguales conservan los resultados no temporales.
- Backtracking exporta nodos, hojas, ramas podadas y consultas evitadas.
"""

import contexto
contexto.agregar_ruta_fuente()

import csv
import tempfile
import unittest
from pathlib import Path

from prompt_opt.ejecucion import ejecutar_escenario
from contexto import CARPETA_RAIZ


RUTA_ESCENARIO = CARPETA_RAIZ / "configuracion" / "escenario_humo.json"
RUTA_ESCENARIO_BACKTRACKING = (
    CARPETA_RAIZ / "configuracion" / "escenario_backtracking.json"
)


class PruebasEjecucionCompleta(unittest.TestCase):
    def test_corrida_de_humo_es_correcta(self):
        """La corrida base debe completarse con los valores del plan."""
        with tempfile.TemporaryDirectory() as temporal:
            resultado = ejecutar_escenario(RUTA_ESCENARIO, temporal)
            self.assertEqual(resultado.estado, "completada")
            self.assertTrue(resultado.completa)
            self.assertEqual(resultado.total_configuraciones, 32)
            self.assertEqual(resultado.instancias_busqueda, 16)
            self.assertEqual(resultado.instancias_reservadas, 16)
            self.assertEqual(resultado.presupuesto_busqueda, 512)
            self.assertEqual(resultado.consultas_nuevas, 512)
            self.assertEqual(resultado.consultas_reutilizadas, 0)
            self.assertEqual(resultado.consultas_reservadas, 16)
            self.assertIsNotNone(resultado.ganador)
            self.assertGreaterEqual(resultado.precision_busqueda, 0.0)
            self.assertLessEqual(resultado.precision_busqueda, 1.0)
            self.assertGreaterEqual(resultado.precision_reservada, 0.0)
            self.assertLessEqual(resultado.precision_reservada, 1.0)

    def test_resultados_no_temporales_son_reproducibles(self):
        """Dos corridas iguales deben conservar ganador, precisión y consultas."""
        with tempfile.TemporaryDirectory() as temporal:
            primera = ejecutar_escenario(RUTA_ESCENARIO, temporal)
            segunda = ejecutar_escenario(RUTA_ESCENARIO, temporal)

            self.assertEqual(primera.ganador, segunda.ganador)
            self.assertEqual(primera.precision_busqueda, segunda.precision_busqueda)
            self.assertEqual(primera.precision_reservada, segunda.precision_reservada)
            self.assertEqual(primera.consultas_nuevas, segunda.consultas_nuevas)
            self.assertEqual(primera.consultas_reservadas, segunda.consultas_reservadas)

    def test_exporta_tabla_y_resumen(self):
        """La ejecución debe escribir el CSV y el resumen en la carpeta indicada."""
        with tempfile.TemporaryDirectory() as temporal:
            ejecutar_escenario(RUTA_ESCENARIO, temporal)
            carpeta = Path(temporal)
            ruta_csv = carpeta / "resultados_humo_base.csv"
            ruta_resumen = carpeta / "resumen_humo_base.md"

            self.assertTrue(ruta_csv.is_file())
            self.assertTrue(ruta_resumen.is_file())

            with ruta_csv.open("r", encoding="utf-8", newline="") as archivo:
                filas = list(csv.DictReader(archivo))

            self.assertEqual(len(filas), 1)
            fila = filas[0]
            self.assertEqual(fila["total_configuraciones"], "32")
            self.assertEqual(fila["consultas_nuevas"], "512")
            self.assertEqual(fila["consultas_reservadas"], "16")
            self.assertEqual(fila["estado"], "completada")

    def test_resumen_explica_la_validacion_reservada(self):
        """El resumen debe distinguir búsqueda y validación reservada."""
        with tempfile.TemporaryDirectory() as temporal:
            ejecutar_escenario(RUTA_ESCENARIO, temporal)
            texto = (Path(temporal) / "resumen_humo_base.md").read_text(encoding="utf-8")
            self.assertIn("Precisión reservada", texto)
            self.assertIn("La precisión de búsqueda se usa para elegir el ganador", texto)

    def test_backtracking_exporta_metricas_de_poda(self):
        """El CSV y el resumen deben conservar las métricas internas."""
        with tempfile.TemporaryDirectory() as temporal:
            resultado = ejecutar_escenario(RUTA_ESCENARIO_BACKTRACKING, temporal)
            self.assertEqual(resultado.algoritmo, "backtracking_cota_independiente")
            self.assertLess(resultado.consultas_nuevas, 512)
            self.assertGreater(resultado.detalle["ramas_podadas"], 0)
            self.assertGreater(resultado.detalle["consultas_evitadas"], 0)

            ruta_csv = Path(temporal) / "resultados_backtracking_base.csv"
            with ruta_csv.open("r", encoding="utf-8", newline="") as archivo:
                fila = next(csv.DictReader(archivo))

            self.assertEqual(fila["modo_cota"], "independiente")
            self.assertGreater(int(fila["ramas_podadas"]), 0)
            self.assertGreater(int(fila["consultas_evitadas"]), 0)

            texto = (Path(temporal) / "resumen_backtracking_base.md").read_text(encoding="utf-8")
            self.assertIn("Ramas podadas", texto)
            self.assertIn("Consultas evitadas por poda", texto)


if __name__ == "__main__":
    unittest.main()
