"""Pruebas del generador de instancias y del evaluador sintético.

Verifican los requisitos BI-03 y FO-06:
- La generación es reproducible con la misma semilla.
- Los conjuntos de búsqueda y reservado quedan separados.
- La evaluación es binaria y todo o nada.
- El ejemplo manual del documento coincide con el resultado calculado.
"""

import contexto
contexto.agregar_ruta_fuente()

import unittest

from prompt_opt.catalogo import construir_catalogo
from prompt_opt.evaluador import EvaluadorSintetico
from prompt_opt.instancias import GeneradorInstancias
from prompt_opt.modelos import Configuracion, Escenario, Instancia
from prompt_opt.configuracion import escenario_desde_diccionario


def escenario_prueba(semilla: int = 2026) -> Escenario:
    """Construye un escenario pequeño para pruebas reproducibles."""
    return escenario_desde_diccionario(
        {
            "nombre": "prueba",
            "semilla": semilla,
            "familia": "independiente",
            "opciones_por_categoria": [2, 2, 2, 2, 2],
            "instancias_busqueda": 8,
            "instancias_reservadas": 8,
            "presupuesto_busqueda": 64,
            "algoritmo": "enumeracion_uniforme",
        }
    )


class PruebasInstancias(unittest.TestCase):
    def test_misma_semilla_genera_las_mismas_instancias(self):
        """Dos generaciones con la misma semilla deben ser idénticas."""
        primera = GeneradorInstancias(2026, "independiente").generar(
            "busqueda", 8, (2, 2, 2, 2, 2)
        )
        segunda = GeneradorInstancias(2026, "independiente").generar(
            "busqueda", 8, (2, 2, 2, 2, 2)
        )
        self.assertEqual(primera, segunda)

    def test_conjuntos_busqueda_y_reservado_estan_separados(self):
        """Los dos conjuntos usan etiquetas distintas para evitar confusiones."""
        escenario = escenario_prueba()
        generador = GeneradorInstancias(escenario.semilla, escenario.familia)
        busqueda = generador.generar(
            "busqueda", escenario.instancias_busqueda, escenario.opciones_por_categoria
        )
        reservado = generador.generar(
            "reservado", escenario.instancias_reservadas, escenario.opciones_por_categoria
        )
        self.assertTrue(all(instancia.conjunto == "busqueda" for instancia in busqueda))
        self.assertTrue(all(instancia.conjunto == "reservado" for instancia in reservado))

    def test_instancias_tienen_un_objetivo_por_categoria(self):
        """Cada instancia debe tener longitud C y opciones dentro del rango."""
        instancias = GeneradorInstancias(2026, "independiente").generar(
            "busqueda", 20, (2, 2, 2, 2, 2)
        )
        for instancia in instancias:
            self.assertEqual(len(instancia.objetivos), 5)
            self.assertTrue(all(objetivo in (0, 1) for objetivo in instancia.objetivos))


class PruebasEvaluador(unittest.TestCase):
    def setUp(self):
        self.evaluador = EvaluadorSintetico("independiente")
        self.instancia = Instancia(
            indice=0,
            conjunto="busqueda",
            objetivos=(0, 1, 0, 1, 0),
            familia="independiente",
        )

    def _configuracion(self, opciones: tuple[int, ...]) -> Configuracion:
        return Configuracion(0, "C000000", opciones)

    def test_configuracion_exacta_acierta(self):
        """El ejemplo del documento: la coincidencia total acierta."""
        configuracion = self._configuracion((0, 1, 0, 1, 0))
        self.assertTrue(self.evaluador.acierta(configuracion, self.instancia))

    def test_una_categoria_fallida_invalida_la_instancia(self):
        """La evaluación es todo o nada: cuatro de cinco no es suficiente."""
        configuracion = self._configuracion((0, 1, 0, 1, 1))
        self.assertFalse(self.evaluador.acierta(configuracion, self.instancia))

    def test_precision_es_proporcion_de_aciertos(self):
        """Tres aciertos entre cuatro instancias dan precisión 0.75."""
        precision = self.evaluador.precision([True, False, True, True])
        self.assertAlmostEqual(precision, 0.75)

    def test_precision_conjunto_vacio_es_cero(self):
        """Una lista vacía no debe provocar una división por cero."""
        self.assertEqual(self.evaluador.precision([]), 0.0)

    def test_familia_incompatible_genera_error(self):
        """No se puede evaluar una instancia de otra familia con este evaluador."""
        otra = Instancia(0, "busqueda", (0, 0, 0, 0, 0), "interacciones")
        with self.assertRaisesRegex(ValueError, "otra familia"):
            self.evaluador.acierta(self._configuracion((0, 0, 0, 0, 0)), otra)

    def test_escenario_base_genera_mismos_conjuntos(self):
        """La función de alto nivel también debe ser reproducible."""
        from prompt_opt.instancias import generar_conjuntos

        busqueda_1, reservado_1 = generar_conjuntos(escenario_prueba())
        busqueda_2, reservado_2 = generar_conjuntos(escenario_prueba())
        self.assertEqual(busqueda_1, busqueda_2)
        self.assertEqual(reservado_1, reservado_2)


if __name__ == "__main__":
    unittest.main()
