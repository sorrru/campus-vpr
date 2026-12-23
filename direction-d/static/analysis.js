// The server supplies both decisions and all aggregate figures. This module only presents them.
const $ = id => document.getElementById(id);
export function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
export const photo = id => '/photo?id=' + encodeURIComponent(id);
export const periodName = {all:'全部', query_day:'白天', query_dusk:'傍晚'};
const colors = ['#5653dc', '#0c9c90', '#e69a33', '#ba598b', '#417ec2'];

function image(src, label) {
  const img = el('img');
  img.src = src;
  img.alt = label;
  return img;
}

export function renderFusion(d, place, enlarge) {
  const counts = Object.entries(d.counts).sort((a,b) => b[1]-a[1]);
  const color = Object.fromEntries(Object.keys(d.counts).map((pid,i) => [pid, colors[i]]));
  const same = d.top1 === d.vote;
  const why = d.tied.length
    ? d.tied.join('、')+' 各得 '+d.counts[d.vote]+' 票，并列最高。'+d.vote+' 在并列地点中排名最靠前。'
    : place(d.vote)+' 获得 '+d.counts[d.vote]+' 票，票数最多。';
  $('tally').textContent = counts.map(([pid,n]) => pid+' × '+n).join('　');
  $('explain').textContent = why+(same ? '两种方法预测一致。' : '投票改变了首选结果。');
  $('pipelineImage').src = $('query').src;
  $('pipelineName').textContent = $('filename').textContent;
  $('pipelineName').title = $('filename').textContent;

  $('ranking').replaceChildren();
  const hasNegative = d.hits.some(h => h.similarity < 0);
  for (const h of d.hits) {
    const pid = h.place_id;
    const row = el('button', undefined, 'rank-row');
    const pic = image(photo(h.reference_id), h.reference_id);
    const text = el('span', undefined, 'rank-text');
    const track = el('span', undefined, 'track');
    const bar = el('span');
    // Use a zero line in the middle for queries with negative cosine scores.
    const zero = hasNegative ? 50 : 0;
    const value = h.similarity * (100-zero);
    bar.style.left = (zero+Math.min(0,value))+'%';
    bar.style.width = Math.abs(value)+'%';
    bar.style.background = color[pid];
    track.classList.toggle('signed', hasNegative);
    track.append(bar);
    text.append(el('strong', pid+' '+place(pid)), track);
    row.append(el('small','#'+h.rank), pic, text, el('b',h.similarity.toFixed(4)));
    row.onclick = () => enlarge(pic.src, place(pid)+' · '+h.reference_id);
    $('ranking').append(row);
  }
  $('voteTotal').textContent = counts.length+' 个地点 · 共 '+d.hits.length+' 票';
  $('legend').replaceChildren();
  const arcs = [];
  let start = 0;
  for (const [pid,n] of counts) {
    const end = start+100*n/d.hits.length;
    arcs.push(color[pid]+' '+start+'% '+(end-.6)+'%', 'white '+(end-.6)+'% '+end+'%');
    start = end;
    const item = el('div');
    const bullet = el('i');
    bullet.style.background = color[pid];
    item.append(bullet, el('span', pid+' '+place(pid)), el('b',n+' 票'));
    $('legend').append(item);
  }
  $('donut').style.background = 'conic-gradient('+arcs.join(',')+')';
  $('winCount').textContent = d.counts[d.vote];
  $('decisions').replaceChildren();
  for (const key of ['top1','vote']) {
    const row = el('div');
    const hit = d[key]===d.truth;
    row.append(el('span', key==='top1'?'Top-1 首选':'Top-5 投票'), el('strong',place(d[key])));
    if (d.truth) row.append(el('b',hit?'命中':'误判',hit?'badge':'badge miss'));
    $('decisions').append(row);
  }
  $('reasonTitle').textContent = d.tied.length?'平票时看候选排名':same?'两种方法预测一致':'票数改变了预测';
  let reason = why;
  if (!same) {
    const ranks = pid => d.hits.filter(h=>h.place_id===pid).map(h=>h.rank).join('、');
    reason = d.tied.length ? why+'首位的'+place(d.top1)+'只有 '+d.counts[d.top1]+' 票。' :
      '第 '+ranks(d.top1)+' 名是'+place(d.top1)+'，共 '+d.counts[d.top1]+' 票。'+
      place(d.vote)+'凭第 '+ranks(d.vote)+' 名的 '+d.counts[d.vote]+' 票胜出。';
  }
  reason += d.truth ? '真实地点为'+place(d.truth)+'。' : '上传照片没有真实地点标签。';
  $('reasonText').textContent = reason+'每张图权重相同。';
}

function pressed(group, value) {
  for (const b of $(group).children) b.setAttribute('aria-pressed', b.dataset[group]===value);
}
function percent(n) {
  return Number(n).toFixed(2).replace(/\.00$/, '')+'%';
}

// All filters below operate on formal queries, independently of the open photo.
export function setupResults(catalog, place, replay) {
  let period = 'all', outcome = 'miss', page = 0;
  const size = 8;
  const summaries = Object.fromEntries(catalog.summary.map(row => [row.split, row]));
  const queries = Object.entries(catalog.queries);
  for (const key of ['all','query_day','query_dusk']) {
    const group = summaries[key];
    const row = el('div', undefined, 'comparison');
    row.dataset.group = key;
    const label = el('div');
    label.append(el('strong',periodName[key]), el('small',group.queries+' 张'));
    const series = el('div');
    for (const method of ['top1','vote']) {
      const pct = group[method+'_pct'];
      const line = el('div', undefined, method);
      const track = el('div', undefined, 'track');
      const bar = el('span');
      bar.style.width = pct+'%';
      track.append(bar);
      line.append(track, el('b',percent(pct)));
      line.setAttribute('aria-label',(method==='top1'?'Top-1 首选':'Top-5 投票')+' '+percent(pct));
      series.append(line);
    }
    row.append(label,series);
    $('comparisons').append(row);
  }

  function updateCases() {
    pressed('outcome',outcome);
    const rows = queries.filter(([,q]) =>
      (period==='all' || period===q.split) && (q.vote===q.place_id)===(outcome==='hit'));
    const pages = Math.ceil(rows.length/size);
    $('caseCount').textContent = rows.length+' 张';
    $('cases').replaceChildren();
    for (const [id,q] of rows.slice(page*size,(page+1)*size)) {
      const item = el('button',undefined,'case panel');
      const img = image(photo(id)+'&size=small','');
      img.loading = 'lazy';
      const meta = el('span');
      meta.append(el('small',periodName[q.split]+' · '+id), el('strong',place(q.place_id)));
      const result = el('span', '投票预测 '+place(q.vote), q.place_id===q.vote?'ok':'wrong');
      meta.append(result);
      item.title = '查看 '+id+' 的候选和投票';
      item.append(img, meta, el('span','›','arrow'));
      item.onclick = () => replay(id);
      $('cases').append(item);
    }
    if (!rows.length) $('cases').append(el('p','该组没有匹配的案例。'));
    $('pager').hidden = pages<2;
    $('prev').disabled = page===0;
    $('next').disabled = page>=pages-1;
    $('pageCount').textContent = (page+1)+' / '+pages;
  }

  function update() {
    pressed('period', period);
    const group = summaries[period];
    for (const row of $('comparisons').children) {
      row.classList.toggle('selected', row.dataset.group===period);
    }
    const change = Number(group.delta_pp);
    $('deltaTitle').textContent = periodName[period]+'查询 · 投票前后命中率变化';
    $('delta').textContent = (change>0?'+':'')+group.delta_pp;
    $('deltaText').textContent = group.top1_hits===group.queries
      ? 'Top-1 在这 '+group.queries+' 张查询中全部命中，投票后有 '+group.introduced+' 张改判错误。'
      : '在 '+group.queries+' 张查询中，投票纠正了 '+group.corrected+
      ' 次错误，新增 '+group.introduced+' 次误判。';
    $('hits').replaceChildren();
    for (const [key, label] of [['top1','Top-1 首选'], ['vote','Top-5 投票']]) {
      const item = el('div');
      item.append(el('span',label), el('b', group[key+'_hits']+' / '+group.queries));
      $('hits').append(item);
    }
    page=0;
    updateCases();
  }
  for (const b of $('period').children) b.onclick=()=>{period=b.dataset.period;update();};
  for (const b of $('outcome').children) b.onclick=()=>{outcome=b.dataset.outcome;page=0;updateCases();};
  $('prev').onclick=()=>{page--;updateCases();};
  $('next').onclick=()=>{page++;updateCases();};
  update();
}
