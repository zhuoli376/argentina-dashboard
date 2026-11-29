"""Generate the static site into /docs. The page contains NO data values and NO per-series metadata:
it fetches docs/data/*.json (copied from data/ by the pipeline) at load time."""
from __future__ import annotations

import shutil
from pathlib import Path

from .common import ROOT, load_config, write_json_atomic

GROUP_TITLES = {
    "disinflation": "Disinflation",
    "growth_jobs": "Growth and jobs",
    "external": "External stability and monetary stance",
}

HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Argentina macro dashboard (INDEC &amp; BCRA)</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<header class="wrap">
  <h1>Argentina: disinflation, growth, jobs and external stability</h1>
  <p class="sub">Data: INDEC and BCRA only. Sample: January 2019 to the latest available observation.</p>
  <section id="banner" class="banner" aria-label="Refresh status">
    <div class="stamp"><span class="k">Last successful refresh</span>
      <span class="v" id="refresh-utc">loading…</span>
      <span class="v2" id="refresh-ba"></span></div>
    <div class="stamp-note">Written only when the whole pipeline finishes successfully. It says nothing about how recent the data are; see each series' latest observation below.</div>
    <table id="obs-table" class="obs"><caption>Latest observation per series (date of the last data point)</caption>
      <thead><tr><th>Series</th><th>Latest observation</th><th>Fetch status</th></tr></thead><tbody></tbody></table>
  </section>
  <nav class="filters" aria-label="Time range">
    <span class="k">Range</span>
    <button data-years="0" aria-pressed="true">All (since 2019)</button>
    <button data-years="5" aria-pressed="false">Last 5 years</button>
    <button data-years="3" aria-pressed="false">Last 3 years</button>
    <button data-years="1" aria-pressed="false">Last 12 months</button>
  </nav>
</header>
<main class="wrap" id="groups"></main>
<section class="wrap how" id="how">
  <h2>How to read this</h2>
  <ul>
    <li>Each chart shows one indicator. Charts with two panels show two different measures stacked (never two scales on one axis).</li>
    <li>Hover (or focus) a chart to read exact values; every chart has a table view and a link to its full CSV.</li>
    <li>"Last successful refresh" is when the pipeline last completed without errors. "Latest observation" is the date of the last data point in a series. They are different things.</li>
    <li>A series marked <b>STALE</b> failed to refresh; the last good data is shown. A <b>source lag</b> flag means the source has not published a recent observation.</li>
    <li>Growth rates (m/m, y/y) and rolling sums are computed by the pipeline from index/levels as stated under each chart.</li>
    <li>The exchange rate is quoted as ARS per 1 USD: a rise means peso depreciation.</li>
  </ul>
</section>
<section class="wrap notes" id="notes">
  <h2>Notes and caveats</h2>
  <ul>
    <li><b>A 3500 methodology:</b> BCRA changed the Comunicación "A" 3500 calculation methodology effective 1 Jan 2026, so the series may have a break (statement from the project brief; confirm on the BCRA page).</li>
    <li><b>EMAE revisions:</b> the latest EMAE value is a preliminary estimate and is revised in later releases; history can also change.</li>
    <li><b>Reserves:</b> gross international reserves are provisional and subject to valuation changes.</li>
    <li><b>EPH lag:</b> unemployment is quarterly and published with a lag of about a quarter.</li>
    <li><b>Access layer:</b> INDEC series are retrieved through the datos.gob.ar Series de Tiempo API; INDEC remains the original source and the access layer can lag INDEC's own release. The latest observation date under each chart shows what was actually retrieved.</li>
    <li><b>Policy rate:</b> TAMAR (private banks), nominal annual rate (TNA), BCRA monetary statistics API v4.0. If TAMAR cannot be verified the fallback is the monetary base, and the chart notes would say so.</li>
    <li>No editorial conclusions are drawn on this page; it presents data and notes only.</li>
  </ul>
</section>
<script src="vendor/plotly.min.js"></script>
<script src="app.js"></script>
</body>
</html>
"""

CSS = """
:root{color-scheme:light;--page:#f9f9f9;--surface:#fff;--ink:#191919;--ink2:#666;--grid:#e7e7e7;--axis:#c2c2c2;
--series-1:#257de0;--series-2:#f47230;--series-3:#00b894;--warn:#8a5a00;--warn-bg:#fff4d6;--bad:#a4161a;--bad-bg:#fde8e8;--ok:#006c10;--ring:rgba(11,11,11,.10)}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--page:#0b0b0b;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;--axis:#474747;
--series-1:#338ced;--series-2:#e76624;--series-3:#00a888;--warn:#fbb315;--warn-bg:#2b2208;--bad:#f08a8b;--bad-bg:#2e1213;--ok:#53c556;--ring:rgba(255,255,255,.10)}}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:16px}
h1{font-size:1.5rem;margin:.4em 0 .1em}h2{font-size:1.2rem;margin:1.6em 0 .6em}h3{font-size:1.05rem;margin:0 0 .2em}
.sub,.k,.stamp-note,.meta dt,caption{color:var(--ink2)}
.sub{margin:0 0 12px}
.banner{background:var(--surface);border:1px solid var(--ring);border-radius:10px;padding:14px 16px}
.stamp{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:baseline}
.stamp .v{font-size:1.25rem;font-weight:600}.stamp .v2{color:var(--ink2)}
.stamp-note{font-size:.85rem;margin:4px 0 10px}
table{border-collapse:collapse;width:100%}
th,td{text-align:left;padding:4px 8px;border-bottom:1px solid var(--grid);font-size:.88rem}
caption{text-align:left;font-size:.85rem;padding:4px 0}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.filters{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:14px 0 0}
button{font:inherit;color:var(--ink);background:var(--surface);border:1px solid var(--axis);border-radius:8px;padding:5px 12px;cursor:pointer}
button[aria-pressed=true]{border-color:var(--series-1);font-weight:600}
button:focus-visible,summary:focus-visible{outline:2px solid var(--series-1);outline-offset:2px}
.group-title{border-bottom:2px solid var(--axis);padding-bottom:4px}
.card{background:var(--surface);border:1px solid var(--ring);border-radius:10px;padding:14px 16px;margin:14px 0}
.card .units{color:var(--ink2);font-size:.85rem;margin:0 0 6px}
.chart{width:100%}
.flag{display:inline-block;border-radius:6px;padding:2px 8px;font-size:.8rem;font-weight:600;margin:4px 6px 4px 0}
.flag.stale,.flag.lag{background:var(--warn-bg);color:var(--warn)}.flag.error{background:var(--bad-bg);color:var(--bad)}.flag.ok{color:var(--ok)}
.flagmsg{font-size:.82rem;color:var(--ink2);margin:0 0 6px;word-break:break-word}
dl.meta{display:grid;grid-template-columns:max-content 1fr;gap:2px 12px;margin:10px 0 0;font-size:.85rem}
dl.meta dt{margin:0}dl.meta dd{margin:0;word-break:break-word}
a{color:var(--series-1)}
details{margin-top:8px}summary{cursor:pointer;color:var(--ink2);font-size:.88rem}
.tablewrap{max-height:320px;overflow:auto;margin-top:6px}
ul{padding-left:1.2em}li{margin:.3em 0}
.notes li,.how li{font-size:.92rem}
@media (max-width:600px){.wrap{padding:10px}dl.meta{grid-template-columns:1fr}dl.meta dt{margin-top:6px;font-weight:600}h1{font-size:1.25rem}}
@media (forced-colors:active){.flag{border:1px solid CanvasText}}
"""

JS = r"""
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
"""


def build(root: Path = ROOT) -> None:
    cfg = load_config(root / "config" / "series.yaml")
    docs = root / "docs"
    (docs / "vendor").mkdir(parents=True, exist_ok=True)
    (docs / "data").mkdir(parents=True, exist_ok=True)
    (docs / "index.html").write_text(HTML, encoding="utf-8")
    (docs / "style.css").write_text(CSS, encoding="utf-8")
    (docs / "app.js").write_text(JS, encoding="utf-8")
    (docs / ".nojekyll").write_text("", encoding="utf-8")
    import plotly  # vendored so the site has no CDN dependency
    src = Path(plotly.__file__).parent / "package_data" / "plotly.min.js"
    shutil.copy2(src, docs / "vendor" / "plotly.min.js")
    groups: dict[str, list[str]] = {}
    for key, s in cfg["series"].items():
        groups.setdefault(s["group"], []).append(key)
    write_json_atomic(docs / "data" / "manifest.json", {
        "groups": groups, "titles": GROUP_TITLES, "names": {k: s["name"] for k, s in cfg["series"].items()}})
