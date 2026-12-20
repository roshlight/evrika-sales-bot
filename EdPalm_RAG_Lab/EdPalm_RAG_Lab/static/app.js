(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  let token = '', run = null;
  const text = (node, value) => { node.textContent = value == null ? '' : String(value); return node; };
  const el = (tag, cls, value) => text(Object.assign(document.createElement(tag), {className: cls || ''}), value);
  // Plotly labels support markup, unlike textContent; escape all corpus strings.
  const escape = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const number = (value) => value == null ? '—' : Number(value).toFixed(4);

  async function api(path, body) {
    const response = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json', 'X-Lab-Token':token}, body:JSON.stringify(body)});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Проверьте поля запроса.');
    return data;
  }
  async function configure() {
    const response = await fetch('/api/config');
    if (!response.ok) throw new Error('Не удалось загрузить конфигурацию.');
    const data = await response.json(); token = data.token;
    ['', '-2'].forEach((suffix) => {
      [['model',data.models], ['variant',data.variants], ['method',data.methods], ['k',data.ks]].forEach(([key,values]) => {
        values.forEach((value) => $(key+suffix).append(el('option', '', value)));
      });
      $('method'+suffix).value = 'hybrid'; $('k'+suffix).value = '5';
    });
    $('variant-2').value = 'B';
    const missing = data.indexes.filter((index) => !index.available);
    if (missing.length) text($('status'), `Не собраны индексы: ${missing.map((index) => `${index.model}/${index.variant}`).join(', ')}. Доступен локальный FTS.`);
  }
  function card(item, side, index) {
    const result = el('article', 'result');
    const head = el('div', 'result-head');
    head.append(el('span', 'rank', `#${index + 1}`), el('strong', '', item.id));
    const scores = el('p', 'score', `score ${number(item.score)} · cosine ${number(item.cosine)} · lexical ${number(item.lexical_score)}`);
    const metadata = el('details', 'result-meta');
    metadata.append(el('summary', '', 'Все метаданные'), el('pre', 'metadata-json', JSON.stringify(item.chunk || {}, null, 2)));
    const label = el('label', 'labels', 'Ручная релевантность');
    const select = el('select', 'relevance'); select.dataset.key = `${side}:${item.id}`;
    [['unjudged','Не оценено'], ['relevant','Релевантно'], ['partial','Частично'], ['irrelevant','Нерелевантно']].forEach(([value,caption]) => {
      const option = el('option','',caption); option.value = value; select.append(option);
    });
    label.append(select);
    result.append(head, scores, el('h3','',item.chunk?.title), el('p','chunk-text',item.chunk?.text), metadata, label);
    return result;
  }
  function projectionControls(side, panel, hasEmbedding) {
    const controls = el('div','actions'); const method = el('select','');
    ['pca','umap'].forEach((value) => { const option = el('option','',value.toUpperCase()); option.value = value; method.append(option); });
    method.setAttribute('aria-label', 'Проекция вопроса');
    const button = el('button','secondary','Показать вопрос на карте'); button.disabled = !hasEmbedding;
    const status = el('p','timing', hasEmbedding ? 'Использует уже сохранённый вектор вопроса, без API.' : 'FTS не создаёт вектор вопроса.');
    const plot = el('div','query-plot');
    button.addEventListener('click', async () => {
      button.disabled = true; text(status,'Построение проекции…');
      try {
        const data = await api('/api/project', {run_id:run.run_id,side,method:method.value});
        await Plotly.react(plot, [
          {x:data.points.map((xy)=>xy[0]), y:data.points.map((xy)=>xy[1]), mode:'markers', type:'scatter', name:'Корпус', text:data.ids.map(escape), marker:{color:'#78c9bb',size:6}, hovertemplate:'%{text}<extra></extra>'},
          {x:[data.xy[0]], y:[data.xy[1]], mode:'markers', type:'scatter', name:'Вопрос', marker:{symbol:'star',size:18,color:'#ffbe78'}, hovertemplate:'Вопрос<extra></extra>'}
        ], {paper_bgcolor:'transparent',plot_bgcolor:'#111720',font:{color:'#cbd6e6'},height:340,margin:{t:25,l:35,r:15,b:35}}, {responsive:true,displaylogo:false});
        text(status,`${data.method.toUpperCase()}: положение вопроса — приближение; ранжирование использует полное пространство.`);
      } catch (error) { text(status,error.message); }
      finally { button.disabled = false; }
    });
    controls.append(method,button); panel.append(controls,status,plot);
  }
  function render(data) {
    run = data; const results = $('results'); results.replaceChildren(); $('review').hidden = false;
    data.comparisons.forEach((comparison, side) => {
      const panel = el('section','comparison-panel');
      panel.append(el('h2','',`${comparison.config.model} · ${comparison.config.variant} · ${comparison.config.method} · K=${comparison.config.k}`));
      if (comparison.error) panel.append(el('p','error',comparison.error));
      else {
        const timing = comparison.response.timing || {};
        panel.append(el('p','timing',`${comparison.response.results.length} результатов · всего ${Number(timing.total_ms || 0).toFixed(1)} ms · API ${Number(timing.api_ms || 0).toFixed(1)} ms · локально ${Number(timing.local_ms || 0).toFixed(1)} ms · кеш ${timing.cache_hit == null ? 'не применяется' : timing.cache_hit ? 'hit' : 'miss'}`));
        if (!comparison.response.results.length) panel.append(el('p','','Нет результатов с выбранными условиями.'));
        comparison.response.results.forEach((item,index) => panel.append(card(item,side,index)));
        projectionControls(side,panel,comparison.config.method !== 'fts' && comparison.response.results.length > 0);
      }
      results.append(panel);
    });
  }
  async function search() {
    $('search').disabled = true; text($('status'),'Выполняется поиск…');
    try {
      const filters = {};
      ['grade','market','country','academic_year','tariff'].forEach((key) => { if ($(key).value.trim()) filters[key] = $(key).value.trim(); });
      const configs = ['', '-2'].map((suffix) => ({model:$('model'+suffix).value,variant:$('variant'+suffix).value,method:$('method'+suffix).value,k:Number($('k'+suffix).value)}));
      const data = await api('/api/search',{query:$('query').value,context:$('context').value,filters,configs});
      render(data); text($('status'),data.redacted ? 'Готово. Частые персональные данные удалены перед поиском и сохранением.' : 'Готово. Результат сохранён локально.');
    } catch (error) { text($('status'),error.message); }
    finally { $('search').disabled = false; }
  }
  function labels() {
    const result = {}; document.querySelectorAll('.relevance').forEach((select) => { result[select.dataset.key] = select.value; }); return result;
  }
  async function saveReview() {
    if (!run) return; $('save-review').disabled = true;
    try { const data = await api('/api/reviews',{run_id:run.run_id,labels:labels(),note:$('review-note').value}); text($('status'),`Оценки сохранены локально (#${data.review_id}).`); }
    catch (error) { text($('status'),error.message); }
    finally { $('save-review').disabled = false; }
  }
  function exportResults() {
    if (!run) return;
    // Export only the server-sanitized snapshot; never copy the raw input fields.
    const blob = new Blob([JSON.stringify({...run,labels:labels()},null,2)],{type:'application/json'});
    const url = URL.createObjectURL(blob); const link = document.createElement('a');
    link.href = url; link.download = `retrieval-${run.run_id}.json`; link.click(); setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  $('search').addEventListener('click',search); $('save-review').addEventListener('click',saveReview);
  $('export-results').addEventListener('click',exportResults);
  configure().catch((error)=>text($('status'),error.message));
})();
