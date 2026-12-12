"""Pruebas del algoritmo Backtracking con poda admisible.

Verifican los requisitos EX-02 a EX-07:
- Backtracking encuentra el mismo ganador que la enumeración exhaustiva.
- La poda no consume consultas del evaluador.
- El desempate lexicográfico se conserva.
- Existen casos favorables con poda significativa.
- Existe un caso adverso sin poda para la cota genérica.
- Las métricas de nodos, hojas y ramas podadas se registran.
- Un presupuesto insuficiente falla de forma controlada.
"""

import contexto
contexto.agregar_ruta_fuente()

import unittest

from prompt_opt.algoritmos.backtracking import Backtracking, mejor_indice_para_prefijo
from prompt_opt.algoritmos.enumeracion_uniforme import EnumeracionUniforme
from prompt_opt.catalogo import construir_catalogo
from prompt_opt.evaluador import EvaluadorSintetico
from prompt_opt.instancias import GeneradorInstancias
from prompt_opt.modelos import Instancia
from prompt_opt.presupuesto import PresupuestoAgotadoError, RegistroPresupuesto


OPCIONES = (2, 2, 2, 2, 2)


class PruebasBacktracking(unittest.TestCase):
    def setUp(self):
        self.catalogo = construir_catalogo(OPCIONES)
        self.evaluador = EvaluadorSintetico("independiente")

    def test_backtracking_coincide_con_enumeracion_en_varias_semillas(self):
        """El método exacto con poda debe conservar la optimalidad."""
        enumeracion = EnumeracionUniforme()
        backtracking = Backtracking("independiente")

        for semilla in range(1, 11):
            instancias = GeneradorInstancias(semilla, "independiente").generar(
                "busqueda", 8, OPCIONES
            )
            registro_exhaustivo = RegistroPresupuesto(32 * 8)
            registro_backtracking = RegistroPresupuesto(32 * 8)

            resultado_exhaustivo = enumeracion.buscar(
                self.catalogo, instancias, self.evaluador, registro_exhaustivo, "prueba", semilla
            )
            resultado_backtracking = backtracking.buscar(
                self.catalogo, instancias, self.evaluador, registro_backtracking, "prueba", semilla
            )

            self.assertEqual(resultado_backtracking.ganador, resultado_exhaustivo.ganador)
            self.assertEqual(
                resultado_backtracking.precision_busqueda,
                resultado_exhaustivo.precision_busqueda,
            )
            self.assertLessEqual(
                resultado_backtracking.consultas_nuevas,
                resultado_exhaustivo.consultas_nuevas,
            )

    def test_cota_independiente_reducela_consulta_en_caso_favorable(self):
        """Con una instancia perfecta al inicio, la poda evita las demás hojas."""
        instancia = Instancia(0, "busqueda", (0, 0, 0, 0, 0), "independiente")
        registro = RegistroPresupuesto(32)
        resultado = Backtracking("independiente").buscar(
            self.catalogo, [instancia], self.evaluador, registro, "prueba", 2026
        )

        self.assertEqual(resultado.consultas_nuevas, 1)
        self.assertGreater(resultado.detalle["ramas_podadas"], 0)
        self.assertGreater(resultado.detalle["consultas_evitadas"], 0)
        self.assertEqual(resultado.detalle["hojas_evaluadas"], 1)
        self.assertEqual(resultado.ganador.opciones, (0, 0, 0, 0, 0))

    def test_cota_generica_es_valida_y_poda_solo_con_precision_uno(self):
        """La cota genérica puede podar sólo después de encontrar precisión uno."""
        instancia = Instancia(0, "busqueda", (0, 0, 0, 0, 0), "independiente")
        registro = RegistroPresupuesto(32)
        resultado = Backtracking("generica").buscar(
            self.catalogo, [instancia], self.evaluador, registro, "prueba", 2026
        )

        self.assertEqual(resultado.consultas_nuevas, 1)
        self.assertGreater(resultado.detalle["ramas_podadas"], 0)
        self.assertEqual(resultado.precision_busqueda, 1.0)

    def test_costo_cota_independiente_cuenta_prefijos_en_categorias_unitarias(self):
        """La suma ponderada de profundidades cubre categorías con una opción."""
        catalogo = construir_catalogo((1, 1, 1, 1, 1))
        instancia = Instancia(0, "busqueda", (0, 0, 0, 0, 0), "independiente")
        resultado = Backtracking("independiente").buscar(
            catalogo,
            [instancia],
            self.evaluador,
            RegistroPresupuesto(1),
            "prueba",
            1,
        )

        # Hay un nodo por profundidad: 0+1+2+3+4+5=15 comparaciones del prefijo.
        self.assertEqual(resultado.detalle["nodos_visitados"], 6)
        self.assertEqual(resultado.detalle["operaciones_cota"], 15)

    def test_caso_adverso_generico_no_poda_y_evalua_todas_las_hojas(self):
        """Sin precisión uno, la cota genérica explora el peor caso completo."""
        instancias = [
            Instancia(0, "busqueda", (0, 0, 0, 0, 0), "independiente"),
            Instancia(1, "busqueda", (1, 1, 1, 1, 1), "independiente"),
        ]
        registro = RegistroPresupuesto(64)
        resultado = Backtracking("generica").buscar(
            self.catalogo, instancias, self.evaluador, registro, "prueba", 2026
        )

        self.assertEqual(resultado.detalle["ramas_podadas"], 0)
        self.assertEqual(resultado.detalle["hojas_evaluadas"], 32)
        self.assertEqual(resultado.consultas_nuevas, 64)
        self.assertAlmostEqual(resultado.precision_busqueda, 0.5)

    def test_calculo_indice_lexicografico_es_correcto(self):
        """El índice calculado debe coincidir con el orden del catálogo."""
        self.assertEqual(mejor_indice_para_prefijo(self.catalogo, (0, 0, 0, 0, 0)), 0)
        self.assertEqual(mejor_indice_para_prefijo(self.catalogo, (1, 0, 0, 0, 0)), 16)
        self.assertEqual(mejor_indice_para_prefijo(self.catalogo, (1, 1, 1, 1, 1)), 31)

    def test_presupuesto_insuficiente_genera_error_controlado(self):
        """Si la poda no alcanza para evitar el límite, el error es explícito."""
        instancias = GeneradorInstancias(2026, "independiente").generar(
            "busqueda", 16, OPCIONES
        )
        registro = RegistroPresupuesto(1)
        with self.assertRaises(PresupuestoAgotadoError):
            Backtracking("independiente").buscar(
                self.catalogo, instancias, self.evaluador, registro, "prueba", 2026
            )
        self.assertEqual(registro.consultas_nuevas, 1)

    def test_modo_cota_invalido_genera_error(self):
        """No se permite usar una cota no definida."""
        with self.assertRaisesRegex(ValueError, "modo de cota"):
            Backtracking("mágica")


if __name__ == "__main__":
    unittest.main()
