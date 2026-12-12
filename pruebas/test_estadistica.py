"""Pruebas de las funciones estadísticas del resumen experimental.

Verifican la tarea MJ-11:
- El percentil usa interpolación lineal y es reproducible a mano.
- Los cinco números incluyen mínimo, percentiles 25 y 75, mediana y máximo.
- Los casos vacíos e inválidos no producen resultados silenciosamente erróneos.
"""

import contexto
contexto.agregar_ruta_fuente()

import unittest

from prompt_opt.estadistica import cinco_numeros, percentil


class PruebasEstadistica(unittest.TestCase):
    def test_percentiles_de_cuatro_valores(self):
        """Con datos 1, 2, 3 y 4 los percentiles se interpolan linealmente."""
        valores = [1.0, 2.0, 3.0, 4.0]
        self.assertAlmostEqual(percentil(valores, 0.25), 1.75)
        self.assertAlmostEqual(percentil(valores, 0.50), 2.50)
        self.assertAlmostEqual(percentil(valores, 0.75), 3.25)

    def test_percentiles_no_dependen_del_orden(self):
        """La función ordena internamente las observaciones."""
        self.assertAlmostEqual(percentil([4.0, 1.0, 3.0, 2.0], 0.25), 1.75)

    def test_percentil_de_un_solo_valor(self):
        """Un único dato devuelve ese mismo valor en cualquier percentil."""
        self.assertEqual(percentil([7.5], 0.0), 7.5)
        self.assertEqual(percentil([7.5], 0.75), 7.5)
        self.assertEqual(percentil([7.5], 1.0), 7.5)

    def test_percentil_de_lista_vacia_es_cero(self):
        """Una lista vacía no debe generar una excepción en el resumen."""
        self.assertEqual(percentil([], 0.25), 0.0)

    def test_proporcion_fuera_de_rango_genera_error(self):
        """Una proporción inválida indica un uso incorrecto y debe fallar."""
        with self.assertRaisesRegex(ValueError, "entre cero y uno"):
            percentil([1.0, 2.0], 1.5)

    def test_cinco_numeros_completos(self):
        """El resumen devuelve mínimo, cuartiles, mediana y máximo."""
        resumen = cinco_numeros([1.0, 2.0, 3.0, 4.0])
        self.assertEqual(resumen["minimo"], 1.0)
        self.assertAlmostEqual(resumen["percentil25"], 1.75)
        self.assertAlmostEqual(resumen["mediana"], 2.5)
        self.assertAlmostEqual(resumen["percentil75"], 3.25)
        self.assertEqual(resumen["maximo"], 4.0)

    def test_cinco_numeros_de_lista_vacia(self):
        """Sin datos, todos los valores son cero y no se inventa dispersión."""
        resumen = cinco_numeros([])
        self.assertEqual(
            resumen,
            {
                "minimo": 0.0,
                "percentil25": 0.0,
                "mediana": 0.0,
                "percentil75": 0.0,
                "maximo": 0.0,
            },
        )


if __name__ == "__main__":
    unittest.main()
