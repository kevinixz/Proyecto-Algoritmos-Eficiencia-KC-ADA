"""Contratos de la ampliación: mismo catálogo, memoria acotada y poda verificable."""
import sys
import unittest
from pathlib import Path
from math import prod

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from prompt_opt.catalogo import construir_catalogo, ConfiguracionesImplicitas
from prompt_opt.algoritmos import obtener_algoritmo
from prompt_opt.algoritmos.backtracking import Backtracking
from prompt_opt.evaluador import EvaluadorSintetico
from prompt_opt.instancias import GeneradorInstancias
from prompt_opt.presupuesto import RegistroPresupuesto, PresupuestoInsuficienteError


class PruebasEscala(unittest.TestCase):
    def setUp(self):
        self.opciones = (2, 3, 2, 4, 2)
        self.catalogo = construir_catalogo(self.opciones, implicito=True)
        self.lote = GeneradorInstancias(2026, "independiente").generar("busqueda", 16, self.opciones)
        self.evaluador = EvaluadorSintetico("independiente")

    def test_catalogo_implicito_conserva_orden_y_contenido(self):
        materializado = construir_catalogo(self.opciones)
        self.assertEqual(tuple(self.catalogo.configuraciones), materializado.configuraciones)
        self.assertEqual(self.catalogo.configuraciones[-1], materializado.configuraciones[-1])
        self.assertEqual(self.catalogo.configuraciones[4:10:2], materializado.configuraciones[4:10:2])

    def test_millones_sin_materializar(self):
        catalogo = construir_catalogo((20,) * 5, implicito=True)
        self.assertEqual(catalogo.total_configuraciones, 3_200_000)
        self.assertIsInstance(catalogo.configuraciones, ConfiguracionesImplicitas)
        self.assertEqual(catalogo.configuracion(3_199_999).opciones, (19,) * 5)
        for indice in (-1, 3_200_000):
            with self.assertRaises(IndexError):
                catalogo.configuracion(indice)

    def test_algoritmos_conservan_resultado_con_catalogo_implicito(self):
        for metodo in ("enumeracion_uniforme", "successive_halving", "busqueda_coordenadas", "reparto_uniforme_limitado"):
            ganadores = []
            for catalogo in (self.catalogo, construir_catalogo(self.opciones)):
                resultado = obtener_algoritmo(metodo).buscar(catalogo, self.lote, self.evaluador, RegistroPresupuesto(10000))
                ganadores.append((resultado.ganador, resultado.consultas_nuevas))
            self.assertEqual(*ganadores, msg=metodo)

    def test_poda_cubre_catalogo_sin_solapamientos_ni_perder_optimo(self):
        registro = RegistroPresupuesto(10000)
        resultado = Backtracking(registrar_podas=True).buscar(self.catalogo, self.lote, self.evaluador, registro)
        consultadas = {key[2] for key in registro.cache}
        podadas = set()
        for prefijo in resultado.detalle["prefijos_podados"]:
            hojas = {c.indice for c in self.catalogo.configuraciones if c.opciones[:len(prefijo)] == prefijo}
            self.assertFalse(hojas & podadas)
            self.assertFalse(hojas & consultadas)
            podadas |= hojas
        self.assertEqual(len(podadas | consultadas), prod(self.opciones))
        exacto = obtener_algoritmo("enumeracion_uniforme").buscar(self.catalogo, self.lote, self.evaluador, RegistroPresupuesto(10000))
        self.assertEqual(resultado.ganador, exacto.ganador)

    def test_muestreo_respeta_presupuesto_y_es_reproducible(self):
        resultados = []
        for _ in range(2):
            registro = RegistroPresupuesto(103)
            resultado = obtener_algoritmo("muestreo_aleatorio").buscar(self.catalogo, self.lote, self.evaluador, registro, semilla=42)
            self.assertEqual(resultado.consultas_nuevas, 96)
            self.assertEqual(resultado.consultas_reutilizadas, 0)
            resultados.append((resultado.ganador, set(registro.cache)))
        self.assertEqual(*resultados)

    def test_muestreo_exhaustivo_coincide_con_enumeracion(self):
        resultados = [obtener_algoritmo(m).buscar(self.catalogo, self.lote, self.evaluador, RegistroPresupuesto(10000)) for m in ("muestreo_aleatorio", "enumeracion_uniforme")]
        self.assertEqual(resultados[0].ganador, resultados[1].ganador)
        self.assertEqual(resultados[0].consultas_nuevas, resultados[1].consultas_nuevas)

    def test_familia_por_categoria_y_cota_conservan_optimo(self):
        for k in (2, 3):
            opciones=(k,)*5
            catalogo=construir_catalogo(opciones,implicito=True)
            lote=GeneradorInstancias(2026,'por_categoria').generar('busqueda',16,opciones)
            evaluador=EvaluadorSintetico('por_categoria')
            exacto=obtener_algoritmo('enumeracion_uniforme').buscar(catalogo,lote,evaluador,RegistroPresupuesto(16*k**5))
            podado=Backtracking('independiente').buscar(catalogo,lote,evaluador,RegistroPresupuesto(16*k**5))
            self.assertEqual(podado.ganador,exacto.ganador)
            self.assertEqual(podado.precision_busqueda,exacto.precision_busqueda)
            self.assertGreater(podado.detalle['ramas_podadas'],0)

    def test_muestreo_rechaza_presupuesto_sin_candidato_completo(self):
        registro = RegistroPresupuesto(15)
        with self.assertRaises(PresupuestoInsuficienteError):
            obtener_algoritmo("muestreo_aleatorio").buscar(self.catalogo, self.lote, self.evaluador, registro)
        self.assertEqual(registro.consultas_nuevas, 0)

    def test_poda_generica_parcial_conserva_mejor_y_declara_limite(self):
        registro = RegistroPresupuesto(35)
        resultado = Backtracking('generica', registrar_podas=True, permitir_incompleta=True).buscar(self.catalogo,self.lote,self.evaluador,registro)
        self.assertFalse(resultado.completa)
        self.assertEqual(resultado.consultas_nuevas,32)
        self.assertEqual(resultado.detalle['hojas_evaluadas'],2)
        self.assertEqual(resultado.detalle['eventos'][-1]['tipo'],'limite')
        precisiones = [(sum(self.evaluador.acierta(self.catalogo.configuracion(i),q) for q in self.lote)/len(self.lote), i) for i in range(2)]
        ganador = min(precisiones,key=lambda x:(-x[0],x[1]))
        self.assertEqual(resultado.ganador.indice,ganador[1])
        self.assertEqual(resultado.precision_busqueda,ganador[0])

    def test_eventos_de_poda_reproducen_decisiones_y_cobertura(self):
        resultado=Backtracking(registrar_podas=True).buscar(self.catalogo,self.lote,self.evaluador,RegistroPresupuesto(10000))
        mejor=-1
        hojas=0
        consultas=0
        for evento in resultado.detalle['eventos']:
            self.assertGreaterEqual(evento['consultas'],consultas)
            consultas=evento['consultas']
            self.assertEqual(evento['mejor'],mejor)
            if evento['tipo']=='poda':
                self.assertLessEqual(evento['cota'],mejor)
                hojas+=evento['hojas']
            elif evento['tipo']=='evaluacion':
                mejor=max(mejor,evento['precision'])
                hojas+=1
            else:
                self.assertGreater(evento['cota'],mejor)
        self.assertEqual(hojas,self.catalogo.total_configuraciones)
        self.assertEqual(mejor,resultado.precision_busqueda)


if __name__ == "__main__":
    unittest.main()
