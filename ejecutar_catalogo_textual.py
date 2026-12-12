"""Prepara o ejecuta un ensayo textual acotado. Sin --ejecutar no llama al modelo."""
import argparse
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path
RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))
from prompt_opt.catalogo_textual import VERSION, preguntas, construir_textual, FORMATOS, evaluar_respuesta
from prompt_opt.catalogo import construir_catalogo
from prompt_opt.llm import ClienteOllama


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ejecutar", action="store_true")
    parser.add_argument("--modelo", default="gemma3:4b")
    parser.add_argument("--candidatos", type=int, default=8)
    parser.add_argument("--preguntas", type=int, default=6)
    parser.add_argument("--reservadas", type=int, default=24, help="Preguntas de validación tras elegir el ganador")
    parser.add_argument("--presupuesto", type=int, default=72, help="Incluye las 24 consultas de validación reservada")
    parser.add_argument("--semilla", type=int, default=2026)
    parser.add_argument("--salida", type=Path, default=RAIZ / "resultados_textuales")
    parser.add_argument("--evaluar", type=Path, help="Evalúa un ensayo descargado con respuesta pegada, sin llamar al modelo")
    args = parser.parse_args()
    if args.evaluar:
        ensayo = json.loads(args.evaluar.read_text(encoding="utf-8-sig"))
        if ensayo["version"] != VERSION: parser.error("Versión de ensayo desconocida")
        print(json.dumps(evaluar_respuesta(ensayo["respuesta"], FORMATOS[ensayo["opciones"][2]], ensayo["pregunta"]["esperada"]), ensure_ascii=False))
        return
    if not 1 <= args.candidatos <= 1000 or not 1 <= args.preguntas <= 24 or not 1 <= args.reservadas <= 24:
        parser.error("Usa 1–1000 candidatos y 1–24 preguntas de búsqueda y reservadas.")
    requerido = args.candidatos * args.preguntas + args.reservadas
    if args.presupuesto < requerido: parser.error(f"Se requieren {requerido} consultas incluida la validación.")
    catalogo = construir_catalogo((20,)*5, implicito=True)
    indices = [0] + random.Random(args.semilla).sample(range(1,20**5), args.candidatos-1)
    banco = preguntas()
    busqueda = [q for q in banco if q["conjunto"] == "busqueda"][:args.preguntas]
    reservado = [q for q in banco if q["conjunto"] == "reservado"][:args.reservadas]
    manifiesto = {"version": VERSION, "semilla": args.semilla, "modelo": args.modelo,
                  "candidatos": indices, "preguntas_busqueda": [q["id"] for q in busqueda],
                  "preguntas_reservadas": [q["id"] for q in reservado], "presupuesto": args.presupuesto,
                  "consultas_planificadas": requerido, "estado": "preparado"}
    args.salida.mkdir(parents=True, exist_ok=True)
    (args.salida / "plan_ensayo.json").write_text(json.dumps(manifiesto,ensure_ascii=False,indent=2),encoding="utf-8")
    if not args.ejecutar:
        print(f"Preparado: {len(indices)} candidatos, {len(busqueda)} preguntas, {len(reservado)} reservadas; {requerido} consultas. No se llamó a un modelo.")
        return
    cliente = ClienteOllama(args.modelo, timeout=60, max_tokens=128)
    archivo = args.salida / ("llamadas_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".jsonl")
    consultas, puntuaciones = 0, {}
    def consultar(indice, q):
        nonlocal consultas
        if consultas >= args.presupuesto: raise RuntimeError("Presupuesto agotado")
        config = catalogo.configuracion(indice)
        prompt = construir_textual(indice,q)
        registro = {"version": VERSION, "modelo": args.modelo, "semilla": args.semilla,
                    "indice": indice, "opciones": config.opciones, "pregunta": q, "prompt": prompt}
        consultas += 1
        try:
            registro["respuesta"] = cliente.completar(prompt)
            registro["evaluacion"] = evaluar_respuesta(registro["respuesta"], FORMATOS[config.opciones[2]], q["esperada"])
            registro["estado"] = "respondido"
        except Exception as error:
            registro["estado"], registro["error"] = "error", str(error)
            with archivo.open("a",encoding="utf-8") as f: f.write(json.dumps(registro,ensure_ascii=False)+"\n")
            raise
        with archivo.open("a",encoding="utf-8") as f: f.write(json.dumps(registro,ensure_ascii=False)+"\n")
        print(f"{consultas}/{requerido} · C{indice:06d} · {q['id']} · {registro['evaluacion']['acierto']}",flush=True)
        return int(registro["evaluacion"]["acierto"])
    try:
        for indice in indices: puntuaciones[indice] = sum(consultar(indice,q) for q in busqueda)
        ganador = min(indices, key=lambda i:(-puntuaciones[i],i))
        aciertos_reservados = sum(consultar(ganador,q) for q in reservado)
        manifiesto.update(estado="completo", ganador=ganador, aciertos_busqueda=puntuaciones,
                          precision_busqueda=puntuaciones[ganador]/len(busqueda), precision_reservada=aciertos_reservados/len(reservado))
    except Exception as error:
        manifiesto.update(estado="interrumpido", error=str(error))
    manifiesto.update(consultas_intentadas=consultas, llamadas=archivo.name)
    (args.salida / "resumen_ensayo.json").write_text(json.dumps(manifiesto,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"Estado: {manifiesto['estado']}. Consultas intentadas: {consultas}. Registro: {archivo}")
    if manifiesto["estado"] != "completo": sys.exit(1)


if __name__ == "__main__": main()
