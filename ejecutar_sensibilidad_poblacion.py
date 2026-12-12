"""Controles de ancho, cruce y elitismo con semillas separadas y presupuesto fijo."""
import csv
from ejecutar_auditoria_word import (AlgoritmoGenetico, BusquedaHaz, EvaluadorSintetico,
    GeneradorInstancias, OPCIONES, RegistroPresupuesto, SALIDA, construir_catalogo, referencia)


def ejecutar():
    catalogo = construir_catalogo(OPCIONES)
    variantes = {f"Haz W={w}": BusquedaHaz(w, muestra=128) for w in (1, 4, 8)}
    variantes.update({"Genético": AlgoritmoGenetico(muestra=128),
                      "Sin cruce": AlgoritmoGenetico(cruce=False, muestra=128),
                      "Sin élite": AlgoritmoGenetico(elite=0, muestra=128)})
    filas = []
    for familia in ("por_categoria", "independiente"):
        for semilla in range(2026, 2036):
            generador = GeneradorInstancias(semilla, familia)
            reserva = generador.generar("reservado", 150, OPCIONES)
            preguntas = generador.generar("busqueda", 150, OPCIONES)
            evaluar = EvaluadorSintetico(familia)
            puntuar = referencia(preguntas, familia)
            optimo = max(puntuar(c.opciones) for c in catalogo.configuraciones)
            for nombre, algoritmo in variantes.items():
                r = algoritmo.buscar(catalogo, preguntas, evaluar, RegistroPresupuesto(30720), semilla=semilla)
                if r.consultas_nuevas != 30720:
                    raise ValueError("Presupuesto efectivo distinto entre variantes")
                aciertos = puntuar(r.ganador.opciones)
                filas.append(dict(familia=familia, semilla=semilla, serie="original" if semilla <= 2030 else "nueva",
                                  variante=nombre, consultas=r.consultas_nuevas, hojas=len(r.detalle["puntos"]),
                                  etapas=len(r.detalle["etapas"]), ganador=r.ganador.indice, aciertos=aciertos,
                                  optimo=optimo, brecha=optimo-aciertos,
                                  reserva=sum(evaluar.acierta(r.ganador, x) for x in reserva)))
    with (SALIDA / "sensibilidad_poblacion.csv").open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=filas[0])
        escritor.writeheader()
        escritor.writerows(filas)
    print(f"{len(filas)} corridas de sensibilidad verificadas.")


if __name__ == "__main__":
    ejecutar()
