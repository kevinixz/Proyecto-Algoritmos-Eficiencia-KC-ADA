(() => {
  const model=data.textual, $=id=>document.getElementById(id);
  const picks=[], banco=model.preguntas;let request=null;
  const q=()=>banco.find(q=>q.id==$('textual-question').value);
  model.categorias.forEach((name,i)=>{
    const label=document.createElement('label');label.textContent=name;
    const select=document.createElement('select');select.setAttribute('aria-label',name+' textual');
    model.opciones[i].forEach((text,j)=>select.add(new Option(`${j+1}. ${text}`,j)));
    label.append(select);$('textual-slots').append(label);picks.push(select);select.onchange=render;
    $('textual-category').add(new Option(name,i));
  });
  banco.forEach(q=>$('textual-question').add(new Option(`${q.id} · ${q.conjunto} · ${q.pregunta}`,q.id)));
  const options=()=>picks.map(s=>Number(s.value));
  const index=()=>options().reduce((s,v)=>s*20+v,0);
  function render(){
    if(request) request.abort();
    const values=options(),question=q();
    $('textual-id').textContent=`C${String(index()).padStart(6,'0')} · ${values.map(v=>v+1).join(' / ')} · biblioteca ${model.version}`;
    $('textual-prompt').textContent=['Resuelve la tarea. El contrato de Formato determina la presentación; no muestres explicaciones ni revisiones.',...values.map((v,i)=>model.opciones[i][v]),'Pregunta: '+question.pregunta,'Respuesta:'].join('\n');
    $('textual-contract').textContent=model.formatos[values[2]].texto;
    $('textual-expected').textContent='Valor esperado calculado: '+question.esperada+'. Es la solución de referencia, no una respuesta del modelo. La salida real aparece sólo al consultar Ollama o pegar una respuesta.';
    $('textual-split').textContent=`${question.conjunto==='busqueda'?'Búsqueda':'Reservado'} · familia ${question.familia}.`;
    $('textual-answer').value='';$('textual-verdict').replaceChildren();$('textual-status').textContent='Sin respuesta del modelo en este ensayo. La vista previa muestra el prompt y la solución esperada; aún no se ha elegido un ganador textual.';
  }
  function evaluate(answer,format,expected){
    const text=answer.replace(/\r\n/g,'\n').trim();let value='',valid=false;
    try{
      if(format.tipo==='envoltura'){
        valid=text.startsWith(format.prefijo)&&text.endsWith(format.sufijo)&&text.length>=format.prefijo.length+format.sufijo.length;
        if(valid)value=text.slice(format.prefijo.length,format.sufijo?-format.sufijo.length:undefined);
      }else{
        const obj=JSON.parse(text);
        if(format.tipo==='objeto'){
          valid=/^\{\s*"respuesta"\s*:\s*"(?:[^"\\\u0000-\u001f]|\\.)*"\s*\}$/.test(text)&&obj!==null&&typeof obj==='object'&&!Array.isArray(obj)&&Object.keys(obj).length===1&&typeof obj.respuesta==='string';
          if(valid)value=obj.respuesta;
        }else if(format.tipo==='array'){valid=Array.isArray(obj)&&obj.length===1&&typeof obj[0]==='string';if(valid)value=obj[0];}
        else if(format.tipo==='cadena'){valid=typeof obj==='string';if(valid)value=obj;}
      }
    }catch{}
    const content=valid&&value.normalize('NFC')===expected.normalize('NFC');
    return {formato:valid,contenido:content,acierto:valid&&content,valor_extraido:value};
  }
  function check(){
    const verdict=evaluate($('textual-answer').value,model.formatos[options()[2]],q().esperada);
    const area=$('textual-verdict');area.replaceChildren();
    [['Formato válido',verdict.formato],['Contenido exacto extraído',verdict.contenido],['Cumple ambas condiciones',verdict.acierto]].forEach(([label,pass])=>{
      const p=document.createElement('p');p.textContent=(pass?'✓ ':'✗ ')+label;p.style.color=pass?'#91ffe0':'#ffafbd';area.append(p);
    });
    const p=document.createElement('p');p.className='hint';p.textContent='Valor extraído: '+JSON.stringify(verdict.valor_extraido)+'. Se tolera espacio exterior; el contenido distingue mayúsculas y signos.';area.append(p);
    return verdict;
  }
  $('textual-check').onclick=()=>{check();$('textual-status').textContent='Comprobación local de la respuesta pegada. Sin consultas al modelo.';};
  $('textual-answer').oninput=()=>$('textual-verdict').replaceChildren();
  $('textual-question').onchange=render;
  function openIndex(value){for(let i=4;i>=0;i--){picks[i].value=value%20;value=Math.floor(value/20);}render();}
  $('textual-random').onclick=()=>openIndex(Math.floor(Math.random()*model.total));
  window.addEventListener('textual-config',e=>{openIndex(e.detail);$('textual').scrollIntoView({behavior:'smooth'});});
  $('textual-export').onclick=()=>{
    const ensayo={version:model.version,indice:index(),opciones:options(),pregunta:q(),prompt:$('textual-prompt').textContent,respuesta:$('textual-answer').value,evaluacion:check()};
    Taller.descargar(`ensayo-textual-${index()}.json`,JSON.stringify(ensayo,null,2),'application/json');
    $('textual-status').textContent='Ensayo descargado. Puedes verificarlo con: python ejecutar_catalogo_textual.py --evaluar "ruta/al/ensayo.json"';
  };
  $('textual-run').onclick=async()=>{
    const button=$('textual-run'), controller=new AbortController();request=controller;button.disabled=true;
    $('textual-answer').value='';$('textual-verdict').replaceChildren();$('textual-status').textContent='Esperando a gemma3:4b en Ollama local…';
    const timer=setTimeout(()=>controller.abort(),60000);
    try{
      const response=await fetch('http://127.0.0.1:8765/api/generate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({model:'gemma3:4b',prompt:$('textual-prompt').textContent,stream:false,options:{temperature:0,num_predict:128}}),signal:controller.signal});
      if(!response.ok)throw Error('HTTP '+response.status);
      const result=await response.json();if(typeof result.response!=='string')throw Error(result.error||'Respuesta de Ollama incompleta');
      if(controller.signal.aborted)return;
      $('textual-answer').value=result.response;check();$('textual-status').textContent='Respuesta recibida de Ollama y evaluada. Descarga el ensayo para conservarla.';
    }catch(error){if(request===controller)$('textual-status').textContent='No se obtuvo una respuesta: '+error.message+'. Ejecuta python servir_panel_v2.py y comprueba Ollama local.';}
    finally{clearTimeout(timer);button.disabled=false;if(request===controller)request=null;}
  };
  function proposals(){
    const area=$('textual-saved');area.replaceChildren();
    try{Taller.entradas('fragmentos').forEach(entry=>{const p=document.createElement('p');p.textContent=entry.nombre+' · '+entry.texto;area.append(p);});}catch{}
  }
  $('textual-save').onclick=()=>{
    try{const text=$('textual-proposal').value.trim();if(!text)throw Error('Escribe un fragmento.');
      Taller.guardar('fragmentos',{nombre:model.categorias[Number($('textual-category').value)]+' '+new Date().toLocaleTimeString(),texto:text});proposals();$('textual-status').textContent='Propuesta de fragmento guardada en este navegador.';
    }catch(error){$('textual-status').textContent=error.message;}
  };
  // Función compartida con las comprobaciones de paridad navegador/Python.
  window.evaluarTextual=evaluate;
  render();proposals();
  const real=data.textual_real, realSelect=$('textual-real-select');
  if(real?.registros?.length){
    const summary=real.resumen, records=real.registros;
    $('textual-real-summary').textContent=`${summary.modelo} · ${summary.estado} · ${summary.candidatos.length} candidatos · ${summary.preguntas_busqueda.length} preguntas de búsqueda por candidato · ${summary.preguntas_reservadas.length} reservadas para el ganador · ${summary.consultas_intentadas} llamadas reales. Ganador del ensayo: C${String(summary.ganador).padStart(6,'0')}; ${summary.precision_busqueda*100} % en búsqueda y ${summary.precision_reservada*100} % en reservadas. Es un ensayo pequeño, no el óptimo de los 3,2 millones.`;
    records.forEach((r,i)=>realSelect.add(new Option(`${i+1}. C${String(r.indice).padStart(6,'0')} · ${r.pregunta.id} · ${r.pregunta.conjunto}`,i)));
    const showReal=()=>{
      const record=records[Number(realSelect.value)];
      record.opciones.forEach((value,i)=>picks[i].value=String(value));
      $('textual-question').value=record.pregunta.id;
      render();
      $('textual-answer').value=record.respuesta??'';
      if(record.estado==='respondido')check();
      $('textual-status').textContent=`Respuesta real registrada de ${record.modelo} · ${record.pregunta.id}. ${record.estado==='respondido'?'Puedes cambiar la combinación y consultar de nuevo; la salida registrada seguirá en el archivo del ensayo.':'La llamada terminó con error.'}`;
      $('textual-real-answer').textContent=record.respuesta??`Error: ${record.error??'sin respuesta'}`;
      $('textual-real-verdict').textContent=`C${String(record.indice).padStart(6,'0')} · esperado: ${record.pregunta.esperada} · formato ${record.evaluacion?.formato?'válido':'inválido'} · contenido ${record.evaluacion?.contenido?'correcto':'incorrecto'} · acierto ${record.evaluacion?.acierto?'sí':'no'}.`;
    };
    realSelect.onchange=showReal;
    showReal();
  }else{
    $('textual-real-summary').textContent='Aún no hay una corrida real integrada en esta versión del panel.';
    realSelect.disabled=true;
  }
  const bt=data.textual_backtracking;
  if(bt?.resumen){
    const s=bt.resumen,events=s.eventos,records=bt.registros;
    $('textual-bt-summary').textContent=`${s.modelo} · ${s.opciones_por_categoria} opciones × 5 categorías = ${s.opciones_por_categoria**5} hojas posibles. ${s.hojas_evaluadas} hojas completas, ${s.consultas_busqueda}/${s.presupuesto_busqueda} consultas de búsqueda, ${s.nodos_visitados} nodos, ${s.ramas_podadas} ramas podadas. Ganador observado: C${String(s.ganador).padStart(6,'0')} con ${s.aciertos_busqueda}/${s.preguntas_busqueda.length} aciertos; reservado: ${s.precision_reservada*100} %. ${s.completa?'Recorrido completo.':'Recorrido incompleto por presupuesto; no certifica el óptimo.'}`;
    const step=$('textual-bt-step'),call=$('textual-bt-call');
    events.forEach((e,i)=>step.add(new Option(`${i+1}. ${e.tipo} · ${e.prefijo.map(v=>v+1).join(' / ')||'raíz'}`,i)));
    records.forEach((r,i)=>call.add(new Option(`${i+1}. C${String(r.indice).padStart(6,'0')} · ${r.pregunta.id} · ${r.pregunta.conjunto}`,i)));
    const showStep=()=>{
      const e=events[Number(step.value)],route=e.prefijo.map((v,i)=>`${model.categorias[i]} ${v+1}`).join(' → ')||'Raíz';
      let detail=e.tipo==='expansion'?`Abre hijos; cota 100 % frente al mejor ${e.mejor===null?'sin candidato':e.mejor*100+' %'}.`:
        e.tipo==='evaluacion'?`Hoja evaluada: ${e.aciertos}/${e.total} aciertos; ${e.mejora?'nuevo mejor':'conserva el mejor anterior'}.`:
        e.tipo==='poda'?`Poda ${e.hojas} hojas: ya se midió un candidato con 100 %, el máximo posible.`:
        'Se detiene: el presupuesto no alcanza para evaluar otra hoja completa.';
      $('textual-bt-event').textContent=`${route} · ${detail} Consultas acumuladas: ${e.consultas}.`;
    };
    const showCall=(openPrompt)=>{
      const r=records[Number(call.value)];
      $('textual-bt-answer').textContent=r.respuesta??`Error: ${r.error??'sin respuesta'}`;
      $('textual-bt-verdict').textContent=`Esperado: ${r.pregunta.esperada} · formato ${r.evaluacion?.formato?'válido':'inválido'} · contenido ${r.evaluacion?.contenido?'correcto':'incorrecto'}.`;
      if(openPrompt){
        r.opciones.forEach((value,i)=>picks[i].value=String(value));
        $('textual-question').value=r.pregunta.id;render();
        $('textual-answer').value=r.respuesta??'';if(r.estado==='respondido')check();
        $('textual-status').textContent=`Respuesta de Backtracking real · ${r.modelo} · C${String(r.indice).padStart(6,'0')} · ${r.pregunta.id}.`;
      }
    };
    step.onchange=showStep;call.onchange=()=>showCall(true);showStep();showCall(false);
  }else{
    $('textual-bt-summary').textContent='Aún no hay un ensayo de Backtracking real integrado.';
    $('textual-bt-step').disabled=true;$('textual-bt-call').disabled=true;
  }
})();
