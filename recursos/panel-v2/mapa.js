(() => {
  const model = data.mapa;
  const descriptions = {
    successive_halving: ["Successive Halving", "Evalúa una muestra inicial, conserva la mitad con más aciertos acumulados y amplía la muestra en la ronda siguiente."],
    reparto_uniforme_limitado: ["Reparto uniforme", "Divide el presupuesto entre las 32 configuraciones. Cada una recibe el mismo número de preguntas."],
    enumeracion_uniforme: ["Enumeración exhaustiva", "Evalúa cada hoja con todo el lote, en orden de índice, y elige la de mayor precisión."],
    busqueda_coordenadas: ["Búsqueda por coordenadas", "Cambia una categoría a la vez. Compara las opciones de esa categoría y reutiliza las respuestas ya conocidas."],
    backtracking_cota_independiente: ["Backtracking · cota independiente", "Recorre el árbol por prefijos. Si la cota de un prefijo descarta una mejora, omite todas sus hojas."],
    backtracking_cota_generica: ["Backtracking · cota genérica", "Usa una cota superior de precisión de 1. Mientras el mejor resultado sea menor, sigue explorando ramas."]
  };
  const selector = el("map-method"), slider = el("map-step"), tree = el("tree");
  let selected = 0, tick = 0, timer = null;
  const depth = model.categorias.length;
  const trace = () => model.trazas[selector.value];
  const code = i => "C" + String(i).padStart(6,"0");
  for (const id of Object.keys(model.trazas)) selector.add(new Option(descriptions[id][0],id));
  const slots = model.categorias.map((name, pos) => {
    const row = document.createElement("div");
    row.className = "slot";
    const head = document.createElement("div"), title = document.createElement("strong"), controls = document.createElement("div");
    title.textContent = name;
    for (let option=0; option<2; option++) {
      const btn = document.createElement("button");
      btn.textContent = option; btn.type = "button";
      btn.setAttribute("aria-label",name + ", opción " + option);
      btn.onclick = () => {
        const mask = 1 << (depth-1-pos);
        inspect(option ? selected | mask : selected & ~mask);
      };
      controls.append(btn);
    }
    head.append(title,controls);
    const phrase = document.createElement("p"); row.append(head,phrase); el("map-slots").append(row);
    return {phrase, buttons:[...controls.children]};
  });
  const levels = [];
  function point(d,i) {
    if (!d) return [0,0];
    const theta = 2*Math.PI*(i+.5)/(2**d)-Math.PI/2;
    const radius = 33*d+10;
    return [radius*Math.cos(theta),radius*Math.sin(theta)];
  }
  const edges = svgNode("g",{},tree), nodes = svgNode("g",{},tree);
  for(let d=0; d<=depth; d++) {
    const level = [];
    if(d) svgNode("circle",{cx:0,cy:0,r:d*33+10,class:"orbit"},edges);
    for(let i=0;i<2**d;i++) {
      const [x,y]=point(d,i);
      const parent=point(d-1,i>>1);
      const edge=d?svgNode("line",{x1:parent[0],y1:parent[1],x2:x,y2:y,class:"branch"},edges):null;
      const dot=svgNode("circle",{cx:x,cy:y,r:d===depth?4.8:3.7,class:"node"},nodes);
      if(d===depth) {
        const label=svgNode("text",{x:x*1.105,y:y*1.105+3.5,"text-anchor":"middle",class:"leaf-label"},nodes,String(i).padStart(2,"0"));
        const hit=svgNode("circle",{cx:x,cy:y,r:13,fill:"transparent",class:"hit"},nodes);
        svgNode("title",{},hit,code(i)+" · "+i.toString(2).padStart(depth,"0"));
        [label,hit].forEach(node=>node.addEventListener("click",()=>inspect(i)));
      }
      level.push({edge,dot});
    }
    levels.push(level);
  }
  function stop() {
    clearInterval(timer); timer=null; el("map-play").textContent="Reproducir";
  }
  function inspect(i) { stop(); selected=i; render(); }
  function move(to) {
    tick=Math.max(0,Math.min(trace().pasos.length,to));
    selected=tick?trace().pasos[tick-1].indice:0;
    render();
  }
  const mostrarEjemplo=iniciarEnsayos(model,inspect);
  function render() {
    const run=trace(), past=run.pasos.slice(0,tick), visited=new Set(past.map(p=>p.indice));
    const fresh=past.reduce((v,p)=>v+p.nuevas,0), cached=past.reduce((v,p)=>v+p.cache,0);
    let spent=0, completed=null;
    for(const round of run.rondas) {
      spent+=round.consultas_nuevas;
      if(spent>fresh)break;
      completed=round;
    }
    const survivors=new Set(completed?.sobrevivientes_indices || []);
    el("map-survivor-key").hidden=!completed;
    levels.forEach((level,d)=>level.forEach(({dot,edge},i)=>{
      const active=(selected>>(depth-d))===i;
      const seen=[...visited].some(id=>(id>>(depth-d))===i);
      dot.classList.toggle("survivor", d===depth && survivors.has(i));
      for(const node of [dot,edge]) if(node) {node.classList.toggle("seen",seen);node.classList.toggle("picked",active);}
    }));
    slots.forEach(({phrase,buttons},pos)=>{
      const bit=(selected>>(depth-pos-1))&1;
      phrase.textContent=model.opciones[model.categorias[pos]][bit];
      buttons.forEach((btn,i)=>btn.setAttribute("aria-pressed",String(bit===i)));
    });
    el("map-config").textContent=code(selected)+" · "+selected.toString(2).padStart(depth,"0");
    mostrarEjemplo(selected);
    slider.value=tick;
    el("map-position").textContent="Paso "+tick+" / "+run.pasos.length;
    el("map-back").disabled=tick===0;el("map-next").disabled=tick===run.pasos.length;
    const last=tick?"Última visita: "+code(past.at(-1).indice)+". ":"";
    let result="";
    if(tick===run.pasos.length) result=" Ganadora: "+code(run.ganador)+".";
    else if(tick && run.rondas.length){
      let cumulative=0;
      const round=run.rondas.find(r=>(cumulative+=r.consultas_nuevas)>=fresh);
      if(round) result=" Ronda "+round.ronda+".";
    }
    if(completed) result+=" Tras la ronda "+completed.ronda+(survivors.size===1?" queda 1 configuración.":" quedan "+survivors.size+" configuraciones.");
    el("map-status").textContent=last+visited.size+" de "+model.prompts.length+" configuraciones evaluadas · "+fresh+" consultas nuevas · "+cached+" reutilizadas."+result;
  }
  function changeMethod(){
    stop();slider.max=trace().pasos.length;
    el("map-edit-algorithm").href="cuaderno.html?metodo="+encodeURIComponent(selector.value)+"#laboratorio";
    el("map-explanation").textContent=descriptions[selector.value][1];
    el("map-sample").textContent="Semilla "+model.semilla+" · "+model.instancias+" instancias · B = "+trace().presupuesto;
    move(0);
  }
  selector.onchange=changeMethod;
  slider.oninput=()=>{stop();move(Number(slider.value));};
  el("map-back").onclick=()=>{stop();move(tick-1);};
  el("map-next").onclick=()=>{stop();move(tick+1);};
  el("map-play").onclick=()=>{
    if(timer!==null){stop();return;}
    if(tick===trace().pasos.length)move(0);
    el("map-play").textContent="Pausar";
    const advance=()=>{move(tick+1);if(tick===trace().pasos.length)stop();};
    timer=setInterval(advance,550);advance();
  };
  document.addEventListener("visibilitychange",()=>{if(document.hidden)stop();});
  changeMethod();
})();
