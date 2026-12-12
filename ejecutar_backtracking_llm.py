"""Ensayo acotado de Backtracking textual con Ollama y cota de caja negra.

La cota de un prefijo es 100 %: sin consultar sus hojas no se conoce su calidad.
Sólo se poda cuando ya existe un candidato con 100 % en las preguntas de búsqueda.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))
from prompt_opt.catalogo_textual import FORMATOS, VERSION, construir_textual, evaluar_respuesta, preguntas
from prompt_opt.llm import ClienteOllama


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modelo", default="gemma3:4b")
    parser.add_argument("--opciones", type=int, default=2, help="Primeras K opciones por cada una de las cinco categorías")
    parser.add_argument("--preguntas", default="Q018,Q019", help="IDs de preguntas de búsqueda separados por coma")
    parser.add_argument("--presupuesto-busqueda", type=int, default=64)
    parser.add_argument("--reservadas", type=int, default=2)
    parser.add_argument("--salida", type=Path, default=RAIZ / "resultados_textuales" / "backtracking_real_v1")
    args = parser.parse_args()
    banco = {q["id"]: q for q in preguntas()}
    ids = [s.strip() for s in args.preguntas.split(",") if s.strip()]
    if not 1 <= args.opciones <= 20 or not ids or len(set(ids)) != len(ids):
        parser.error("Indica 1–20 opciones y preguntas de búsqueda distintas.")
    if any(id not in banco or banco[id]["conjunto"] != "busqueda" for id in ids):
        parser.error("Las preguntas de búsqueda deben existir en Q000–Q023.")
    if args.presupuesto_busqueda < len(ids) or not 0 <= args.reservadas <= 24:
        parser.error("El presupuesto debe cubrir al menos una hoja; reservadas debe estar entre 0 y 24.")
    busqueda = [banco[id] for id in ids]
    reservadas = [q for q in banco.values() if q["conjunto"] == "reservado"][:args.reservadas]
    cliente = ClienteOllama(args.modelo, timeout=60, max_tokens=128)
    args.salida.mkdir(parents=True, exist_ok=True)
    archivo = args.salida / ("llamadas_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".jsonl")
    eventos = []
    mejor = None
    mejor_aciertos = -1
    consultas_busqueda = hojas = nodos = podas = hojas_podadas = 0
    completa = True

    def indice(prefijo):
        value = 0
        for option in prefijo:
            value = value * 20 + option
        return value

    def consultar(prefijo, q):
        config = indice(prefijo)
        record = {"version": VERSION, "modelo": args.modelo, "indice": config,
                  "opciones": list(prefijo), "pregunta": q, "prompt": construir_textual(config, q)}
        try:
            record["respuesta"] = cliente.completar(record["prompt"])
            record["evaluacion"] = evaluar_respuesta(record["respuesta"], FORMATOS[prefijo[2]], q["esperada"])
            record["estado"] = "respondido"
        except Exception as error:
            record["estado"], record["error"] = "error", str(error)
        with archivo.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
        if record["estado"] == "error":
            raise RuntimeError(record["error"])
        return int(record["evaluacion"]["acierto"])

    def visitar(prefijo):
        nonlocal mejor, mejor_aciertos, consultas_busqueda, hojas, nodos, podas, hojas_podadas, completa
        nodos += 1
        if mejor_aciertos == len(busqueda):
            podas += 1
            descartadas = args.opciones ** (5-len(prefijo))
            hojas_podadas += descartadas
            eventos.append({"tipo": "poda", "prefijo": list(prefijo), "cota": 1.0,
                            "mejor": 1.0, "hojas": descartadas, "consultas": consultas_busqueda,
                            "motivo": "El mejor ya alcanza el máximo posible de 100 %."})
            return
        if len(prefijo) == 5:
            if consultas_busqueda + len(busqueda) > args.presupuesto_busqueda:
                completa = False
                eventos.append({"tipo": "limite", "prefijo": list(prefijo), "consultas": consultas_busqueda})
                return
            aciertos = 0
            for q in busqueda:
                consultas_busqueda += 1
                aciertos += consultar(prefijo, q)
            hojas += 1
            mejora = aciertos > mejor_aciertos
            eventos.append({"tipo": "evaluacion", "prefijo": list(prefijo), "aciertos": aciertos,
                            "total": len(busqueda), "mejora": mejora, "consultas": consultas_busqueda})
            if mejora:
                mejor, mejor_aciertos = list(prefijo), aciertos
            return
        eventos.append({"tipo": "expansion", "prefijo": list(prefijo), "cota": 1.0,
                        "mejor": None if mejor is None else mejor_aciertos/len(busqueda),
                        "consultas": consultas_busqueda})
        for option in range(args.opciones):
            if not completa:
                return
            visitar(prefijo + (option,))

    error = None
    try:
        visitar(())
        reservados_acertados = sum(consultar(tuple(mejor), q) for q in reservadas) if mejor else 0
    except Exception as exc:
        error, completa, reservados_acertados = str(exc), False, 0
    summary = {"version": VERSION, "algoritmo": "backtracking_caja_negra", "modelo": args.modelo,
               "opciones_por_categoria": args.opciones, "preguntas_busqueda": ids,
               "preguntas_reservadas": [q["id"] for q in reservadas], "presupuesto_busqueda": args.presupuesto_busqueda,
               "consultas_busqueda": consultas_busqueda, "hojas_evaluadas": hojas, "nodos_visitados": nodos,
               "ramas_podadas": podas, "hojas_podadas": hojas_podadas, "completa": completa,
               "ganador": indice(mejor) if mejor else None, "opciones_ganador": mejor,
               "aciertos_busqueda": mejor_aciertos, "precision_reservada": reservados_acertados/len(reservadas) if reservadas else None,
               "cota": "100 % para cualquier prefijo sin evaluar; sólo se poda al alcanzar 100 % medido",
               "eventos": eventos, "llamadas": archivo.name, "error": error}
    (args.salida / "resumen_ensayo.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Hojas {hojas}; consultas {consultas_busqueda}; podas {podas}; completa {completa}; ganador {summary['ganador']}; registro {args.salida}")
    if error:
        raise SystemExit(error)


if __name__ == "__main__":
    main()
