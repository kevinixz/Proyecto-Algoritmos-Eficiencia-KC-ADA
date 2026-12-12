"""Regresiones de caja negra, oráculo por enumeración y contabilidad al agotar B."""
import csv
import itertools
import json
import random
import tempfile
import unittest
from pathlib import Path
import contexto

contexto.agregar_ruta_fuente()
from prompt_opt.algoritmos import Backtracking, SuccessiveHalving
from prompt_opt.catalogo import construir_catalogo
from prompt_opt.ejecucion import ejecutar_escenario
from prompt_opt.evaluador import EvaluadorSintetico
from prompt_opt.experimentos import _fila
from prompt_opt.instancias import GeneradorInstancias
from prompt_opt.presupuesto import RegistroPresupuesto


class AuditoriaWord(unittest.TestCase):
    def test_cada_prefijo_domina_todas_sus_hojas_en_catalogos_asimetricos(self):
        rng = random.Random(9917)
        for familia in ("por_categoria", "independiente"):
            for semilla in range(12):
                bases = tuple(rng.randint(1, 3) for _ in range(5))
                catalogo = construir_catalogo(bases, implicito=True)
                lote = GeneradorInstancias(semilla, familia).generar("busqueda", 13, bases)
                # Oráculo independiente del evaluador y del registro de poda.
                puntajes = {}
                for hoja in itertools.product(*(range(b) for b in bases)):
                    aciertos = sum(hoja == x.objetivos if familia == "independiente" else
                        hoja[x.indice % 5] == x.objetivos[x.indice % 5] for x in lote)
                    for d in range(6):
                        prefijo = hoja[:d]
                        puntajes[prefijo] = max(puntajes.get(prefijo, 0), aciertos)
                for modo in ("independiente", "generica"):
                    bt = Backtracking(modo)
                    for prefijo, mejor in puntajes.items():
                        self.assertGreaterEqual(bt._cota_superior(prefijo, lote)[0], mejor/len(lote))
                    r = bt.buscar(catalogo, lote, EvaluadorSintetico(familia),
                                  RegistroPresupuesto(len(catalogo.configuraciones)*len(lote)))
                    primera = min(p for p in puntajes if len(p) == 5 and puntajes[p] == puntajes[()])
                    self.assertEqual(r.ganador.opciones, primera)
                    self.assertEqual(r.consultas_nuevas + r.detalle["consultas_evitadas"],
                                     catalogo.total_configuraciones * len(lote))

    def test_caja_negra_interacciones_y_optimo_en_ultima_hoja(self):
        class Interacciones:
            familia = "independiente"
            def acierta(self, c, x):
                return (c.indice == 31 and x.indice >= 2) or (c.indice == 0 and x.indice < 2)
        catalogo = construir_catalogo((2,)*5)
        lote = GeneradorInstancias(1,"independiente").generar("busqueda",10,(2,)*5)
        with self.assertRaisesRegex(ValueError, "regla probada"):
            Backtracking("independiente").buscar(catalogo,lote,Interacciones(),RegistroPresupuesto(320))
        for orden in (lote, lote[::-1]):
            exacto = Backtracking("generica").buscar(catalogo,orden,Interacciones(),RegistroPresupuesto(320))
            self.assertEqual((exacto.ganador.indice,exacto.consultas_nuevas),(31,320))
        halving = SuccessiveHalving(2).buscar(catalogo,lote,Interacciones(),RegistroPresupuesto(320))
        self.assertNotEqual(halving.ganador.indice,31)

    def test_fronteras_de_ronda_impar_y_saturacion(self):
        bases = (1,1,1,1,7)
        lote = GeneradorInstancias(7,"por_categoria").generar("busqueda",5,bases)
        # 7×2 + 4×2 + 2×1 = 24. Cada ronda se acepta o rechaza entera.
        for B, Q in [(0,0),(13,0),(14,14),(21,14),(22,22),(23,22),(24,24),(35,24)]:
            r = SuccessiveHalving(2).buscar(construir_catalogo(bases),lote,
                EvaluadorSintetico("por_categoria"),RegistroPresupuesto(B))
            self.assertEqual(r.consultas_nuevas,Q)
            self.assertEqual(r.ganador is None, Q == 0)
            self.assertEqual(r.completa, Q == 24)

    def test_presupuesto_desde_json_hasta_exportacion(self):
        base = json.loads((contexto.CARPETA_RAIZ/"configuracion/escenario_humo.json").read_text())
        with tempfile.TemporaryDirectory() as directorio:
            ruta = Path(directorio)/"escenario.json"
            for metodo, esperado in [("successive_halving",0),("reparto_uniforme_limitado",0),
                    ("busqueda_coordenadas",7),("backtracking_cota_generica",7),("muestreo_aleatorio",0)]:
                ruta.write_text(json.dumps(dict(base, algoritmo=metodo, familia="por_categoria",
                                                presupuesto_busqueda=7)))
                r = ejecutar_escenario(ruta,directorio)
                self.assertEqual(r.estado,"presupuesto_insuficiente")
                self.assertIsNone(r.ganador)
                self.assertEqual((r.consultas_nuevas,r.consultas_reservadas),(esperado,0))
                with (Path(directorio)/"resultados_humo_base.csv").open(encoding="utf-8") as archivo:
                    fila = next(csv.DictReader(archivo))
                self.assertEqual((fila["ganador"],fila["precision_busqueda"],fila["precision_reservada"]),
                                 ("sin_ganador","",""))

    def test_un_optimo_inferior_al_ganador_invalida_el_informe(self):
        bases = (1,1,1,1,1)
        lote = GeneradorInstancias(0,"independiente").generar("busqueda",1,bases)
        r = SuccessiveHalving().buscar(construir_catalogo(bases),lote,
                                       EvaluadorSintetico("independiente"),RegistroPresupuesto(1))
        with self.assertRaisesRegex(ValueError,"referencia"):
            _fila("control",r,0,1,5,1,1.,0.,1.)
