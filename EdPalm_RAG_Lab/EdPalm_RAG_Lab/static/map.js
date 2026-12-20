(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const text = (node,value) => { node.textContent = value == null ? '' : String(value); return node; };
  const escape = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const prefix = (chunk) => chunk.id.match(/^[^0-9]+/)?.[0] || chunk.id;
  let datasets = [], unavailable = [], generation = 0;

  function dataset() { return datasets.find((data) => data.model === $('map-model').value && data.variant === $('map-variant').value); }
  function updateFilters() {
    const data = dataset();
    [['prefix-filter',prefix,'Все категории'],['topic-filter',(chunk)=>chunk.topic || 'unknown','Все темы']].forEach(([id,value,caption]) => {
      const select = $(id), previous = select.value; select.replaceChildren();
      const all = text(document.createElement('option'),caption); all.value = ''; select.append(all);
      [...new Set((data?.chunks || []).map(value))].sort().forEach((item) => select.append(text(document.createElement('option'),item)));
      if ([...select.options].some((option)=>option.value===previous)) select.value = previous;
    });
  }
  async function render() {
    const data = dataset(), ticket = ++generation;
    if (!data) {
      Plotly.purge('map'); Plotly.purge('heatmap');
      text($('map-status'),'Индекс или его проекции отсутствуют. Соберите выбранный индекс и запустите python -m scripts.visualize_embeddings.');
      return;
    }
    const method = $('projection').value, topic = $('topic-filter').value, category = $('prefix-filter').value;
    const query = $('id-search').value.trim().toLowerCase();
    const points = data.chunks.map((chunk,index)=>({chunk,index})).filter(({chunk}) =>
      (!category || prefix(chunk)===category) && (!topic || (chunk.topic || 'unknown')===topic) &&
      (!query || `${chunk.id} ${chunk.title} ${chunk.topic} ${chunk.text}`.toLowerCase().includes(query)));
    const topics = [...new Set(points.map(({chunk})=>chunk.topic || 'unknown'))];
    const traces = topics.map((topic) => {
      const group = points.filter(({chunk})=>(chunk.topic || 'unknown')===topic);
      return {x:group.map(({index})=>data[method][index][0]), y:group.map(({index})=>data[method][index][1]),
        mode:'markers',type:'scatter',name:escape(topic), customdata:group.map(({index})=>index),
        text:group.map(({chunk})=>`${escape(chunk.id)} · ${escape(chunk.title)}<br>${escape(chunk.text.slice(0,180))}…`),
        hovertemplate:'%{text}<extra></extra>',marker:{size:10,opacity:.85}};
    });
    const layout = {paper_bgcolor:'transparent',plot_bgcolor:'#111720',font:{color:'#cbd6e6'},hovermode:'closest',height:620,
      margin:{l:50,r:20,t:20,b:50},xaxis:{title:{text:`${method.toUpperCase()} 1`}},yaxis:{title:{text:`${method.toUpperCase()} 2`}},
      uirevision:`${data.model}/${data.variant}/${method}`,legend:{orientation:'h'}};
    await Plotly.react('map',traces,layout,{responsive:true,displaylogo:false,scrollZoom:true});
    if (ticket !== generation) return;
    $('map').removeAllListeners('plotly_click');
    $('map').on('plotly_click',(event)=>showPoint(data,event.points[0].customdata));
    text($('map-status'),`${data.model}/${data.variant} · ${points.length}/${data.chunks.length} точек · seed ${data.seed}. Доступно ${datasets.length} индексов${unavailable.length ? `; отсутствуют ${unavailable.length}` : ''}.`);
    const ids = points.map(({chunk})=>escape(chunk.id));
    const matrix = points.map((left)=>points.map((right)=>data.cosine[left.index][right.index]));
    await Plotly.react('heatmap',points.length ? [{z:matrix,x:ids,y:ids,type:'heatmap',colorscale:'RdBu',reversescale:true,zmin:-1,zmax:1,
      hovertemplate:'%{x} ↔ %{y}<br>cosine %{z:.4f}<extra></extra>'}] : [],
      {paper_bgcolor:'transparent',plot_bgcolor:'#111720',font:{color:'#cbd6e6'},title:{text:'Cosine в исходном пространстве · все отфильтрованные записи'},
        height:540,margin:{l:85,r:30,t:60,b:100},xaxis:{tickangle:-60}}, {responsive:true,displaylogo:false});
    if (ticket !== generation) return;
    $('heatmap').removeAllListeners('plotly_click');
    $('heatmap').on('plotly_click',(event)=>{
      const clicked = event.points[0].x; const row = points.find(({chunk})=>escape(chunk.id)===clicked);
      if (row) showPoint(data,row.index);
    });
  }
  function showPoint(data,index) {
    const chunk = data.chunks[index]; if (!chunk) return;
    const info = $('point-info'); info.replaceChildren();
    info.append(text(document.createElement('h2'),`${chunk.id} · ${chunk.title}`),text(document.createElement('pre'),chunk.text));
    const meta = document.createElement('details'); meta.append(text(document.createElement('summary'),'Все метаданные'),text(document.createElement('pre'),JSON.stringify(chunk,null,2))); info.append(meta);
    info.append(text(document.createElement('h3'),'5 ближайших в исходном пространстве (без фильтров карты)'));
    const neighbors = data.cosine[index].map((score,index)=>({score,index})).filter((item)=>item.index!==index).sort((a,b)=>b.score-a.score || a.index-b.index).slice(0,5);
    const list = document.createElement('ol');
    neighbors.forEach((item) => {
      const row = document.createElement('li'); const target = data.chunks[item.index];
      const button = text(document.createElement('button'),`${target.id} · cosine ${item.score.toFixed(4)} · ${target.title}`);
      button.className = 'neighbor'; button.addEventListener('click',()=>showPoint(data,item.index)); row.append(button); list.append(row);
    }); info.append(list);
  }
  async function load() {
    try {
      const embedded = document.getElementById('map-data'); let data;
      if (embedded) data = {datasets:JSON.parse(embedded.textContent),unavailable:[]};
      else { const response = await fetch('/api/maps'); if (!response.ok) throw new Error('Не удалось загрузить карты.'); data = await response.json(); }
      datasets = data.datasets; unavailable = data.unavailable;
      [...new Set([...datasets,...unavailable].map((item)=>item.model))].forEach((model)=>$('map-model').append(text(document.createElement('option'),model)));
      if (!datasets.length) { text($('map-status'),'Проекции пока не созданы. Запустите python -m scripts.visualize_embeddings после сборки индексов.'); return; }
      $('map-model').value = datasets[0].model; $('map-variant').value = datasets[0].variant;
      updateFilters(); await render();
    } catch (error) { text($('map-status'),error.message); }
  }
  ['map-model','map-variant'].forEach((id)=>$(id).addEventListener('change',()=>{updateFilters();render().catch((error)=>text($('map-status'),error.message));}));
  ['projection','prefix-filter','topic-filter','id-search'].forEach((id)=>$(id).addEventListener('input',()=>render().catch((error)=>text($('map-status'),error.message))));
  load();
})();
