"""Pruebas del cálculo compartido del índice lexicográfico.

Verifican las tareas MJ-05 y MJ-07:
- Existe una sola implementación del índice para ambos algoritmos.
- Los pesos de bloque se precomputan y el índice coincide con el catálogo.
- Las opciones fuera de rango y las longitudes incorrectas se rechazan.
"""

import contexto
contexto.agregar_ruta_fuente()

import unittest

from prompt_opt.algoritmos import busqueda_coordenadas
from prompt_opt.algoritmos.backtracking import mejor_indice_para_prefijo
from prompt_opt.catalogo import construir_catalogo
from prompt_opt.indices import indice_lexicografico, pesos_lexicograficos


class PruebasIndices(unittest.TestCase):
    def test_pesos_de_bloque(self):
        """Para opciones 2, 3 y 4 los pesos son 12, 4 y 1."""
        self.assertEqual(pesos_lexicograficos((2, 3, 4)), (12, 4, 1))

    def test_indice_con_pesos_precomputados(self):
        """El índice de (1, 2, 3) es 1*12 + 2*4 + 3 = 23."""
        self.assertEqual(indice_lexicografico((2, 3, 4), (1, 2, 3)), 23)
        pesos = pesos_lexicograficos((2, 3, 4))
        self.assertEqual(indice_lexicografico((2, 3, 4), (1, 2, 3), pesos), 23)

    def test_indice_coincide_con_el_catalogo(self):
        """Cada configuración generada debe recuperar su propio índice."""
        catalogo = construir_catalogo((2, 3, 2, 2, 2))
        pesos = pesos_lexicograficos(catalogo.opciones_por_categoria)
        for configuracion in catalogo.configuraciones:
            indice = indice_lexicografico(
                catalogo.opciones_por_categoria, configuracion.opciones, pesos
            )
            self.assertEqual(indice, configuracion.indice)

    def test_wrapper_de_backtracking_usa_la_utilidad_comun(self):
        """El nombre público de Backtracking conserva el resultado esperado."""
        catalogo = construir_catalogo((2, 2, 2, 2, 2))
        self.assertEqual(mejor_indice_para_prefijo(catalogo, (1, 0, 0, 0, 0)), 16)
        self.assertEqual(
            mejor_indice_para_prefijo(catalogo, (1, 1, 1, 1, 1)),
            indice_lexicografico(catalogo.opciones_por_categoria, (1, 1, 1, 1, 1)),
        )

    def test_busqueda_por_coordenadas_no_duplica_el_calculo(self):
        """El módulo de coordenadas ya no debe conservar una copia privada."""
        self.assertFalse(hasattr(busqueda_coordenadas, "_indice_lexicografico"))

    def test_opcion_fuera_de_rango_genera_error(self):
        """Una opción inválida no puede producir un índice silencioso."""
        with self.assertRaisesRegex(ValueError, "fuera de rango"):
            indice_lexicografico((2, 2), (0, 2))

    def test_longitud_incorrecta_genera_error(self):
        """La configuración debe tener una opción por categoría."""
        with self.assertRaisesRegex(ValueError, "una opción por categoría"):
            indice_lexicografico((2, 2), (0,))

    def test_categoria_sin_opciones_genera_error(self):
        """Una categoría vacía no describe un catálogo válido."""
        with self.assertRaisesRegex(ValueError, "al menos una opción"):
            pesos_lexicograficos((2, 0))


if __name__ == "__main__":
    unittest.main()
