"""Datos del mapa interactivo de Traza. El registro observa consultas sin cambiar la búsqueda."""
from .algoritmos import obtener_algoritmo
from .catalogo import NOMBRES_CATEGORIAS, construir_catalogo
from .evaluador import EvaluadorSintetico
from .instancias import GeneradorInstancias
from .llm import PLANTILLAS, PREGUNTAS_DEMO, construir_prompt
from .presupuesto import RegistroPresupuesto


class RegistroMapa(RegistroPresupuesto):
    """Agrupa las consultas consecutivas a una configuración en un paso visual."""

    def __init__(self, presupuesto):
        super().__init__(presupuesto)
        self.pasos = []

    def evaluar(self, configuracion, instancia, evaluador):
        anteriores = self.consultas_nuevas
        acierto = super().evaluar(configuracion, instancia, evaluador)
        if not self.pasos or self.pasos[-1]["indice"] != configuracion.indice:
            self.pasos.append({"indice": configuracion.indice, "nuevas": 0, "cache": 0})
        campo = "nuevas" if self.consultas_nuevas > anteriores else "cache"
        self.pasos[-1][campo] += 1
        return acierto


def datos_mapa():
    semilla = 2026
    opciones = (2,) * len(NOMBRES_CATEGORIAS)
    catalogo = construir_catalogo(opciones)
    lote = GeneradorInstancias(semilla, "independiente").generar("busqueda", 16, opciones)
    evaluador = EvaluadorSintetico("independiente")
    presupuestos = {
        "successive_halving": 96, "reparto_uniforme_limitado": 96,
        "enumeracion_uniforme": 512, "busqueda_coordenadas": 512,
        "backtracking_cota_independiente": 512, "backtracking_cota_generica": 512,
    }
    trazas = {}
    for metodo, presupuesto in presupuestos.items():
        registro = RegistroMapa(presupuesto)
        resultado = obtener_algoritmo(metodo).buscar(
            catalogo, lote, evaluador, registro, escenario="mapa", semilla=semilla
        )
        trazas[metodo] = {"presupuesto": presupuesto, "pasos": registro.pasos,
                          "ganador": resultado.ganador.indice,
                          "rondas": resultado.detalle.get("rondas", [])}
    return {
        "semilla": semilla, "instancias": len(lote), "categorias": NOMBRES_CATEGORIAS,
        "preguntas": [p.pregunta for p in PREGUNTAS_DEMO], "opciones": PLANTILLAS, "trazas": trazas,
        "prompts": [construir_prompt(c, PREGUNTAS_DEMO[0].pregunta) for c in catalogo.configuraciones],
    }

