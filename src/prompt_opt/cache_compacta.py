"""Caché binaria compacta: un byte por pareja, sin omitir evaluaciones."""
class CacheCompacta:
    def __init__(self, n):
        self.n = n
        self.bloques = {}
        self.visitadas = bytearray(n)

    def __contains__(self, key):
        conjunto, instancia, indice = key
        bloque = self.bloques.get((conjunto, instancia))
        return bloque is not None and bloque[indice] != 0

    def __getitem__(self, key):
        conjunto, instancia, indice = key
        return self.bloques[conjunto, instancia][indice] == 2

    def __setitem__(self, key, valor):
        conjunto, instancia, indice = key
        clave = (conjunto, instancia)
        if clave not in self.bloques:
            self.bloques[clave] = bytearray(self.n)
        self.bloques[clave][indice] = 2 if valor else 1
        self.visitadas[indice] = 1
