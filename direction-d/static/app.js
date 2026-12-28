import {el, photo, periodName, MODE_NAMES, renderFusion, setupResults} from './analysis.js';

const $ = id => document.getElementById(id);
const place = id => catalog.places[id]?.place_name || id;
let catalog, current, queryUrl, requestNo = 0, mode = 'cascade', focusId;
let replayModel = 'dinov2-small', replayCondition = 'full', lastFormalId = 'P05_B_front';
let scale = 1, x = 0, y = 0;
const view = $('viewport'), layer = $('layer'), overlay = $('mapOverlay');

function message(text = '', error = false) {
  $('notice').textContent = text;
  $('notice').hidden = !text;
  $('notice').classList.toggle('error', error);
}

async function read(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw Error(data.error || '请求失败');
  return data;
}

function page() {
  return {'#fusion': 'fusion', '#results': 'results'}[location.hash] || 'locate';
}

function navigate() {
  if (!catalog) return;
  const active = page();
  for (const a of document.querySelectorAll('nav a')) {
    if (a.hash === '#' + active) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  }
  $('heading').hidden = active === 'results' || !current;
  $('pageTitle').textContent = active === 'fusion' ? '候选融合、置信度与按需几何验证' : '校园视觉定位';
  $('locatePage').hidden = active !== 'locate' || !current;
  $('fusionPage').hidden = active !== 'fusion' || !current;
  $('resultsPage').hidden = active !== 'results';
  $('footer').hidden = false;
  $('footnote').textContent = active === 'results'
    ? '仅统计正式查询（每模型 120 张），现场上传或粘贴的照片不计入实验统计。'
    : '支持拖拽或直接按 Ctrl+V 粘贴截图实时定位；检索范围限于已知 20 个校园点位。';
  if (active === 'locate' && current && current[mode]) updateMapFocus(current[mode]);
  window.scrollTo(0, 0);
}
window.addEventListener('hashchange', navigate);

function pan() {
  const w = view.clientWidth, h = view.clientHeight;
  x = Math.max(-1206 * scale + w * .18, Math.min(x, w * .82));
  y = Math.max(-1473 * scale + h * .18, Math.min(y, h * .82));
  layer.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + scale + ')';
  for (const dot of layer.querySelectorAll('button')) {
    dot.style.transform = 'translate(-50%,-50%) scale(' + (1 / scale) + ')';
  }
}

function zoom(factor) {
  const newScale = Math.min(2.6, Math.max(.23, scale * factor));
  x = view.clientWidth / 2 + (x - view.clientWidth / 2) * newScale / scale;
  y = view.clientHeight / 2 + (y - view.clientHeight / 2) * newScale / scale;
  scale = newScale;
  pan();
}

function candidateShares(d) {
  if (d.voting_available && d.weight_shares && Object.keys(d.weight_shares).length) {
    return d.weight_shares;
  }
  const total = Object.values(d.counts || {}).reduce((a, b) => a + b, 0) || 1;
  return Object.fromEntries(Object.entries(d.counts || {}).map(([k, v]) => [k, v / total]));
}

function renderSpatialOverlay(selectedId) {
  overlay.replaceChildren();
  if (!current) return;
  const ns = 'http://www.w3.org/2000/svg';
  const shares = candidateShares(current);

  // 1. Weighted competition halos for all Top-5 candidate places
  for (const [pid, share] of Object.entries(shares)) {
    const p = catalog.places[pid];
    if (!p) continue;
    const cx = Number(p.map_x_px), cy = Number(p.map_y_px);
    const radius = 22 + 44 * share;
    const circle = document.createElementNS(ns, 'circle');
    circle.setAttribute('cx', cx);
    circle.setAttribute('cy', cy);
    circle.setAttribute('r', radius.toFixed(1));
    const isSelected = pid === selectedId;
    circle.setAttribute('fill', isSelected ? '#514cdb28' : '#e69a3326');
    circle.setAttribute('stroke', isSelected ? '#514cdb' : '#e69a33');
    circle.setAttribute('stroke-width', isSelected ? '2.5' : '2');
    circle.setAttribute('stroke-dasharray', isSelected ? '' : '6 4');
    overlay.append(circle);
  }

  // 2. Misprediction displacement vector (Truth -> Mispredicted place)
  const truth = current.truth;
  if (truth && selectedId && truth !== selectedId && catalog.places[truth] && catalog.places[selectedId]) {
    const pt = catalog.places[truth], ps = catalog.places[selectedId];
    const x1 = Number(pt.map_x_px), y1 = Number(pt.map_y_px);
    const x2 = Number(ps.map_x_px), y2 = Number(ps.map_y_px);
    const dist = Math.hypot(x2 - x1, y2 - y1);
    const sameRoute = pt.route === ps.route;

    const defs = document.createElementNS(ns, 'defs');
    const marker = document.createElementNS(ns, 'marker');
    marker.setAttribute('id', 'errArrow');
    marker.setAttribute('viewBox', '0 0 10 10');
    marker.setAttribute('refX', '8');
    marker.setAttribute('refY', '5');
    marker.setAttribute('markerWidth', '7');
    marker.setAttribute('markerHeight', '7');
    marker.setAttribute('orient', 'auto-start-reverse');
    const path = document.createElementNS(ns, 'path');
    path.setAttribute('d', 'M 0 1 L 10 5 L 0 9 z');
    path.setAttribute('fill', '#be4126');
    marker.append(path);
    defs.append(marker);
    overlay.append(defs);

    const line = document.createElementNS(ns, 'line');
    line.setAttribute('x1', x1);
    line.setAttribute('y1', y1);
    line.setAttribute('x2', x2);
    line.setAttribute('y2', y2);
    line.setAttribute('stroke', '#be4126');
    line.setAttribute('stroke-width', '3.5');
    line.setAttribute('stroke-dasharray', '10 7');
    line.setAttribute('marker-end', 'url(#errArrow)');
    overlay.append(line);

    const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
    const tagText = `${sameRoute ? '同片区相邻混淆' : '跨片区立面混淆'} · 偏移 ${Math.round(dist)} px`;
    const rect = document.createElementNS(ns, 'rect');
    const w = tagText.length * 13 + 22;
    rect.setAttribute('x', (mx - w / 2).toFixed(1));
    rect.setAttribute('y', (my - 15).toFixed(1));
    rect.setAttribute('width', w);
    rect.setAttribute('height', '30');
    rect.setAttribute('rx', '8');
    rect.setAttribute('fill', '#be4126f0');
    const txt = document.createElementNS(ns, 'text');
    txt.setAttribute('x', mx.toFixed(1));
    txt.setAttribute('y', (my + 5).toFixed(1));
    txt.setAttribute('text-anchor', 'middle');
    txt.setAttribute('fill', '#ffffff');
    txt.setAttribute('font-size', '13.5');
    txt.setAttribute('font-weight', '700');
    txt.textContent = tagText;
    overlay.append(rect, txt);
  }
}

function updateMapFocus(id, recenter = true) {
  if (!id || !catalog.places[id]) return;
  focusId = id;
  const p = catalog.places[id];
  const truth = current?.truth;
  const shares = current ? candidateShares(current) : {};
  const isMispred = !!(truth && current && id === current[mode] && id !== truth);

  if (recenter) {
    if (isMispred && catalog.places[truth]) {
      // Frame both the true building and the mispredicted building together!
      const pt = catalog.places[truth];
      const minX = Math.min(Number(p.map_x_px), Number(pt.map_x_px));
      const maxX = Math.max(Number(p.map_x_px), Number(pt.map_x_px));
      const minY = Math.min(Number(p.map_y_px), Number(pt.map_y_px));
      const maxY = Math.max(Number(p.map_y_px), Number(pt.map_y_px));
      const spanW = Math.max(220, maxX - minX + 180);
      const spanH = Math.max(220, maxY - minY + 180);
      scale = Math.max(.42, Math.min(.95, Math.min(view.clientWidth / spanW, view.clientHeight / spanH)));
      x = view.clientWidth / 2 - ((minX + maxX) / 2) * scale;
      y = view.clientHeight * .53 - ((minY + maxY) / 2) * scale;
    } else {
      scale = Math.max(.61, Math.min(1.1, view.clientWidth / 730));
      x = view.clientWidth / 2 - p.map_x_px * scale;
      y = view.clientHeight * .55 - p.map_y_px * scale;
    }
  }

  for (const dot of layer.querySelectorAll('button')) {
    const pid = dot.dataset.id;
    const active = pid === id;
    const isTruth = isMispred && pid === truth;
    const isRival = !active && !isTruth && shares[pid] != null;

    dot.replaceChildren();
    dot.setAttribute('aria-pressed', active);
    if (active) {
      dot.className = isMispred ? 'pin err-pin' : 'pin';
      const label = el('span', place(pid));
      label.prepend(el('small', pid));
      dot.append(label);
    } else if (isTruth) {
      dot.className = 'truth-dot';
      dot.append(el('span', `真实: ${pid} ${place(pid)}`));
    } else if (isRival) {
      dot.className = 'rival-dot';
      const pct = current.voting_available ? `${(100 * shares[pid]).toFixed(0)}%` : '候选';
      dot.append(el('span', `${pid} · ${pct}`));
    } else {
      dot.className = 'dot';
    }
  }

  renderSpatialOverlay(id);

  $('maptag').textContent = id !== current[mode]
    ? '浏览地点 · ' + p.route
    : MODE_NAMES[mode] + '  /  ' + p.route;

  if (isMispred) {
    const pt = catalog.places[truth];
    const dist = Math.round(Math.hypot(Number(p.map_x_px) - Number(pt.map_x_px), Number(p.map_y_px) - Number(pt.map_y_px)));
    $('coord').textContent = `误判偏移：真实 ${truth}(${pt.route}) → 预测 ${id}(${p.route}) · 距离 ${dist} px`;
  } else {
    const rivalCount = Math.max(0, Object.keys(shares).length - 1);
    $('coord').textContent = `底图坐标 (${p.map_x_px}, ${p.map_y_px}) px` +
      (rivalCount ? ` · 地图已标出其余 ${rivalCount} 个 Top-5 竞争候选` : '');
  }
  pan();
}

function drawMap() {
  for (const [id, p] of Object.entries(catalog.places)) {
    const dot = el('button');
    dot.dataset.id = id;
    dot.title = place(id);
    dot.setAttribute('aria-label', place(id));
    dot.style.left = p.map_x_px + 'px';
    dot.style.top = p.map_y_px + 'px';
    dot.onclick = () => updateMapFocus(id, true);
    layer.append(dot);
  }
  const leg = $('mapLegend');
  leg.innerHTML = '<span><i style="background:#514cdb"></i>当前预测</span>' +
    '<span><i style="background:#e69a33"></i>Top-5 竞争圈</span>' +
    '<span><i style="background:#087964"></i>真实点位(误判时)</span>';
}

$('overview').onclick = () => {
  const points = Object.values(catalog.places);
  const xs = points.map(p => Number(p.map_x_px)), ys = points.map(p => Number(p.map_y_px));
  const left = Math.min(...xs), top = Math.min(...ys);
  const w = Math.max(...xs) - left, h = Math.max(...ys) - top;
  scale = Math.min((view.clientWidth - 110) / w, (view.clientHeight - 94) / h);
  x = (view.clientWidth - w * scale) / 2 - left * scale - 18;
  y = (view.clientHeight - h * scale) / 2 - top * scale + 6;
  overlay.replaceChildren();
  for (const dot of layer.querySelectorAll('button')) {
    dot.className = 'dot';
    dot.replaceChildren();
    dot.setAttribute('aria-pressed', false);
  }
  $('maptag').textContent = '校园地图 · ' + points.length + ' 个地点';
  $('coord').textContent = '点击任意标记查看建筑地点';
  pan();
};
$('plus').onclick = () => zoom(1.28);
$('minus').onclick = () => zoom(1 / 1.28);
$('reset').onclick = () => current && current[mode] && updateMapFocus(current[mode], true);
new ResizeObserver(() => {
  if (current && view.clientWidth) updateMapFocus(focusId || current[mode], true);
}).observe(view);

let drag;
view.onpointerdown = e => {
  if (e.target.closest('button')) return;
  drag = [e.clientX - x, e.clientY - y];
  view.setPointerCapture(e.pointerId);
};
view.onpointermove = e => {
  if (drag) { x = e.clientX - drag[0]; y = e.clientY - drag[1]; pan(); }
};
view.onpointerup = view.onpointercancel = view.onlostpointercapture = () => { drag = null; };
view.onkeydown = e => {
  const step = {ArrowLeft: [30, 0], ArrowRight: [-30, 0], ArrowUp: [0, 30], ArrowDown: [0, -30]}[e.key];
  if (step) { e.preventDefault(); x += step[0]; y += step[1]; pan(); }
};

const PICK_KEYS = ['top1', 'vote', 'weighted', 'rerank', 'cascade'];

function select(which) {
  if (!current[which]) which = 'cascade';
  mode = which;
  const id = current[mode], truth = current.truth;
  $('title').textContent = place(id);
  $('caption').textContent = id + '  ·  ' + catalog.places[id].route +
    (truth ? '　·　真实地点 ' + truth + ' ' + place(truth) : '　·　现场上传/粘贴照片，真值未知');
  $('judgement').textContent = !truth ? '实时推理' : truth === id ? '命中' : '误判';
  $('judgement').classList.toggle('err', !!truth && truth !== id);

  const conf = current.confidence;
  const cb = $('confBadge');
  if (conf) {
    cb.textContent = conf.label;
    cb.title = conf.reason;
    cb.className = conf.level === 'low' ? 'badge warn' : (conf.level === 'verified' ? 'badge verified' : 'badge');
  } else {
    cb.textContent = '';
  }

  for (const key of PICK_KEYS) {
    const btn = $(key);
    const pid = current[key];
    btn.disabled = !pid;
    btn.setAttribute('aria-pressed', key === mode);
    btn.querySelector('strong').textContent = pid ? `${pid} ${place(pid)}` : '候选不足 5 张';
  }
  for (const card of $('cards').children) {
    card.classList.toggle('active', card.dataset.id === id);
  }
  if (view.clientWidth) updateMapFocus(id, true);
}

for (const key of PICK_KEYS) {
  $(key).onclick = () => current && current[key] && select(key);
}

function enlarge(src, title) {
  $('large').src = src;
  $('zoomtitle').textContent = title;
  $('zoom').showModal();
}
$('photo').onclick = () => enlarge($('query').src, $('filename').textContent);
$('inputPhoto').onclick = () => $('photo').click();

const STAGE_NOTES = {
  high_gap_top1: '高分差直接采纳 Top-1（零局部开销）',
  sift_ransac: '低分差由 SIFT+RANSAC 几何内点确认',
  weighted_fallback: '低分差且几何无支撑 → 自动由 E2 加权投票兜底',
  top1_fallback: '候选不足 5 张，保留首位预测',
};

function updateStatusStrip(d, isLive) {
  const rd = d.rerank_detail;
  const strip = $('statusStrip');
  strip.className = 'status-strip';
  const gapStr = d.gap != null ? d.gap.toFixed(4) : 'N/A';
  const thStr = rd.threshold != null ? rd.threshold.toFixed(4) : 'N/A';

  let leftText = '';
  if (d.confidence && d.confidence.level === 'low') {
    strip.classList.add('warn');
    leftText = d.confidence.reason;
  } else if (rd.fallback_reason === 'opencv_unavailable' || rd.fallback_reason === 'rerank_unavailable') {
    strip.classList.add('warn');
    leftText = `分差 Δ = ${gapStr}（阈值 τ = ${thStr}）· 未安装 OpenCV，级联决策已自动由 E2 加权投票兜底`;
  } else if (rd.triggered) {
    strip.classList.add('triggered');
    leftText = `Δ = ${gapStr} ≤ τ = ${thStr} · ${STAGE_NOTES[d.cascade_stage] || ''}`;
  } else {
    leftText = `Δ = ${gapStr} > τ = ${thStr} · ${STAGE_NOTES[d.cascade_stage] || ''}`;
  }
  const rightText = isLive && rd.global_ms != null
    ? `实时耗时：全局 ${rd.global_ms.toFixed(1)} ms / 局部 ${rd.local_ms.toFixed(1)} ms`
    : (d.condition === 'cross' ? '预计算回放 · 40 张跨视角库' : '预计算回放 · 60 张完整库');
  strip.replaceChildren(el('span', leftText), el('b', rightText));
}

function render(d, file) {
  current = d;
  const isLive = !!file;
  if (!isLive) {
    lastFormalId = d.query_id;
    replayModel = d.model;
    replayCondition = d.condition;
    $('modelSelect').value = replayModel;
    $('conditionSelect').value = replayCondition;
  }
  $('replayControls').hidden = isLive;

  if (queryUrl) URL.revokeObjectURL(queryUrl);
  queryUrl = isLive ? URL.createObjectURL(file) : null;
  const qSrc = queryUrl || photo(d.query_id);
  $('query').src = qSrc;
  $('queryBadge').textContent = isLive ? '现场上传 / 粘贴' : '正式查询图';

  const qMeta = catalog.queries[d.query_id];
  $('filename').textContent = isLive
    ? file.name
    : `${d.query_id} · ${periodName[qMeta.split]} · ${d.condition === 'cross' ? '跨视角40张库' : '完整60张库'}`;
  $('source').textContent = `${d.model_label} · ${isLive ? '实时检索推理' : '预计算回放'}`;
  $('source').classList.toggle('live', isLive);

  $('sub-top1').textContent = `首位余弦 ${d.hits[0].similarity.toFixed(4)}`;
  $('sub-vote').textContent = d.voting_available
    ? (d.tied.length ? `平票 ${d.counts[d.vote]} 票 · 取最前` : `${d.counts[d.vote]} / 5 票`)
    : '排除同方向后不足 5 张';
  $('sub-weighted').textContent = d.voting_available
    ? `权重占比 ${(100 * d.weight_shares[d.weighted]).toFixed(1)}%`
    : '排除同方向后不足 5 张';
  $('sub-rerank').textContent = d.rerank_detail.triggered
    ? (d.rerank_detail.fallback_reason === 'no_local_support' ? '已触发 · 无几何支撑退回首位' : '已触发 SIFT+RANSAC')
    : (d.rerank_detail.fallback_reason === 'opencv_unavailable' ? '无 OpenCV · 退回首位' : '高分差跳过局部匹配');
  $('sub-cascade').textContent = STAGE_NOTES[d.cascade_stage] || '推荐最终级联输出';

  for (const b of $('shortcuts').querySelectorAll('button')) {
    const matched = !isLive
      && b.dataset.id === d.query_id
      && b.dataset.model === d.model
      && b.dataset.condition === d.condition;
    b.setAttribute('aria-pressed', matched);
  }

  $('topKTag').textContent = `Top ${d.hits.length}`;
  $('cards').replaceChildren();
  d.hits.forEach((hit, idx) => {
    const card = el('button', undefined, 'card panel');
    const img = el('img');
    const info = el('span', undefined, 'info');
    const label = hit.place_id + '  ' + place(hit.place_id);
    img.src = photo(hit.reference_id);
    img.alt = label;
    card.dataset.id = hit.place_id;
    const wText = d.hit_weights[idx] != null ? `w=${d.hit_weights[idx].toFixed(2)}` : hit.reference_id;
    const meta = el('small', `${hit.reference_id} (${wText})`);
    meta.append(el('b', hit.similarity.toFixed(4)));
    info.append(el('b', label), meta);
    card.append(img, el('span', '#' + hit.rank, 'rank'), info);
    card.onclick = () => enlarge(img.src, label + ' · ' + hit.reference_id);
    $('cards').append(card);
  });

  updateStatusStrip(d, isLive);
  renderFusion(d, place, enlarge, qSrc, isLive, read);
  select('cascade');
}

async function load(id, file = null, target = null, model = replayModel, condition = replayCondition) {
  const no = ++requestNo;
  message(file ? '正在实时提取特征并执行级联几何验证…' : '正在读取候选与级联验证记录…');
  try {
    const d = file
      ? await read('/api/query', {method: 'POST', headers: {'X-Campus-Upload': '1'}, body: file})
      : await read(`/api/case?id=${encodeURIComponent(id)}&model=${encodeURIComponent(model)}&condition=${encodeURIComponent(condition)}`);
    if (no !== requestNo) return;
    render(d, file);
    message();
    if (target && location.hash !== '#' + target) location.hash = target;
    else navigate();
  } catch (err) {
    if (no === requestNo) message(err.message + (current ? ' 当前结果未更新。' : ''), true);
  }
}

$('modelSelect').onchange = () => {
  replayModel = $('modelSelect').value;
  load(lastFormalId, null, null, replayModel, replayCondition);
};
$('conditionSelect').onchange = () => {
  replayCondition = $('conditionSelect').value;
  load(lastFormalId, null, null, replayModel, replayCondition);
};

function upload(file) {
  if (!file || !catalog) return;
  window.scrollTo(0, 0);
  if (!catalog.model_file) {
    return message('现场上传或粘贴图片需先下载 DINOv2 权重。请运行 python direction-d/download_model.py 并刷新本页（正式样例回放无需权重）。', true);
  }
  if (!file.size || file.size > 20 * 1024 * 1024) {
    return message('请选择 20 MB 以内的非空图片。', true);
  }
  load(null, file, 'locate');
}

$('upload').onclick = () => $('file').click();
$('file').onchange = e => { upload(e.target.files[0]); e.target.value = ''; };
window.ondragover = e => { e.preventDefault(); document.body.classList.add('dragging'); };
window.ondragleave = e => { if (!e.relatedTarget) document.body.classList.remove('dragging'); };
window.ondrop = e => {
  e.preventDefault();
  document.body.classList.remove('dragging');
  for (const dialog of document.querySelectorAll('dialog[open]')) dialog.close();
  upload(e.dataTransfer.files[0]);
};

// Global Ctrl+V clipboard image paste localization
window.addEventListener('paste', e => {
  const items = e.clipboardData?.items || [];
  for (const item of items) {
    if (item.type && item.type.startsWith('image/')) {
      const blob = item.getAsFile();
      if (blob) {
        e.preventDefault();
        for (const dialog of document.querySelectorAll('dialog[open]')) dialog.close();
        const ext = blob.type.split('/')[1] || 'png';
        const named = new File([blob], `clipboard-paste.${ext}`, {type: blob.type});
        upload(named);
        return;
      }
    }
  }
});

for (const d of document.querySelectorAll('dialog')) {
  d.querySelector('.close').onclick = () => d.close();
  d.onclick = e => { if (e.target === d) d.close(); };
}

for (const button of $('shortcuts').querySelectorAll('button')) {
  button.onclick = () => load(
    button.dataset.id,
    null,
    null,
    button.dataset.model || 'dinov2-small',
    button.dataset.condition || 'full',
  );
}

const thumbnails = new IntersectionObserver(entries => {
  for (const entry of entries) if (entry.isIntersecting) {
    const img = entry.target;
    img.src = img.dataset.src;
    thumbnails.unobserve(img);
  }
}, {root: $('samples'), rootMargin: '100px'});

function samples() {
  thumbnails.disconnect();
  $('samples').replaceChildren();
  const filter = $('filter').value.toLowerCase().trim();
  const activeQueries = catalog.models[replayModel].queries;
  for (const [id, meta] of Object.entries(activeQueries)) {
    const {place_id: pid, split: round} = meta;
    const title = place(pid);
    if (($('split').value && round !== $('split').value) || !(id.toLowerCase() + title).includes(filter)) continue;
    const b = el('button'), img = el('img');
    img.dataset.src = photo(id) + '&size=small';
    img.alt = '';
    thumbnails.observe(img);
    const tag = meta.triggered ? ' · Δ≤τ 触发验证' : '';
    b.append(img, el('b', title), el('span', id + tag));
    b.onclick = () => {
      $('picker').close();
      load(id, null, page() === 'fusion' ? 'fusion' : 'locate', replayModel, replayCondition);
    };
    $('samples').append(b);
  }
  if (!$('samples').childElementCount) $('samples').textContent = '没有找到对应照片';
  $('samples').scrollTop = 0;
}
$('browse').onclick = () => { samples(); $('picker').showModal(); };
$('split').onchange = $('filter').oninput = samples;

(async () => {
  try {
    catalog = await read('/api/catalog');
    drawMap();
    const envNote = catalog.opencv ? 'OpenCV 几何匹配就绪' : '离线几何回放模式';
    $('scope').textContent = `Campus-20　/　${Object.keys(catalog.places).length} 个地点　/　${catalog.references} 张参考图　/　${envNote}`;
    setupResults(catalog, place, (id, m = 'dinov2-small', cond = 'full') => load(id, null, 'fusion', m, cond));
    $('browse').disabled = $('upload').disabled = false;
    await load('P05_B_front', null, null, 'dinov2-small', 'full');
  } catch (e) {
    message('数据加载失败。' + e.message, true);
  }
})();
