import unittest
from contexto import *
from prompt_opt.cache_compacta import CacheCompacta
from prompt_opt.catalogo import construir_catalogo
from prompt_opt.instancias import GeneradorInstancias
from prompt_opt.evaluador import EvaluadorSintetico
from prompt_opt.presupuesto import RegistroPresupuesto
from prompt_opt.algoritmos import obtener_algoritmo


class CacheTests(unittest.TestCase):
    def test_mismos_resultados_y_contadores_en_todos_los_metodos(self):
        catalogo = construir_catalogo((2,)*5, implicito=True)
        lote = GeneradorInstancias(2026, 'por_categoria').generar('busqueda', 16, (2,)*5)
        evaluador = EvaluadorSintetico('por_categoria')
        for metodo in ('enumeracion_uniforme','backtracking_cota_independiente','backtracking_cota_generica','successive_halving','busqueda_coordenadas','reparto_uniforme_limitado','muestreo_aleatorio'):
            registros = [RegistroPresupuesto(512), RegistroPresupuesto(512)]
            registros[1].cache = CacheCompacta(32)
            resultados = [obtener_algoritmo(metodo).buscar(catalogo,lote,evaluador,r) for r in registros]
            with self.subTest(metodo=metodo):
                self.assertEqual(resultados[0].ganador, resultados[1].ganador)
                self.assertEqual(resultados[0].consultas_nuevas, resultados[1].consultas_nuevas)
                self.assertEqual(resultados[0].consultas_reutilizadas, resultados[1].consultas_reutilizadas)

    def test_separa_conjuntos_y_conserva_fallos(self):
        cache = CacheCompacta(3)
        cache['busqueda',0,1] = False
        cache['reservado',0,1] = True
        self.assertIn(('busqueda',0,1), cache)
        self.assertFalse(cache['busqueda',0,1])
        self.assertTrue(cache['reservado',0,1])
