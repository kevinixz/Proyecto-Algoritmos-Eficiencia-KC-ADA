"""Reproduce el caso de §4.2 y la serie de tiempo contra n con catálogo fijo."""
import csv
import json
import platform
import random
import sys
from collections import Counter
from itertools import groupby, product
from pathlib import Path
from statistics import median

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))
from prompt_opt.algoritmos import AlgoritmoGenetico, BusquedaHaz, obtener_algoritmo, SuccessiveHalving
from prompt_opt.catalogo import construir_catalogo
from prompt_opt.evaluador import EvaluadorSintetico
from prompt_opt.graficas import graficar_lineas, graficar_barras
from prompt_opt.instancias import GeneradorInstancias
from prompt_opt.presupuesto import RegistroPresupuesto

OPCIONES = (4, 4, 5, 6, 8)
TAMANOS = (30, 60, 90, 120, 150)
SEMILLAS = range(2026, 2031)
SALIDA = RAIZ / "resultados" / "auditoria_word"
METODOS = {
    "enumeracion_uniforme": "Enumeración",
    "backtracking_cota_generica": "BT genérico",
    "backtracking_cota_independiente": "BT estructural",
    "successive_halving": "Halving",
    "busqueda_coordenadas": "Coordenadas",
    "reparto_uniforme_limitado": "Uniforme",
    "muestreo_aleatorio": "Aleatorio",
    "halving_pareado": "Halving pareado",
    "ucb1": "UCB1",
    "busqueda_haz": "Búsqueda en haz",
    "genetico": "Genético",
}
POBLACION = ("busqueda_haz", "genetico")
PAREADOS = ("reparto_uniforme_limitado", "halving_pareado", "ucb1", *POBLACION)


def referencia(lote, familia):
    """Cuenta frecuencias desde las instancias sin llamar al evaluador de búsqueda."""
    if familia == "independiente":
        frecuencia = Counter(x.objetivos for x in lote)
        return lambda opciones: frecuencia[opciones]
    frecuencias = [Counter() for _ in OPCIONES]
    for x in lote:
        j = x.indice % len(OPCIONES)
        frecuencias[j][x.objetivos[j]] += 1
    return lambda opciones: sum(tabla[o] for tabla, o in zip(frecuencias, opciones))


def ejecutar():
    SALIDA.mkdir(parents=True, exist_ok=True)
    catalogo = construir_catalogo(OPCIONES)
    N = catalogo.total_configuraciones
    filas = []
    asignaciones = []
    evoluciones = []
    for familia in ("por_categoria", "independiente"):
        evaluador = EvaluadorSintetico(familia)
        for semilla in SEMILLAS:
            generador = GeneradorInstancias(semilla, familia)
            reservado = generador.generar("reservado", 150, OPCIONES)
            banco = generador.generar("busqueda", 150, OPCIONES)
            for n in TAMANOS if familia == "por_categoria" else (150,):
                lote = banco[:n]
                puntuar = referencia(lote, familia)
                tuplas = product(*(range(k) for k in OPCIONES))
                ganador_exacto = max(tuplas, key=puntuar)
                optimo = puntuar(ganador_exacto)
                metodos = list(METODOS)
                if n != 150:
                    metodos = [m for m in metodos if m not in ("halving_pareado", *POBLACION)]
                random.Random(semilla + n).shuffle(metodos)
                for nombre in metodos:
                    limitado = nombre in (*PAREADOS, "muestreo_aleatorio")
                    B = N * (8 if limitado else n)
                    algoritmo = (SuccessiveHalving(muestra_inicial=2) if nombre in
                                 ("successive_halving", "halving_pareado") else obtener_algoritmo(nombre))
                    if nombre in POBLACION:
                        algoritmo = (BusquedaHaz if nombre == "busqueda_haz" else AlgoritmoGenetico)(muestra=128)
                    registro = RegistroPresupuesto(B)
                    r = algoritmo.buscar(catalogo, lote, evaluador, registro, "word", semilla)
                    ganador = r.ganador
                    aciertos = puntuar(ganador.opciones)
                    if nombre.startswith("backtracking") or nombre == "enumeracion_uniforme":
                        if ganador.opciones != ganador_exacto or round(r.precision_busqueda*n) != optimo:
                            raise ValueError(f"El método exacto {nombre} discrepa de la referencia")
                    if aciertos != sum(evaluador.acierta(ganador, x) for x in lote):
                        raise ValueError("La referencia y el evaluador discrepan sobre el ganador")
                    if n == 150 and nombre in PAREADOS and r.consultas_nuevas != 30720:
                        raise ValueError("El ensayo pareado exige el mismo gasto efectivo")
                    if nombre in POBLACION:
                        evoluciones.append(dict(familia=familia, semilla=semilla, metodo=nombre,
                                                ganador=ganador.indice, **r.detalle))
                    conteos = [0] * N
                    for conjunto, _, indice in registro.cache:
                        if conjunto != "busqueda":
                            raise ValueError("Instancia ajena a la búsqueda")
                        conteos[indice] += 1
                    if sum(conteos) != r.consultas_nuevas or max(conteos) > n or sum(conteos) > B:
                        raise ValueError("Asignación incompatible con la contabilidad")
                    asignaciones.append(dict(familia=familia, n=n, semilla=semilla, metodo=nombre,
                        tramos=[[valor, sum(1 for _ in grupo)] for valor, grupo in groupby(conteos)]))
                    filas.append(dict(familia=familia, N=N, n=n, semilla=semilla, metodo=nombre, B=B,
                        consultas=r.consultas_nuevas, reutilizadas=r.consultas_reutilizadas,
                        hojas=sum(x > 0 for x in conteos), nodos=r.detalle.get("nodos_visitados",""),
                        comparaciones_cota=r.detalle.get("operaciones_cota",""),
                        iteraciones=r.detalle.get("iteraciones_coordenadas",""),
                        rondas=r.detalle.get("rondas_ejecutadas",""), ganador=ganador.indice,
                        aciertos=aciertos, optimo=optimo, aciertos_reservados=sum(
                            evaluador.acierta(ganador,x) for x in reservado), H=len(reservado),
                        completa=r.completa, segundos=r.tiempo_segundos))
    with (SALIDA / "corridas.csv").open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, filas[0])
        escritor.writeheader()
        escritor.writerows(filas)
    (SALIDA / "asignaciones.json").write_text(json.dumps(asignaciones, separators=(",",":")), encoding="utf-8")
    (SALIDA / "evoluciones.json").write_text(json.dumps(evoluciones, separators=(",",":")), encoding="utf-8")
    (SALIDA / "entorno.txt").write_text(f"{platform.platform()}\n{sys.version}\n",encoding="utf-8")
    figuras(filas)
    escribir_cuadro(filas)
    print(f"{len(filas)} corridas verificadas en {SALIDA}")


def figuras(filas):
    principal = [f for f in filas if f["familia"] == "por_categoria"]
    tiempos = []
    for metodo, titulo in METODOS.items():
        if metodo in ("halving_pareado", *POBLACION):
            continue
        valores = [median(f["segundos"] for f in principal if f["metodo"] == metodo and f["n"] == n)
                   for n in TAMANOS]
        tiempos.append(dict(nombre=titulo, valores=valores))
    base = tiempos[0]["valores"][0]
    tiempos[-1]["color"] = "#704124"
    tiempos.append(dict(nombre="Lineal desde n=30", color="#404040", valores=[base*n/30 for n in TAMANOS]))
    graficar_lineas(SALIDA/"tiempo.svg", "Tiempo de búsqueda con 3.840 configuraciones",
        "Solicitudes del lote (n)", "Mediana de cinco semillas (s, escala log)", list(map(str,TAMANOS)),
        tiempos, ancho=1080, escala_y="logaritmica")
    etiquetas, valores = [], []
    for familia in ("por_categoria", "independiente"):
        for metodo in PAREADOS:
            grupo = [f for f in filas if f["familia"] == familia and f["n"] == 150 and f["metodo"] == metodo]
            etiquetas.append(f"{METODOS[metodo]} / {familia}")
            valores.append(sum(f["aciertos"] == f["optimo"] for f in grupo))
    graficar_barras(SALIDA/"reparto.svg", "Recuperación del óptimo con 30.720 consultas por política",
        "Semillas con óptimo del lote (de 5)", "Política y familia", etiquetas, valores)


def resumen_familia(filas, familia):
    """Misma agregación para el informe reproducible y el panel HTML."""
    for metodo, nombre in METODOS.items():
        grupo = [f for f in filas if f["familia"] == familia and int(f["n"]) == 150 and f["metodo"] == metodo]
        if len(grupo) != len(SEMILLAS) or {int(f["semilla"]) for f in grupo} != set(SEMILLAS):
            raise ValueError(f"Serie incompleta para {familia}, {metodo}")
        def mediana(campo):
            return median(float(f[campo]) for f in grupo)
        q = int(mediana("consultas"))
        tasa = sum(int(f["aciertos"]) == int(f["optimo"]) for f in grupo)
        yield (nombre, int(mediana("B")), q, f"{100*(1-q/576000):.2f} %",
               int(mediana("hojas")), f'{1000*mediana("segundos"):.2f}',
               int(mediana("aciertos")), int(mediana("aciertos_reservados")), f"{tasa}/5")


def escribir_cuadro(filas):
    with (SALIDA / "eficiencias.csv").open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(("Familia", "Método", "Límite B", "Consultas", "Ahorro",
                           "Hojas consultadas", "Tiempo (ms)", "Aciertos /150", "Reserva /150", "Óptimos /5"))
        for familia in ("por_categoria", "independiente"):
            for fila in resumen_familia(filas, familia):
                escritor.writerow((familia, *fila))


if __name__ == "__main__":
    ejecutar()
