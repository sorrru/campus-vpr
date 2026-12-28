// Present server-verified fusion, cascade, confidence, risk-coverage, and spatial diagnostics.
const $ = id => document.getElementById(id);

export const STAGE_NOTES = {
  high_gap_top1: '高分差直接采纳 Top-1',
  sift_ransac: '采用 SIFT + RANSAC 重排结果',
  weighted_fallback: '几何无支撑，采用 E2 加权投票',
  top1_fallback: '候选不足，保留首位预测',
  unavailable_weighted: '未能进行几何复核，采用 E2 加权投票',
  unavailable_top1: '无法复核或投票，保留首位预测',
};

export function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

export const photo = id => '/photo?id=' + encodeURIComponent(id);
export const periodName = {all: '全部', query_day: '白天', query_dusk: '傍晚'};
export const MODE_NAMES = {
  top1: 'Top-1 首选 (E0)',
  vote: 'Top-5 等权投票 (E1)',
  weighted: 'Top-5 加权投票 (E2)',
  adaptive: '分差自适应融合',
  rerank: '按需几何验证 (E6)',
  cascade: '级联融合 (E6→E2)',
};
const colors = ['#5653dc', '#0c9c90', '#e69a33', '#ba598b', '#417ec2'];

const REASON_LABELS = {
  '': '几何一致（通过单应矩阵内点检验）',
  large_gap: '高分差（Δ > τ），按需跳过局部几何计算',
  too_few_matches: '有效 SIFT 匹配不足 8 对（弱纹理或视角差异过大）',
  weak_geometry: 'RANSAC 内点 < 8 或内点率 < 25%（疑似重复窗格/纹理误配）',
  invalid_geometry: '无法估计有效单应矩阵（特征点共线或几何退化）',
  no_local_support: '前三候选均无有效几何内点支撑（单独 E6 退回首位；级联融合自动改由 E2 加权投票兜底）',
  opencv_unavailable: '当前运行环境未安装 OpenCV，级联融合自动改由 E2 加权投票兜底',
  cache_unavailable: '局部特征缓存不可用，级联融合自动改由 E2 加权投票兜底',
  rerank_unavailable: '局部验证模块未加载，自动回退至全局融合',
  need_other_place: '候选中缺少异地点对照，保留首位预测',
};

function image(src, label) {
  const img = el('img');
  img.src = src;
  img.alt = label;
  return img;
}

function pressed(group, key, value) {
  for (const b of $(group).children) b.setAttribute('aria-pressed', b.dataset[key] === value);
}

function percent(n) {
  return Number(n).toFixed(2).replace(/\.00$/, '') + '%';
}

function renderSvgCorrespondence(viewer, querySrc, refId, refLabel, geom) {
  viewer.hidden = false;
  viewer.replaceChildren();
  const [qw, qh] = geom.query_size;
  const [rw, rh] = geom.ref_size;
  const gapX = 28;
  const H = Math.max(qh, rh);
  const qScale = H / qh, rScale = H / rh;
  const qDrawW = qw * qScale, rDrawW = rw * rScale;
  const totalW = qDrawW + gapX + rDrawW;

  const pointsQ = geom.points_query || [];
  const pointsR = geom.points_reference || [];
  const mask = geom.mask || [];
  const inlierCount = mask.filter(Boolean).length;

  const head = el('div', undefined, 'match-head');
  head.append(
    el('strong', `SIFT + RANSAC 特征对应连线 · 查询图 ↔ ${refId} (${refLabel})`),
    el('span', `有效比值匹配 ${pointsQ.length} 对 · RANSAC 内点 ${inlierCount} 对（绿线）`, 'muted'),
  );
  viewer.append(head);

  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', `0 0 ${totalW.toFixed(1)} ${H.toFixed(1)}`);
  svg.setAttribute('class', 'match-svg');

  const mkImg = (href, xPos, width, height) => {
    const im = document.createElementNS(ns, 'image');
    im.setAttribute('href', href);
    im.setAttribute('x', xPos);
    im.setAttribute('y', '0');
    im.setAttribute('width', width);
    im.setAttribute('height', height);
    im.setAttribute('preserveAspectRatio', 'none');
    return im;
  };
  svg.append(mkImg(querySrc, 0, qDrawW, H));
  svg.append(mkImg(photo(refId), qDrawW + gapX, rDrawW, H));

  pointsQ.forEach((pq, idx) => {
    if (mask[idx]) return;
    const pr = pointsR[idx];
    const c1 = document.createElementNS(ns, 'circle');
    c1.setAttribute('cx', (pq[0] * qScale).toFixed(1));
    c1.setAttribute('cy', (pq[1] * qScale).toFixed(1));
    c1.setAttribute('r', '3');
    c1.setAttribute('fill', '#f59e0b88');
    const c2 = document.createElementNS(ns, 'circle');
    c2.setAttribute('cx', (qDrawW + gapX + pr[0] * rScale).toFixed(1));
    c2.setAttribute('cy', (pr[1] * rScale).toFixed(1));
    c2.setAttribute('r', '3');
    c2.setAttribute('fill', '#f59e0b88');
    svg.append(c1, c2);
  });

  pointsQ.forEach((pq, idx) => {
    if (!mask[idx]) return;
    const pr = pointsR[idx];
    const x1 = (pq[0] * qScale).toFixed(1), y1 = (pq[1] * qScale).toFixed(1);
    const x2 = (qDrawW + gapX + pr[0] * rScale).toFixed(1), y2 = (pr[1] * rScale).toFixed(1);
    const line = document.createElementNS(ns, 'line');
    line.setAttribute('x1', x1); line.setAttribute('y1', y1);
    line.setAttribute('x2', x2); line.setAttribute('y2', y2);
    line.setAttribute('stroke', '#10b981');
    line.setAttribute('stroke-width', '2.1');
    line.setAttribute('stroke-opacity', '0.86');
    const c1 = document.createElementNS(ns, 'circle');
    c1.setAttribute('cx', x1); c1.setAttribute('cy', y1); c1.setAttribute('r', '3.6');
    c1.setAttribute('fill', '#34d399');
    const c2 = document.createElementNS(ns, 'circle');
    c2.setAttribute('cx', x2); c2.setAttribute('cy', y2); c2.setAttribute('r', '3.6');
    c2.setAttribute('fill', '#34d399');
    svg.append(line, c1, c2);
  });

  viewer.append(svg);
}

export function renderFusion(d, place, enlarge, querySrc, isLive, apiRead) {
  const uniquePlaces = [...new Set(d.hits.map(h => h.place_id))];
  const color = Object.fromEntries(uniquePlaces.map((pid, i) => [pid, colors[i % colors.length]]));

  $('pipelineImage').src = querySrc;
  $('pipelineName').textContent = $('filename').textContent;
  $('pipelineName').title = $('filename').textContent;
  $('pipelineModel').textContent = `${d.model_label} 全局检索`;
  $('referenceCount').textContent = `${d.condition === 'cross' ? '40 张跨视角参考库' : '60 张完整参考库'} · Top-${d.hits.length}`;

  const rd = d.rerank_detail;
  const gapText = d.gap != null ? d.gap.toFixed(4) : 'N/A';
  const thText = rd.threshold != null ? rd.threshold.toFixed(4) : 'N/A';
  $('pipelineGap').textContent = `Δ = ${gapText} vs τ = ${thText}`;
  $('pipelineAction').textContent = STAGE_NOTES[d.cascade_stage];

  if (d.voting_available) {
    const counts = Object.entries(d.counts).sort((a, b) => b[1] - a[1]);
    const wSorted = Object.entries(d.weights).sort((a, b) => b[1] - a[1]);
    $('tally').textContent = `等权: ${counts.map(([p, n]) => `${p}×${n}`).join(' ')}　|　加权(τ=0.05): ${wSorted.map(([p, w]) => `${p}=${w.toFixed(2)}`).join(' ')}`;
    const prediction = id => place(id) + (d.truth ? (id === d.truth ? '（命中）' : '（误判）') : '');
    $('explain').textContent = `等权 ${prediction(d.vote)}，加权 ${prediction(d.weighted)}，E6 ${prediction(d.rerank)}，级联 ${prediction(d.cascade)}。`;
  } else {
    $('tally').textContent = '跨视角过滤说明';
    $('explain').textContent = d.voting_note;
  }

  $('ranking').replaceChildren();
  const hasNegative = d.hits.some(h => h.similarity < 0);
  d.hits.forEach((h, idx) => {
    const pid = h.place_id;
    const row = el('button', undefined, 'rank-row');
    const pic = image(photo(h.reference_id), h.reference_id);
    const text = el('span', undefined, 'rank-text');
    const track = el('span', undefined, 'track');
    const bar = el('span');
    const zero = hasNegative ? 50 : 0;
    const value = Math.max(-1, Math.min(1, h.similarity)) * (100 - zero);
    bar.style.left = (zero + Math.min(0, value)) + '%';
    bar.style.width = Math.abs(value) + '%';
    bar.style.background = color[pid];
    track.classList.toggle('signed', hasNegative);
    track.append(bar);
    text.append(el('strong', `${pid} ${place(pid)} · ${h.reference_id}`), track);

    const scoreCol = el('span', undefined, 'score-col');
    scoreCol.append(
      el('b', h.similarity.toFixed(4)),
      el('span', d.hit_weights[idx] != null ? `权重 ${d.hit_weights[idx].toFixed(3)}` : '仅重排'),
    );
    row.append(el('small', '#' + h.rank), pic, text, scoreCol);
    row.onclick = () => enlarge(pic.src, `${place(pid)} · ${h.reference_id}`);
    $('ranking').append(row);
  });

  let donutMode = 'weighted';
  function drawDonut() {
    pressed('weightView', 'view', donutMode);
    $('legend').replaceChildren();
    if (!d.voting_available) {
      $('donut').style.background = '#e5e9f2';
      $('winCount').textContent = '—';
      $('winLabel').textContent = '候选 < 5 张';
      $('legend').append(el('p', d.voting_note, 'note'));
      return;
    }
    const entries = donutMode === 'weighted'
      ? Object.entries(d.weight_shares).sort((a, b) => b[1] - a[1])
      : Object.entries(d.counts).sort((a, b) => b[1] - a[1]).map(([p, n]) => [p, n / d.hits.length]);
    const arcs = [];
    let start = 0;
    for (const [pid, share] of entries) {
      const end = start + 100 * share;
      const gap = entries.length > 1 ? 0.6 : 0;
      arcs.push(`${color[pid]} ${start}% ${Math.max(start, end - gap)}%`);
      if (gap) arcs.push(`white ${Math.max(start, end - gap)}% ${end}%`);
      start = end;
      const item = el('div');
      const bullet = el('i');
      bullet.style.background = color[pid];
      const valText = donutMode === 'weighted'
        ? `${d.weights[pid].toFixed(2)} (${(100 * share).toFixed(1)}%)`
        : `${d.counts[pid]} 票`;
      item.append(bullet, el('span', `${pid} ${place(pid)}`), el('b', valText));
      $('legend').append(item);
    }
    $('donut').style.background = `conic-gradient(${arcs.join(',')})`;
    if (donutMode === 'weighted') {
      $('winCount').textContent = `${(100 * d.weight_shares[d.weighted]).toFixed(0)}%`;
      $('winLabel').textContent = '最高权重占比';
    } else {
      $('winCount').textContent = `${d.counts[d.vote]} 票`;
      $('winLabel').textContent = '最高得票数';
    }
  }
  for (const b of $('weightView').children) {
    b.onclick = () => { donutMode = b.dataset.view; drawDonut(); };
  }
  drawDonut();

  $('decisions').replaceChildren();
  const rows = [
    ['top1', 'Top-1 首选 (E0)'],
    ['vote', 'Top-5 等权投票 (E1)'],
    ['weighted', 'Top-5 加权投票 (E2)'],
    ['adaptive', '分差自适应融合'],
    ['rerank', '按需几何验证 (E6)'],
    ['cascade', '★ 几何+加权级联 (Cascade)'],
  ];
  for (const [key, label] of rows) {
    const line = el('div');
    const pid = d[key];
    line.append(el('span', label), el('strong', pid ? `${pid} ${place(pid)}` : '不适用 (候选<5)'));
    if (pid && d.truth) {
      const hit = pid === d.truth;
      line.append(el('b', hit ? '命中' : '误判', hit ? 'badge' : 'badge miss'));
    } else if (pid && !d.truth) {
      line.append(el('b', '实时预测', 'badge neutral'));
    }
    $('decisions').append(line);
  }

  const conf = d.confidence;
  const ru = d.runner_up;
  const gapSentence = ru
    ? `首位 ${d.top1} (${d.hits[0].similarity.toFixed(4)}) 与次高异地点 #${ru.rank} ${ru.place_id} ${place(ru.place_id)} (${ru.similarity.toFixed(4)}) 分差 Δ = ${d.gap.toFixed(4)}（阈值 τ = ${thText}）。`
    : '前五名均为同一地点。';
  $('reasonTitle').textContent = `${conf ? conf.label : '决策依据'}`;
  $('reasonText').textContent = `${gapSentence}${conf ? conf.reason : ''}`;

  const badge = $('geomBadge');
  badge.textContent = STAGE_NOTES[d.cascade_stage];
  badge.className = conf?.level === 'low' ? 'badge warn' : 'badge neutral';

  $('geomMeta').textContent = isLive && rd.global_ms != null
    ? `全局检索 ${rd.global_ms.toFixed(1)} ms · 局部几何 ${rd.local_ms.toFixed(1)} ms · 检索至决策 ${rd.total_ms.toFixed(1)} ms`
    : `数据来源：${rd.source === 'replay' ? `五折内部验证回放（第 ${rd.fold} 折阈值）` : '实时推理'}`;

  $('geomSummary').textContent = rd.triggered
    ? `当前查询满足 Δ (${gapText}) ≤ τ (${thText})，对全局前 3 张参考照片提取 SIFT 特征点并用 RANSAC 拟合单应矩阵。${REASON_LABELS[rd.fallback_reason] || ''}`
    : STAGE_NOTES[d.cascade_stage];

  const tbody = $('geomRows');
  tbody.replaceChildren();
  const viewer = $('matchViewer');
  viewer.requestToken = null;
  viewer.hidden = true;
  viewer.replaceChildren();

  async function showPairMatch(cand) {
    const token = Symbol();
    viewer.requestToken = token;
    if (cand.points_query && rd.query_size && cand.ref_size) {
      renderSvgCorrespondence(viewer, querySrc, cand.reference_id, place(cand.place_id), {
        query_size: rd.query_size,
        ref_size: cand.ref_size,
        points_query: cand.points_query,
        points_reference: cand.points_reference,
        mask: cand.mask,
      });
      return;
    }
    if (!isLive && d.live_geometry_available) {
      viewer.hidden = false;
      viewer.textContent = '正在实时提取特征点并绘制 RANSAC 内点连线…';
      try {
        const geom = await apiRead(`/api/geometry?id=${encodeURIComponent(d.query_id)}&ref=${encodeURIComponent(cand.reference_id)}`);
        if (viewer.requestToken !== token) return;
        renderSvgCorrespondence(viewer, querySrc, cand.reference_id, place(cand.place_id), geom);
      } catch (err) {
        if (viewer.requestToken === token) viewer.textContent = err.message;
      }
    }
  }

  for (const cand of rd.candidates) {
    const tr = el('tr');
    if (cand.new_rank !== cand.old_rank) tr.className = 'moved';
    const rankChange = cand.new_rank < cand.old_rank ? ' ↑' : (cand.new_rank > cand.old_rank ? ' ↓' : '');
    tr.append(
      el('td', `#${cand.new_rank}${rankChange}`),
      el('td', `#${cand.old_rank}`),
      el('td', `${cand.reference_id} · ${cand.place_id} ${place(cand.place_id)}`),
      el('td', Number(cand.similarity).toFixed(4)),
      el('td', cand.matches != null ? String(cand.matches) : '跳过'),
      el('td', cand.inliers != null ? String(cand.inliers) : '跳过'),
      el('td', cand.inlier_ratio != null ? `${(100 * cand.inlier_ratio).toFixed(1)}%` : '—'),
      el('td', cand.local_score != null ? Number(cand.local_score).toFixed(4) : '—'),
      el('td', Number(cand.final_score).toFixed(4)),
    );
    const actionTd = el('td');
    const canDraw = (cand.points_query && rd.query_size) || (!isLive && d.live_geometry_available && rd.triggered);
    if (canDraw) {
      const btn = el('button', '查看内点连线', 'mini-btn');
      btn.onclick = () => showPairMatch(cand);
      actionTd.append(btn);
    } else {
      actionTd.textContent = REASON_LABELS[cand.reason] || '保留全局分';
    }
    tr.append(actionTd);
    tbody.append(tr);
  }

  if (rd.triggered && rd.candidates.length) {
    const bestLocal = rd.candidates.find(c => (c.inliers || 0) >= 8) || rd.candidates[0];
    if ((bestLocal.points_query && rd.query_size) || (!isLive && d.live_geometry_available)) {
      showPairMatch(bestLocal);
    } else if (!isLive && d.opt_figure) {
      viewer.hidden = false;
      const head = el('div', undefined, 'match-head');
      head.append(
        el('strong', `离线预渲染 SIFT + RANSAC 几何验证图（${d.query_id}）`),
        el('span', '当前未安装 OpenCV，展示仓库预渲染的真实特征点内点连线图（点击放大）', 'muted'),
      );
      const fig = image(d.opt_figure, `${d.query_id} SIFT 匹配图`);
      fig.className = 'match-fig';
      fig.onclick = () => enlarge(d.opt_figure, `${d.query_id} · SIFT + RANSAC 几何重排匹配图`);
      viewer.append(head, fig);
    }
  }
}
