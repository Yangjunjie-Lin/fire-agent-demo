from __future__ import annotations

import html
import json
from typing import Any


STYLE = """
:root{color-scheme:dark;--bg:#08111f;--panel:#101d30;--line:#28405f;--accent:#ff7a45;--text:#eaf2ff;--muted:#98abc4}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 system-ui,sans-serif}header{padding:18px 24px;border-bottom:1px solid var(--line);display:flex;gap:18px;align-items:center}nav a{color:#b9d4f4;margin-right:14px;text-decoration:none}main{padding:24px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px}.card,.panel{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px}.value{font-size:28px;font-weight:700;color:var(--accent)}table{border-collapse:collapse;width:100%}th,td{padding:8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}input,select,button{background:#162740;color:var(--text);border:1px solid #3b587c;border-radius:5px;padding:7px}button{cursor:pointer}pre{white-space:pre-wrap;word-break:break-word;color:#c8d9ed}.muted{color:var(--muted)}#graph{width:100%;height:70vh;background:#07101b;border:1px solid var(--line)}.toolbar{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}.node{cursor:grab}.edge{stroke:#4b6789;stroke-width:1}.label{fill:#dbeaff;font-size:10px;pointer-events:none}
"""

NAV = '<nav><a href="dashboard.html">Dashboard</a><a href="graph.html">Graph</a><a href="review_queue.html">Reviews</a><a href="bundle_comparison.html">Bundles</a><a href="quality_report.html">Quality</a><a href="experiment_lineage.html">Experiments</a></nav>'


def safe_script_data(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")


def page(title: str, body: str, *, script: str = "", data: Any | None = None) -> str:
    embedded = f'<script id="page-data" type="application/json">{safe_script_data(data)}</script>' if data is not None else ""
    return f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{html.escape(title)}</title><style>{STYLE}</style></head><body><header><strong>FireAgent Resource Admin v1</strong>{NAV}</header><main><h1>{html.escape(title)}</h1>{body}</main>{embedded}<script>{script}</script></body></html>'


def json_table(rows: list[dict[str, Any]], columns: list[str], limit: int = 1000) -> str:
    head = "".join(f"<th>{html.escape(column)}</th>" for column in columns)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(row.get(column, '')))}</td>" for column in columns) + "</tr>" for row in rows[:limit])
    return f'<div class="panel"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


GRAPH_SCRIPT = r"""
const data=JSON.parse(document.getElementById('page-data').textContent);const svg=document.getElementById('graph');const ns='http://www.w3.org/2000/svg';
let scale=1,panX=0,panY=0,drag=null;const scene=document.createElementNS(ns,'g');svg.appendChild(scene);const visible=new Map();
function color(t){return {rule:'#ff7a45',evidence_chunk:'#42b883',kg_triple:'#a987ff',resource_bundle:'#ffd166',source:'#5dade2',quality_issue:'#ef476f',experiment_run:'#06d6a0'}[t]||'#7796b8'}
const viewTypes={lineage:['source','source_document','document_version','clean_text','evidence_chunk','rule','kg_triple'],'rule-evidence':['source','evidence_chunk','rule','safety_constraint','sop_template','kg_triple'],bundle:['resource_bundle','rule','safety_constraint','sop_template','evidence_chunk','kg_triple','dynamic_state_schema','dynamic_state_snapshot'],review:['raw_asset','review_item','source'],experiment:['dataset','experiment_run','resource_bundle','runtime_config','evaluation_report','freeze_snapshot'],quality:['quality_issue']};
function layout(){scene.innerHTML='';visible.clear();const q=(document.getElementById('search').value||'').toLowerCase(),type=document.getElementById('type').value,layer=document.getElementById('layer').value,status=document.getElementById('status').value,view=document.getElementById('view').value,bundle=document.getElementById('bundle').value,max=Math.max(1,Number(document.getElementById('max').value)||data.nodes.length),allowed=viewTypes[view]||null,bundleNode='bundle:'+bundle,bundleMembers=new Set(data.edges.filter(e=>!bundle||e.source===bundleNode&&e.type==='INCLUDES').flatMap(e=>[e.source,e.target]));const nodes=data.nodes.filter(n=>(!q||(n.id+' '+n.label).toLowerCase().includes(q))&&(!type||n.type===type)&&(!layer||n.layer===layer)&&(!status||n.review_status===status)&&(!allowed||allowed.includes(n.type))&&(!bundle||bundleMembers.has(n.id))).slice(0,max);nodes.forEach((n,i)=>{n.x=n.x||70+(i%12)*105;n.y=n.y||60+Math.floor(i/12)*85;visible.set(n.id,n)});data.edges.filter(e=>visible.has(e.source)&&visible.has(e.target)).forEach(e=>{const a=visible.get(e.source),b=visible.get(e.target),line=document.createElementNS(ns,'line');line.setAttribute('class','edge');line.setAttribute('x1',a.x);line.setAttribute('y1',a.y);line.setAttribute('x2',b.x);line.setAttribute('y2',b.y);line.dataset.s=e.source;line.dataset.t=e.target;scene.appendChild(line)});nodes.forEach(n=>{const g=document.createElementNS(ns,'g');g.setAttribute('class','node');g.setAttribute('transform',`translate(${n.x},${n.y})`);g.dataset.id=n.id;const c=document.createElementNS(ns,'circle');c.setAttribute('r','9');c.setAttribute('fill',color(n.type));const t=document.createElementNS(ns,'text');t.setAttribute('class','label');t.setAttribute('x','13');t.setAttribute('y','4');t.textContent=(n.label||n.id).slice(0,26);g.append(c,t);g.onpointerdown=e=>{drag={n,g};g.setPointerCapture(e.pointerId)};g.onpointermove=e=>{if(!drag)return;n.x+=e.movementX/scale;n.y+=e.movementY/scale;layout()};g.onpointerup=()=>drag=null;g.onclick=()=>document.getElementById('detail').textContent=JSON.stringify({node:n,incoming:data.edges.filter(e=>e.target===n.id),outgoing:data.edges.filter(e=>e.source===n.id)},null,2);scene.appendChild(g)});transform()}
function transform(){scene.setAttribute('transform',`translate(${panX},${panY}) scale(${scale})`)}svg.onwheel=e=>{e.preventDefault();scale=Math.max(.2,Math.min(4,scale*(e.deltaY<0?1.1:.9)));transform()};let panning=false,last;svg.onpointerdown=e=>{if(e.target===svg){panning=true;last=e}};svg.onpointermove=e=>{if(panning){panX+=e.clientX-last.clientX;panY+=e.clientY-last.clientY;last=e;transform()}};svg.onpointerup=()=>panning=false;
for(const id of ['search','view','type','layer','status','bundle','max'])document.getElementById(id).oninput=layout;document.getElementById('export').onclick=()=>{const blob=new Blob([JSON.stringify([...visible.values()],null,2)],{type:'application/json'}),a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='fireagent-graph-nodes.json';a.click();URL.revokeObjectURL(a.href)};layout();
"""
