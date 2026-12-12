import unittest
import contexto

contexto.agregar_ruta_fuente()
from prompt_opt.algoritmos import AlgoritmoGenetico, BusquedaHaz
from prompt_opt.catalogo import construir_catalogo
from prompt_opt.indices import indice_lexicografico
from prompt_opt.instancias import GeneradorInstancias
from prompt_opt.presupuesto import PresupuestoInsuficienteError, RegistroPresupuesto


class DosCambios:
    familia = "caja_negra"

    def acierta(self, c, x):
        return c.indice == 11 or (c.indice == 0 and x.indice == 0)


class PoblacionTests(unittest.TestCase):
    bases = (2, 1, 3, 2, 1)

    def corrida(self, algoritmo, b, evaluador=None):
        self.catalogo = construir_catalogo(self.bases, implicito=True)
        preguntas = GeneradorInstancias(53, "por_categoria").generar("busqueda", 4, self.bases)
        registro = RegistroPresupuesto(b)
        r = algoritmo.buscar(self.catalogo, preguntas, evaluador or DosCambios(), registro, semilla=14)
        self.assertEqual(len(registro.cache), r.consultas_nuevas)
        self.assertTrue(all(x[0] == "busqueda" for x in registro.cache))
        return r

    def test_presupuesto_parcial_y_agotamiento_del_catalogo(self):
        for algoritmo in (AlgoritmoGenetico(poblacion=4), BusquedaHaz(ancho=1)):
            with self.assertRaises(PresupuestoInsuficienteError):
                self.corrida(algoritmo, 3)
            for b in (4, 7, 16, 29, 48, 120):
                r = self.corrida(algoritmo, b)
                self.assertEqual(r.consultas_nuevas, min(b//4, 12)*4)
                puntos = r.detalle["puntos"]
                self.assertEqual(r.ganador.indice, min(puntos, key=lambda i: (-puntos[i], i)))
                if b >= 48:
                    self.assertEqual(r.ganador.indice, 11)
                    self.assertTrue(r.detalle["catalogo_completo"])

    def test_vecinos_solo_cambian_una_categoria_y_haz_se_reproduce(self):
        algoritmo = BusquedaHaz(ancho=2)
        r = self.corrida(algoritmo, 44)
        self.assertEqual(r.detalle, self.corrida(algoritmo, 44).detalle)
        for etapa in r.detalle["etapas"]:
            for hijo in etapa["propuestas"]:
                genes = self.catalogo.configuracion(hijo["id"]).opciones
                for padre, posicion in hijo.get("origen", []):
                    anterior = self.catalogo.configuracion(padre).opciones
                    self.assertEqual([j for j, (a,b) in enumerate(zip(genes, anterior)) if a != b], [posicion])

    def test_torneos_mutacion_y_elites_sobre_empates(self):
        class Empate:
            familia = "todo_cero"
            def acierta(self, c, x):
                return False
        algoritmo = AlgoritmoGenetico(poblacion=4, torneo=3, mutacion=1, elite=2)
        r = self.corrida(algoritmo, 48, Empate())
        self.assertEqual(r.ganador.indice, 0)
        etapas = r.detalle["etapas"]
        cruces = 0
        for anterior, actual in zip(etapas, etapas[1:]):
            self.assertEqual(actual["elite"], sorted(anterior["activos"])[:2])
            self.assertTrue(set(actual["elite"]).issubset(actual["activos"]))
            for hijo in actual["propuestas"]:
                if "padres" not in hijo:
                    continue
                cruces += 1
                self.assertEqual(hijo["padres"], list(map(min, hijo["torneos"])))
                for candidatos in hijo["torneos"]:
                    self.assertEqual(len(set(candidatos)), 3)
                genes = hijo["cruce"].copy()
                for j, alelo in enumerate(genes):
                    self.assertIn(alelo, [self.catalogo.configuracion(i).opciones[j] for i in hijo["padres"]])
                self.assertEqual(len(hijo["mutaciones"]), 3)
                for j, a, b in hijo["mutaciones"]:
                    self.assertEqual(genes[j], a)
                    self.assertNotEqual(a, b)
                    genes[j] = b
                self.assertEqual(indice_lexicografico(self.bases, tuple(genes)), hijo["id"])
        self.assertGreater(cruces, 0)

    def test_inmigracion_con_clones_sin_mutacion(self):
        algoritmo = AlgoritmoGenetico(poblacion=3, torneo=3, elite=2, cruce=False, mutacion=0)
        r = self.corrida(algoritmo, 48)
        self.assertTrue(any(p.get("inmigrante") for e in r.detalle["etapas"] for p in e["propuestas"]))
        self.assertEqual(r.ganador.indice, 11)
