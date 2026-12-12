"""Prueba del ejemplo de la reducción desde Cobertura Máxima.

Verifica el requisito NP-06:
- La construcción con k categorías y m opciones reproduce el valor óptimo de
  la instancia original de Cobertura Máxima.
- Permitir opciones repetidas no mejora ni degrada la unión alcanzable.
- El ejemplo del documento de reducción se valida por enumeración.
"""

import contexto
contexto.agregar_ruta_fuente()

import unittest
from itertools import combinations, product


UNIVERSO = {1, 2, 3, 4}
SUBCONJUNTOS = [
    {1, 2},
    {2, 3},
    {3, 4},
]
K = 2
UMBRAL = 4


def cobertura_configuracion(opciones: tuple[int, ...]) -> int:
    """Calcula cuántos elementos cubre una configuración de la reducción.

    parámetros:
        opciones: Índices de los subconjuntos elegidos, uno por categoría.
    """
    union: set[int] = set()
    for indice in opciones:
        union.update(SUBCONJUNTOS[indice])
    return len(union)


def acierta_elemento(opciones: tuple[int, ...], elemento: int) -> bool:
    """Evalúa la regla compacta de la reducción para un elemento del universo."""
    return any(elemento in SUBCONJUNTOS[indice] for indice in opciones)


class PruebasReduccion(unittest.TestCase):
    def test_ejemplo_alcanza_el_umbral(self):
        """La configuración S1 en categoría 1 y S3 en categoría 2 cubre todo."""
        cobertura = cobertura_configuracion((0, 2))
        self.assertEqual(cobertura, UMBRAL)
        self.assertEqual(SUBCONJUNTOS[0] | SUBCONJUNTOS[2], UNIVERSO)

    def test_enumeracion_de_prompt_encuentra_el_maximo(self):
        """Las nueve configuraciones del ejemplo tienen máximo de cobertura cuatro."""
        coberturas = [
            cobertura_configuracion(opciones)
            for opciones in product(range(len(SUBCONJUNTOS)), repeat=K)
        ]
        self.assertEqual(len(coberturas), 9)
        self.assertEqual(max(coberturas), UMBRAL)
        self.assertEqual(coberturas.count(UMBRAL), 2)

    def test_prompt_coincide_con_cobertura_maxima(self):
        """El máximo de Cobertura Máxima es igual al máximo de Cobertura-Prompt."""
        maximo_cobertura = max(
            len(set().union(*(SUBCONJUNTOS[indice] for indice in combinacion)))
            for combinacion in combinations(range(len(SUBCONJUNTOS)), K)
        )
        maximo_prompt = max(
            cobertura_configuracion(opciones)
            for opciones in product(range(len(SUBCONJUNTOS)), repeat=K)
        )
        self.assertEqual(maximo_cobertura, UMBRAL)
        self.assertEqual(maximo_prompt, maximo_cobertura)

    def test_reduccion_incluye_presupuesto_para_evaluacion_completa(self):
        """Con B=N·M, el máximo exacto del destino conserva el umbral de origen."""
        configuraciones = list(product(range(len(SUBCONJUNTOS)), repeat=K))
        cantidad_instancias = len(UNIVERSO)
        presupuesto = len(configuraciones) * cantidad_instancias

        # El evaluador de la reducción acierta exactamente los elementos de la unión.
        precisiones_destino = []
        for configuracion in configuraciones:
            aciertos = sum(acierta_elemento(configuracion, elemento) for elemento in UNIVERSO)
            self.assertEqual(aciertos, cobertura_configuracion(configuracion))
            precisiones_destino.append(aciertos / cantidad_instancias)

        # La asignación completa usa M consultas por configuración: B=N·M.
        llamadas_necesarias = len(configuraciones) * cantidad_instancias
        self.assertEqual(presupuesto, 36)
        self.assertEqual(llamadas_necesarias, presupuesto)

        maximo_origen = max(
            len(set().union(*(SUBCONJUNTOS[indice] for indice in seleccion)))
            for seleccion in combinations(range(len(SUBCONJUNTOS)), K)
        )
        maximo_destino = max(precisiones_destino)
        for umbral in range(cantidad_instancias + 1):
            self.assertEqual(
                maximo_destino >= umbral / cantidad_instancias,
                maximo_origen >= umbral,
            )

    def test_repeticiones_no_cambian_el_optimo(self):
        """Repetir un subconjunto no cubre elementos adicionales."""
        self.assertEqual(cobertura_configuracion((0, 0)), len(SUBCONJUNTOS[0]))
        self.assertLessEqual(cobertura_configuracion((0, 0)), UMBRAL)


if __name__ == "__main__":
    unittest.main()
