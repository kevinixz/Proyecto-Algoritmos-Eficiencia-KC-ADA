for (const visor of document.querySelectorAll('.evolucion')) {
  const series = JSON.parse(visor.querySelector('script').textContent);
  const get = selector => visor.querySelector(selector);
  const selector = get('select');
  const barra = get('input');
  const categorias = ['Rol', 'Estrategia', 'Formato', 'Verificación', 'Recordatorio'];
  for (const [i, serie] of series.entries()) selector.add(new Option(serie.titulo, i));
  get('[data-selector]').hidden = series.length === 1;

  function dibujar() {
    const serie = series[selector.selectedIndex];
    const parametros = serie.parametros;
    const numero = Number(barra.value);
    const etapa = serie.etapas[numero];
    const codigo = i => 'C' + String(i).padStart(6, '0');
    const id = i => serie.brazos ? 'Brazo ' + (i + 1) : codigo(i);
    const puntos = i => id(i) + ' (' + serie.puntos[i] + '/' + serie.muestra + ')';
    get('[data-antes]').disabled = numero === 0;
    get('[data-despues]').disabled = numero === serie.etapas.length - 1;
    get('[data-resumen]').textContent = etapa.tipo + ' · Etapa ' + numero + ' de ' + (serie.etapas.length - 1)
      + ' · ' + etapa.consultas.toLocaleString('es-CO') + ' consultas acumuladas. Mejor observado: ' + puntos(etapa.mejor) + '.';
    const regla = parametros.ancho ? 'Haz de ancho ' + parametros.ancho + '. Cada vecino cambia una categoría.'
      : 'Población de ' + parametros.poblacion + ', torneos de ' + parametros.torneo + ' y ' + parametros.elite
        + ' élites. Cruce uniforme y probabilidad de mutación del ' + Math.round(100 * parametros.mutacion) + ' % por gen.';
    get('[data-parametros]').textContent = regla + ' La aptitud cuenta los aciertos sobre las mismas ' + serie.muestra
      + ' preguntas. En empate tiene prioridad el índice menor.';
    const activos = get('[data-activos]');
    activos.replaceChildren();
    for (const i of etapa.activos) {
      const fila = document.createElement('div');
      const valor = document.createElement('meter');
      valor.max = serie.muestra;
      valor.value = serie.puntos[i];
      valor.setAttribute('aria-label', 'Aciertos de ' + id(i));
      fila.append(valor, puntos(i));
      if (etapa.elite?.includes(i)) fila.append(' · Élite');
      if (i === etapa.mejor) fila.append(' · Mejor observado');
      activos.append(fila);
    }
    const decisiones = get('[data-decisiones]');
    decisiones.replaceChildren();
    const linea = texto => {
      const parrafo = document.createElement('p');
      parrafo.textContent = texto;
      decisiones.append(parrafo);
    };
    if (etapa.tipo === 'Reinicio del haz') linea('Se agotaron los vecinos nuevos del haz anterior. Se sortearon semillas inéditas conservando el mejor global.');
    if (etapa.elite?.length) linea('Pasaron directamente por aptitud: ' + etapa.elite.map(puntos).join(', ') + '.');
    for (const propuesta of etapa.propuestas) {
      let motivo;
      if (propuesta.origen) {
        motivo = 'Vecino de ' + propuesta.origen.map(([padre, j]) => id(padre) + ' por ' + categorias[j]).join(', ') + '.';
      } else if (propuesta.torneos) {
        motivo = propuesta.torneos.map((t, j) => 'Torneo ' + (j + 1) + ': ' + t.map(puntos).join(' / ')
          + ' → ' + id(propuesta.padres[j])).join('. ') + '. Cruce: [' + propuesta.cruce.map(a => a + 1).join(', ') + ']. ';
        motivo += propuesta.mutaciones.length ? 'Mutación: ' + propuesta.mutaciones.map(([j, a, b]) =>
          categorias[j] + ' ' + (a + 1) + ' → ' + (b + 1)).join(', ') + '.' : 'El hijo conservó los alelos del cruce.';
        if (propuesta.reutilizado) motivo += ' Aptitud recuperada de una etapa anterior.';
      } else if (propuesta.inmigrante) {
        motivo = 'Se incorporó una configuración inédita tras repetir candidatos.';
      } else {
        motivo = 'Configuración inicial.';
      }
      linea(puntos(propuesta.id) + ' · ' + motivo + (etapa.activos.includes(propuesta.id)
        ? ' Conservado.' : ' Quedó fuera del grupo activo.'));
      if (serie.brazos) {
        const respuestas = document.createElement('details');
        const titulo = document.createElement('summary');
        titulo.textContent = 'Respuestas de ' + id(propuesta.id) + ' · ' + codigo(serie.identificadores[propuesta.id]);
        respuestas.append(titulo);
        const registros = visor.closest('article').querySelectorAll('[data-busqueda] > [data-candidato="' + propuesta.id + '"]');
        registros.forEach(registro => respuestas.append(registro.cloneNode(true)));
        decisiones.append(respuestas);
      }
    }
    if (etapa.ranking) linea('Orden por aciertos y desempate: ' + etapa.ranking.map(puntos).join(' › ') + '.');
    if (etapa.pendientes) linea('El presupuesto dejó ' + etapa.pendientes + ' vecinos sin evaluar en esta expansión.');
  }
  function cambiarSerie() {
    barra.max = series[selector.selectedIndex].etapas.length - 1;
    barra.value = 0;
    dibujar();
  }
  selector.addEventListener('change', cambiarSerie);
  barra.addEventListener('input', dibujar);
  get('[data-antes]').addEventListener('click', () => { barra.stepDown(); dibujar(); });
  get('[data-despues]').addEventListener('click', () => { barra.stepUp(); dibujar(); });
  cambiarSerie();
}
