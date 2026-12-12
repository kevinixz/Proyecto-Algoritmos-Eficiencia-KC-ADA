"""Generación de gráficas SVG con la biblioteca estándar.

El proyecto no depende de servicios externos. Para las gráficas del análisis
experimental se escribe SVG directamente, un formato vectorial legible por
navegadores y editores de documentos.

Cada gráfica declara:
- Título.
- Etiqueta del eje horizontal.
- Etiqueta del eje vertical.
- Series con nombre, color y valores.
- Etiquetas de los puntos horizontales.

La escala vertical puede ser lineal o logarítmica. La leyenda se distribuye en
varias filas para que cuatro series no se solapen. También se ofrece una gráfica
de barras para comparar categorías sin sugerir una continuidad inexistente.
"""

from __future__ import annotations

import math
from pathlib import Path
from statistics import median


# Paleta sencilla con suficiente contraste sobre fondo blanco.
COLORES = ("#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e", "#8c564b")


def _formatear_numero(valor: float) -> str:
    """Formatea un número para etiquetas de ejes sin notación confusa."""
    if valor == 0:
        return "0"
    if abs(valor) >= 1000:
        return f"{valor:,.0f}"
    if abs(valor) >= 10:
        return f"{valor:.1f}"
    if abs(valor) >= 0.01:
        return f"{valor:.3f}"
    return f"{valor:.2e}"


def _escala_svg(texto: str) -> str:
    """Escapa caracteres especiales de XML en textos de la gráfica."""
    return (
        texto.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _disposicion_leyenda(
    series: list[dict[str, object]],
    ancho_disponible: float,
) -> list[list[int]]:
    """Agrupa los índices de las series en filas que caben en el ancho.

    Cada elemento devuelto es una fila con los índices de serie que se dibujan
    en esa línea. La estimación del ancho usa el tamaño de fuente de la leyenda.
    """
    filas: list[list[int]] = []
    fila_actual: list[int] = []
    ancho_actual = 0.0

    for numero, serie in enumerate(series):
        nombre = str(serie.get("nombre", f"Serie {numero + 1}"))
        ancho_item = 46.0 + 7.2 * len(nombre)
        if fila_actual and ancho_actual + ancho_item > ancho_disponible:
            filas.append(fila_actual)
            fila_actual = []
            ancho_actual = 0.0
        fila_actual.append(numero)
        ancho_actual += ancho_item

    if fila_actual:
        filas.append(fila_actual)
    return filas or [[]]


def graficar_lineas(
    ruta: str | Path,
    titulo: str,
    etiqueta_x: str,
    etiqueta_y: str,
    etiquetas_x: list[str],
    series: list[dict[str, object]],
    ancho: int = 900,
    alto: int = 520,
    escala_y: str = "lineal",
) -> Path:
    """Escribe una gráfica de líneas con una o varias series.

    parámetros:
        ruta: Archivo SVG de salida.
        titulo: Título visible de la gráfica.
        etiqueta_x: Nombre del eje horizontal.
        etiqueta_y: Nombre del eje vertical.
        etiquetas_x: Etiquetas de los puntos horizontales.
        series: Lista de diccionarios con nombre, color opcional y valores.
        escala_y: "lineal" o "logaritmica". La escala logarítmica exige valores
            estrictamente positivos y ayuda a examinar potencias.

    caso límite:
        Si no hay etiquetas, alguna serie tiene distinta longitud o la escala
        logarítmica recibe un valor no positivo, se genera un error claro para
        evitar gráficas incompletas o engañosas.
    """
    if not etiquetas_x:
        raise ValueError("La gráfica necesita al menos una etiqueta horizontal.")
    if not series:
        raise ValueError("La gráfica necesita al menos una serie.")

    escala = escala_y.lower()
    if escala in ("log", "logaritmica", "logarítmica"):
        escala = "logaritmica"
    elif escala == "lineal":
        pass
    else:
        raise ValueError("La escala vertical debe ser 'lineal' o 'logaritmica'.")

    for numero, serie in enumerate(series, start=1):
        valores = serie.get("valores")
        if not isinstance(valores, list) or len(valores) != len(etiquetas_x):
            raise ValueError(
                f"La serie {numero} debe tener exactamente {len(etiquetas_x)} valores."
            )
        if escala == "logaritmica" and any(float(valor) <= 0 for valor in valores):
            raise ValueError(
                "La escala logarítmica sólo admite valores estrictamente positivos."
            )

    margen_izquierdo = 110
    margen_derecho = 30
    margen_superior = 70

    ancho_util = ancho - margen_izquierdo - margen_derecho
    filas_leyenda = _disposicion_leyenda(series, ancho_util)
    margen_inferior = 100 + (len(filas_leyenda) - 1) * 22
    alto_util = alto - margen_superior - margen_inferior

    def transformar(valor: float) -> float:
        """Lleva el valor a la escala usada para posicionar la serie."""
        if escala == "logaritmica":
            return math.log10(float(valor))
        return float(valor)

    todos_transformados: list[float] = []
    for serie in series:
        todos_transformados.extend(
            transformar(float(valor)) for valor in serie["valores"]  # type: ignore[index]
        )
    minimo = min(todos_transformados)
    maximo = max(todos_transformados)
    if minimo == maximo:
        minimo -= 1.0
        maximo += 1.0
    else:
        holgura = (maximo - minimo) * 0.08
        minimo -= holgura
        maximo += holgura

    def posicion_x(indice: int) -> float:
        if len(etiquetas_x) == 1:
            return margen_izquierdo + ancho_util / 2
        paso = ancho_util / (len(etiquetas_x) - 1)
        return margen_izquierdo + indice * paso

    def posicion_y(valor: float) -> float:
        proporcion = (transformar(valor) - minimo) / (maximo - minimo)
        return margen_superior + alto_util - proporcion * alto_util

    def marcas_y() -> list[tuple[float, float, str]]:
        """Devuelve parejas de valor real y etiqueta para las líneas guía."""
        if escala == "lineal":
            marcas: list[tuple[float, float, str]] = []
            for paso in range(5):
                valor = minimo + (maximo - minimo) * paso / 4
                marcas.append((valor, valor, _formatear_numero(valor)))
            return marcas

        exponente_bajo = math.floor(minimo)
        exponente_alto = math.ceil(maximo)
        cantidad = exponente_alto - exponente_bajo + 1
        paso_exponente = max(1, math.ceil(cantidad / 6))
        marcas = []
        for exponente in range(exponente_bajo, exponente_alto + 1, paso_exponente):
            valor = 10.0 ** exponente
            marcas.append((math.log10(valor), valor, _formatear_numero(valor)))
        return marcas

    partes: list[str] = []
    partes.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" '
        f'viewBox="0 0 {ancho} {alto}">'
    )
    partes.append('<rect width="100%" height="100%" fill="white"/>')
    partes.append(
        f'<text x="{ancho / 2}" y="34" text-anchor="middle" font-family="Arial" '
        f'font-size="20" font-weight="bold" fill="#202124">{_escala_svg(titulo)}</text>'
    )
    partes.append(
        f'<line x1="{margen_izquierdo}" y1="{margen_superior}" '
        f'x2="{margen_izquierdo}" y2="{margen_superior + alto_util}" '
        f'stroke="#444746" stroke-width="2"/>'
    )
    partes.append(
        f'<line x1="{margen_izquierdo}" y1="{margen_superior + alto_util}" '
        f'x2="{margen_izquierdo + ancho_util}" y2="{margen_superior + alto_util}" '
        f'stroke="#444746" stroke-width="2"/>'
    )

    # Líneas horizontales de referencia con sus valores reales.
    for posicion_guia, valor_real, etiqueta in marcas_y():
        y = margen_superior + alto_util - (
            (posicion_guia - minimo) / (maximo - minimo)
        ) * alto_util
        partes.append(
            f'<line x1="{margen_izquierdo}" y1="{y:.2f}" '
            f'x2="{margen_izquierdo + ancho_util}" y2="{y:.2f}" '
            f'stroke="#dadce0" stroke-width="1"/>'
        )
        partes.append(
            f'<text x="{margen_izquierdo - 12}" y="{y + 5:.2f}" text-anchor="end" '
            f'font-family="Arial" font-size="12" fill="#5f6368">'
            f'{_escala_svg(etiqueta)}</text>'
        )

    for indice, etiqueta in enumerate(etiquetas_x):
        x = posicion_x(indice)
        partes.append(
            f'<text x="{x:.2f}" y="{margen_superior + alto_util + 26}" text-anchor="middle" '
            f'font-family="Arial" font-size="12" fill="#202124">{_escala_svg(etiqueta)}</text>'
        )

    partes.append(
        f'<text x="{margen_izquierdo + ancho_util / 2}" '
        f'y="{margen_superior + alto_util + 50}" text-anchor="middle" '
        f'font-family="Arial" font-size="14" fill="#202124">{_escala_svg(etiqueta_x)}</text>'
    )
    partes.append(
        f'<text x="28" y="{margen_superior + alto_util / 2}" text-anchor="middle" '
        f'font-family="Arial" font-size="14" fill="#202124" '
        f'transform="rotate(-90 28 {margen_superior + alto_util / 2})">'
        f'{_escala_svg(etiqueta_y)}</text>'
    )

    for numero, serie in enumerate(series):
        color = str(serie.get("color", COLORES[numero % len(COLORES)]))
        valores = [float(valor) for valor in serie["valores"]]  # type: ignore[index]
        puntos = " ".join(
            f"{posicion_x(indice):.2f},{posicion_y(valor):.2f}"
            for indice, valor in enumerate(valores)
        )
        partes.append(f'<polyline points="{puntos}" fill="none" stroke="{color}" stroke-width="3"/>')
        for indice, valor in enumerate(valores):
            x = posicion_x(indice)
            y = posicion_y(valor)
            partes.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5" fill="{color}"/>')

    # Leyenda en filas: cada fila se dibuja debajo del eje horizontal.
    for fila_numero, fila in enumerate(filas_leyenda):
        leyenda_x = margen_izquierdo
        leyenda_y = margen_superior + alto_util + 80 + fila_numero * 22
        for numero in fila:
            serie = series[numero]
            color = str(serie.get("color", COLORES[numero % len(COLORES)]))
            nombre = str(serie.get("nombre", f"Serie {numero + 1}"))
            partes.append(
                f'<line x1="{leyenda_x}" y1="{leyenda_y}" x2="{leyenda_x + 26}" '
                f'y2="{leyenda_y}" stroke="{color}" stroke-width="4"/>'
            )
            partes.append(
                f'<text x="{leyenda_x + 34}" y="{leyenda_y + 5}" font-family="Arial" '
                f'font-size="13" fill="#202124">{_escala_svg(nombre)}</text>'
            )
            leyenda_x += 46 + 7.2 * len(nombre)

    partes.append("</svg>")

    ruta_archivo = Path(ruta)
    ruta_archivo.parent.mkdir(parents=True, exist_ok=True)
    ruta_archivo.write_text("\n".join(partes), encoding="utf-8")
    return ruta_archivo


def graficar_barras(
    ruta: str | Path,
    titulo: str,
    etiqueta_x: str,
    etiqueta_y: str,
    categorias: list[str],
    valores: list[float],
    ancho: int = 900,
    alto: int = 520,
) -> Path:
    """Escribe una gráfica de barras horizontales para categorías.

    parámetros:
        ruta: Archivo SVG de salida.
        titulo: Título visible.
        etiqueta_x: Nombre del eje de valores.
        etiqueta_y: Nombre del eje de categorías.
        categorias: Nombres de las categorías comparadas.
        valores: Un valor por categoría.

    uso:
        Es apropiada para comparar dos políticas de presupuesto. Una línea entre
        políticas sugeriría un orden continuo que no existe.

    caso límite:
        Listas vacías o de longitudes distintas generan un error claro.
    """
    if not categorias:
        raise ValueError("La gráfica de barras necesita al menos una categoría.")
    if len(categorias) != len(valores):
        raise ValueError("Cada categoría debe tener exactamente un valor.")

    margen_izquierdo = 220
    margen_derecho = 100
    margen_superior = 70
    margen_inferior = 90
    ancho_util = ancho - margen_izquierdo - margen_derecho
    alto_util = alto - margen_superior - margen_inferior

    maximo = max(float(valor) for valor in valores)
    if maximo <= 0:
        maximo = 1.0
    limite = maximo * 1.12
    alto_barra = max(12.0, alto_util / len(categorias) * 0.55)

    def posicion_x(valor: float) -> float:
        return margen_izquierdo + (float(valor) / limite) * ancho_util

    partes: list[str] = []
    partes.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" '
        f'viewBox="0 0 {ancho} {alto}">'
    )
    partes.append('<rect width="100%" height="100%" fill="white"/>')
    partes.append(
        f'<text x="{ancho / 2}" y="34" text-anchor="middle" font-family="Arial" '
        f'font-size="20" font-weight="bold" fill="#202124">{_escala_svg(titulo)}</text>'
    )
    partes.append(
        f'<line x1="{margen_izquierdo}" y1="{margen_superior}" '
        f'x2="{margen_izquierdo}" y2="{margen_superior + alto_util}" '
        f'stroke="#444746" stroke-width="2"/>'
    )
    partes.append(
        f'<line x1="{margen_izquierdo}" y1="{margen_superior + alto_util}" '
        f'x2="{margen_izquierdo + ancho_util}" y2="{margen_superior + alto_util}" '
        f'stroke="#444746" stroke-width="2"/>'
    )

    for paso in range(5):
        valor = limite * paso / 4
        x = posicion_x(valor)
        partes.append(
            f'<line x1="{x:.2f}" y1="{margen_superior}" '
            f'x2="{x:.2f}" y2="{margen_superior + alto_util}" '
            f'stroke="#dadce0" stroke-width="1"/>'
        )
        partes.append(
            f'<text x="{x:.2f}" y="{margen_superior + alto_util + 24}" '
            f'text-anchor="middle" font-family="Arial" font-size="12" fill="#5f6368">'
            f'{_formatear_numero(valor)}</text>'
        )

    for indice, (categoria, valor) in enumerate(zip(categorias, valores)):
        centro = margen_superior + alto_util * (indice + 0.5) / len(categorias)
        y = centro - alto_barra / 2
        x_fin = posicion_x(valor)
        color = COLORES[indice % len(COLORES)]
        partes.append(
            f'<rect x="{margen_izquierdo}" y="{y:.2f}" '
            f'width="{max(0.0, x_fin - margen_izquierdo):.2f}" '
            f'height="{alto_barra:.2f}" fill="{color}" opacity="0.85"/>'
        )
        partes.append(
            f'<text x="{margen_izquierdo - 12}" y="{centro + 5:.2f}" text-anchor="end" '
            f'font-family="Arial" font-size="14" fill="#202124">'
            f'{_escala_svg(categoria)}</text>'
        )
        partes.append(
            f'<text x="{x_fin + 8:.2f}" y="{centro + 5:.2f}" text-anchor="start" '
            f'font-family="Arial" font-size="13" fill="#202124">'
            f'{_formatear_numero(float(valor))}</text>'
        )

    partes.append(
        f'<text x="{margen_izquierdo + ancho_util / 2}" y="{alto - 24}" '
        f'text-anchor="middle" font-family="Arial" font-size="14" fill="#202124">'
        f'{_escala_svg(etiqueta_x)}</text>'
    )
    partes.append(
        f'<text x="28" y="{margen_superior + alto_util / 2}" text-anchor="middle" '
        f'font-family="Arial" font-size="14" fill="#202124" '
        f'transform="rotate(-90 28 {margen_superior + alto_util / 2})">'
        f'{_escala_svg(etiqueta_y)}</text>'
    )

    partes.append("</svg>")

    ruta_archivo = Path(ruta)
    ruta_archivo.parent.mkdir(parents=True, exist_ok=True)
    ruta_archivo.write_text("\n".join(partes), encoding="utf-8")
    return ruta_archivo


def mediana(valores: list[float]) -> float:
    """Calcula la mediana de una lista, con cero si la lista está vacía."""
    if not valores:
        return 0.0
    return float(median(valores))
