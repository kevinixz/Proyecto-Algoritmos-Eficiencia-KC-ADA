"""Publica en HTML la misma deducción textual que se incluye en el informe."""


def deduccion_html(raiz):
    return (raiz / "recursos/panel-v2/deduccion.html").read_text(encoding="utf-8")
