"""Experimento reproducible: catálogo implícito de 32 a 3.200.000 configuraciones.

Ejecutar: python ejecutar_escala.py. No envía consultas a un LLM.
"""
from pathlib import Path
import csv
import json
import sys
import time
from collections import Counter


RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))
from prompt_opt.algoritmos import obtener_algoritmo
from prompt_opt.algoritmos.backtracking import Backtracking
from prompt_opt.catalogo import construir_catalogo, NOMBRES_CATEGORIAS
from prompt_opt.evaluador import EvaluadorSintetico
from prompt_opt.instancias import GeneradorInstancias
from prompt_opt.presupuesto import RegistroPresupuesto
from prompt_opt.cache_compacta import CacheCompacta
COMPLETO = "--completo" in sys.argv
WORKER = next((int(a.split("=")[1]) for a in sys.argv if a.startswith("--semilla-k20=")), None)

METODOS = {
    "enumeracion_uniforme": "Enumeración",
    "backtracking_cota_independiente": "Poda independiente",
    "backtracking_cota_generica": "Poda genérica",
    "successive_halving": "Successive Halving",
    "busqueda_coordenadas": "Coordenadas",
    "reparto_uniforme_limitado": "Reparto uniforme",
    "muestreo_aleatorio": "Muestreo aleatorio",
}
DENSOS = {"enumeracion_uniforme", "successive_halving", "reparto_uniforme_limitado"}


SOLO_METODO = next((a.split("=")[1] for a in sys.argv if a.startswith("--metodo=")), None)

def intervalos(indices):
    """Intervalos inclusivos disjuntos de hojas realmente consultadas."""
    salida = []
    for indice in sorted(set(indices)):
        if salida and indice == salida[-1][1] + 1:
            salida[-1][1] = indice
        else:
            salida.append([indice, indice])
    return salida


def unir_intervalos(rangos):
    salida = []
    for a, b in sorted(rangos):
        if salida and a <= salida[-1][1] + 1:
            salida[-1][1] = max(salida[-1][1], b)
        else:
            salida.append([a, b])
    return salida


class RegistroRecorrido(RegistroPresupuesto):
    def __init__(self, presupuesto):
        super().__init__(presupuesto)
        self.eventos = []
        self.grupos = 0
        self.ultimo = None

    def evaluar(self, configuracion, instancia, evaluador):
        nuevas = self.consultas_nuevas
        valor = super().evaluar(configuracion, instancia, evaluador)
        if self.ultimo != configuracion.indice:
            self.grupos += 1
            self.ultimo = configuracion.indice
            if self.grupos <= 5000:
                self.eventos.append(dict(tipo="consulta", prefijo=configuracion.opciones,
                    nuevas=0, cache=0, aciertos=0, muestra=0))
        if self.grupos <= 5000:
            e = self.eventos[-1]
            e["nuevas" if nuevas < self.consultas_nuevas else "cache"] += 1
            e["aciertos"] += int(valor)
            e["muestra"] += 1
            e["consultas"] = self.consultas_nuevas
        return valor


def ejecutar():
    if SOLO_METODO and SOLO_METODO not in METODOS:
        raise ValueError("El método solicitado no existe en el experimento de escala")
    datos = {"modo_completo": COMPLETO, "categorias": NOMBRES_CATEGORIAS, "familia": "por_categoria", "metodos": METODOS,
             "semillas": [2026, 2027, 2028, 2029, 2030], "m": 16, "h": 64, "escenarios": []}
    filas = []
    evaluador = EvaluadorSintetico("por_categoria")
    for k in ((20,) if WORKER else (2, 4, 6, 8, 12, 20)):
        inicio = time.perf_counter()
        catalogo = construir_catalogo((k,) * 5, implicito=True)
        construccion = time.perf_counter() - inicio
        n = catalogo.total_configuraciones
        escenario = {"k": k, "n": n, "construccion_segundos": construccion,
                     "resultados": [], "trazas": {}, "omitidos": [], "instancias_2026": [], "optimos_2026": []}
        for semilla in ([WORKER] if WORKER else datos["semillas"]):
            generador = GeneradorInstancias(semilla, "por_categoria")
            lote = generador.generar("busqueda", datos["m"], (k,) * 5)
            reservado = generador.generar("reservado", datos["h"], (k,) * 5)
            # Oráculo analítico SOLO de esta familia: la opción más frecuente de cada categoría activa.
            cuentas = [Counter(i.objetivos[pos] for i in lote if i.indice % 5 == pos) for pos in range(5)]
            maximos = [max(c.values()) for c in cuentas]
            optimo = sum(maximos) / len(lote)
            if semilla == 2026:
                escenario["instancias_2026"] = [{"id": i.indice, "categoria": i.indice % 5, "objetivos": i.objetivos} for i in lote]
                from itertools import product
                ganadoras = [sorted(v for v,c in cuentas[pos].items() if c == maximos[pos]) for pos in range(5)]
                escenario["optimos_2026"] = [{"indice": sum(v * k**(4-pos) for pos,v in enumerate(tupla)), "aciertos": sum(maximos)} for tupla in product(*ganadoras)]
            for metodo in METODOS:
                if SOLO_METODO and metodo != SOLO_METODO: continue
                if not COMPLETO and k > 8 and metodo in DENSOS:
                    if semilla == datos["semillas"][0]:
                        escenario["omitidos"].append(metodo)
                    continue
                presupuesto = n * len(lote)
                if not COMPLETO and metodo in ("successive_halving", "reparto_uniforme_limitado"):
                    presupuesto = 3 * n
                if not COMPLETO and metodo == "muestreo_aleatorio":
                    presupuesto = min(4096, n * len(lote))
                if not COMPLETO and metodo == "backtracking_cota_generica" and k > 8:
                    presupuesto = 4096
                algoritmo = (Backtracking("independiente" if metodo.endswith("independiente") else "generica",
                                          registrar_podas=semilla == 2026, permitir_incompleta=not COMPLETO and k > 8)
                             if metodo.startswith("backtracking") else obtener_algoritmo(metodo))
                registro = RegistroRecorrido(presupuesto) if semilla == 2026 else RegistroPresupuesto(presupuesto)
                registro.cache = CacheCompacta(n)
                checkpoint = RAIZ / "resultados" / "completo" / f"k{k}_{semilla}_{metodo}.json"
                if COMPLETO and checkpoint.exists():
                    previo = json.loads(checkpoint.read_text(encoding="utf-8"))
                    filas.append(previo["fila"]); escenario["resultados"].append(previo["fila"])
                    if semilla == 2026: escenario["trazas"][metodo] = previo["traza"]
                    continue
                print(f"Iniciando K={k} semilla={semilla} {metodo} B={presupuesto}", flush=True)
                resultado = algoritmo.buscar(catalogo, lote, evaluador, registro,
                                             escenario=f"escala_k{k}", semilla=semilla)
                ganador = resultado.ganador
                precision = sum(evaluador.acierta(ganador, i) for i in lote) / len(lote)
                if metodo in ("enumeracion_uniforme", "backtracking_cota_independiente", "backtracking_cota_generica") and resultado.completa:
                    assert precision == optimo, (k, semilla, metodo)
                visitadas = intervalos(i for i,v in enumerate(registro.cache.visitadas) if v)
                fila = {"k": k, "n": n, "semilla": semilla, "algoritmo": metodo,
                        "presupuesto": presupuesto, "consultas": resultado.consultas_nuevas,
                        "cache": resultado.consultas_reutilizadas, "segundos": resultado.tiempo_segundos,
                        "hojas": sum(b - a + 1 for a, b in visitadas), "ganador": ganador.indice,
                        "precision": precision, "aciertos_busqueda": round(precision * len(lote)), "optimo": optimo, "brecha": optimo - precision,
                        "es_optimo": precision == optimo,
                        "precision_reservada": sum(evaluador.acierta(ganador, i) for i in reservado) / len(reservado),
                        "consultas_reservadas": len(reservado), "completa": resultado.completa,
                        "ramas_podadas": resultado.detalle.get("ramas_podadas", 0),
                        "nodos_visitados": resultado.detalle.get("nodos_visitados", 0),
                        "operaciones_cota": resultado.detalle.get("operaciones_cota", 0)}
                filas.append(fila)
                escenario["resultados"].append(fila)
                if semilla == datos["semillas"][0]:
                    escenario["trazas"][metodo] = {
                        "visitadas": visitadas, "podadas": unir_intervalos(
                            (
                            (sum(v * k**(4-pos) for pos,v in enumerate(prefijo)),
                             sum(v * k**(4-pos) for pos,v in enumerate(prefijo)) + k**(5-len(prefijo))-1)
                            for prefijo in resultado.detalle.get("prefijos_podados", []))),
                        "ganador": ganador.indice,
                        "eventos": resultado.detalle.get("eventos", registro.eventos),
                        "total_eventos": resultado.detalle.get("total_eventos", registro.grupos),
                        "rondas": [{key:val for key,val in r.items() if key != "sobrevivientes_indices"} for r in resultado.detalle.get("rondas", [])],
                        "pasadas": resultado.detalle.get("pasadas", []),
                    }
                if COMPLETO:
                    checkpoint.parent.mkdir(exist_ok=True)
                    checkpoint.write_text(json.dumps({"fila": fila, "traza": escenario["trazas"].get(metodo)}, ensure_ascii=False), encoding="utf-8")
                print(f"Terminado: {metodo}, {fila['consultas']} consultas, {fila['hojas']} hojas, completa={fila['completa']}", flush=True)
        datos["escenarios"].append(escenario)
        print(f"K={k}: {n:,} configuraciones, {len(escenario['resultados'])} corridas", flush=True)
    if WORKER:
        print(f"Semilla {WORKER} completada en checkpoints", flush=True)
        return
    salida = RAIZ / "resultados"
    salida.mkdir(exist_ok=True)
    nombre_salida = "escala" if COMPLETO else "escala_acotada"
    if SOLO_METODO:
        nombre_salida += "_" + SOLO_METODO
    (salida / f"{nombre_salida}.json").write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    with (salida / f"{nombre_salida}.csv").open("w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=list(filas[0]))
        escritor.writeheader()
        escritor.writerows(filas)
    print(f"{len(filas)} corridas guardadas; validación reservada y auditoría fuera del tiempo de búsqueda.")


if __name__ == "__main__":
    ejecutar()
