"""Exporta instrucciones Python por renglón y contrasta conteos con tiempos sin instrumentar."""
import csv
import dis
import linecache
import sys
from collections import Counter
from contextlib import contextmanager
from statistics import median

from ejecutar_auditoria_word import (
    METODOS, RAIZ, SALIDA, TAMANOS, AlgoritmoGenetico, BusquedaHaz, EvaluadorSintetico,
    GeneradorInstancias, RegistroPresupuesto, SuccessiveHalving, construir_catalogo,
    graficar_lineas, obtener_algoritmo,
)

FUENTE = RAIZ / "src" / "prompt_opt"


@contextmanager
def contar_instrucciones():
    """Cuenta bytecode del proyecto. Las llamadas nativas se registran en su frontera."""
    conteos = Counter()
    instrucciones = {}

    def traza_marco(marco, evento, argumento):
        if evento == "opcode":
            ruta, mapa = instrucciones[marco.f_code]
            op = mapa[marco.f_lasti]
            conteos[ruta, op.positions.lineno or marco.f_lineno, op.opname,
                    op.argrepr if op.opname == "BINARY_OP" else ""] += 1
        return traza_marco

    def traza_llamada(marco, evento, argumento):
        codigo = marco.f_code
        if evento != "call" or not codigo.co_filename.casefold().startswith(str(FUENTE).casefold()):
            return None
        if codigo not in instrucciones:
            ruta = codigo.co_filename[len(str(RAIZ)) + 1:]
            instrucciones[codigo] = ruta, {op.offset: op for op in dis.get_instructions(codigo)}
        marco.f_trace_lines = False
        marco.f_trace_opcodes = True
        return traza_marco

    anterior = sys.gettrace()
    # CPython 3.12 activa los eventos opcode si algún marco los pide al instalar la traza.
    marco_activo = sys._getframe()
    opcodes_anteriores = marco_activo.f_trace_opcodes
    marco_activo.f_trace_opcodes = True
    sys.settrace(traza_llamada)
    try:
        yield conteos
    finally:
        sys.settrace(anterior)
        marco_activo.f_trace_opcodes = opcodes_anteriores


def categoria(op):
    if op in ("BINARY_SUBSCR", "STORE_SUBSCR", "DELETE_SUBSCR", "BINARY_SLICE"):
        return "Acceso, escritura o corte por índice"
    if op in ("COMPARE_OP", "CONTAINS_OP", "IS_OP"):
        return "Comparación o pertenencia"
    if op in ("BINARY_OP", "UNARY_NEGATIVE"):
        return "Operador binario o negación"
    if op.startswith(("BUILD_", "UNPACK_", "LIST_", "SET_", "DICT_")):
        return "Construcción o modificación de colección"
    if op.startswith("CALL"):
        return "Llamada"
    return "Control, carga, asignación u otra"


def escribir(nombre, encabezados, filas):
    with (SALIDA / nombre).open("w", newline="", encoding="utf-8-sig") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(encabezados)
        escritor.writerows(filas)


def perfil():
    bases = (2,) * 5
    catalogo = construir_catalogo(bases)
    lote = GeneradorInstancias(2026, "por_categoria").generar("busqueda", 8, bases)
    evaluador = EvaluadorSintetico("por_categoria")
    metodos_limitados = {"halving_pareado": SuccessiveHalving(2), "busqueda_haz": BusquedaHaz(muestra=4),
                         "genetico": AlgoritmoGenetico(poblacion=4, muestra=4)}
    detalle, totales = [], []
    for clave, nombre in METODOS.items():
        algoritmo = metodos_limitados.get(clave) or obtener_algoritmo(clave)
        b = 64 if clave in {*metodos_limitados, "ucb1", "reparto_uniforme_limitado", "muestreo_aleatorio"} else 256
        registro = RegistroPresupuesto(b)
        entrada = (catalogo, lote, evaluador)
        normal = algoritmo.buscar(*entrada, RegistroPresupuesto(b), semilla=2026)
        with contar_instrucciones() as conteos:
            r = algoritmo.buscar(*entrada, registro, semilla=2026)
        assert (r.ganador, r.consultas_nuevas, r.consultas_reutilizadas, r.detalle) == (
            normal.ganador, normal.consultas_nuevas, normal.consultas_reutilizadas, normal.detalle)
        retornos = sum(n for (ruta, _, op, _), n in conteos.items()
                       if ruta.endswith("evaluador.py") and op.startswith("RETURN_"))
        if retornos != r.consultas_nuevas:
            raise ValueError(f"{nombre}: {retornos} retornos frente a {r.consultas_nuevas} consultas. "
                             f"Archivos: {sorted({ruta for ruta, _, _, _ in conteos})}")
        for (ruta, linea, op, operador), veces in sorted(conteos.items()):
            codigo = linecache.getline(str(RAIZ / ruta), linea).strip()
            detalle.append((nombre, ruta, linea, codigo, categoria(op), op, operador, veces))
        totales.append((nombre, b, r.consultas_nuevas, r.consultas_reutilizadas, sum(conteos.values())))
    escribir("operaciones_por_renglon.csv", ("Método", "Archivo", "Línea", "Código", "Grupo", "Instrucción",
                                          "Operador", "Veces"), detalle)
    escribir("resumen_renglones.csv", ("Método", "B", "Nuevas", "Reutilizadas", "Instrucciones Python"), totales)


def contraste():
    with (SALIDA / "corridas.csv").open(encoding="utf-8", newline="") as archivo:
        corridas = list(csv.DictReader(archivo))
    catalogo = construir_catalogo((4, 4, 5, 6, 8))
    evaluador = EvaluadorSintetico("por_categoria")
    # Completa la curva de las variantes de población con los mismos lotes y semillas del Word.
    for semilla in range(2026, 2031):
        banco = GeneradorInstancias(semilla, evaluador.familia).generar(
            "busqueda", 150, catalogo.opciones_por_categoria)
        for n in TAMANOS[:-1]:
            for tipo in (BusquedaHaz, AlgoritmoGenetico):
                r = tipo(muestra=min(n, 128)).buscar(catalogo, banco[:n], evaluador,
                                                      RegistroPresupuesto(30720), semilla=semilla)
                corridas.append(dict(familia=evaluador.familia, metodo=r.algoritmo, n=n,
                                     consultas=r.consultas_nuevas, reutilizadas=r.consultas_reutilizadas,
                                     comparaciones_cota=0, segundos=r.tiempo_segundos))
    filas = []
    for clave in METODOS:
        if clave == "halving_pareado":
            continue
        nombre = METODOS[clave]
        tiempos, trabajos = [], []
        for n in TAMANOS:
            grupo = [f for f in corridas if f["familia"] == "por_categoria" and f["metodo"] == clave
                     and int(f["n"]) == n]
            consultas = [int(f["consultas"]) for f in grupo]
            if clave == "backtracking_cota_generica":
                assert all(q == 3840*n for q in consultas)
            reutilizadas = [int(f["reutilizadas"]) for f in grupo]
            cotas = [int(f["comparaciones_cota"] or 0) for f in grupo]
            # Conteos dominantes seleccionados. Cada evento se cuenta una vez, sin ponderar su duración.
            trabajo = median(q + h + c for q, h, c in zip(consultas, reutilizadas, cotas))
            tiempo = median(float(f["segundos"]) for f in grupo)
            trabajos.append(trabajo)
            tiempos.append(tiempo)
            filas.append((nombre, n, median(consultas), median(reutilizadas), median(cotas), trabajo, tiempo,
                          trabajo / trabajos[0], tiempo / tiempos[0]))
        series = [dict(nombre="Tiempo / tiempo inicial", valores=[x/tiempos[0] for x in tiempos]),
                  dict(nombre="Eventos / eventos iniciales", valores=[x/trabajos[0] for x in trabajos])]
        graficar_lineas(SALIDA / f"contraste_{clave}.svg", f"{nombre} · tiempo y eventos contados",
                       "Solicitudes de búsqueda n", "Factor frente a n=30", list(map(str, TAMANOS)), series)
    escribir("contraste_operaciones.csv", ("Método", "n", "Nuevas", "Reutilizadas", "Comparaciones de cota",
              "Mediana de Q+H+C", "Segundos", "Factor de eventos", "Factor de tiempo"), filas)


if __name__ == "__main__":
    perfil()
    contraste()
