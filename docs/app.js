
(function(){
'use strict';
const DATA='data/';
const GROUP_ORDER=['disinflation','growth_jobs','external'];
const ACCESS={datos_gob_ar:'via datos.gob.ar Series de Tiempo API (original source: INDEC)',bcra_api_v4:'BCRA monetary statistics API v4.0 (original source: BCRA)'};
let range=0, manifest, status, cache={}, drawn=[];

function el(tag,attrs,...kids){const e=document.createElement(tag);
  for(const [k,v] of Object.entries(attrs||{})){ if(k==='class')e.className=v; else e.setAttribute(k,v);}
  for(const c of kids){ if(c==null)continue; e.appendChild(typeof c==='string'?document.createTextNode(c):c);} return e;}
async function getJSON(name,optional){
  try{const r=await fetch(DATA+name,{cache:'no-store'}); if(!r.ok) throw new Error(r.status); return await r.json();}
  catch(e){ if(optional) return null; throw e; }}
const tok=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const fmt=v=>Number(v).toLocaleString(undefined,{maximumFractionDigits:2});

function cut(f,latest){ if(!f) return {dates:[],values:[]};
  if(!range) return f;
  const d=new Date(latest+'T00:00:00Z'); d.setUTCFullYear(d.getUTCFullYear()-range);
  const lim=d.toISOString().slice(0,10); const i=f.dates.findIndex(x=>x>=lim);
  return i<0?{dates:[],values:[]}:{dates:f.dates.slice(i),values:f.values.slice(i)}; }

function flagsFor(st){const box=el('div');
  if(!st) return box;
  if(st.status==='stale') box.append(el('span',{class:'flag stale'},'⚠ STALE: last good data shown'));
  if(st.status==='error') box.append(el('span',{class:'flag error'},'✖ ERROR: no data available'));
  if(st.status!=='ok' && st.message) box.append(el('p',{class:'flagmsg'},'Last fetch failed: '+st.message));
  if(st.lagging) box.append(el('span',{class:'flag lag'},'ℹ Source lag: latest observation is '+st.lag_days+' days old'));
  return box;}

function drawChart(div,data){
  const meta=data.meta, panels=meta.display.panels, palette=[tok('--series-1'),tok('--series-2'),tok('--series-3')];
  const latest=meta.latest_observation, traces=[]; let slot=0;
  const legend=panels.some(p=>p.traces.length>1);
  const wide={monthly:0.6*30*864e5,quarterly:0.6*91*864e5};
  panels.forEach((p,pi)=>p.traces.forEach(t=>{
    const f=cut(data.series[t.series],latest), color=palette[slot++%palette.length];
    const ax=pi?{xaxis:'x2',yaxis:'y2'}:{xaxis:'x',yaxis:'y'};
    const name=t.label, hover='%{y:,.2f}<extra>'+name.replace(/[<>]/g,'')+'</extra>';
    if(t.style==='bar'){
      traces.push(Object.assign({type:'bar',x:f.dates,y:f.values,name,marker:{color},width:meta.frequency in wide?wide[meta.frequency]:undefined,hovertemplate:hover},ax));
    }else{
      const step=t.style==='step';
      traces.push(Object.assign({type:'scatter',mode:step?'lines+markers':'lines',x:f.dates,y:f.values,name,
        line:{width:2,color,shape:step?'hv':'linear'},marker:{size:8,color,line:{width:2,color:tok('--surface')}},hovertemplate:hover},ax));
      if(f.dates.length && p.traces[0]===t){const n=f.dates.length-1;
        traces.push(Object.assign({type:'scatter',mode:'markers+text',x:[f.dates[n]],y:[f.values[n]],text:[fmt(f.values[n])],textposition:'top left',
          textfont:{color:tok('--ink'),size:12},marker:{size:9,color,line:{width:2,color:tok('--surface')}},showlegend:false,hoverinfo:'skip'},ax));}
    }}));
  const two=panels.length>1, ink2=tok('--ink2'), grid=tok('--grid'), axis=tok('--axis');
  const ax=(o)=>Object.assign({gridcolor:grid,linecolor:axis,zerolinecolor:axis,tickfont:{color:ink2,size:11},automargin:true},o);
  const layout={height:two?560:340,margin:{l:64,r:24,t:two?8:8,b:36},paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',
    font:{family:'system-ui,-apple-system,"Segoe UI",sans-serif',color:tok('--ink')},hovermode:'x unified',bargap:.25,showlegend:legend,
    legend:{orientation:'h',y:1.08,x:0,font:{color:ink2,size:12}},
    hoverlabel:{bgcolor:tok('--surface'),font:{color:tok('--ink')},bordercolor:axis},
    xaxis:ax({type:'date',showgrid:false,anchor:'y',showticklabels:!two}),
    yaxis:ax({domain:two?[.60,1]:[0,1],title:{text:panels[0].y_title,font:{color:ink2,size:12}}}),annotations:[]};
  if(two){layout.xaxis2=ax({type:'date',showgrid:false,anchor:'y2',matches:'x'});
    layout.yaxis2=ax({domain:[0,.40],title:{text:panels[1].y_title,font:{color:ink2,size:12}}});
    panels.forEach((p,i)=>{ if(p.title) layout.annotations.push({xref:'paper',yref:'paper',x:0,y:i?.43:1.0,xanchor:'left',yanchor:'bottom',showarrow:false,text:p.title,font:{color:ink2,size:12}});});
    layout.margin.t=20; }
  Plotly.react(div,traces,layout,{responsive:true,displayModeBar:false});
}

function tableFor(data,key){
  const names=data.meta.display.table_series||Object.keys(data.series), map={}, dates=new Set();
  names.forEach(n=>{const f=data.series[n]; if(!f) return; map[n]={}; f.dates.forEach((d,i)=>{map[n][d]=f.values[i]; dates.add(d);});});
  const rows=[...dates].sort().reverse().slice(0,60);
  const t=el('table'); const hr=el('tr',{},el('th',{},'Date')); names.forEach(n=>hr.append(el('th',{class:'num'},n))); t.append(el('thead',{},hr));
  const tb=el('tbody'); rows.forEach(d=>{const tr=el('tr',{},el('td',{},d)); names.forEach(n=>tr.append(el('td',{class:'num'},map[n]&&map[n][d]!=null?fmt(map[n][d]):'')));tb.append(tr);});
  t.append(tb);
  return el('details',{},el('summary',{},'Table view (most recent 60 dates)'),el('div',{class:'tablewrap'},t),
    el('p',{class:'flagmsg'},'Full series: ',el('a',{href:DATA+key+'.csv'},key+'.csv')));
}

function metaBlock(m){
  const ids=Object.entries(m.series_id).map(([k,v])=>k+': '+v).join(' · ');
  const dl=el('dl',{class:'meta'});
  const add=(k,v)=>{dl.append(el('dt',{},k)); dl.append(el('dd',{},v));};
  add('Units',m.units); add('Frequency',m.frequency);
  add('Source',el('span',{},m.source_org+' – ',el('a',{href:m.source_url,rel:'noopener'},m.source_name)));
  add('Access',ACCESS[m.access_layer]||m.access_layer);
  add('Transformation',m.transformation);
  add('Latest observation',m.latest_observation);
  add('Data retrieved (UTC)',m.fetched_at_utc);
  add('Series ID',ids);
  const notes=(m.notes||[]); if(notes.length) add('Notes',el('ul',{},...notes.map(n=>el('li',{},n))));
  return dl;}

async function buildCard(key){
  const card=el('article',{class:'card',id:'card-'+key}), st=status.series[key]||{};
  let data=null; try{data=await getJSON(key+'.json');}catch(e){}
  card.append(el('h3',{},data?data.meta.name:key));
  card.append(flagsFor(st));
  if(!data){card.append(el('p',{},'No data available yet for this series.')); return card;}
  card.append(el('p',{class:'units'},data.meta.units+' · '+data.meta.frequency));
  const div=el('div',{class:'chart',role:'img','aria-label':data.meta.name+' chart. A table view is available below.'}); card.append(div);
  cache[key]={data,div};
  card.append(tableFor(data,key)); card.append(metaBlock(data.meta));
  return card;}

function redraw(){Object.values(cache).forEach(c=>drawChart(c.div,c.data));}

async function main(){
  [manifest,status]=await Promise.all([getJSON('manifest.json'),getJSON('status.json',true).then(s=>s||{series:{}})]);
  const refresh=await getJSON('refresh.json',true);
  $id('refresh-utc').textContent=refresh?refresh.utc+' (UTC)':'never (no fully successful run yet)';
  $id('refresh-ba').textContent=refresh?refresh.buenos_aires+' (Buenos Aires)':'';
  const tb=document.querySelector('#obs-table tbody');
  const groups=$id('groups');
  for(const g of GROUP_ORDER){ const keys=manifest.groups[g]||[]; if(!keys.length) continue;
    const sec=el('section',{},el('h2',{class:'group-title'},manifest.titles[g])); groups.append(sec);
    for(const k of keys){
      const st=status.series[k]||{status:'error'};
      tb.append(el('tr',{},el('td',{},manifest.names[k]),el('td',{class:'num'},st.latest_observation||'–'),
        el('td',{},st.status==='ok'?(st.lagging?'ok (source lag)':'ok'):st.status.toUpperCase())));
      sec.append(await buildCard(k)); if(cache[k]) drawChart(cache[k].div,cache[k].data); } }
  document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{
    range=Number(b.dataset.years); document.querySelectorAll('.filters button').forEach(x=>x.setAttribute('aria-pressed',String(x===b))); redraw();}));
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change',redraw);
}
function $id(i){return document.getElementById(i);}
main().catch(e=>{$id('refresh-utc').textContent='Could not load data files: '+e.message;});
})();
