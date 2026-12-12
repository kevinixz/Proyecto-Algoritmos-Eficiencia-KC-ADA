// Cada copia tiene su propia clave para conservar las variantes al trabajar en varias pestañas.
const Taller = {
  entradas(grupo) {
    const prefijo = "traza.v2." + grupo + ".";
    const items = [];
    for (let i=0;i<localStorage.length;i++) {
      const clave=localStorage.key(i);
      if (!clave || !clave.startsWith(prefijo)) continue;
      try {
        const item=JSON.parse(localStorage.getItem(clave));
        if (item && typeof item.nombre==="string") items.push({...item,clave});
      } catch { /* Una entrada dañada no impide abrir las demás. */ }
    }
    return items.sort((a,b)=>a.nombre.localeCompare(b.nombre));
  },
  guardar(grupo, item) {
    const nombre=item.nombre.trim();
    if (!nombre) throw Error("Escribe un nombre para la copia.");
    if (this.entradas(grupo).some(x=>x.nombre.toLocaleLowerCase()===nombre.toLocaleLowerCase()))
      throw Error("Ese nombre ya existe. Elige otro para guardar una nueva copia.");
    const clave="traza.v2."+grupo+"."+encodeURIComponent(nombre.toLocaleLowerCase());
    localStorage.setItem(clave,JSON.stringify({...item,nombre}));
    return clave;
  },
  descargar(nombre, texto, tipo) {
    const url=URL.createObjectURL(new Blob([texto],{type:tipo}));
    const link=document.createElement("a");link.href=url;link.download=nombre;link.click();
    setTimeout(()=>URL.revokeObjectURL(url),3000);
  },
  archivo(nombre, extension) {
    return (nombre.normalize("NFKD").replace(/[^a-z0-9_-]+/gi,"_").slice(0,60) || "variante")+extension;
  }
};
