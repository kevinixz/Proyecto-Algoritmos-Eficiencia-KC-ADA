import math
import unittest
import contexto

contexto.agregar_ruta_fuente()
from prompt_opt.algoritmos import obtener_algoritmo
from prompt_opt.catalogo import construir_catalogo
from prompt_opt.evaluador import EvaluadorSintetico
from prompt_opt.instancias import GeneradorInstancias
from prompt_opt.presupuesto import RegistroPresupuesto, PresupuestoInsuficienteError


class UcbFinito(unittest.TestCase):
    def test_secuencia_contra_maximo_directo_en_cada_paso(self):
        bases = (2, 1, 3, 1, 1)
        catalogo = construir_catalogo(bases)
        for familia in ("por_categoria", "independiente"):
            lote = GeneradorInstancias(17, familia).generar("busqueda", 8, bases)
            evaluador = EvaluadorSintetico(familia)
            for B in (6, 7, 21, 47, 48, 100):
                registro = RegistroPresupuesto(B)
                r = obtener_algoritmo("ucb1").buscar(catalogo, lote, evaluador, registro)
                n = [0]*6
                a = [0]*6
                esperado = []
                for t in range(1, min(B, 48)+1):
                    if t <= 6:
                        i = t-1
                    else:
                        i = max((j for j in range(6) if n[j]<8),
                                key=lambda j: a[j]/n[j]+math.sqrt(2*math.log(t)/n[j]))
                    esperado.append(("busqueda", n[i], i))
                    a[i] += evaluador.acierta(catalogo.configuracion(i), lote[n[i]])
                    n[i] += 1
                self.assertEqual(list(registro.cache), esperado)
                self.assertEqual(r.ganador.indice, max(range(6), key=lambda j:a[j]/n[j]))
                self.assertEqual(r.consultas_nuevas, min(B,48))

    def test_presupuesto_inicial_insuficiente(self):
        bases = (2,1,1,1,1)
        lote = GeneradorInstancias(2,"independiente").generar("busqueda",1,bases)
        registro = RegistroPresupuesto(1)
        with self.assertRaises(PresupuestoInsuficienteError):
            obtener_algoritmo("ucb1").buscar(construir_catalogo(bases), lote,
                                             EvaluadorSintetico("independiente"), registro)
        self.assertEqual(registro.consultas_nuevas,0)
