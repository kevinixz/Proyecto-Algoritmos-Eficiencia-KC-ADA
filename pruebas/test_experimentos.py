"""Pruebas de la configuración del experimento.

Verifican parte de los requisitos EXp-01 y EXp-02:
- El experimento define cinco tamaños crecientes.
- Usa treinta semillas en los métodos principales.
- Define la comparación de presupuesto con igual presupuesto efectivo.
- La tabla de resultados incluye las métricas necesarias.
"""

import contexto
contexto.agregar_ruta_fuente()

import json
import unittest

from prompt_opt.experimentos import (
    CAMPOS_CALENDARIO,
    CAMPOS_EXPERIMENTO,
    CAMPOS_RESUMEN,
    _cargar_configuracion,
    _filas_calendario,
    _n_para_k,
    _resumir,
)
from prompt_opt.modelos import ResultadoAlgoritmo
from pruebas.contexto import CARPETA_RAIZ


RUTA_EXPERIMENTO = CARPETA_RAIZ / "configuracion" / "experimento_crecimiento.json"


class PruebasExperimento(unittest.TestCase):
    def setUp(self):
        with RUTA_EXPERIMENTO.open("r", encoding="utf-8") as archivo:
            self.datos = json.load(archivo)

    def test_experimento_tiene_cinco_tamanos(self):
        """El requisito mínimo de tamaños crecientes es cinco."""
        self.assertEqual(self.datos["opciones_por_categoria"], [2, 3, 4, 5, 6])

    def test_experimento_usa_treinta_semillas_principales(self):
        """Los métodos principales deben compararse con treinta semillas."""
        self.assertEqual(len(self.datos["semillas"]), 30)
        self.assertEqual(self.datos["semillas"][0], 1)
        self.assertEqual(self.datos["semillas"][-1], 30)

    def test_comparacion_presupuesto_usa_igual_presupuesto(self):
        """Uniforme y adaptativo deben recibir el mismo presupuesto efectivo."""
        comparacion = self.datos["comparacion_presupuesto"]
        self.assertEqual(comparacion["presupuesto_busqueda"], 96)
        self.assertEqual(comparacion["algoritmo_uniforme"], "reparto_uniforme_limitado")
        self.assertEqual(comparacion["algoritmo_adaptativo"], "successive_halving")

    def test_campos_requeridos_estan_definidos(self):
        """La tabla cruda y el resumen deben conservar las métricas del protocolo."""
        for campo in (
            "tiempo_segundos",
            "consultas_nuevas",
            "precision_busqueda",
            "precision_reservada",
            "es_optimo",
            "ramas_podadas",
            "rondas_ejecutadas",
            "iteraciones_coordenadas",
        ):
            self.assertIn(campo, CAMPOS_EXPERIMENTO)
        for campo in (
            "mediana_tiempo_segundos",
            "mediana_consultas_nuevas",
            "tasa_optimo",
        ):
            self.assertIn(campo, CAMPOS_RESUMEN)

    def test_cargar_configuracion_valida_archivo(self):
        """El cargador debe leer el archivo real del experimento."""
        datos = _cargar_configuracion(RUTA_EXPERIMENTO)
        self.assertEqual(datos["nombre"], "crecimiento_base")
        self.assertEqual(datos["categorias"], 5)
        self.assertEqual(datos["instancias_busqueda"], 8)
        self.assertEqual(datos["instancias_reservadas"], 16)

    def test_resumen_incluye_dispersion_y_diferencia(self):
        """El resumen debe declarar cuartiles, extremos y diferencia al óptimo."""
        for campo in (
            "minimo_tiempo_segundos",
            "percentil25_tiempo_segundos",
            "percentil75_tiempo_segundos",
            "maximo_tiempo_segundos",
            "minimo_precision_busqueda",
            "percentil25_precision_busqueda",
            "percentil75_precision_busqueda",
            "maximo_precision_busqueda",
            "mediana_diferencia_optimo",
        ):
            self.assertIn(campo, CAMPOS_RESUMEN)

    def test_tabla_cruda_incluye_precision_optima_y_diferencia(self):
        """Cada corrida debe compararse contra el óptimo exacto de su semilla."""
        self.assertIn("precision_optimo", CAMPOS_EXPERIMENTO)
        self.assertIn("diferencia_optimo", CAMPOS_EXPERIMENTO)


class PruebasAgregacion(unittest.TestCase):
    """Verifican la tarea MJ-11 con datos sintéticos conocidos."""

    def _fila(
        self,
        tiempo: float,
        precision: float,
        reservada: float,
        diferencia: float,
        optimo: str,
    ) -> dict[str, object]:
        return {
            "experimento": "prueba",
            "algoritmo": "metodo",
            "k_opciones": 2,
            "total_configuraciones": 32,
            "tiempo_segundos": f"{tiempo:.9f}",
            "consultas_nuevas": 10,
            "precision_busqueda": f"{precision:.6f}",
            "precision_reservada": f"{reservada:.6f}",
            "diferencia_optimo": f"{diferencia:.6f}",
            "es_optimo": optimo,
        }

    def test_agregacion_calcula_mediana_y_cuartiles(self):
        """Con 1, 2, 3 y 4 la mediana es 2.5 y los cuartiles 1.75 y 3.25."""
        filas = [
            self._fila(1.0, 0.1, 0.0, 0.3, "no"),
            self._fila(2.0, 0.2, 0.0, 0.2, "no"),
            self._fila(3.0, 0.3, 0.0, 0.1, "si"),
            self._fila(4.0, 0.4, 0.0, 0.0, "si"),
        ]
        resumen = _resumir(filas)
        self.assertEqual(len(resumen), 1)
        fila = resumen[0]
        self.assertEqual(fila["semillas"], 4)
        self.assertEqual(fila["minimo_tiempo_segundos"], "1.000000000")
        self.assertEqual(fila["percentil25_tiempo_segundos"], "1.750000000")
        self.assertEqual(fila["mediana_tiempo_segundos"], "2.500000000")
        self.assertEqual(fila["percentil75_tiempo_segundos"], "3.250000000")
        self.assertEqual(fila["maximo_tiempo_segundos"], "4.000000000")
        self.assertEqual(fila["minimo_precision_busqueda"], "0.100000")
        self.assertEqual(fila["percentil25_precision_busqueda"], "0.175000")
        self.assertEqual(fila["mediana_precision_busqueda"], "0.250000")
        self.assertEqual(fila["percentil75_precision_busqueda"], "0.325000")
        self.assertEqual(fila["maximo_precision_busqueda"], "0.400000")
        self.assertEqual(fila["mediana_diferencia_optimo"], "0.150000")
        self.assertEqual(fila["tasa_optimo"], "0.500000")

    def test_agregacion_separa_por_algoritmo_y_tamano(self):
        """Grupos distintos no deben mezclar sus observaciones."""
        filas = [
            self._fila(1.0, 0.1, 0.0, 0.0, "si"),
            self._fila(1.0, 0.1, 0.0, 0.0, "si"),
        ]
        otra = dict(filas[0])
        otra["algoritmo"] = "otro"
        otra["k_opciones"] = 3
        otra["total_configuraciones"] = 243
        filas.append(otra)
        resumen = _resumir(filas)
        self.assertEqual(len(resumen), 2)
        self.assertEqual({fila["algoritmo"] for fila in resumen}, {"metodo", "otro"})

    def test_calendario_exporta_rondas_y_sobrevivientes(self):
        """El detalle de Successive Halving se convierte en filas auditables."""
        resultado = ResultadoAlgoritmo(
            escenario="prueba",
            familia="independiente",
            algoritmo="successive_halving",
            semilla=7,
            total_configuraciones=32,
            instancias_busqueda=8,
            presupuesto_busqueda=96,
            ganador=None,
            precision_busqueda=0.0,
            consultas_nuevas=96,
            consultas_reutilizadas=0,
            tiempo_segundos=0.0,
            completa=True,
            detalle={
                "rondas": [
                    {
                        "ronda": 1,
                        "candidatos_evaluados": 32,
                        "instancias_nuevas": 1,
                        "consultas_nuevas": 32,
                        "sobrevivientes": 16,
                        "sobrevivientes_indices": [0, 2, 4],
                    }
                ]
            },
        )
        filas = _filas_calendario(resultado, "crecimiento_base", 7, 2, 5)
        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0]["semilla"], 7)
        self.assertEqual(filas[0]["categorias"], 5)
        self.assertEqual(filas[0]["sobrevivientes_indices"], "0;2;4")
        self.assertIn("ronda", CAMPOS_CALENDARIO)

    def test_calendario_vacio_para_algoritmos_sin_rondas(self):
        """Un algoritmo sin calendario no debe inventar filas."""
        resultado = ResultadoAlgoritmo(
            escenario="prueba",
            familia="independiente",
            algoritmo="enumeracion_uniforme",
            semilla=1,
            total_configuraciones=32,
            instancias_busqueda=8,
            presupuesto_busqueda=256,
            ganador=None,
            precision_busqueda=0.0,
            consultas_nuevas=256,
            consultas_reutilizadas=0,
            tiempo_segundos=0.0,
            completa=True,
            detalle={"politica": "uniforme"},
        )
        self.assertEqual(_filas_calendario(resultado, "crecimiento_base", 1, 2, 5), [])

    def test_n_para_k_lee_la_tabla_resumida(self):
        """N se obtiene de los datos y no de una potencia fija en el código."""
        resumen = [{"k_opciones": 4, "total_configuraciones": 1024}]
        self.assertEqual(_n_para_k(resumen, 4), 1024)
        with self.assertRaisesRegex(RuntimeError, "K=9"):
            _n_para_k(resumen, 9)


if __name__ == "__main__":
    unittest.main()
