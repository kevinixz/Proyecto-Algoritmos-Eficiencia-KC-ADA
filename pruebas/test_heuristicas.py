"""Pruebas de Successive Halving, búsqueda por coordenadas y reparto uniforme.

Verifican los requisitos HE-01 a HE-10:
- Successive Halving respeta el presupuesto y usa evaluación acumulativa.
- Funciona con N potencia de dos y con N arbitrario.
- Búsqueda por coordenadas converge o se detiene por límite de iteraciones.
- Se incluye un ejemplo exacto de óptimo local.
- El reparto uniforme limitado usa el mismo número de consultas por configuración.
- Uniforme y adaptativo pueden compararse con igual presupuesto efectivo.
"""

import contexto
contexto.agregar_ruta_fuente()

import unittest

from prompt_opt.algoritmos.busqueda_coordenadas import BusquedaCoordenadas
from prompt_opt.algoritmos.enumeracion_uniforme import EnumeracionUniforme
from prompt_opt.algoritmos.reparto_uniforme import RepartoUniformeLimitado
from prompt_opt.algoritmos.successive_halving import SuccessiveHalving
from prompt_opt.catalogo import construir_catalogo
from prompt_opt.evaluador import EvaluadorSintetico
from prompt_opt.instancias import GeneradorInstancias
from prompt_opt.modelos import Instancia
from prompt_opt.presupuesto import RegistroPresupuesto


OPCIONES = (2, 2, 2, 2, 2)


class PruebasSuccessiveHalving(unittest.TestCase):
    def setUp(self):
        self.catalogo = construir_catalogo(OPCIONES)
        self.evaluador = EvaluadorSintetico("independiente")
        self.instancias = GeneradorInstancias(2026, "independiente").generar(
            "busqueda", 16, OPCIONES
        )

    def test_calendario_base_usa_96_consultas_y_termina(self):
        """N=32, M=16, muestra inicial uno y factor dos requieren 96 consultas."""
        registro = RegistroPresupuesto(96)
        resultado = SuccessiveHalving().buscar(
            self.catalogo, self.instancias, self.evaluador, registro, "prueba", 2026
        )
        self.assertTrue(resultado.completa)
        self.assertEqual(resultado.consultas_nuevas, 96)
        self.assertEqual(resultado.detalle["rondas_ejecutadas"], 5)
        self.assertEqual(resultado.detalle["instancias_evaluadas_ganador"], 16)
        self.assertIsNotNone(resultado.ganador)

    def test_funciona_cuando_n_no_es_potencia_de_dos(self):
        """Con N=48 el redondeo de sobrevivientes debe seguir siendo controlado."""
        catalogo = construir_catalogo((3, 2, 2, 2, 2))
        instancias = GeneradorInstancias(31, "independiente").generar(
            "busqueda", 8, (3, 2, 2, 2, 2)
        )
        registro = RegistroPresupuesto(200)
        resultado = SuccessiveHalving().buscar(
            catalogo, instancias, self.evaluador, registro, "prueba", 31
        )
        self.assertTrue(resultado.completa)
        self.assertLessEqual(resultado.consultas_nuevas, 200)
        self.assertGreater(resultado.detalle["rondas_ejecutadas"], 0)

    def test_presupuesto_insuficiente_no_supera_b(self):
        """Si no alcanza para la primera ronda, se detiene sin superar B."""
        registro = RegistroPresupuesto(10)
        resultado = SuccessiveHalving().buscar(
            self.catalogo, self.instancias, self.evaluador, registro, "prueba", 2026
        )
        self.assertFalse(resultado.completa)
        self.assertEqual(resultado.consultas_nuevas, 0)
        self.assertIsNone(resultado.ganador)

    def test_empates_eliminan_conservando_menor_indice(self):
        """Con muchos empates, la primera ronda conserva los índices menores."""
        instancia = Instancia(0, "busqueda", (0, 0, 0, 0, 0), "independiente")
        registro = RegistroPresupuesto(96)
        resultado = SuccessiveHalving().buscar(
            self.catalogo, [instancia], self.evaluador, registro, "prueba", 2026
        )
        primera_ronda = resultado.detalle["rondas"][0]
        self.assertEqual(primera_ronda["sobrevivientes_indices"][:16], list(range(16)))

    def test_parametros_invalidos_generan_error(self):
        """El calendario necesita muestra positiva y factor al menos dos."""
        with self.assertRaisesRegex(ValueError, "muestra inicial"):
            SuccessiveHalving(muestra_inicial=0)
        with self.assertRaisesRegex(ValueError, "factor"):
            SuccessiveHalving(factor=1)

    def test_segunda_ronda_conserva_aciertos_del_prefijo(self):
        catalogo = construir_catalogo((1, 1, 1, 2, 2))
        instancias = [
            Instancia(0, "busqueda", (0, 0, 0, 0, 1), "independiente"),
            Instancia(1, "busqueda", (0, 0, 0, 1, 1), "independiente"),
        ]
        resultado = SuccessiveHalving().buscar(
            catalogo, instancias, self.evaluador, RegistroPresupuesto(6)
        )
        self.assertEqual(resultado.ganador.indice, 1)
        self.assertEqual(resultado.precision_busqueda, 0.5)
        self.assertEqual(resultado.consultas_nuevas, 6)


class PruebasBusquedaCoordenadas(unittest.TestCase):
    def setUp(self):
        self.catalogo = construir_catalogo(OPCIONES)
        self.evaluador = EvaluadorSintetico("independiente")
        self.instancias = GeneradorInstancias(2026, "independiente").generar(
            "busqueda", 16, OPCIONES
        )

    def test_busqueda_coordenadas_termina_sin_superar_presupuesto(self):
        """La búsqueda local debe terminar y registrar sus iteraciones."""
        registro = RegistroPresupuesto(512)
        resultado = BusquedaCoordenadas().buscar(
            self.catalogo, self.instancias, self.evaluador, registro, "prueba", 2026
        )
        self.assertIsNotNone(resultado.ganador)
        self.assertLessEqual(resultado.consultas_nuevas, 512)
        self.assertGreaterEqual(resultado.detalle["iteraciones_coordenadas"], 1)
        self.assertGreaterEqual(resultado.detalle["tamano_muestra"], 1)

    def test_ejemplo_exacto_de_optimo_local(self):
        """Ningún cambio individual mejora, pero cambiar dos categorías sí."""
        objetivos = [
            (0, 0, 0, 0, 0),
            (0, 0, 0, 0, 0),
            (1, 1, 0, 0, 0),
            (1, 1, 0, 0, 0),
            (1, 1, 0, 0, 0),
        ]
        instancias = [
            Instancia(indice, "busqueda", objetivo, "independiente")
            for indice, objetivo in enumerate(objetivos)
        ]

        registro_local = RegistroPresupuesto(100)
        resultado_local = BusquedaCoordenadas().buscar(
            self.catalogo, instancias, self.evaluador, registro_local, "prueba", 2026
        )
        registro_exacto = RegistroPresupuesto(32 * 5)
        resultado_exacto = EnumeracionUniforme().buscar(
            self.catalogo, instancias, self.evaluador, registro_exacto, "prueba", 2026
        )

        self.assertEqual(resultado_local.ganador.opciones, (0, 0, 0, 0, 0))
        self.assertAlmostEqual(resultado_local.precision_busqueda, 0.4)
        self.assertEqual(resultado_exacto.ganador.opciones, (1, 1, 0, 0, 0))
        self.assertAlmostEqual(resultado_exacto.precision_busqueda, 0.6)
        self.assertLess(resultado_local.precision_busqueda, resultado_exacto.precision_busqueda)

    def test_empate_por_coordenada_conserva_opcion_menor(self):
        """Si todas las opciones de una coordenada empatan, se conserva la menor."""
        objetivos = [(0, 0, 0, 1, 1), (1, 1, 1, 0, 0)]
        instancias = [
            Instancia(indice, "busqueda", objetivo, "independiente")
            for indice, objetivo in enumerate(objetivos)
        ]
        registro = RegistroPresupuesto(100)
        resultado = BusquedaCoordenadas().buscar(
            self.catalogo, instancias, self.evaluador, registro, "prueba", 2026
        )
        self.assertTrue(resultado.completa)
        self.assertEqual(resultado.ganador.opciones, (0, 0, 0, 0, 0))
        self.assertEqual(resultado.detalle["cambios_coordenadas"], 0)

    def test_parametros_invalidos_generan_error(self):
        """No se permite un límite o una muestra no positivos."""
        with self.assertRaisesRegex(ValueError, "límite de iteraciones"):
            BusquedaCoordenadas(maximo_iteraciones=0)
        with self.assertRaisesRegex(ValueError, "muestra"):
            BusquedaCoordenadas(muestra=0)


class PruebasRepartoUniforme(unittest.TestCase):
    def setUp(self):
        self.catalogo = construir_catalogo(OPCIONES)
        self.evaluador = EvaluadorSintetico("independiente")
        self.instancias = GeneradorInstancias(2026, "independiente").generar(
            "busqueda", 16, OPCIONES
        )

    def test_presupuesto_divisible_entre_n(self):
        """Con B=96 y N=32, cada configuración recibe exactamente tres consultas."""
        registro = RegistroPresupuesto(96)
        resultado = RepartoUniformeLimitado().buscar(
            self.catalogo, self.instancias, self.evaluador, registro, "prueba", 2026
        )
        self.assertTrue(resultado.completa)
        self.assertEqual(resultado.consultas_nuevas, 96)
        self.assertEqual(resultado.detalle["consultas_por_configuracion"], 3)
        self.assertEqual(resultado.detalle["presupuesto_no_utilizado"], 0)

    def test_presupuesto_no_divisible_declara_sobrante(self):
        """Con B=100 y N=32, se usan 96 consultas y el sobrante es cuatro."""
        registro = RegistroPresupuesto(100)
        resultado = RepartoUniformeLimitado().buscar(
            self.catalogo, self.instancias, self.evaluador, registro, "prueba", 2026
        )
        self.assertTrue(resultado.completa)
        self.assertEqual(resultado.consultas_nuevas, 96)
        self.assertEqual(resultado.detalle["presupuesto_no_utilizado"], 4)

    def test_presupuesto_menor_que_n_no_consume_consultas(self):
        """Si B<N, ninguna configuración puede recibir una consulta uniforme."""
        registro = RegistroPresupuesto(10)
        resultado = RepartoUniformeLimitado().buscar(
            self.catalogo, self.instancias, self.evaluador, registro, "prueba", 2026
        )
        self.assertFalse(resultado.completa)
        self.assertEqual(resultado.consultas_nuevas, 0)
        self.assertEqual(resultado.detalle["presupuesto_no_utilizado"], 10)

    def test_empate_en_reparto_uniforme_conserva_menor_indice(self):
        """Si dos configuraciones empatan al máximo, gana la de menor índice."""
        objetivos = [(0, 0, 0, 0, 0), (1, 1, 1, 1, 1)]
        instancias = [
            Instancia(indice, "busqueda", objetivo, "independiente")
            for indice, objetivo in enumerate(objetivos)
        ]
        registro = RegistroPresupuesto(64)
        resultado = RepartoUniformeLimitado().buscar(
            self.catalogo, instancias, self.evaluador, registro, "prueba", 2026
        )
        self.assertEqual(resultado.ganador.opciones, (0, 0, 0, 0, 0))
        self.assertAlmostEqual(resultado.precision_busqueda, 0.5)

    def test_uniforme_y_successive_halving_usan_igual_presupuesto_efectivo(self):
        """La comparación de políticas puede hacerse con 96 consultas efectivas."""
        registro_uniforme = RegistroPresupuesto(96)
        resultado_uniforme = RepartoUniformeLimitado().buscar(
            self.catalogo, self.instancias, self.evaluador, registro_uniforme, "prueba", 2026
        )
        registro_halving = RegistroPresupuesto(96)
        resultado_halving = SuccessiveHalving().buscar(
            self.catalogo, self.instancias, self.evaluador, registro_halving, "prueba", 2026
        )

        self.assertEqual(resultado_uniforme.consultas_nuevas, 96)
        self.assertEqual(resultado_halving.consultas_nuevas, 96)
        self.assertTrue(resultado_uniforme.completa)
        self.assertTrue(resultado_halving.completa)


if __name__ == "__main__":
    unittest.main()
