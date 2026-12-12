"""Pruebas del presupuesto y del algoritmo de enumeración uniforme.

Verifican los requisitos BI-04 y BI-05:
- Ninguna consulta nueva puede superar el presupuesto.
- Las consultas repetidas se reutilizan sin consumir presupuesto.
- La enumeración completa usa exactamente N*M consultas.
- El desempate es determinista.
- Un presupuesto insuficiente se detecta antes de consumir consultas.
"""

import contexto
contexto.agregar_ruta_fuente()

import unittest

from prompt_opt.algoritmos.enumeracion_uniforme import EnumeracionUniforme
from prompt_opt.catalogo import construir_catalogo
from prompt_opt.evaluador import EvaluadorSintetico
from prompt_opt.instancias import Instancia
from prompt_opt.modelos import Configuracion
from prompt_opt.presupuesto import (
    PresupuestoAgotadoError,
    PresupuestoInsuficienteError,
    RegistroPresupuesto,
)


OPCIONES = (2, 2, 2, 2, 2)


class PruebasPresupuesto(unittest.TestCase):
    def setUp(self):
        self.evaluador = EvaluadorSintetico("independiente")
        self.configuracion = Configuracion(0, "C000000", (0, 1, 0, 1, 0))
        self.instancia = Instancia(
            0, "busqueda", (0, 1, 0, 1, 0), "independiente"
        )

    def test_consulta_repetida_no_consume_presupuesto(self):
        """La segunda evaluación de la misma pareja debe reutilizarse."""
        registro = RegistroPresupuesto(2)
        registro.evaluar(self.configuracion, self.instancia, self.evaluador)
        registro.evaluar(self.configuracion, self.instancia, self.evaluador)
        self.assertEqual(registro.consultas_nuevas, 1)
        self.assertEqual(registro.consultas_reutilizadas, 1)

    def test_presupuesto_agotado_genera_error(self):
        """Con presupuesto uno, la segunda consulta nueva debe fallar."""
        registro = RegistroPresupuesto(1)
        registro.evaluar(self.configuracion, self.instancia, self.evaluador)
        otra_configuracion = Configuracion(1, "C000001", (1, 1, 0, 1, 0))
        with self.assertRaises(PresupuestoAgotadoError):
            registro.evaluar(otra_configuracion, self.instancia, self.evaluador)
        self.assertEqual(registro.consultas_nuevas, 1)

    def test_presupuesto_negativo_es_invalido(self):
        """El constructor debe rechazar un presupuesto negativo."""
        with self.assertRaisesRegex(ValueError, "negativo"):
            RegistroPresupuesto(-1)

    def test_llaves_separan_busqueda_y_reservado(self):
        """Instancias con igual índice pero distinto conjunto no comparten caché."""
        registro = RegistroPresupuesto(2)
        reservada = Instancia(
            0, "reservado", (0, 1, 0, 1, 0), "independiente"
        )
        registro.evaluar(self.configuracion, self.instancia, self.evaluador)
        registro.evaluar(self.configuracion, reservada, self.evaluador)
        self.assertEqual(registro.consultas_nuevas, 2)
        self.assertEqual(registro.consultas_reutilizadas, 0)


class PruebasEnumeracionUniforme(unittest.TestCase):
    def setUp(self):
        self.catalogo = construir_catalogo(OPCIONES)
        self.evaluador = EvaluadorSintetico("independiente")
        self.algoritmo = EnumeracionUniforme()

    def test_usa_exactamente_n_por_m_consultas(self):
        """N=32 y M=2 deben producir exactamente 64 consultas nuevas."""
        instancias = [
            Instancia(0, "busqueda", (0, 0, 0, 0, 0), "independiente"),
            Instancia(1, "busqueda", (1, 1, 1, 1, 1), "independiente"),
        ]
        registro = RegistroPresupuesto(64)
        resultado = self.algoritmo.buscar(
            self.catalogo, instancias, self.evaluador, registro, "prueba", 2026
        )
        self.assertTrue(resultado.completa)
        self.assertEqual(resultado.consultas_nuevas, 64)
        self.assertEqual(resultado.consultas_reutilizadas, 0)
        self.assertAlmostEqual(resultado.precision_busqueda, 0.5)

    def test_desempate_lexicografico_es_determinista(self):
        """Con dos ganadoras empatadas debe conservarse la primera."""
        instancias = [
            Instancia(0, "busqueda", (0, 0, 0, 0, 0), "independiente"),
            Instancia(1, "busqueda", (1, 1, 1, 1, 1), "independiente"),
        ]
        registro = RegistroPresupuesto(64)
        resultado = self.algoritmo.buscar(
            self.catalogo, instancias, self.evaluador, registro, "prueba", 2026
        )
        self.assertIsNotNone(resultado.ganador)
        assert resultado.ganador is not None
        self.assertEqual(resultado.ganador.opciones, (0, 0, 0, 0, 0))

    def test_presupuesto_insuficiente_no_consume_consultas(self):
        """Con N=32, M=16 y B=100, la enumeración requiere 512 y debe detenerse."""
        instancias = [
            Instancia(indice, "busqueda", (0, 0, 0, 0, 0), "independiente")
            for indice in range(16)
        ]
        registro = RegistroPresupuesto(100)
        with self.assertRaises(PresupuestoInsuficienteError):
            self.algoritmo.buscar(
                self.catalogo, instancias, self.evaluador, registro, "prueba", 2026
            )
        self.assertEqual(registro.consultas_nuevas, 0)

    def test_sin_instancias_genera_error(self):
        """Un algoritmo de búsqueda no puede ejecutarse sin instancias."""
        registro = RegistroPresupuesto(10)
        with self.assertRaisesRegex(ValueError, "al menos una instancia"):
            self.algoritmo.buscar(
                self.catalogo, [], self.evaluador, registro, "prueba", 2026
            )


if __name__ == "__main__":
    unittest.main()
