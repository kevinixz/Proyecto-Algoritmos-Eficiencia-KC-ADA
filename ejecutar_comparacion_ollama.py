"""Compara cinco políticas con respuestas de Ollama y audita el óptimo del microlote."""
import json
import sys
from fractions import Fraction
from math import log, sqrt
from pathlib import Path
from time import perf_counter
from urllib.request import urlopen

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))
from prompt_opt.algoritmos import AlgoritmoGenetico, BusquedaHaz, SuccessiveHalving, obtener_algoritmo
from prompt_opt.catalogo import construir_catalogo
from prompt_opt.catalogo_textual import FORMATOS, VERSION, construir_textual, evaluar_respuesta, preguntas
from prompt_opt.indices import indice_lexicografico
from prompt_opt.llm import ClienteOllama, PreguntaLLM
from prompt_opt.presupuesto import RegistroPresupuesto

SALIDA = RAIZ / "resultados_textuales" / "comparacion_ollama_v1"
BASE_URL = "http://127.0.0.1:11434"
MODELO = "gemma3:4b"
OPCIONES = {"temperature": 0, "seed": 2026, "num_ctx": 2048, "num_predict": 48}
PRESUPUESTO = 16
BUSQUEDA = ("Q018", "Q007", "Q014", "Q003", "Q022", "Q017")
RESERVA = ("Q024", "Q031", "Q038", "Q045", "Q028", "Q041")
METODOS = {"ucb1": "UCB1", "successive_halving": "Successive Halving",
           "reparto_uniforme_limitado": "Uniforme", "busqueda_haz": "Búsqueda en haz",
           "genetico": "Genético"}


def get_api(ruta):
    with urlopen(f"{BASE_URL}/api/{ruta}", timeout=20) as respuesta:
        return json.load(respuesta)


class OraculoTextual:
    familia = "llm"

    def __init__(self, manifiesto, banco):
        self.banco = banco
        self.carpeta = SALIDA
        self.carpeta.mkdir(parents=True, exist_ok=True)
        ruta = self.carpeta / "protocolo.json"
        if ruta.exists() and json.loads(ruta.read_text(encoding="utf-8")) != manifiesto:
            raise ValueError("El protocolo guardado difiere del actual. Usa una carpeta nueva para otro ensayo.")
        ruta.write_text(json.dumps(manifiesto, ensure_ascii=False, indent=2), encoding="utf-8")
        self.archivo = self.carpeta / "generaciones.jsonl"
        self.registros = {}
        if self.archivo.exists():
            for linea in self.archivo.read_text(encoding="utf-8").splitlines():
                registro = json.loads(linea)
                self.registros[registro["id"]] = registro
        self.cliente = ClienteOllama(MODELO, base_url=BASE_URL, max_tokens=OPCIONES["num_predict"])
        self.fase = "búsqueda"

    def respuesta(self, configuracion, pregunta_id):
        id = f"{configuracion.indice}/{pregunta_id}"
        pregunta = self.banco[pregunta_id]
        indice_textual = indice_lexicografico((20,) * 5, configuracion.opciones)
        prompt = construir_textual(indice_textual, pregunta)
        registro = self.registros.get(id)
        if registro is not None:
            if registro["prompt"] != prompt or registro["pregunta"] != pregunta:
                raise ValueError(f"Cambió el banco o el prompt en {id}.")
            return registro
        respuesta = self.cliente.generar(prompt, opciones=OPCIONES)
        texto = respuesta["response"]
        formato = FORMATOS[configuracion.opciones[2]]
        registro = {
            "id": id, "candidato": configuracion.indice, "indice_textual": indice_textual,
            "pregunta": pregunta, "prompt": prompt, "respuesta": texto, "formato": formato["nombre"],
            "evaluacion": evaluar_respuesta(texto, formato, pregunta["esperada"]),
            "primera_fase": self.fase,
            **{campo: respuesta.get(campo) for campo in (
                "created_at", "done_reason", "prompt_eval_count", "eval_count",
                "total_duration", "load_duration", "prompt_eval_duration", "eval_duration")},
        }
        with self.archivo.open("a", encoding="utf-8") as archivo:
            archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")
        self.registros[id] = registro
        print(f"Inferencia {len(self.registros)} · {id} · {self.fase}", flush=True)
        return registro

    def acierta(self, configuracion, instancia):
        return self.respuesta(configuracion, BUSQUEDA[instancia.indice])["evaluacion"]["acierto"]


def traza(metodo, registro, oraculo, candidatos, rondas, etapas):
    aciertos, medidas, pasos = [0] * candidatos, [0] * candidatos, []
    ronda_por_pregunta = [r["ronda"] for r in rondas for _ in range(r["instancias_nuevas"])]
    origen = {}
    for numero, etapa in enumerate(etapas):
        for propuesta in etapa["propuestas"]:
            origen.setdefault(propuesta["id"], f'{etapa["tipo"]} · etapa {numero}. Puntúa el candidato sobre el lote fijo.')
    for t, ((_, pregunta, candidato), acierto) in enumerate(registro.cache.items(), start=1):
        if metodo == "ucb1":
            if medidas[candidato]:
                media = aciertos[candidato]/medidas[candidato]
                bono = sqrt(2*log(t)/medidas[candidato])
                motivo = f"Mayor índice UCB: media {media:.3f} + bono {bono:.3f} = {media+bono:.3f}."
            else:
                motivo = "Primera observación del brazo."
        elif metodo == "successive_halving":
            ronda = ronda_por_pregunta[pregunta]
            motivo = f"Ronda {ronda}: amplía el prefijo común de los candidatos activos."
        elif etapas:
            motivo = origen[candidato]
        else:
            motivo = "Mismo prefijo de preguntas para cada candidato."
        aciertos[candidato] += acierto
        medidas[candidato] += 1
        pasos.append({"llamada": oraculo.registros[f"{candidato}/{BUSQUEDA[pregunta]}"]["id"],
                      "motivo": motivo, "aciertos": aciertos[candidato], "medidas": medidas[candidato]})
    return pasos, aciertos, medidas


def main():
    inicio = perf_counter()
    catalogo = construir_catalogo((1, 1, 4, 2, 1))
    banco = {pregunta["id"]: pregunta for pregunta in preguntas()}
    modelo = next(m for m in get_api("tags")["models"] if m["name"] == MODELO)
    manifiesto = {"version": VERSION, "modelo": MODELO, "digest": modelo["digest"],
                  "cuantizacion": modelo["details"]["quantization_level"], "opciones": OPCIONES,
                  "catalogo": list(catalogo.opciones_por_categoria), "busqueda": list(BUSQUEDA),
                  "reserva": list(RESERVA), "presupuesto_por_metodo": PRESUPUESTO}
    oraculo = OraculoTextual(manifiesto, banco)
    instancias = [PreguntaLLM(i, "busqueda", banco[id]["pregunta"], banco[id]["esperada"])
                  for i, id in enumerate(BUSQUEDA)]
    metodos = ejecutar_metodos(catalogo, instancias, oraculo, PRESUPUESTO, 1)
    ampliado = ejecutar_metodos(catalogo, instancias, oraculo, 24, 2)

    # Los ganadores ya están elegidos. Se completa el microlote para certificar su máximo.
    oraculo.fase = "referencia exhaustiva posterior"
    referencia = [sum(oraculo.respuesta(c, id)["evaluacion"]["acierto"] for id in BUSQUEDA)
                  for c in catalogo.configuraciones]
    oraculo.fase = "validación reservada"
    for metodo in metodos + ampliado:
        c = catalogo.configuracion(metodo["ganador"])
        metodo["reserva"] = [oraculo.respuesta(c, id)["id"] for id in RESERVA]
        registros = [oraculo.registros[p["llamada"]] for p in metodo["pasos"]]
        metodo["tokens_entrada"] = sum(r["prompt_eval_count"] or 0 for r in registros)
        metodo["tokens_salida"] = sum(r["eval_count"] or 0 for r in registros)
    ps = next((m for m in get_api("ps")["models"] if m["name"] == MODELO), {})
    previo = SALIDA / "resultado.json"
    if not ps and previo.is_file():
        ps = json.loads(previo.read_text(encoding="utf-8")).get("ollama_ps", {})
    resultado = {**manifiesto, "metodos": metodos, "sensibilidad_24": ampliado, "referencia": referencia,
                 "respuestas": oraculo.registros, "ollama_ps": ps,
                 "segundos_ejecutor": perf_counter() - inicio}
    temporal = SALIDA / "resultado.tmp"
    temporal.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    temporal.replace(SALIDA / "resultado.json")
    print(f"Terminó el ensayo. {len(oraculo.registros)} inferencias únicas. Referencia: {referencia}", flush=True)


def ejecutar_metodos(catalogo, instancias, oraculo, presupuesto, muestra_inicial):
    metodos = []
    for metodo, nombre in METODOS.items():
        oraculo.fase = nombre
        registro = RegistroPresupuesto(presupuesto)
        if metodo == "successive_halving":
            algoritmo = SuccessiveHalving(muestra_inicial=muestra_inicial)
        elif metodo == "busqueda_haz":
            algoritmo = BusquedaHaz(ancho=2, muestra=4)
        elif metodo == "genetico":
            algoritmo = AlgoritmoGenetico(poblacion=3, torneo=2, elite=2, muestra=4)
        else:
            algoritmo = obtener_algoritmo(metodo)
        r = algoritmo.buscar(catalogo, instancias, oraculo, registro, semilla=2026)
        if r.consultas_nuevas != presupuesto:
            raise ValueError(f"{nombre} no consumió el presupuesto acordado.")
        ganador = r.ganador.indice
        rondas = r.detalle.get("rondas", [])
        etapas = r.detalle.get("etapas", [])
        pasos, aciertos, medidas = traza(metodo, registro, oraculo, catalogo.total_configuraciones, rondas, etapas)
        elegibles = rondas[-2]["sobrevivientes_indices"] if len(rondas) > 1 else [i for i, m in enumerate(medidas) if m]
        elegibles = sorted(elegibles, key=lambda i: (-Fraction(aciertos[i], medidas[i]), i))
        if elegibles[0] != ganador:
            raise ValueError("La traza no concuerda con la configuración elegida.")
        empatados = [i for i in elegibles
                     if Fraction(aciertos[i], medidas[i]) == Fraction(aciertos[ganador], medidas[ganador])]
        metodos.append(dict(nombre=nombre, ganador=ganador, pasos=pasos, aciertos=aciertos,
                            medidas=medidas, rondas=rondas, empatados=empatados, completa=r.completa,
                            etapas=etapas, parametros=r.detalle.get("parametros", {})))
    return metodos


if __name__ == "__main__":
    main()
