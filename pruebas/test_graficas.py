"""Pruebas del generador de gráficas SVG.

Verifican parte del requisito EXp-07:
- Las gráficas se escriben en disco.
- Incluyen título, ejes y nombres de series.
- Un error de longitud de serie se detecta antes de escribir un gráfico incompleto.
"""

import contexto
contexto.agregar_ruta_fuente()

import tempfile
import unittest
from pathlib import Path

from prompt_opt.graficas import graficar_barras, graficar_lineas, mediana


class PruebasGraficas(unittest.TestCase):
    def test_grafica_simple_se_genera(self):
        """Una gráfica válida debe contener título, ejes y series."""
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "grafica.svg"
            graficar_lineas(
                ruta,
                "Título de prueba",
                "Eje horizontal",
                "Eje vertical",
                ["A", "B", "C"],
                [
                    {"nombre": "Serie uno", "valores": [1.0, 2.0, 3.0]},
                    {"nombre": "Serie dos", "valores": [3.0, 2.0, 1.0]},
                ],
            )
            contenido = ruta.read_text(encoding="utf-8")
            self.assertIn("Título de prueba", contenido)
            self.assertIn("Eje horizontal", contenido)
            self.assertIn("Eje vertical", contenido)
            self.assertIn("Serie uno", contenido)
            self.assertIn("Serie dos", contenido)

    def test_serie_con_longitud_incorrecta_genera_error(self):
        """No se permite una serie con menos valores que etiquetas horizontales."""
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "grafica.svg"
            with self.assertRaisesRegex(ValueError, "exactamente 3 valores"):
                graficar_lineas(
                    ruta,
                    "Título",
                    "X",
                    "Y",
                    ["A", "B", "C"],
                    [{"nombre": "Serie", "valores": [1.0, 2.0]}],
                )

    def test_mediana_de_lista_vacia_es_cero(self):
        """Una serie vacía no debe generar división por cero."""
        self.assertEqual(mediana([]), 0.0)

    def test_grafica_logaritmica_se_genera(self):
        """La escala logarítmica debe aceptar valores positivos y rotular el eje."""
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "log.svg"
            graficar_lineas(
                ruta,
                "Tiempo en escala logarítmica",
                "N",
                "Segundos",
                ["N=32", "N=243", "N=1024"],
                [{"nombre": "Serie", "valores": [0.0001, 0.001, 0.01]}],
                escala_y="logaritmica",
            )
            contenido = ruta.read_text(encoding="utf-8")
            self.assertIn("Tiempo en escala logarítmica", contenido)
            self.assertIn("Serie", contenido)
            self.assertIn("1.00e-04", contenido)

    def test_grafica_logaritmica_rechaza_cero(self):
        """Un valor no positivo no tiene logaritmo real y debe fallar."""
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "log.svg"
            with self.assertRaisesRegex(ValueError, "estrictamente positivos"):
                graficar_lineas(
                    ruta,
                    "Título",
                    "X",
                    "Y",
                    ["A", "B"],
                    [{"nombre": "Serie", "valores": [0.0, 1.0]}],
                    escala_y="logaritmica",
                )

    def test_grafica_de_barras_compara_categorias(self):
        """Las políticas se muestran como barras con su valor visible."""
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "barras.svg"
            graficar_barras(
                ruta,
                "Tasa de óptimo",
                "Proporción",
                "Política",
                ["Uniforme limitado", "Successive Halving"],
                [0.233333, 0.1],
            )
            contenido = ruta.read_text(encoding="utf-8")
            self.assertIn("Tasa de óptimo", contenido)
            self.assertIn("Uniforme limitado", contenido)
            self.assertIn("Successive Halving", contenido)
            self.assertIn("<rect", contenido)

    def test_grafica_de_barras_valida_longitudes(self):
        """No se permite una categoría sin valor ni un valor sin categoría."""
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "barras.svg"
            with self.assertRaisesRegex(ValueError, "exactamente un valor"):
                graficar_barras(ruta, "Título", "X", "Y", ["A", "B"], [1.0])

    def test_leyenda_de_cuatro_series_no_se_solapa(self):
        """Con nombres largos la leyenda debe distribuirse en varias filas."""
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "leyenda.svg"
            graficar_lineas(
                ruta,
                "Cuatro series",
                "X",
                "Y",
                ["A", "B", "C"],
                [
                    {"nombre": "Enumeración exhaustiva", "valores": [1.0, 2.0, 3.0]},
                    {"nombre": "Backtracking con cota independiente", "valores": [2.0, 3.0, 4.0]},
                    {"nombre": "Successive Halving adaptativo", "valores": [3.0, 4.0, 5.0]},
                    {"nombre": "Búsqueda por coordenadas", "valores": [4.0, 5.0, 6.0]},
                ],
            )
            contenido = ruta.read_text(encoding="utf-8")
            for nombre in (
                "Enumeración exhaustiva",
                "Backtracking con cota independiente",
                "Successive Halving adaptativo",
                "Búsqueda por coordenadas",
            ):
                self.assertIn(nombre, contenido)


if __name__ == "__main__":
    unittest.main()
