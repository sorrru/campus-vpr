'use strict';
const $ = id => document.getElementById(id);
const el = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
const photo = id => '/photo?id=' + encodeURIComponent(id);
const place = id => catalog.places[id].place_name;
let catalog, current, queryUrl, requestNo=0, mode='top1', focusId;
let scale=1, x=0, y=0;
const view=$('viewport'), layer=$('layer');

function message(text='', error=false) {
  $('notice').textContent=text;
  $('notice').hidden=!text;
  $('notice').classList.toggle('error',error);
}
async function read(url, options) {
  const response=await fetch(url,options);
  const data=await response.json();
  if (!response.ok) throw Error(data.error || '请求失败');
  return data;
}

function pan() {
  const w=view.clientWidth,h=view.clientHeight;
  x=Math.max(-1206*scale+w*.18,Math.min(x,w*.82));
  y=Math.max(-1473*scale+h*.18,Math.min(y,h*.82));
  layer.style.transform='translate('+x+'px,'+y+'px) scale('+scale+')';
  for (const dot of layer.querySelectorAll('button')) dot.style.transform='translate(-50%,-50%) scale('+(1/scale)+')';
}
function zoom(factor) {
  const newScale=Math.min(2.6,Math.max(.23,scale*factor));
  x=view.clientWidth/2+(x-view.clientWidth/2)*newScale/scale;
  y=view.clientHeight/2+(y-view.clientHeight/2)*newScale/scale;
  scale=newScale;pan();
}
function center(id) {
  focusId=id;
  const p=catalog.places[id];
  scale=Math.max(.59,Math.min(1.14,view.clientWidth/745));
  x=view.clientWidth/2-p.map_x_px*scale;
  y=view.clientHeight*.55-p.map_y_px*scale;
  for(const dot of layer.querySelectorAll('button')) {
    const active=dot.dataset.id===id;
    dot.className=active?'pin':'dot';
    dot.replaceChildren();
    if (active) dot.append(el('span',id+'  '+place(id)));
  }
  $('maptag').textContent=id!==current[mode]?'浏览地点 · '+p.route:
    (mode==='top1'?'Top-1 首选':'Top-5 投票')+'  /  '+p.route;
  $('coord').textContent='底图坐标  ('+p.map_x_px+', '+p.map_y_px+') px';
  pan();
}
function drawMap() {
  for (const [id,p] of Object.entries(catalog.places)) {
    const dot=el('button'); dot.dataset.id=id;
    dot.title=place(id);dot.setAttribute('aria-label',place(id));dot.style.left=p.map_x_px+'px';dot.style.top=p.map_y_px+'px';
    dot.onclick=()=>center(id);layer.append(dot);
  }
}
$('plus').onclick=()=>zoom(1.28);
$('minus').onclick=()=>zoom(1/1.28);
$('reset').onclick=()=>center(current[mode]);
new ResizeObserver(()=>{ if (current && view.clientWidth) center(focusId || current[mode]); }).observe(view);
let drag;
view.onpointerdown=e=>{
  if(e.target.closest('button'))return;
  drag=[e.clientX-x,e.clientY-y];view.setPointerCapture(e.pointerId);
};
view.onpointermove=e=>{if (drag){ x=e.clientX-drag[0];y=e.clientY-drag[1];pan(); }};
view.onpointerup=view.onpointercancel=view.onlostpointercapture=()=>{drag=null;};
view.onkeydown=e=>{
  const step={ArrowLeft:[30,0],ArrowRight:[-30,0],ArrowUp:[0,30],ArrowDown:[0,-30]}[e.key];
  if(step){e.preventDefault(); x+=step[0]; y+=step[1];pan();}
};
function select(which) {
  mode=which;
  const id=current[mode],truth=current.truth;
  $('title').textContent=place(id);
  $('caption').textContent=(mode==='top1'?'首位预测':'投票预测')+'  /  '+id+
    (truth?'　·　真实地点 '+place(truth):'　·　上传图片，真值未知');
  $('judgement').textContent=!truth?'':truth===id?'命中':'误判';
  $('judgement').classList.toggle('err',!!truth && truth!==id);
  for (const key of ['top1','vote']) {
    $(key).setAttribute('aria-pressed',key===mode);
    $(key).querySelector('strong').textContent=place(current[key]);
  }
  for(const card of $('cards').children) card.classList.toggle('active',card.dataset.id===id);
  center(id);
}
for(const key of ['top1','vote']) $(key).onclick=()=>select(key);
function enlarge(src,title) {
  $('large').src=src;$('zoomtitle').textContent=title;$('zoom').showModal();
}
$('photo').onclick=()=>enlarge($('query').src,$('filename').textContent);
function render(d,file) {
  current=d;
  if(queryUrl) URL.revokeObjectURL(queryUrl);
  queryUrl=file?URL.createObjectURL(file):null;
  $('query').src=queryUrl||photo(d.query_id);
  $('filename').textContent=file?file.name:d.query_id+'   /   '+(catalog.queries[d.query_id].split==='query_day'?'白天':'傍晚');
  $('source').textContent='DINOv2  ·  '+(file?'实时检索':'正式候选回放');
  $('results').hidden=false; $('list').hidden=false;
  for(const b of document.querySelectorAll('[data-id]')) b.classList.toggle('active',b.dataset.id===d.query_id);
  const counts=Object.entries(d.counts).sort((a,b)=>b[1]-a[1]);
  $('tally').textContent=counts.map(([id,n])=>id+' × '+n).join('　');
  $('cards').replaceChildren();
  for(const hit of d.hits) {
    const card=el('button',undefined,'card'),img=el('img'),info=el('span',undefined,'info');
    const label=hit.place_id+'  '+place(hit.place_id);
    img.src=photo(hit.reference_id);img.alt=label;card.dataset.id=hit.place_id;
    const meta=el('small',hit.reference_id);
    meta.append(el('b',hit.similarity.toFixed(4)));
    info.append(el('b',label),meta);
    card.append(img,el('span','#'+hit.rank,'rank'),info);
    card.onclick=()=>enlarge(img.src,label+' · '+hit.reference_id);
    $('cards').append(card);
  }
  const why=d.tied.length?d.tied.join('、')+' 并列最高票，'+d.vote+' 最先出现。':
    place(d.vote)+' 获得 '+d.counts[d.vote]+' 票，票数最多。';
  $('explain').textContent=why+(d.top1===d.vote?'两种方法的预测一致。':'投票将预测从'+place(d.top1)+'改为'+place(d.vote)+'。');
  select(d.truth && d.top1!==d.vote?'vote':'top1');
}
async function load(id,file=null) {
  const no=++requestNo;
  message(file?'照片检索中，首次建立参考库需要一些时间…':'正在读取正式候选…');
  try {
    const d=file ? await read('/api/query',{method:'POST',headers:{'X-Campus-Upload':'1'},body:file}):
      await read('/api/case?id='+encodeURIComponent(id));
    if(no!==requestNo)return;
    message();render(d,file);
  } catch(err) {if(no===requestNo)message(err.message+' 当前结果未更新。',true);}
}
function upload(file) {
  if (!file) return;
  if (!catalog.model_file) return message('上传需先下载 DINOv2 权重。请运行 python direction-d/download_model.py 并刷新本页。',true);
  if(file.size>20*1024*1024) return message('文件超过 20 MB，请缩小后重试。',true);
  load(null,file);
}
$('upload').onclick=()=>$('file').click();
$('file').onchange=e=>{upload(e.target.files[0]);e.target.value='';};
window.ondragover=e=>{e.preventDefault();document.body.classList.add('dragging');};
window.ondragleave=e=>{if(!e.relatedTarget)document.body.classList.remove('dragging');};
window.ondrop=e=>{e.preventDefault();document.body.classList.remove('dragging');upload(e.dataTransfer.files[0]);};
for(const d of document.querySelectorAll('dialog')) {
  d.querySelector('.close').onclick=()=>d.close();
  d.onclick=e=>{if(e.target===d)d.close();};
}
for(const button of document.querySelectorAll('[data-id]')) button.onclick=()=>load(button.dataset.id);
const thumbnails = new IntersectionObserver(entries=>{
  for(const entry of entries) if(entry.isIntersecting){
    const img=entry.target;
    img.src=img.dataset.src;
    thumbnails.unobserve(img);
  }
},{root:$('samples'),rootMargin:'100px'});
function samples() {
  thumbnails.disconnect();
  $('samples').replaceChildren();
  const filter=$('filter').value.toLowerCase().trim();
  for(const [id,meta] of Object.entries(catalog.queries)) {
    const {place_id:pid, split:round}=meta;
    const title=place(pid);
    if(($('split').value && round!==$('split').value) || !(id.toLowerCase()+title).includes(filter))continue;
    const b=el('button'),img=el('img');img.dataset.src=photo(id)+'&size=small';img.alt='';thumbnails.observe(img);
    b.append(img,el('b',title),el('span',id));
    b.onclick=()=>{$('picker').close();load(id);};
    $('samples').append(b);
  }
  if (!$('samples').childElementCount) $('samples').textContent='没有找到对应照片';
  $('samples').scrollTop=0;
}
$('browse').onclick=()=>{samples();$('picker').showModal();};
$('split').onchange=$('filter').oninput=samples;
(async()=>{
  try {
    catalog=await read('/api/catalog');drawMap();
    await load('P06_C_front');
  } catch(e) {message('数据加载失败。'+e.message,true);}
})();
