"use strict";
const data = JSON.parse(document.getElementById("dataset").textContent);
const el = id => document.getElementById(id);
const number = (v, digits = 0) => v.toLocaleString("es-CO", {maximumFractionDigits: digits});
el("runs").textContent = number(data.corridas);
el("space").textContent = number(Math.max(...data.series.map(row => row.n)));
el("seeds").textContent = number(data.semillas);

// Una superficie paramétrica ilustrativa, independiente de las mediciones.
function terrain() {
  const canvas = el("terrain");
  const rect = canvas.getBoundingClientRect();
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = rect.width, h = rect.height;
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(h * dpr);
  const ctx = canvas.getContext("2d");
  if (!ctx || !w || !h) return;
  ctx.scale(dpr, dpr);
  function point(x, y) {
    const ridge = (x0, y0, a, b) => Math.exp(-((x-x0)**2/a + (y-y0)**2/b));
    const z = 1.32*ridge(.13,.12,.13,.26) + .80*ridge(-.47,-.26,.08,.15) + .58*ridge(.62,-.52,.11,.07)
      + .065*Math.sin(x*7-y*4)*Math.cos(y*5);
    return [w*(.51 + x*.37 + y*.15), h*(.63 + y*.22 - x*.08 - z*.31), z];
  }
  ctx.fillStyle = "rgba(198,225,187,.22)";
  for (let y=14;y<h;y+=22) for(let x=10;x<w;x+=22) ctx.fillRect(x,y,1,1);
  // Las bandas se dibujan desde el fondo para ocultar la malla tras cada cresta.
  const rows=62, cols=66;
  for(let r=0;r<rows;r++) {
    const y=-1+2*r/rows, next=y+2/rows;
    const a=[], b=[];
    for(let c=0;c<=cols;c++) {
      const x=-1+2*c/cols;
      a.push(point(x,y)); b.push(point(x,next));
    }
    ctx.beginPath(); a.forEach(([x,v],i)=>i?ctx.lineTo(x,v):ctx.moveTo(x,v));
    for(let c=cols;c>=0;c--) ctx.lineTo(b[c][0],b[c][1]);
    ctx.closePath();ctx.fillStyle="#10152c";ctx.fill();
    for(let c=0;c<cols;c++) {
      const z=a[c][2], lum=Math.max(0,Math.min(1,z));
      ctx.strokeStyle="rgba("+Math.round(78+lum*95)+","+Math.round(104+lum*75)+","+Math.round(190+lum*63)+","+(.44+lum*.42)+")";
      ctx.lineWidth=.72;ctx.beginPath();ctx.moveTo(a[c][0],a[c][1]);ctx.lineTo(b[c][0],b[c][1]);ctx.lineTo(b[c+1][0],b[c+1][1]);ctx.stroke();
    }
  }
  const path=[];
  for(let i=0;i<=80;i++){
    const t=i/80, x=-.81+.95*t, y=.72-.60*t+.09*Math.sin(t*5);
    path.push(point(x,y));
  }
  ctx.beginPath();path.forEach(([x,y],i)=>i?ctx.lineTo(x,y-2):ctx.moveTo(x,y-2));ctx.strokeStyle="#8dfff3";ctx.lineWidth=2;ctx.stroke();
  [0,24,47,64,80].forEach(i=>{const [x,y]=path[i];ctx.beginPath();ctx.arc(x,y-2,i===80?4.5:2.8,0,2*Math.PI);ctx.fillStyle="#b4fff5";ctx.fill();});
  const [px,py]=path.at(-1);ctx.beginPath();ctx.arc(px,py-2,9,0,2*Math.PI);ctx.strokeStyle="#6cf8dc99";ctx.stroke();
}
terrain();
if ("ResizeObserver" in window) new ResizeObserver(terrain).observe(el("terrain"));
else window.addEventListener("resize",terrain);

const methods = [
  ["enumeracion_uniforme","Enumeración","#69efd8"],["successive_halving","Successive Halving","#ee9bde"],
  ["busqueda_coordenadas","Coordenadas","#66bcff"],["backtracking_cota_independiente","Poda independiente","#c3a6ff"]
].filter(([id]) => data.series.some(row => row.algoritmo === id));
const visible = new Set(methods.map(([id])=>id));
const sizes = [...new Set(data.series.map(row=>row.n))].sort((a,b)=>a-b);
const svgNS="http://www.w3.org/2000/svg";
function svgNode(type, attrs, parent, text) {
  const node=document.createElementNS(svgNS,type);
  Object.entries(attrs).forEach(([k,v])=>node.setAttribute(k,v));
  if(text!==undefined) node.textContent=text;
  parent.appendChild(node);return node;
}
function chart(){
  const timing=el("metric").value==="tiempo", unit=timing?"ms":"consultas";
  el("chart-caption").textContent="Medianas por tamaño del catálogo · Escala vertical logarítmica";
  const value=row=>timing?row.metricas.tiempo[2]*1000:row.metricas.consultas[0];
  const rows=data.series.filter(row=>visible.has(row.algoritmo));
  const positive=rows.map(value).filter(v=>v>0);
  const plot=el("plot");plot.replaceChildren();
  const svg=svgNode("svg",{viewBox:"0 0 628 216",role:"img","aria-label":"Mediana de "+unit+" por número de configuraciones. Valores exactos en la tabla inferior."},plot);
  const low=Math.floor(Math.log10(Math.min(...positive))), high=Math.max(low+1,Math.ceil(Math.log10(Math.max(...positive))));
  const x=n=>66+535*sizes.indexOf(n)/Math.max(1,sizes.length-1);
  const y=v=>169-144*(Math.log10(v)-low)/(high-low);
  const label={fill:"#aab9d3","font-family":"Consolas, monospace","font-size":12};
  if(positive.length) {
    for(let power=low;power<=high;power++){
      const v=10**power, pos=y(v);
      svgNode("line",{x1:66,x2:601,y1:pos,y2:pos,stroke:"#30394b","stroke-dasharray":"3 4"},svg);
      svgNode("text",{x:55,y:pos+4,"text-anchor":"end",...label},svg,number(v,4));
    }
  }
  sizes.forEach(n=>svgNode("text",{x:x(n),y:191,...label,"text-anchor":"middle"},svg,number(n)));
  svgNode("text",{x:335,y:212,...label,"text-anchor":"middle"},svg,"Configuraciones (N)");
  const table=el("values");table.replaceChildren();const header=table.createTHead().insertRow();
  ["Método",...sizes.map(n=>"N = "+number(n))].forEach(name=>{const th=document.createElement("th");th.scope="col";th.textContent=name;header.appendChild(th)});
  const tbody=table.createTBody();
  methods.filter(([id])=>visible.has(id)).forEach(([id,name,color])=>{
    const series=rows.filter(row=>row.algoritmo===id).sort((a,b)=>a.n-b.n);
    const points=series.filter(row=>value(row)>0);
    svgNode("polyline",{points:points.map(r=>[x(r.n),y(value(r))].join(",")).join(" "),fill:"none",stroke:color,"stroke-width":2.6,"stroke-linejoin":"round"},svg);
    points.forEach(r=>{const dot=svgNode("circle",{cx:x(r.n),cy:y(value(r)),r:4,fill:"#0f1423",stroke:color,"stroke-width":2},svg);
      svgNode("title",{},dot,name+" · N = "+number(r.n)+" · "+number(value(r),4)+" "+unit);});
    const tr=tbody.insertRow();const th=document.createElement("th");th.scope="row";th.textContent=name;tr.appendChild(th);
    sizes.forEach(n=>{const r=series.find(row=>row.n===n);tr.insertCell().textContent=r?number(value(r),timing?4:0):"—";});
  });
}
methods.forEach(([id,name,color])=>{
  const button=document.createElement("button");button.type="button";button.style.setProperty("--line",color);
  button.setAttribute("aria-pressed","true");button.append(document.createElement("i"),document.createTextNode(name));
  button.onclick=()=>{if(visible.has(id)) {if(visible.size===1)return;visible.delete(id);}else visible.add(id);
    button.setAttribute("aria-pressed",String(visible.has(id)));chart();};
  el("legend").appendChild(button);
});
el("metric").onchange=chart;chart();
const policies=Object.entries(data.politicas);
const budgets=[...new Set(policies.flatMap(([,policy])=>policy.consultas))];
el("budget").textContent=budgets.length===1?number(budgets[0])+" consultas por método.":"Proporción de corridas con un ganador óptimo.";
for(const [id,policy] of policies) {
  const rate=policy.optimos/policy.corridas;
  const box=document.createElement("div");box.className="result";
  const name=id==="successive_halving"?"Successive Halving":"Reparto uniforme";
  box.innerHTML="<div><span>"+name+"</span><strong>"+number(rate*100,1)+" %</strong></div><span class='track'><i style='width:"+rate*100+"%'></i></span><small>"+policy.optimos+" de "+policy.corridas+" corridas</small>";
  el("policies").append(box);
}
