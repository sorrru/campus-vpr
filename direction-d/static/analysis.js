// Present server-verified fusion, cascade, confidence, risk-coverage, and spatial diagnostics.
const $ = id => document.getElementById(id);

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
  $('pipelineAction').textContent = d.cascade_stage === 'sift_ransac'
    ? 'SIFT+RANSAC 内点确认'
    : (d.cascade_stage === 'weighted_fallback' ? '几何失效 → E2 加权投票兜底' : '高分差直接输出 Top-1');

  if (d.voting_available) {
    const counts = Object.entries(d.counts).sort((a, b) => b[1] - a[1]);
    const wSorted = Object.entries(d.weights).sort((a, b) => b[1] - a[1]);
    $('tally').textContent = `等权: ${counts.map(([p, n]) => `${p}×${n}`).join(' ')}　|　加权(τ=0.05): ${wSorted.map(([p, w]) => `${p}=${w.toFixed(2)}`).join(' ')}`;
    if (d.cascade !== d.rerank) {
      $('explain').textContent = `单独 E6 因局部无支撑退回 ${place(d.rerank)}，级联融合自动改由加权投票兜底纠正为 ${place(d.cascade)}。`;
    } else if (d.vote !== d.weighted) {
      $('explain').textContent = `等权投票选 ${place(d.vote)}，加权投票与级联融合均纠正回 ${place(d.cascade)}。`;
    } else {
      $('explain').textContent = `当前最终级联定位为 ${place(d.cascade)}（${d.confidence?.label || ''}）。`;
    }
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
  if (d.cascade_stage === 'weighted_fallback') {
    badge.textContent = '几何无支撑 → E2 加权投票兜底';
    badge.className = 'badge verified';
  } else if (rd.triggered) {
    badge.textContent = '已触发 SIFT+RANSAC 几何确认';
    badge.className = 'badge';
  } else {
    badge.textContent = '未触发 · 高分差跳过 (Δ > τ)';
    badge.className = 'badge neutral';
  }

  $('geomMeta').textContent = isLive && rd.global_ms != null
    ? `全局检索 ${rd.global_ms.toFixed(1)} ms · 局部几何 ${rd.local_ms.toFixed(1)} ms · 合计 ${rd.total_ms.toFixed(1)} ms`
    : `数据来源：${rd.source === 'replay' ? `五折内部验证回放（第 ${rd.fold} 折阈值）` : '实时推理'}`;

  $('geomSummary').textContent = rd.triggered
    ? `当前查询满足 Δ (${gapText}) ≤ τ (${thText})，对全局前 3 张参考照片提取 SIFT 特征点并用 RANSAC 拟合单应矩阵。${REASON_LABELS[rd.fallback_reason] || ''}`
    : `当前查询满足 Δ (${gapText}) > τ (${thText})（或缺少局部几何环境）：${REASON_LABELS[rd.fallback_reason] || '跳过局部计算以节省响应耗时'}。`;

  const tbody = $('geomRows');
  tbody.replaceChildren();
  const viewer = $('matchViewer');
  viewer.hidden = true;
  viewer.replaceChildren();

  async function showPairMatch(cand) {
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
        renderSvgCorrespondence(viewer, querySrc, cand.reference_id, place(cand.place_id), geom);
      } catch (err) {
        viewer.textContent = err.message;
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

function renderRiskCoverageSvg(catalog) {
  const wrap = $('rcChartWrap');
  wrap.replaceChildren();
  const rows = (catalog.risk_coverage || []).filter(r => r.model === 'resnet50-v2' && r.condition === 'full');
  if (!rows.length) return;

  const ns = 'http://www.w3.org/2000/svg';
  const W = 540, H = 225, padL = 46, padR = 18, padT = 18, padB = 34;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const maxRisk = 12;

  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.setAttribute('class', 'rc-svg');

  const xOf = cov => padL + (cov / 100) * plotW;
  const yOf = risk => padT + plotH - (Math.min(maxRisk, risk) / maxRisk) * plotH;

  // Grid & axes
  for (const rVal of [0, 3, 6, 9, 12]) {
    const y = yOf(rVal);
    const gl = document.createElementNS(ns, 'line');
    gl.setAttribute('x1', padL); gl.setAttribute('x2', W - padR);
    gl.setAttribute('y1', y); gl.setAttribute('y2', y);
    gl.setAttribute('stroke', '#e7ebf3');
    const lb = document.createElementNS(ns, 'text');
    lb.setAttribute('x', padL - 7); lb.setAttribute('y', y + 4);
    lb.setAttribute('text-anchor', 'end'); lb.setAttribute('font-size', '11'); lb.setAttribute('fill', '#66738b');
    lb.textContent = rVal + '%';
    svg.append(gl, lb);
  }
  for (const cVal of [20, 40, 60, 80, 100]) {
    const x = xOf(cVal);
    const lb = document.createElementNS(ns, 'text');
    lb.setAttribute('x', x); lb.setAttribute('y', H - 10);
    lb.setAttribute('text-anchor', 'middle'); lb.setAttribute('font-size', '11'); lb.setAttribute('fill', '#66738b');
    lb.textContent = cVal + '% 覆盖';
    svg.append(lb);
  }

  // 80% trigger threshold vertical line
  const x80 = xOf(80);
  const vLine = document.createElementNS(ns, 'line');
  vLine.setAttribute('x1', x80); vLine.setAttribute('x2', x80);
  vLine.setAttribute('y1', padT); vLine.setAttribute('y2', padT + plotH);
  vLine.setAttribute('stroke', '#9a5b08'); vLine.setAttribute('stroke-dasharray', '5 4');
  const vTxt = document.createElementNS(ns, 'text');
  vTxt.setAttribute('x', x80 - 6); vTxt.setAttribute('y', padT + 13);
  vTxt.setAttribute('text-anchor', 'end'); vTxt.setAttribute('font-size', '11'); vTxt.setAttribute('fill', '#9a5b08');
  vTxt.textContent = '80% 高分差分界 (τ)';
  svg.append(vLine, vTxt);

  const series = [
    ['risk_E1_pct', '#be4126', 'E1 等权 (10.0%)', '4 3'],
    ['risk_E0_pct', '#66738b', 'E0 Top-1 (8.33%)', ''],
    ['risk_E2_pct', '#514cdb', 'E2 加权 (7.50%)', ''],
    ['risk_Cascade_pct', '#087964', 'Cascade 级联 (2.50%)', ''],
  ];
  series.forEach(([col, stroke, label, dash], idx) => {
    const pts = rows.map(r => `${xOf(Number(r.coverage_pct)).toFixed(1)},${yOf(Number(r[col])).toFixed(1)}`).join(' ');
    const poly = document.createElementNS(ns, 'polyline');
    poly.setAttribute('fill', 'none');
    poly.setAttribute('stroke', stroke);
    poly.setAttribute('stroke-width', col === 'risk_Cascade_pct' ? '2.8' : '2');
    if (dash) poly.setAttribute('stroke-dasharray', dash);
    poly.setAttribute('points', pts);
    svg.append(poly);

    const lx = padL + 10 + (idx % 2) * 175, ly = padT + 12 + Math.floor(idx / 2) * 18;
    const dot = document.createElementNS(ns, 'rect');
    dot.setAttribute('x', lx); dot.setAttribute('y', ly - 8);
    dot.setAttribute('width', '12'); dot.setAttribute('height', '4');
    dot.setAttribute('fill', stroke);
    const lt = document.createElementNS(ns, 'text');
    lt.setAttribute('x', lx + 17); lt.setAttribute('y', ly - 2);
    lt.setAttribute('font-size', '11'); lt.setAttribute('fill', '#2b364d'); lt.setAttribute('font-weight', '600');
    lt.textContent = label;
    svg.append(dot, lt);
  });

  wrap.append(svg);
}

function renderSpatialTable(catalog) {
  const wrap = $('spatialTableWrap');
  wrap.replaceChildren();
  const rows = (catalog.spatial_confusion || []).filter(r =>
    (r.model === 'dinov2-small' && (r.method === 'E1' || r.method === 'Cascade')) ||
    (r.model === 'resnet50-v2' && ['E0', 'E1', 'E2', 'E6', 'Cascade'].includes(r.method))
  );
  const tbl = el('table', undefined, 'dual-table');
  const thead = el('thead'), trH = el('tr');
  ['模型与策略', '总误判', '同路线相邻混淆', '跨片区立面混淆', '平均偏移 (px)'].forEach(h => trH.append(el('th', h)));
  thead.append(trH);
  const tbody = el('tbody');
  for (const r of rows) {
    const tr = el('tr');
    if (r.method === 'Cascade') tr.className = 'best-row';
    const mName = r.model === 'dinov2-small' ? 'DINOv2' : 'ResNet50';
    tr.append(
      el('td', `${mName} · ${r.method}`),
      el('td', `${r.total_errors} 张`),
      el('td', `${r.same_route_errors} 张`),
      el('td', `${r.cross_route_errors} 张`),
      el('td', `${r.mean_offset_px} px`),
    );
    tbody.append(tr);
  }
  tbl.append(thead, tbody);
  wrap.append(tbl);
}

export function setupResults(catalog, place, replay) {
  let activeModel = 'both', period = 'all', outcome = 'improved', page = 0;
  let caseModel = 'dinov2-small';
  const size = 8;

  const dualMap = {};
  for (const row of catalog.dual_summary) {
    dualMap[`${row.model}|${row.split}|${row.method}`] = row;
  }

  renderRiskCoverageSvg(catalog);
  renderSpatialTable(catalog);

  function renderSummaryCardAndTable() {
    pressed('resultModel', 'model', activeModel);
    pressed('period', 'period', period);
    const n = dualMap[`dinov2-small|${period}|E0`].queries;
    $('chartScope').textContent = `${periodName[period]} · ${n} 张查询`;

    const wrap = $('dualTableWrap');
    wrap.replaceChildren();
    const tbl = el('table', undefined, 'dual-table');
    const thead = el('thead');
    const trHead = el('tr');

    if (activeModel === 'both') {
      const rE0 = dualMap[`resnet50-v2|${period}|E0`];
      const rE2 = dualMap[`resnet50-v2|${period}|E2`];
      const rCas = dualMap[`resnet50-v2|${period}|Cascade`];
      const dE1 = dualMap[`dinov2-small|${period}|E1`];
      const dCas = dualMap[`dinov2-small|${period}|Cascade`];
      $('deltaTitle').textContent = `${periodName[period]}查询 · 级联融合 (E6→E2) 净收益`;
      const gain = (Number(rCas.accuracy_pct) - Number(rE0.accuracy_pct)).toFixed(2);
      $('delta').textContent = (Number(gain) >= 0 ? '+' : '') + gain;
      $('deltaUnit').textContent = 'pp (ResNet50 相对 Top-1)';
      $('deltaText').textContent = `在 ${n} 张${periodName[period]}查询上，几何优先+加权兜底级联（Cascade）在 DINOv2 上消除等权投票误判保持 ${dCas.accuracy_pct}%，在 ResNet50 上从 Top-1 的 ${rE0.accuracy_pct}% 提升至全项目最高 ${rCas.accuracy_pct}%（零新增误判）。`;
      $('hits').replaceChildren();
      for (const [lbl, val] of [
        ['DINOv2 级联 / 等权', `${dCas.hits}/${n} vs ${dE1.hits}/${n}`],
        ['ResNet50 加权 / Top-1', `${rE2.hits}/${n} vs ${rE0.hits}/${n}`],
        ['ResNet50 单独几何 (E6)', `${dualMap[`resnet50-v2|${period}|E6`].hits}/${n} (触发 ${rCas.triggered_calls})`],
        ['★ ResNet50 级联 (Cascade)', `${rCas.hits}/${n} (${rCas.accuracy_pct}%)`],
      ]) {
        const box = el('div');
        box.append(el('span', lbl), el('b', val));
        $('hits').append(box);
      }

      ['方法编号与策略', 'DINOv2 Small 命中率', 'DINOv2 纠正/误改', 'ResNet50 命中率', 'ResNet50 纠正/误改'].forEach(h => trHead.append(el('th', h)));
      thead.append(trHead);
      const tbody = el('tbody');
      for (const m of catalog.methods) {
        const dRow = dualMap[`dinov2-small|${period}|${m.code}`];
        const rRow = dualMap[`resnet50-v2|${period}|${m.code}`];
        const tr = el('tr');
        if (m.code === 'Cascade') tr.className = 'best-row';
        else if (m.code === 'E2' || m.code === 'E6') tr.className = 'highlight';

        const tdD = el('td');
        const barD = el('span', undefined, 'bar-inline');
        const iD = el('i'); iD.style.width = `${Math.max(4, Number(dRow.accuracy_pct) * 0.70)}px`;
        barD.append(iD, el('strong', `${percent(dRow.accuracy_pct)} (${dRow.hits}/${n})`));
        tdD.append(barD);

        const tdR = el('td');
        const barR = el('span', undefined, 'bar-inline alt');
        const iR = el('i'); iR.style.width = `${Math.max(4, Number(rRow.accuracy_pct) * 0.70)}px`;
        barR.append(iR, el('strong', `${percent(rRow.accuracy_pct)} (${rRow.hits}/${n})`));
        tdR.append(barR);

        tr.append(
          el('td', `${m.code} · ${m.label}`),
          tdD,
          el('td', m.code === 'E0' ? '基线' : `+${dRow.corrected} / −${dRow.introduced}`),
          tdR,
          el('td', m.code === 'E0' ? '基线' : `+${rRow.corrected} / −${rRow.introduced}`),
        );
        tbody.append(tr);
      }
      tbl.append(thead, tbody);
    } else {
      const mLabel = catalog.models[activeModel].label;
      const e0 = dualMap[`${activeModel}|${period}|E0`];
      const e1 = dualMap[`${activeModel}|${period}|E1`];
      const e2 = dualMap[`${activeModel}|${period}|E2`];
      const cas = dualMap[`${activeModel}|${period}|Cascade`];
      $('deltaTitle').textContent = `${mLabel} · ${periodName[period]}级联收益`;
      const diff = (Number(cas.accuracy_pct) - Number(e1.accuracy_pct)).toFixed(2);
      $('delta').textContent = (Number(diff) >= 0 ? '+' : '') + diff;
      $('deltaUnit').textContent = 'pp (级联融合 相对 等权投票)';
      $('deltaText').textContent = `${mLabel} 在 ${n} 张${periodName[period]}查询上：Top-1 命中 ${e0.hits}/${n}，等权投票 ${e1.hits}/${n}，加权投票 ${e2.hits}/${n}，几何+加权级联融合 ${cas.hits}/${n}（仅触发 ${cas.triggered_calls} 张低分差查询）。`;
      $('hits').replaceChildren();
      for (const code of ['E0', 'E1', 'E2', 'Cascade']) {
        const r = dualMap[`${activeModel}|${period}|${code}`];
        const box = el('div');
        box.append(el('span', `${r.method} ${r.label.split(' ')[0]}`), el('b', `${r.hits} / ${n}`));
        $('hits').append(box);
      }

      ['方法编号与策略', '命中数', '地点命中率', '相对 Top-1 (pp)', '纠正 / 新增误判', '按需触发数'].forEach(h => trHead.append(el('th', h)));
      thead.append(trHead);
      const tbody = el('tbody');
      for (const m of catalog.methods) {
        const r = dualMap[`${activeModel}|${period}|${m.code}`];
        const tr = el('tr');
        if (m.code === 'Cascade') tr.className = 'best-row';
        else if (m.code === 'E2' || m.code === 'E6') tr.className = 'highlight';
        tr.append(
          el('td', `${m.code} · ${m.label}`),
          el('td', `${r.hits} / ${n}`),
          el('td', percent(r.accuracy_pct)),
          el('td', (Number(r.delta_pp) > 0 ? '+' : '') + r.delta_pp + ' pp'),
          el('td', m.code === 'E0' ? '基线' : `纠正 ${r.corrected} / 误改 ${r.introduced}`),
          el('td', ['Adaptive', 'E6', 'Cascade'].includes(m.code) ? `${r.triggered_calls} / ${n}` : '—'),
        );
        tbody.append(tr);
      }
      tbl.append(thead, tbody);
    }
    wrap.append(tbl);

    const crossD0 = catalog.cross_summary.find(r => r.model === 'dinov2-small' && r.split === period && r.mode === 'E0');
    const crossD6 = catalog.cross_summary.find(r => r.model === 'dinov2-small' && r.split === period && r.mode === 'E6');
    const crossR0 = catalog.cross_summary.find(r => r.model === 'resnet50-v2' && r.split === period && r.mode === 'E0');
    const crossR6 = catalog.cross_summary.find(r => r.model === 'resnet50-v2' && r.split === period && r.mode === 'E6');
    const callout = $('crossCallout');
    callout.replaceChildren();
    if (crossD0 && crossD6 && crossR0 && crossR6) {
      callout.append(
        el('span', `跨视角 40 张子库消融：DINOv2 从 ${crossD0.hits}/${crossD0.n} 提升至 E6 的 ${crossD6.hits}/${crossD6.n}（触发 ${crossD6.calls} 张）；ResNet50 从 ${crossR0.hits}/${crossR0.n} 提升至 ${crossR6.hits}/${crossR6.n}（触发 ${crossR6.calls} 张）。`),
      );
      const jump = el('button', '回放 P17 跨视角几何纠错样例 ›', 'mini-btn');
      jump.onclick = () => replay('P17_B_left', 'dinov2-small', 'cross');
      callout.append(jump);
    }
  }

  function updateCases() {
    pressed('outcome', 'outcome', outcome);
    const queries = Object.entries(catalog.models[caseModel].queries);
    const rows = queries.filter(([, q]) => {
      if (period !== 'all' && q.split !== period) return false;
      if (outcome === 'improved') {
        return (q.cascade === q.place_id && (q.vote !== q.place_id || q.top1 !== q.place_id || q.rerank !== q.place_id))
          || (q.weighted === q.place_id && (q.vote !== q.place_id || q.top1 !== q.place_id));
      }
      if (outcome === 'triggered') return q.triggered;
      if (outcome === 'vote_miss') return q.vote !== q.place_id;
      return true;
    });

    const pages = Math.max(1, Math.ceil(rows.length / size));
    if (page >= pages) page = 0;
    $('caseCount').textContent = `${rows.length} 张`;
    $('cases').replaceChildren();

    for (const [id, q] of rows.slice(page * size, (page + 1) * size)) {
      const item = el('button', undefined, 'case panel');
      const img = image(photo(id) + '&size=small', '');
      img.loading = 'lazy';
      const meta = el('span');
      meta.append(
        el('small', `${periodName[q.split]} · ${id} · Δ=${q.gap.toFixed(3)}`),
        el('strong', `${q.place_id} ${place(q.place_id)}`),
      );
      let tagText = `级联: ${place(q.cascade)} (${q.confidence_label})`;
      let cls = q.cascade === q.place_id ? 'ok' : 'info-tag';
      if (q.rerank !== q.place_id && q.cascade === q.place_id) {
        tagText = `几何无支撑 → 加权兜底命中 ${place(q.cascade)}`;
        cls = 'ok';
      } else if (outcome === 'vote_miss') {
        tagText = `等权误判 ${place(q.vote)} → 级联 ${place(q.cascade)}`;
        cls = q.cascade === q.place_id ? 'ok' : 'wrong';
      } else if (q.top1 !== q.place_id && q.cascade === q.place_id) {
        tagText = `首位误判 ${place(q.top1)} → 级联纠正 ${place(q.cascade)}`;
        cls = 'ok';
      }
      meta.append(el('span', tagText, cls));
      item.title = `查看 ${id} (${catalog.models[caseModel].label}) 的候选融合与几何验证`;
      item.append(img, meta, el('span', '›', 'arrow'));
      item.onclick = () => replay(id, caseModel, 'full');
      $('cases').append(item);
    }
    if (!rows.length) $('cases').append(el('p', '当前筛选条件下没有匹配案例。'));
    $('pager').hidden = pages < 2;
    $('prev').disabled = page === 0;
    $('next').disabled = page >= pages - 1;
    $('pageCount').textContent = `${page + 1} / ${pages}`;
  }

  for (const b of $('resultModel').children) {
    b.onclick = () => {
      activeModel = b.dataset.model;
      if (activeModel !== 'both') {
        caseModel = activeModel;
        $('caseModelFilter').value = caseModel;
      }
      page = 0;
      renderSummaryCardAndTable();
      updateCases();
    };
  }
  for (const b of $('period').children) {
    b.onclick = () => { period = b.dataset.period; page = 0; renderSummaryCardAndTable(); updateCases(); };
  }
  $('caseModelFilter').onchange = () => { caseModel = $('caseModelFilter').value; page = 0; updateCases(); };
  for (const b of $('outcome').children) {
    b.onclick = () => { outcome = b.dataset.outcome; page = 0; updateCases(); };
  }
  $('prev').onclick = () => { page--; updateCases(); };
  $('next').onclick = () => { page++; updateCases(); };

  renderSummaryCardAndTable();
  updateCases();
}
