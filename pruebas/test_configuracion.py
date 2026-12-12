"""Pruebas de carga y validación del escenario.

Verifican el requisito BI-01 y la guía de modificaciones:
- El escenario base carga correctamente.
- Los campos inválidos generan mensajes comprensibles.
- Cambiar opciones, semilla o presupuesto queda centralizado en un archivo.
"""

import contexto
contexto.agregar_ruta_fuente()

import copy
import json
import tempfile
import unittest
from pathlib import Path

from prompt_opt.configuracion import (
    cargar_escenario,
    escenario_desde_diccionario,
)
from contexto import CARPETA_RAIZ


ESCENARIO_BASE = {
    "nombre": "prueba",
    "semilla": 2026,
    "familia": "independiente",
    "opciones_por_categoria": [2, 2, 2, 2, 2],
    "instancias_busqueda": 16,
    "instancias_reservadas": 16,
    "presupuesto_busqueda": 512,
    "algoritmo": "enumeracion_uniforme",
}


class PruebasEscenario(unittest.TestCase):
    def test_escenario_valido(self):
        """Un escenario completo se convierte en un objeto validado."""
        escenario = escenario_desde_diccionario(copy.deepcopy(ESCENARIO_BASE))
        self.assertEqual(escenario.nombre, "prueba")
        self.assertEqual(escenario.opciones_por_categoria, (2, 2, 2, 2, 2))

    def test_campo_faltante_genera_error_claro(self):
        """Si falta presupuesto, el mensaje debe mencionar el campo exacto."""
        datos = copy.deepcopy(ESCENARIO_BASE)
        del datos["presupuesto_busqueda"]
        with self.assertRaisesRegex(ValueError, "presupuesto_busqueda"):
            escenario_desde_diccionario(datos)

    def test_opcion_cero_genera_error(self):
        """Una categoría sin opciones invalida el catálogo futuro."""
        datos = copy.deepcopy(ESCENARIO_BASE)
        datos["opciones_por_categoria"] = [2, 2, 0, 2, 2]
        with self.assertRaisesRegex(ValueError, "mayor que cero"):
            escenario_desde_diccionario(datos)

    def test_presupuesto_negativo_genera_error(self):
        """El presupuesto no puede ser negativo."""
        datos = copy.deepcopy(ESCENARIO_BASE)
        datos["presupuesto_busqueda"] = -1
        with self.assertRaisesRegex(ValueError, "presupuesto_busqueda"):
            escenario_desde_diccionario(datos)

    def test_familia_no_implementada_genera_error(self):
        """No se permite usar una familia sin generador y evaluador."""
        datos = copy.deepcopy(ESCENARIO_BASE)
        datos["familia"] = "interacciones"
        with self.assertRaisesRegex(ValueError, "no está implementada"):
            escenario_desde_diccionario(datos)

    def test_algoritmo_no_implementado_genera_error(self):
        """El escenario no puede solicitar un algoritmo inexistente."""
        datos = copy.deepcopy(ESCENARIO_BASE)
        datos["algoritmo"] = "backtracking"
        with self.assertRaisesRegex(ValueError, "no está implementado"):
            escenario_desde_diccionario(datos)

    def test_escenario_humo_existe_y_carga(self):
        """El escenario base debe estar disponible para la corrida de humo."""
        ruta = CARPETA_RAIZ / "configuracion" / "escenario_humo.json"
        escenario = cargar_escenario(ruta)
        self.assertEqual(escenario.nombre, "humo_base")
        self.assertEqual(escenario.instancias_busqueda, 16)
        self.assertEqual(escenario.presupuesto_busqueda, 512)

    def test_archivo_con_marca_de_orden_de_bytes_carga(self):
        """Algunos editores de Windows guardan JSON con marca UTF-8."""
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "escenario_con_marca.json"
            contenido = json.dumps(ESCENARIO_BASE, ensure_ascii=False)
            ruta.write_bytes(contenido.encode("utf-8-sig"))
            escenario = cargar_escenario(ruta)
            self.assertEqual(escenario.nombre, "prueba")
            self.assertEqual(escenario.semilla, 2026)


if __name__ == "__main__":
    unittest.main()
