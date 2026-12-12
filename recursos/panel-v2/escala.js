(() => {
  const model = data.escala;
  if (!model) return;
  model.metodos.backtracking_cota_independiente='Backtracking · cota del simulador';
  model.metodos.backtracking_cota_generica='Backtracking · caja negra';
  if(model.modo_completo)model.metodos.muestreo_aleatorio='Recorrido aleatorio completo';
  const $ = id => document.getElementById(id);
  const fmt = (v, digits = 0) => v.toLocaleString('es-CO', {maximumFractionDigits: digits});
  const ns = 'http://www.w3.org/2000/svg';
  const colors = {visited:'#b79aff', pruned:'#ec7da9', unseen:'#4e5a75', winner:'#78ffe0'};
  let eventIndex=0, playing=null, previousPath=[], previousKey='';
  let scenario = model.escenarios.at(-1), method = 'backtracking_cota_generica', path = [];
  const options = (select, entries) => {select.replaceChildren(); entries.forEach(([value, label]) => select.add(new Option(label, value)));};
  options($('scale-size'), model.escenarios.map(s => [s.k, `${s.k} opciones × 5 categorías · ${fmt(s.n)} hojas`]));
  $('scale-size').value = scenario.k;
  function chooseMethods() {
    options($('scale-method'), Object.entries(model.metodos).filter(([id]) => scenario.trazas[id]).map(([id,label])=>[id,label+(id==='backtracking_cota_generica'&&scenario.k>8&&!model.modo_completo?' · B=4.096':'')]));
    if (!scenario.trazas[method]) method = 'backtracking_cota_generica';
    $('scale-method').value = method;
    const pills=$('scale-method-pills');pills.replaceChildren();
    for(const [id,label] of Object.entries(model.metodos))if(scenario.trazas[id]){
      const button=document.createElement('button');button.type='button';button.textContent=label;
      button.setAttribute('aria-pressed',id===method?'true':'false');
      button.onclick=()=>{stop();eventIndex=0;method=id;$('scale-method').value=id;render();};
      pills.append(button);
    }
  }
  function completeReplay(){
    const trace=scenario.trazas[method],row=scenario.resultados.find(r=>r.algoritmo===method&&r.semilla===2026);
    if(!model.modo_completo||method!=='backtracking_cota_generica'||!row.completa||row.ramas_podadas||trace.fullDFS)return;
    const k=scenario.k,n=scenario.n,counts=Array.from({length:5},()=>Array(k).fill(0));
    for(const g of scenario.instancias_2026)counts[g.categoria][g.objetivos[g.categoria]]++;
    const scores=new Uint8Array(n),bestAt=new Uint32Array(n),improvements=[];let best=-1,bestId=0;
    for(let id=0;id<n;id++){
      let v=id,score=0;for(let d=4;d>=0;d--){score+=counts[d][v%k];v=Math.floor(v/k);}
      scores[id]=score;if(score>best){best=score;bestId=id;improvements.push(id);}bestAt[id]=bestId;
    }
    const size=depth=>(k**(6-depth)-1)/(k-1);
    const eventFor=index=>{
      let offset=index,prefix=[];
      while(offset>0&&prefix.length<5){offset--;const block=size(prefix.length+1);const child=Math.floor(offset/block);prefix.push(child);offset%=block;}
      const id=range(prefix)[0],previous=id? scores[bestAt[id-1]]/16:-1;
      return prefix.length===5?{tipo:'evaluacion',prefijo:prefix,precision:scores[id]/16,mejor:previous,mejora:scores[id]/16>previous,consultas:(id+1)*16}:{tipo:'expansion',prefijo:prefix,cota:1,mejor:previous,consultas:id*16};
    };
    trace.eventForLeaf=id=>{let event=0;for(const [d,v] of decode(id).entries())event+=1+v*size(d+1);return event;};
    trace.improvements=improvements;trace.bestAt=bestAt;trace.scores=scores;trace.fullDFS=true;
    trace.eventos=new Proxy({length:size(0)},{get:(target,key)=>key==='length'?target.length:eventFor(Number(key))});
    trace.total_eventos=size(0);
  }
  function range(prefix) {
    const block = scenario.k ** (5-prefix.length);
    const index = prefix.reduce((n, value) => n*scenario.k + value, 0);
    return [index*block, (index+1)*block-1];
  }
  function decode(index) {
    const result = Array(5);
    for(let i=4;i>=0;i--){result[i]=index%scenario.k; index=Math.floor(index/scenario.k);}
    return result;
  }
  const overlap = (ranges,a,b) => ranges.reduce((sum,[x,y]) => sum+Math.max(0,Math.min(b,y)-Math.max(a,x)+1),0);
  function stats(prefix) {
    const trace=scenario.trazas[method], [a,b]=range(prefix);
    const visited=overlap(trace.visitadas,a,b);
    const pruned=overlap(trace.podadas,a,b);
    return {a,b,total:b-a+1,visited,pruned,unseen:b-a+1-visited-pruned,winner:trace.ganador>=a&&trace.ganador<=b};
  }
  function svg(tag, attrs, parent, text) {
    const element=document.createElementNS(ns,tag);
    Object.entries(attrs).forEach(([key,value])=>element.setAttribute(key,value));
    if(text!==undefined) element.textContent=text;
    parent.append(element); return element;
  }
  function replayCoverage(){
    const tr=scenario.trazas[method];
    if(tr.fullDFS){const e=tr.eventos[eventIndex],leaves=e.consultas/16;return {visited:leaves?[[0,leaves-1]]:[],pruned:[],active:e.prefijo};}
    const events=tr.eventos||[],visited=new Map(),pruned=[];
    for(let i=0;i<=eventIndex&&i<events.length;i++){
      const e=events[i];
      if(e.tipo==='poda')pruned.push(range(e.prefijo));
      if(e.tipo==='consulta'||e.tipo==='evaluacion'){
        const interval=range(e.prefijo);
        visited.set(interval[0],interval);
      }
    }
    return {visited:[...visited.values()],pruned,active:events[eventIndex]?.prefijo||[]};
  }
  function renderTree() {
    const tree=$('scale-tree'),key=scenario.k+method;
    const changed=key===previousKey&&path.join('.')!==previousPath.join('.');
    const focusedPrefix=tree.contains(document.activeElement)?document.activeElement.dataset.prefix:undefined;
    tree.replaceChildren();
    const layer=svg('g',{},tree);
    const state=replayCoverage(),k=scenario.k,remaining=5-path.length;
    const active=p=>state.active.length&&p.length<=state.active.length&&p.every((v,i)=>v===state.active[i]);
    const observed=(group,p,x,y,r)=>{
      if(p.length<=state.active.length&&p.every((v,i)=>v===state.active[i])){
        svg('circle',{cx:x,cy:y,r,fill:'#ffda80','pointer-events':'none',class:'scale-observed'},group);
      }
    };
    const visual=p=>{
      const [a,b]=range(p),seen=overlap(state.visited,a,b),cut=overlap(state.pruned,a,b);
      const current=scenario.trazas[method].eventos?.[eventIndex];
      return current?.tipo==='poda'&&p.join('.')===current.prefijo.join('.')?colors.pruned:active(p)?'#ffda80':cut&&cut===b-a+1?colors.pruned:seen?colors.visited:cut?colors.pruned:colors.unseen;
    };
    const selectable=(group,p)=>{const enter=()=>{stop();path=[...p];render();};group.onclick=enter;group.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();enter();}};};
    let total=1,depth=0;
    if(!path.length){
      while(depth<5&&total+k**(depth+1)<=600){depth++;total+=k**depth;}
      for(let d=1;d<=depth;d++)svg('circle',{cx:0,cy:0,r:220*d/depth,fill:'none',stroke:'#353950','stroke-dasharray':'2 5'},layer);
      const lines=svg('g',{'pointer-events':'none'},layer),nodes=svg('g',{},layer);
      function draw(prefix,d,from,start,end){
        if(d>depth)return;
        for(let i=0;i<k;i++){
          const next=prefix.concat(i),a=start+(end-start)*i/k,b=start+(end-start)*(i+1)/k;
          const angle=(a+b)/2-Math.PI/2,r=220*d/depth,x=Math.cos(angle)*r,y=Math.sin(angle)*r;
          const chosen=d===1&&$('scale-child').value!==''&&Number($('scale-child').value)===i;
          const color=visual(next);
          svg('line',{x1:from[0],y1:from[1],x2:x,y2:y,stroke:color,'stroke-opacity':.5},lines);
          const g=svg('g',{class:'scale-node','data-prefix':next.join('.'),role:'button',tabindex:0,'aria-label':model.categorias[d-1]+' opción '+(i+1)},nodes);
          svg('circle',{cx:x,cy:y,r:d===depth?Math.max(2,Math.min(4,430/k**depth)):5,fill:color,stroke:chosen?'#78ffe0':'none','stroke-width':chosen?3:0},g);
          svg('circle',{cx:x,cy:y,r:Math.max(4,Math.min(10,500/k**depth)),fill:'transparent'},g);
          if(d===1)svg('text',{x:x+Math.cos(angle)*13,y:y+Math.sin(angle)*13+3,'text-anchor':'middle',fill:chosen?'#78ffe0':'#cdd5ef'},g,i+1);
          selectable(g,next);draw(next,d+1,[x,y],a,b);
        }
      }
      draw([],1,[0,0],0,2*Math.PI);
      svg('circle',{cx:0,cy:0,r:28,fill:'#121827',stroke:'#8d90b8'},layer);
      svg('text',{x:0,y:4,'text-anchor':'middle',class:'center-sub'},layer,'RAÍZ');
    }else{
      // Cada órbita agrupa las alternativas de un nivel. Las conexiones se
      // reservan para la ruta abierta y sus hijos, para evitar cruces.
      const lines=svg('g',{'pointer-events':'none'},layer),nodes=svg('g',{},layer);
      const xs=Array.from({length:path.length+1},(_,i)=>-140+i*(120/path.length));
      for(let d=0;d<=path.length;d++){
        const prefix=path.slice(0,d),x=xs[d];
        if(d){
          const parent=path.slice(0,d-1),radius=x+140;
          svg('circle',{cx:-140,cy:0,r:radius,fill:'none',stroke:'#697595','stroke-opacity':.58,class:'scale-orbit'},lines);
          for(let i=0;i<k;i++){
            if(i===path[d-1])continue;
            const angle=2*Math.PI*((i-path[d-1]+k)%k)/k;
            const sx=-140+radius*Math.cos(angle),y=radius*Math.sin(angle),sibling=parent.concat(i),color=visual(sibling);
            const other=svg('g',{class:'scale-node scale-sibling','data-prefix':sibling.join('.'),role:'button',tabindex:0,'aria-label':`Abrir ${model.categorias[d-1]} opción ${i+1}`},nodes);
            svg('circle',{cx:sx,cy:y,r:3,fill:color},other);
            svg('circle',{cx:sx,cy:y,r:6,fill:'transparent'},other);
            if(d===path.length)svg('text',{x:sx+5,y:y+3,'font-size':7,fill:'#b9c7d9'},other,String(i+1));
            svg('title',{},other,`${model.categorias[d-1]} · opción ${i+1} · ${fmt(stats(sibling).total)} hojas`);
            selectable(other,sibling);
          }
          svg('line',{x1:xs[d-1],y1:0,x2:x,y2:0,stroke:'#78ffe0','stroke-width':3},lines);
        }
        const g=svg('g',{class:'scale-node','data-prefix':prefix.join('.'),role:'button',tabindex:0,'aria-label':d?model.categorias[d-1]+' opción '+(path[d-1]+1):'Raíz'},nodes);
        svg('circle',{cx:x,cy:0,r:d===path.length?12:8,fill:d===path.length?'#78ffe0':'#182b36',stroke:'#78ffe0','stroke-width':2},g);
        observed(g,prefix,x,0,d===path.length?6:3);
        svg('text',{x,y:-16,'text-anchor':'middle',fill:'#d7f9ee'},g,d?`${d}. ${path[d-1]+1}`:'RAÍZ');
        selectable(g,prefix);
      }
      const fx=xs.at(-1);
      if(remaining){
        const nextX=155,spacing=Math.min(17,380/Math.max(1,k-1));
        for(let i=0;i<k;i++){
          const child=path.concat(i),y=(i-(k-1)/2)*spacing,color=visual(child),chosen=$('scale-child').value!==''&&i===Number($('scale-child').value);
          svg('path',{d:`M${fx},0 C${fx+90},0 ${nextX-70},${y} ${nextX},${y}`,fill:'none',stroke:chosen?'#78ffe0':color,'stroke-width':chosen?2.8:1,'stroke-opacity':chosen?1:.65},lines);
          const g=svg('g',{class:'scale-node','data-prefix':child.join('.'),role:'button',tabindex:0,'aria-label':model.categorias[path.length]+' opción '+(i+1)},nodes);
          svg('circle',{cx:nextX,cy:y,r:chosen?7:5,fill:color,stroke:chosen?'#78ffe0':'none','stroke-width':2},g);
          observed(g,child,nextX,y,3);
          const leaves=k**(remaining-1);
          svg('text',{x:nextX+12,y:y+4,fill:chosen?'#78ffe0':'#cbd5e7'},g,`${i+1} · ${fmt(leaves)} ${leaves===1?'hoja':'hojas'}`);
          selectable(g,child);
        }
      }else{
        svg('text',{x:25,y:-22,fill:'#78ffe0','font-size':15},nodes,`C${String(range(path)[0]).padStart(6,'0')}`);
        svg('text',{x:25,y:2,fill:'#c7d5e8'},nodes,'Hoja completa · cinco decisiones');
      }
    }
    if(changed&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
      layer.animate([{opacity:.65},{opacity:1}],{duration:160,easing:'ease-out'});
    }
    if(focusedPrefix!==undefined) layer.querySelector(`[data-prefix="${focusedPrefix}"]`)?.focus({preventScroll:true});
    previousPath=[...path];previousKey=key;
    renderContext();renderDecision();
    $('scale-view').textContent=path.length?`Ruta visible: raíz → ${path.map((v,i)=>model.categorias[i]+' '+(v+1)).join(' → ')}. Cada órbita muestra las alternativas bajo el padre de ese nivel; pulsa un punto para cambiar de rama. Las opciones siguientes se abren a la derecha. ${remaining?'Elige una opción a la derecha para continuar.':'Ésta es la hoja seleccionada.'}`:`${fmt(total)} nodos de ${depth} niveles. Elige Rol en el gráfico o en el inspector; la opción elegida se marca en verde.`;
  }
  function median(values){const a=[...values].sort((x,y)=>x-y);return a[Math.floor(a.length/2)];}
  function renderResults() {
    const all=scenario.resultados, groups=Object.keys(model.metodos).filter(id=>scenario.trazas[id]).map(id=>({id,rows:all.filter(r=>r.algoritmo===id)}));
    $('scale-protocol').textContent=`5 semillas (2026–2030) · 16 instancias de búsqueda · 64 reservadas por corrida. Tiempos y consultas: medianas. Árbol: corrida con semilla 2026. Catálogo implícito de ${fmt(scenario.n)} configuraciones.`;
    const table=$('scale-results');table.replaceChildren();
    const head=table.createTHead().insertRow();
    ['Método','Límite de consultas','Consultas','Tiempo (ms)','Hojas consultadas','Precisión búsqueda','Óptimo del lote','Terminadas / 5','Óptimos / 5','Brecha media','Precisión reservada'].forEach(label=>{const th=document.createElement('th');th.scope='col';th.textContent=label;head.append(th);});
    const body=table.createTBody(), bars=$('scale-bars');bars.replaceChildren();
    const note=document.createElement('p');note.className='scale-bar-note';note.textContent='Consultas nuevas · barras en escala logarítmica (log₁₀(1 + consultas)).';bars.append(note);
    const max=Math.max(...groups.map(g=>median(g.rows.map(r=>r.consultas))));
    groups.forEach(({id,rows})=>{
      const mean=key=>rows.reduce((s,r)=>s+r[key],0)/rows.length;
      const cost=median(rows.map(r=>r.consultas));
      const tr=body.insertRow();if(id===method) tr.className='selected';
      [model.metodos[id],fmt(rows[0].presupuesto),fmt(cost),fmt(median(rows.map(r=>r.segundos))*1000,3),fmt(median(rows.map(r=>r.hojas))),`${fmt(mean('precision')*100,2)} %`,`${fmt(mean('optimo')*100,2)} %`,`${rows.filter(r=>r.completa).length} / 5`,`${rows.filter(r=>r.es_optimo).length} / 5`,`${fmt(mean('brecha')*100,2)} pp`,`${fmt(mean('precision_reservada')*64,1)} / 64 (${fmt(mean('precision_reservada')*100,2)} %)`].forEach(value=>tr.insertCell().textContent=value);
      const row=document.createElement('div');row.className='scale-bar-row'+(id===method?' selected':'');
      const name=document.createElement('span');name.textContent=model.metodos[id];const track=document.createElement('div'),bar=document.createElement('i');bar.style.width=(100*Math.log10(1+cost)/Math.log10(1+max))+'%';track.append(bar);const count=document.createElement('strong');count.textContent=fmt(cost);row.append(name,track,count);bars.append(row);
    });
    scenario.omitidos.forEach(id=>{const tr=body.insertRow();tr.insertCell().textContent=model.metodos[id];const td=tr.insertCell();td.colSpan=10;td.textContent='No ejecutado a este tamaño · requiere recorrer el catálogo completo';});
    $('scale-omitted').textContent=model.modo_completo?'Todos los métodos se ejecutaron con límite N × 16. Enumeración y reparto comprueban todas las parejas; las heurísticas terminan según su política.':scenario.omitidos.length?'Las filas omitidas no tienen tiempos ni resultados estimados. El catálogo de millones sí fue usado por los cuatro métodos de las filas medidas; la poda genérica muestra su parada por presupuesto.':'Los siete métodos se ejecutaron sobre este tamaño; los presupuestos de las políticas son diferentes y aparecen en la tabla.';
  }
  function render(nextChoice='') {
    completeReplay();
    const s=stats(path), trace=scenario.trazas[method], row=scenario.resultados.find(r=>r.algoritmo===method&&r.semilla===2026);
    const metrics=$('scale-metrics'); metrics.replaceChildren();
    [[scenario.n,'Configuraciones posibles'],[scenario.n*model.m,'Consultas de una enumeración completa'],[row.consultas,'Consultas reales · método seleccionado'],[row.hojas,'Hojas consultadas · semilla 2026']].forEach(([value,label])=>{const box=document.createElement('div'),strong=document.createElement('strong'),span=document.createElement('span');strong.textContent=fmt(value);span.textContent=label;box.append(strong,span);metrics.append(box);});
    $('scale-path').textContent=path.length?path.map((v,i)=>model.categorias[i]+' '+(v+1)).join(' / '):'RAÍZ / Todas las combinaciones';
    $('scale-up').disabled=!path.length;$('scale-root').disabled=!path.length;
    $('scale-branch').textContent=path.length===5?'C'+String(s.a).padStart(6,'0'):`${fmt(s.total)} hojas en esta rama`;
    $('scale-description').textContent=path.length===5?(scenario.k===20?'Configuración completa. Abre su texto en la biblioteca de 20 opciones. Las métricas de esta vista proceden del simulador numérico.':'Configuración del simulador numérico. La biblioteca textual tiene su propia indexación con 20 opciones por categoría.'):`Has fijado ${path.length} de 5 decisiones. Cada rama siguiente añade una opción de ${model.categorias[path.length]}.`;
    const coverage=$('scale-coverage');coverage.replaceChildren();
    [['Consultadas',s.visited],['Podadas con cota',s.pruned],['Sin consultar, sin prueba de poda',s.unseen]].forEach(([label,value])=>{const line=document.createElement('div');line.className='scale-coverage-row';const span=document.createElement('span'),strong=document.createElement('strong');span.textContent=label;strong.textContent=fmt(value);line.append(span,strong);coverage.append(line);});
    options($('scale-child'),path.length<5?[['','Elige una opción para resaltarla'],...Array.from({length:scenario.k},(_,i)=>[i,`${model.categorias[path.length]} · opción ${i+1}${scenario.k===20?' · '+data.textual.opciones[path.length][i]:''}`])]:[['','Configuración completa']]);
    $('scale-child').value=nextChoice;
    $('scale-child').disabled=path.length===5;
    const instructions=$('scale-instructions');instructions.replaceChildren();
    if(scenario.k===20){
      const title=document.createElement('p');title.className='kicker';title.textContent='Instrucciones de la ruta';instructions.append(title);
      path.forEach((v,i)=>{const item=document.createElement('p');item.className='scale-instruction';item.textContent=`${model.categorias[i]} ${v+1} · ${data.textual.opciones[i][v]}`;instructions.append(item);});
      const preview=document.createElement('p');preview.id='scale-option-preview';preview.className='scale-instruction preview';instructions.append(preview);
    }else{const note=document.createElement('p');note.className='hint';note.textContent='Este tamaño corresponde al simulador numérico. Los textos versionados de 20 opciones por categoría están disponibles en K = 20.';instructions.append(note);}
    updateOptionPreview();
    $('scale-execution').textContent=`Corrida registrada: python ejecutar_escala.py ${model.modo_completo?'--completo':''} · método ${method} · K=${scenario.k} · semilla 2026. Datos: resultados/escala.csv y resultados/escala.json. El selector lee ese registro; para crear corridas nuevas ejecuta el comando y regenera V2.`;
    $('scale-leaf').textContent=`Ganador de esta corrida: C${String(trace.ganador).padStart(6,'0')} · precisión ${fmt(row.precision*100,2)} % · óptimo del lote ${fmt(row.optimo*100,2)} %. ${row.es_optimo?'Iguala el óptimo de búsqueda.':'No alcanza el óptimo de búsqueda.'} ${row.completa?'Política terminada.':'Búsqueda incompleta por presupuesto.'}`;
    const inspected=path.length===5?s.a:trace.ganador;
    const selected=decode(inspected),goals=scenario.instancias_2026||[];
    const matches=goals.filter(i=>i.objetivos[i.categoria]===selected[i.categoria]);
    const evidenceSource=path.length===5&&!s.visited
      ? (s.pruned?'El método podó esta hoja.':'El método no consultó esta hoja.')+' La comprobación de abajo se calcula aparte.'
      : 'La tabla comprueba el lote de búsqueda completo, aunque el método haya usado una muestra para elegir.';
    $('scale-evidence').textContent=`${path.length===5?'Hoja seleccionada':'Ganador de la corrida'} C${String(inspected).padStart(6,'0')} = [${selected.map(v=>v+1).join(', ')}]. Acierta ${matches.length} de 16 instancias del simulador. ${evidenceSource}`;
    const evidenceTable=$('scale-instances');evidenceTable.replaceChildren();
    const head=evidenceTable.createTHead().insertRow();['Instancia','Categoría evaluada','Opción objetivo','Coincide','Resultado binario (0/1)'].forEach(label=>{const th=document.createElement('th');th.textContent=label;head.append(th);});
    const body=evidenceTable.createTBody();for(const i of goals){const hit=i.objetivos[i.categoria]===selected[i.categoria],tr=body.insertRow();[String(i.id+1),model.categorias[i.categoria],String(i.objetivos[i.categoria]+1),hit?'Sí':'No',hit?'1 (acierto)':'0 (fallo)'].forEach(value=>tr.insertCell().textContent=value);if(hit)tr.className='selected';}
    const opt=scenario.optimos_2026||[];
    const limits=model.categorias.map((name,pos)=>{const counts=Array(scenario.k).fill(0);goals.filter(g=>g.categoria===pos).forEach(g=>counts[g.objetivos[pos]]++);return name+': máximo '+Math.max(...counts)+' de '+counts.reduce((a,b)=>a+b,0);});
    $('scale-optima').textContent=`Óptimo guardado para esta semilla: ${opt.length} configuraciones empatan con ${opt[0]?.aciertos??0}/16 aciertos (${fmt(row.optimo*100,2)} %). ${opt.slice(0,8).map(v=>'C'+String(v.indice).padStart(6,'0')).join(', ')}${opt.length>8?'…':''}. ${limits.join('; ')}. Una hoja fija una opción por categoría: las instancias con objetivos distintos compiten entre sí. El 0 significa que sí se evaluó y no coincidió; no significa respuesta ausente. ${model.modo_completo?'El máximo se contrastó con enumeración completa en este tamaño.':'Referencia analítica del simulador.'}`;
    $('scale-work').textContent=method.startsWith('backtracking')?`${fmt(row.nodos_visitados)} nodos visitados · ${fmt(row.operaciones_cota)} comparaciones para calcular cotas · ${fmt(row.ramas_podadas)} ramas podadas. Las ${fmt(row.hojas)} hojas consultadas son sólo las configuraciones completas evaluadas.${!model.modo_completo&&method==='backtracking_cota_generica'&&row.ramas_podadas===0?' La cota genérica siempre permite hasta 100 %: aquí no prueba que ninguna rama pueda descartarse. Con B = 4.096 evalúa las primeras 256 hojas lexicográficas; el muestreo usa el mismo B para 256 hojas elegidas aleatoriamente. Gastar lo mismo no implica recorrer lo mismo.':' '}`:'Las hojas sin consultar no tienen una prueba de descarte. La precisión 0 % es un resultado medido; no un dato ausente.';
    $('scale-editor').href=`cuaderno.html?metodo=${method}#laboratorio`;
    $('scale-textual').hidden=scenario.k!==20||path.length!==5;
    $('scale-textual').onclick=()=>window.dispatchEvent(new CustomEvent('textual-config',{detail:s.a}));
    renderTree();renderResults();
    for(const pill of $('scale-method-pills').children)pill.setAttribute('aria-pressed',pill.textContent===model.metodos[method]?'true':'false');
  }
  function updateOptionPreview(){const preview=$('scale-option-preview');if(preview&&path.length<5)preview.textContent=$('scale-child').value===''?'Elige una opción para ver su instrucción.':`Siguiente opción resaltada · ${data.textual.opciones[path.length][Number($('scale-child').value)]}`;$('scale-enter').disabled=path.length===5||$('scale-child').value==='';}
  $('scale-size').addEventListener('change',()=>{stop();eventIndex=0;scenario=model.escenarios.find(s=>s.k===Number($('scale-size').value));path=[];chooseMethods();render();});
  $('scale-method').addEventListener('change',()=>{stop();eventIndex=0;method=$('scale-method').value;render();});
  $('scale-up').onclick=()=>{stop();path.pop();render();};$('scale-root').onclick=()=>{stop();path=[];render();};
  $('scale-child').onchange=()=>{updateOptionPreview();renderTree();};
  $('scale-enter').onclick=()=>{if(path.length<5&&$('scale-child').value!==''){stop();path.push(Number($('scale-child').value));render();}};
  $('scale-winner').onclick=()=>{stop();path=decode(scenario.trazas[method].ganador);render();};
  function renderContext(){
    const mini=$('scale-overview');mini.replaceChildren();
    const active=scenario.trazas[method].eventos?.[eventIndex]?.prefijo||[];
    const point=(v,d)=>{const a=2*Math.PI*(v+.5)/scenario.k-Math.PI/2;return [10*d*Math.cos(a),10*d*Math.sin(a)];};
    for(let d=1;d<=5;d++){
      svg('circle',{r:10*d,fill:'none',stroke:'#35405b'},mini);
      for(let i=0;i<scenario.k;i++){
        const [x,y]=point(i,d);
        svg('circle',{cx:x,cy:y,r:1.3,fill:'#4e5a75'},mini);
      }
    }
    for(const [route,color,offset] of [[path,'#78ffe0',0],[active,'#ffda80',1]]){
      let prev=[0,0];route.forEach((v,i)=>{
        const [x,y]=point(v,i+1);
        svg('line',{x1:prev[0],y1:prev[1],x2:x,y2:y,stroke:color,'stroke-width':offset?1:3,'stroke-dasharray':offset?'2 2':'none'},mini);
        svg('circle',{cx:x,cy:y,r:offset?2:4,fill:offset?color:'none',stroke:color},mini);
        prev=[x,y];
      });
    }
    svg('circle',{r:4,fill:'#ffda80',stroke:'#78ffe0','stroke-width':2},mini);
    const description=mini.parentElement.querySelector('p');
    description.textContent='Tu ruta (borde verde): '+(path.map(v=>v+1).join(' → ')||'raíz')+' · Decisión (centro amarillo): '+(active.map(v=>v+1).join(' → ')||'raíz')+'. Anillos: Rol → Estrategia → Formato → Verificación → Recordatorio.';
    const crumbs=$('scale-breadcrumbs');crumbs.replaceChildren();
    for(let i=0;i<=path.length;i++){
      const button=document.createElement('button');button.textContent=i?model.categorias[i-1]+' '+(path[i-1]+1):'Raíz';button.onclick=()=>{stop();path=path.slice(0,i);render();};crumbs.append(button);
    }
  }
  function renderDecision(){
    const trace=scenario.trazas[method],events=trace.eventos||[],e=events[eventIndex];
    $('scale-event').max=Math.max(0,events.length-1);$('scale-event').value=eventIndex;
    $('scale-prev').disabled=!eventIndex;$('scale-next').disabled=eventIndex>=events.length-1;
    $('scale-event-position').textContent=`Paso ${eventIndex+1} / ${fmt(events.length)} ${trace.fullDFS?'del recorrido completo':'registrado'}${trace.total_eventos>events.length?` · primeros ${fmt(events.length)} de ${fmt(trace.total_eventos)} eventos; no es la traza completa`:''}`;
    if(!e){$('scale-decision').textContent='Sin registro de decisiones.';return;}
    const route=e.prefijo.length?e.prefijo.map((v,i)=>model.categorias[i]+' '+(v+1)).join(' → '):'Raíz';
    const pct=v=>v<0?'sin candidato aún':fmt(v*100,2)+' %';
    let text='';
    if(e.tipo==='poda')text=`PODA: cota ${pct(e.cota)} ≤ mejor ${pct(e.mejor)}. Esta rama no puede mejorar el resultado; descarta ${fmt(e.hojas)} hojas. En empate conserva la hoja lexicográfica anterior.`;
    if(e.tipo==='expansion')text=`EXPANDE: cota ${pct(e.cota)}; mejor ${pct(e.mejor)}. Aún puede mejorar: visita las opciones en orden lexicográfico.`;
    if(e.tipo==='evaluacion')text=`EVALÚA: precisión ${pct(e.precision)} frente al mejor anterior ${pct(e.mejor)}. ${e.mejora?'Actualiza la mejor configuración.':'Conserva la mejor configuración anterior.'}`;
    if(e.tipo==='limite')text=`PARADA: presupuesto insuficiente para otra hoja completa. Mejor ${pct(e.mejor)}; no certifica el óptimo.`;
    if(e.tipo==='consulta')text=`CONSULTA: ${e.aciertos}/${e.muestra} aciertos en este bloque; ${e.nuevas} consultas nuevas y ${e.cache} reutilizadas. Este bloque no representa necesariamente toda la evaluación del candidato.`;
    $('scale-decision').textContent=route+' · '+text+` Consultas acumuladas: ${fmt(e.consultas)}.`;
    const leaves=e.consultas/16;
    const previous=trace.fullDFS?(leaves?[{precision:trace.scores[trace.bestAt[leaves-1]]/16,prefijo:decode(trace.bestAt[leaves-1])}]:[]):events.slice(0,eventIndex+1).filter(item=>item.tipo==='evaluacion');
    const best=previous.reduce((acc,item)=>item.precision>acc.precision?{precision:item.precision,prefijo:item.prefijo}:acc,{precision:-1,prefijo:[]});
    $('scale-best-now').textContent=method.startsWith('backtracking')?`Mejor hoja registrada hasta aquí: ${best.precision<0?'ninguna':`C${String(range(best.prefijo)[0]).padStart(6,'0')} con ${fmt(best.precision*16,0)}/16 aciertos (${fmt(best.precision*100,2)} %)`}. Óptimo comprobable del lote: ${scenario.optimos_2026?.[0]?.aciertos??0}/16. El recorrido es en profundidad: al terminar una rama, vuelve al padre y prueba la siguiente. ${method==='backtracking_cota_independiente'?'La cota de esta variante lee los objetivos internos; una cota 0 % prueba que ninguna instancia puede acertar en ese subárbol.':'Esta variante no lee objetivos internos: su cota es siempre 100 % hasta encontrar una hoja perfecta. Una parada por presupuesto deja la búsqueda incompleta.'}`:'El registro muestra consultas observadas; la decisión interna de cada heurística se resume debajo. El óptimo del lote se calcula aparte para comparar resultados.';
    const policies={enumeracion_uniforme:'Recorre todas las hojas y conserva la mayor precisión.',backtracking_cota_independiente:'Esta cota conoce la opción objetivo y la categoría que evalúa cada instancia. Una rama sólo se poda cuando su máximo posible no supera al mejor; las hojas evaluadas y los nodos examinados son contadores distintos.',backtracking_cota_generica:'Cota constante 100 %. Si el mejor es menor, no puede descartar la rama y recorre todas las hojas con presupuesto completo.',successive_halving:'Ordena por aciertos acumulados, conserva la mejor mitad y aumenta la muestra. Empates por menor índice.',busqueda_coordenadas:'Fija cuatro categorías y prueba las opciones de la quinta. Acepta el mejor resultado de esa coordenada; empates por menor opción. Puede quedar en una meseta de ceros.',reparto_uniforme_limitado:'Evalúa la misma muestra para cada hoja; no poda regiones.',muestreo_aleatorio:'Selecciona índices al azar sin reemplazo, con semilla fija; evalúa cada uno en el lote completo. Las hojas omitidas no están descartadas por una prueba.'};
    const upcoming=trace.fullDFS?trace.improvements.filter(id=>trace.eventForLeaf(id)>eventIndex).map(id=>({tipo:'evaluacion',mejora:true})):events.slice(eventIndex+1);
    $('scale-next-prune').disabled=!upcoming.some(item=>item.tipo==='poda');
    $('scale-next-better').disabled=!upcoming.some(item=>item.tipo==='evaluacion'&&item.mejora);
    $('scale-policy').textContent=(trace.fullDFS?'Recorrido completo: cada paso se reconstruye del orden DFS determinista y los resultados binarios de la corrida exhaustiva verificada. ':'')+policies[method]+(trace.rondas?.length?' Rondas: '+trace.rondas.map(r=>`${r.candidatos_evaluados} → ${r.sobrevivientes} candidatos`).join('; '):'')+(trace.pasadas?.length?' Pasadas: '+trace.pasadas.map(r=>`${r.cambios} cambios`).join('; '):'');
  }
  function stop(){if(playing)clearInterval(playing);playing=null;$('scale-play').textContent='Reproducir decisiones';}
  function step(value){
    const events=scenario.trazas[method].eventos||[],max=events.length-1;
    eventIndex=Math.max(0,Math.min(max,value));
    const prefix=events[eventIndex]?.prefijo||[];
    path=prefix.slice(0,-1);
    render(prefix.length?String(prefix.at(-1)):'');
  }
  $('scale-event').oninput=()=>{stop();step(Number($('scale-event').value));};
  $('scale-prev').onclick=()=>{stop();step(eventIndex-1);};$('scale-next').onclick=()=>{stop();step(eventIndex+1);};
  function jump(type){stop();const trace=scenario.trazas[method];if(trace.fullDFS){const id=trace.improvements.find(id=>trace.eventForLeaf(id)>eventIndex);if(type!=='poda'&&id!==undefined)step(trace.eventForLeaf(id));return;}const events=scenario.trazas[method].eventos||[];const found=events.findIndex((e,i)=>i>eventIndex&&(type==='poda'?e.tipo==='poda':e.tipo==='evaluacion'&&e.mejora));if(found>=0)step(found);}
  $('scale-next-prune').onclick=()=>jump('poda');$('scale-next-better').onclick=()=>jump('mejora');
  $('scale-play').onclick=()=>{if(playing){stop();return;}if(eventIndex>=(scenario.trazas[method].eventos||[]).length-1)eventIndex=0;$('scale-play').textContent='Pausar';playing=setInterval(()=>{step(eventIndex+1);if(eventIndex>=(scenario.trazas[method].eventos||[]).length-1)stop();},650);};
  $('scale-focus-event').onclick=()=>step(eventIndex);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});
  chooseMethods();render();
})();
