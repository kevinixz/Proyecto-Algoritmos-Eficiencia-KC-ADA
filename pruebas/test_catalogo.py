"""Pruebas del catálogo de categorías y configuraciones.

Verifican el requisito BI-02:
- N coincide con el producto de opciones.
- No hay configuraciones duplicadas.
- Se permiten cantidades distintas de opciones entre categorías.
- Una categoría vacía se rechaza con error claro.
"""

import contexto
contexto.agregar_ruta_fuente()

import unittest

from prompt_opt.catalogo import NOMBRES_CATEGORIAS, construir_catalogo


class PruebasCatalogo(unittest.TestCase):
    def test_total_configuraciones_coincide_con_producto(self):
        """Con cinco categorías y dos opciones, N debe ser 32."""
        catalogo = construir_catalogo((2, 2, 2, 2, 2))
        self.assertEqual(len(catalogo.categorias), 5)
        self.assertEqual(catalogo.total_configuraciones, 32)

    def test_permite_opciones_distintas_entre_categorias(self):
        """Cantidades desiguales generan N como producto, no como suma."""
        catalogo = construir_catalogo((3, 2, 2, 2, 2))
        self.assertEqual(catalogo.total_configuraciones, 3 * 2 * 2 * 2 * 2)
        self.assertEqual(catalogo.opciones_por_categoria, (3, 2, 2, 2, 2))

    def test_configuraciones_son_unicas(self):
        """El producto cartesiano no debe generar tuplas repetidas."""
        catalogo = construir_catalogo((2, 3, 2, 2, 4))
        vistas = {configuracion.opciones for configuracion in catalogo.configuraciones}
        self.assertEqual(len(vistas), catalogo.total_configuraciones)

    def test_orden_es_lexicografico(self):
        """La primera configuración debe ser todo ceros y la última el máximo."""
        catalogo = construir_catalogo((2, 2, 2, 2, 2))
        self.assertEqual(catalogo.configuraciones[0].opciones, (0, 0, 0, 0, 0))
        self.assertEqual(catalogo.configuraciones[-1].opciones, (1, 1, 1, 1, 1))

    def test_categoria_vacia_genera_error(self):
        """Una categoría sin opciones invalida el espacio de búsqueda."""
        with self.assertRaisesRegex(ValueError, "al menos una opción"):
            construir_catalogo((2, 0, 2, 2, 2))

    def test_numero_incorrecto_de_categorias_genera_error(self):
        """La versión base usa exactamente cinco categorías."""
        with self.assertRaisesRegex(ValueError, "cinco categorías"):
            construir_catalogo((2, 2, 2))

    def test_nombres_categorias_estan_completos(self):
        """El proyecto requiere las cinco categorías del documento original."""
        self.assertEqual(
            NOMBRES_CATEGORIAS,
            ("Rol", "Estrategia", "Formato", "Verificación", "Recordatorio"),
        )


if __name__ == "__main__":
    unittest.main()
