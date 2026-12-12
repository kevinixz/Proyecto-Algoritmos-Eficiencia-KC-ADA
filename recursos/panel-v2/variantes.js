(() => {
  const factories = {
    muestreo_aleatorio: "MuestreoAleatorio()",
    enumeracion_uniforme: "EnumeracionUniforme()", successive_halving: "SuccessiveHalving()",
    reparto_uniforme_limitado: "RepartoUniformeLimitado()", busqueda_coordenadas: "BusquedaCoordenadas()",
    backtracking_cota_independiente: 'Backtracking("independiente")', backtracking_cota_generica: 'Backtracking("generica")'
  };
  for (const card of document.querySelectorAll("[data-algoritmo-detalle]")) {
    const base=card.dataset.algoritmoDetalle;
    const budget=["reparto_uniforme_limitado","successive_halving"].includes(base)?96:512;
    const original=card.querySelector("pre code").textContent.trimEnd()+"\n\n\nPRESUPUESTO = "+budget+
      "\n\ndef crear_variante():\n    return "+factories[base]+"\n";
    const group="algoritmo."+base;
    const editor=document.createElement("details");
    editor.className="editor-variante";
    editor.innerHTML='<summary>Editar y guardar una variante</summary><div class="variant-fields"><label>Partir de<select class="saved"></select></label><label>Nombre de la nueva variante<input class="name" placeholder="Ej. Halving con muestra doble"></label></div>'+
      '<label>Código de la variante (Python)<textarea class="code" rows="18" spellcheck="false" wrap="off"></textarea></label>'+
      '<div class="variant-actions"><button class="save">Guardar como nueva variante</button><button class="download">Descargar .py</button></div>'+
      '<p class="state" role="status"></p><p>Las copias guardadas aparecen en «Partir de» en este navegador. Para ejecutar tu código, descarga el archivo y, desde la carpeta del proyecto, usa el comando con su ruta.</p><code class="command"></code>';
    card.querySelector(".visor-codigo").before(editor);
    const pick=s=>editor.querySelector(s);
    const saved=pick(".saved"), name=pick(".name"), code=pick(".code"), status=pick(".state");
    const drafts=new Map();let current="";
    function list() {
      saved.replaceChildren(new Option("Algoritmo original",""));
      try {for(const v of Taller.entradas(group)) saved.add(new Option(v.nombre,v.clave));}
      catch {status.textContent="El almacenamiento local no está disponible. Puedes descargar el archivo.";}
    }
    function command() {
      pick(".command").textContent='python probar_traza.py "'+Taller.archivo(name.value || base,".py")+'"';
    }
    function open(key) {
      const entry=key?JSON.parse(localStorage.getItem(key)):null;
      const draft=drafts.get(key);
      code.value=draft?.codigo ?? entry?.codigo ?? original;
      name.value=draft?.nombre ?? (entry?entry.nombre+" copia":base+"-v2");
      current=key;command();
    }
    saved.onchange=()=>{
      drafts.set(current,{codigo:code.value,nombre:name.value});
      open(saved.value);status.textContent="";
    };
    pick(".save").onclick=()=>{
      try {
        if (!code.value.trim()) throw Error("Escribe código para la variante.");
        const key=Taller.guardar(group,{nombre:name.value,codigo:code.value});
        list();saved.value=key;current=key;status.textContent="Variante guardada: "+name.value+".";
      }catch(e){status.textContent="No se guardó la variante. "+e.message;}
    };
    pick(".download").onclick=()=>{
      if(!code.value.trim()){status.textContent="Escribe código antes de descargar.";return;}
      Taller.descargar(Taller.archivo(name.value || base,".py"),code.value,"text/x-python;charset=utf-8");
      status.textContent="Archivo preparado para ejecutar desde la carpeta del proyecto.";
    };
    name.oninput=command;list();open("");
  }
  const requested=new URLSearchParams(location.search).get("metodo");
  const tab=[...document.querySelectorAll(".algoritmo-tab")].find(t=>t.dataset.algoritmo===requested);
  if(tab) {
    tab.click();
    document.querySelector("[data-algoritmo-detalle]:not([hidden]) .editor-variante").open=true;
  }
})();
