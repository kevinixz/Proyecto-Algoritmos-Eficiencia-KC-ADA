function iniciarEnsayos(model, inspeccionar) {
  const examples=el("example-question"), saved=el("saved-prompts");
  const draft=el("proposal-prompt"), name=el("proposal-name"), expected=el("proposal-expected");
  const status=el("proposal-status"), answer=el("live-answer");
  let selected=0, recorded=null, request=null;
  const questions=new Set([...model.preguntas,...Object.keys(data.ejemplos)]);
  for(const q of questions) examples.add(new Option(q,q));
  function show(index) {
    selected=index;
    const question=examples.value;
    const id="C"+String(index).padStart(6,"0");
    recorded=data.ejemplos[question]?.[id];
    const instructions=model.categorias.map((key,pos)=>model.opciones[key][(index>>(model.categorias.length-pos-1))&1]);
    el("map-prompt").textContent=recorded?.prompt ?? [...instructions,"Pregunta: "+question,"Respuesta:"].join("\n");
    el("history-caption").textContent=recorded
      ? "Respuesta registrada · "+(recorded.acierto==="si"?"Acierto":"Fallo")+" según el verificador · Esperada: "+recorded.respuesta_esperada
      : "Vista previa de las plantillas. Esta combinación y pregunta carecen de una respuesta registrada.";
    el("recorded-answer").hidden=!recorded;
    el("recorded-answer").textContent=recorded?.respuesta_modelo ?? "";
  }
  function command() {
    el("prompt-command").textContent='python probar_traza.py "'+Taller.archivo(name.value || "ensayo",".json")+'"';
  }
  function clearTest() {
    if(request)request.abort();answer.hidden=true;answer.textContent="";status.textContent="";command();
  }
  function list() {
    saved.replaceChildren(new Option("Nueva propuesta",""));
    try {for(const entry of Taller.entradas("prompts"))saved.add(new Option(entry.nombre,entry.clave));}
    catch {status.textContent="Almacenamiento local no disponible. Puedes descargar tu ensayo.";}
  }
  function current() {
    if(!draft.value.trim())throw Error("Escribe las instrucciones y la pregunta del ensayo.");
    return {nombre:name.value.trim(),prompt:draft.value,esperada:expected.value.trim()};
  }
  examples.onchange=()=>inspeccionar(selected);
  el("make-proposal").onclick=()=>{
    inspeccionar(selected);
    if(draft.value.trim() && draft.value!==el("map-prompt").textContent &&
        !confirm("¿Reemplazar el borrador con el ejemplo seleccionado?"))return;
    saved.value="";name.value="";draft.value=el("map-prompt").textContent;expected.value=recorded?.respuesta_esperada ?? "";
    clearTest();el("proposal").open=true;draft.focus();
  };
  saved.onchange=()=>{
    const stored=saved.value?JSON.parse(localStorage.getItem(saved.value)):null;
    name.value=stored?.nombre ?? "";draft.value=stored?.prompt ?? "";expected.value=stored?.esperada ?? "";
    clearTest();
  };
  for(const input of [name,draft,expected])input.addEventListener("input",clearTest);
  el("save-prompt").onclick=()=>{
    try {
      const key=Taller.guardar("prompts",current());list();saved.value=key;
      status.textContent="Propuesta guardada en este navegador.";
    }catch(e){status.textContent=e.message;}
  };
  el("export-prompt").onclick=()=>{
    try {
      const item=current();
      Taller.descargar(Taller.archivo(item.nombre || "ensayo",".json"),JSON.stringify(item,null,2),"application/json");
      status.textContent="Ensayo preparado. Usa el comando con la ruta del archivo descargado.";
    }catch(e){status.textContent=e.message;}
  };
  el("try-prompt").onclick=async()=>{
    let item;
    try{item=current();}catch(e){status.textContent=e.message;return;}
    const button=el("try-prompt"), controller=new AbortController();
    request=controller;button.disabled=true;answer.hidden=true;status.textContent="Esperando a Ollama local…";
    const timeout=setTimeout(()=>controller.abort(),180000);
    try{
      const res=await fetch("http://127.0.0.1:11434/api/generate",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({model:"gemma3:4b",prompt:item.prompt,stream:false,options:{temperature:0,num_predict:64}}),signal:controller.signal});
      if(!res.ok)throw Error("Ollama respondió HTTP "+res.status+".");
      const result=await res.json();
      if(typeof result.response!=="string")throw Error("Ollama devolvió una respuesta sin texto.");
      answer.textContent=result.response;answer.hidden=false;status.textContent="Respuesta de gemma3:4b a tu ensayo.";
    }catch(e){
      if(!controller.signal.aborted || draft.value===item.prompt)
        status.textContent="No se obtuvo respuesta de Ollama. Comprueba que gemma3:4b esté disponible. Si el navegador bloquea la conexión, descarga el ensayo y usa el comando local.";
    }finally{clearTimeout(timeout);request=null;button.disabled=false;}
  };
  list();command();return show;
}
