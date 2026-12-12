const assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 776, height: 826 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(process.env.PANEL_URL || pathToFileURL(path.resolve(__dirname, '../panel-v2/index.html')).href);
    const cuadros = page.locator('#eficiencia table');
    const deduccion = page.locator('#deduccion-eficiencia');
    assert.equal(await deduccion.count(), 1);
    assert.equal(await deduccion.locator('table').count(), 2);
    assert.match(await deduccion.innerText(), /T_gen = O/);
    assert.match(await deduccion.innerText(), /Paso 7/);
    await page.getByRole('link', { name: 'Deducción', exact: true }).click();
    const todos = page.locator('#deduccion-todos');
    assert.equal(await todos.locator('option').count(), 11);
    for (const opcion of await todos.locator('option').all()) {
      const valor = await opcion.getAttribute('value');
      await todos.locator('select').selectOption(valor);
      const articulo = todos.locator('[data-deduccion="' + valor + '"]');
      assert.ok(await articulo.isVisible());
      assert.match(await articulo.innerText(), /Paso 6/);
      await articulo.locator('summary').click();
      assert.ok(await articulo.locator('tbody tr').count() > 15);
      assert.match(await articulo.locator('thead').innerText(), /Costo por entrada/);
      await articulo.locator('summary').click();
    }
    assert.equal(await cuadros.count(), 2);
    for (const cuadro of await cuadros.all()) {
      assert.equal(await cuadro.locator('tbody tr').count(), 11);
      assert.match(await cuadro.innerText(), /UCB1/);
      assert.match(await cuadro.innerText(), /31380/);
      assert.match(await cuadro.innerText(), /Halving pareado/);
    }
    const conteo = page.locator('#conteo-operaciones');
    assert.match(await conteo.innerText(), /633.480 comparaciones/);
    assert.equal(await conteo.locator('details').count(), 10);
    await conteo.getByText('BT genérico', { exact: true }).click();
    const graficaCosto = conteo.locator('details[open] img');
    await graficaCosto.scrollIntoViewIfNeeded();
    await page.waitForFunction(() => document.querySelector('#conteo-operaciones details[open] img')?.naturalWidth > 0);
    const ollama = page.locator('#comparacion-ollama');
    if (await ollama.count()) {
      const comparacion = ollama.locator('table').first();
      assert.equal(await comparacion.locator('tbody tr').count(), 5);
      const sintetico = page.locator('#eficiencia .evolucion');
      assert.equal(await sintetico.locator('option').count(), 20);
      await sintetico.locator('select').selectOption('19');
      await sintetico.locator('[data-despues]').click();
      assert.match(await sintetico.locator('[data-resumen]').innerText(), /Etapa 1 de/);
      const genetico = ollama.locator('article').filter({ has: page.getByRole('heading', { name: 'Genético', exact: true }) }).first();
      await genetico.locator('[data-despues]').click();
      await genetico.getByText('Por qué se conservaron o descartaron', {exact:true}).click();
      assert.match(await genetico.locator('[data-decisiones]').innerText(), /Mutación: Formato 1 → 2/);
      const respuestasHijo = genetico.locator('[data-decisiones] details').first();
      await respuestasHijo.locator('summary').first().click();
      assert.equal(await respuestasHijo.locator('.inferencia').count(), 4);
      await respuestasHijo.locator('.inferencia > summary').first().click();
      assert.ok(await respuestasHijo.locator('pre').first().isVisible());
      assert.match(await genetico.locator('[data-activos]').innerText(), /Brazo 2.*Élite/);
      const haz = ollama.locator('article').filter({ has: page.getByRole('heading', { name: 'Búsqueda en haz', exact: true }) }).first();
      await haz.locator('[data-despues]').click();
      await haz.getByText('Por qué se conservaron o descartaron', {exact:true}).click();
      assert.match(await haz.locator('[data-decisiones]').innerText(), /Vecino de Brazo/);
      const ucb = ollama.locator('article').first();
      await ucb.getByText('Ver respuestas y decisiones de búsqueda', { exact: true }).click();
      assert.equal(await ucb.locator('[data-pregunta]').count(), 22);
      const paso = ucb.locator('[data-pregunta="Q018"]').nth(1);
      await paso.locator('summary').first().click();
      await paso.locator('pre').first().waitFor({ state: 'visible' });
      assert.match(await paso.innerText(), /507/);
      assert.match(await paso.innerText(), /Contenido incorrecto/);
      await ollama.getByText('Comparar las políticas con 24 consultas', { exact: true }).click();
      assert.match(await ollama.innerText(), /Ensayo de sensibilidad/);
    }
    await page.locator('#scale-size').selectOption('20');
    assert.equal(await page.locator('#scale-child').inputValue(), '');
    assert.equal(await page.locator('#scale-enter').isDisabled(), true);
    await page.locator('#scale-child').selectOption('2');
    await page.locator('#scale-enter').click();
    assert.match(await page.locator('#scale-path').innerText(), /Rol 3/);
    assert.equal(await page.locator('#scale-tree > g:last-child .scale-sibling').count(), 19);
    await page.locator('#scale-tree > g:last-child .scale-sibling[data-prefix="3"]').click();
    assert.match(await page.locator('#scale-path').innerText(), /Rol 4/);
    assert.equal(await page.locator('#scale-child').inputValue(), '');
    await page.locator('#scale-child').selectOption('6');
    await page.locator('#scale-enter').click();
    assert.match(await page.locator('#scale-path').innerText(), /Rol 4.*Estrategia 7/);
    assert.equal(await page.locator('#scale-tree > g:last-child .scale-sibling').count(), 38);
    assert.equal(await page.locator('#scale-tree .scale-orbit').count(), 2);
    await page.locator('#scale-next').click();
    await page.locator('#scale-enter').click();
    const matchingMarks = await page.locator('#scale-overview').evaluate(svg => {
      const selected = svg.querySelector('circle[stroke="#78ffe0"][fill="none"]');
      const observed = svg.querySelector('circle[fill="#ffda80"][stroke="#ffda80"]');
      return selected && observed && ['cx','cy'].every(axis => selected.getAttribute(axis) === observed.getAttribute(axis));
    });
    assert.equal(matchingMarks, true);
    assert.equal(await page.locator('#scale-tree [data-prefix="0"] .scale-observed').count(), 1);
    // Reproduce la rama de cuatro niveles de la anotación con animaciones activas.
    for (const choice of ['0', '0', '1']) {
      await page.locator('#scale-child').selectOption(choice);
      await page.locator('#scale-enter').click();
    }
    assert.match(await page.locator('#scale-path').innerText(), /Rol 1.*Estrategia 1.*Formato 1.*Verificación 2/);
    assert.equal(await page.locator('#scale-tree .scale-orbit').count(), 4);
    assert.equal(await page.locator('#scale-tree .scale-sibling').count(), 76);
    assert.equal(await page.locator('#scale-tree path').count(), 20);
    const layersAfterBranchChange = await page.locator('#scale-tree').evaluate(tree => {
      tree.querySelector('.scale-sibling[data-prefix="0.0.0.2"]').dispatchEvent(new MouseEvent('click', { bubbles: true }));
      return tree.children.length;
    });
    assert.equal(layersAfterBranchChange, 1);
    assert.match(await page.locator('#scale-path').innerText(), /Verificación 3/);
    await page.locator('#scale-tree .scale-sibling[data-prefix="0.0.0.1"]').press('Enter');
    assert.match(await page.locator('#scale-path').innerText(), /Verificación 2/);
    if (process.env.CAPTURE_TREE) {
      await page.locator('#scale-tree').screenshot({path: process.env.CAPTURE_TREE, animations: 'disabled'});
    }
    assert.equal(await page.locator('#textual-real-select option').count(), 6);
    assert.equal(await page.locator('#textual-answer').inputValue(), '65\n');
    await page.locator('#textual-real-select').selectOption('5');
    assert.match(await page.locator('#textual-real-answer').innerText(), /robiel/);
    assert.match(await page.locator('#textual-bt-summary').innerText(), /32 hojas completas.*0 ramas podadas/);
    assert.equal(await page.locator('#textual-bt-call option').count(), 66);
    await page.locator('#textual-bt-call').selectOption('1');
    assert.match(await page.locator('#textual-status').innerText(), /Backtracking real/);
    assert.match(await page.locator('#textual-bt-event').innerText(), /cota 100 %/);
    if (process.env.LIVE_OLLAMA) {
      await page.locator('#textual-real-select').selectOption('0');
      await page.locator('#textual-run').click();
      await page.waitForFunction(() => document.querySelector('#textual-run').disabled === false, null, {timeout: 90000});
      assert.match(await page.locator('#textual-status').innerText(), /Respuesta recibida de Ollama/);
      assert.notEqual((await page.locator('#textual-answer').inputValue()).trim(), '');
    }
    await page.locator('#scale-method').selectOption('backtracking_cota_generica');
    await page.locator('#scale-event').press('End');
    assert.match(await page.locator('#scale-event-position').innerText(), /3.368.421/);
    assert.match(await page.locator('#scale-decision').innerText(), /EVALÚA/);
    assert.match(await page.locator('#scale-best-now').innerText(), /5\/16/);
    const mismatches=await page.evaluate(()=>{
      const recorded=JSON.parse(document.querySelector('#dataset').textContent).escala.escenarios.at(-1).trazas.backtracking_cota_generica.eventos;
      const replay=data.escala.escenarios.at(-1).trazas.backtracking_cota_generica.eventos;
      return recorded.filter((e,i)=>JSON.stringify(e.prefijo)!==JSON.stringify(replay[i].prefijo)||e.consultas!==replay[i].consultas||e.precision!==replay[i].precision||e.mejor!==replay[i].mejor).length;
    });
    assert.equal(mismatches,0);
    assert.deepEqual(errors, []);
    console.log('Panel V2: ramas hermanas, selección y respuestas reales verificados.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
