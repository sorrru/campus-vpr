import {el, photo, periodName} from './analysis.js';

const $ = id => document.getElementById(id);
const modes = ['E0','E1','E2','Adaptive','E6','Cascade'];
const names = ['首位检索','等权投票','加权投票','自适应融合','按需几何重排','几何优先 + 加权兜底'];
const colors = ['#5750d4','#028473','#bc541b','#66738b'];
const pct = n => Number(n.toFixed(2)) + '%';
const count = (rows, fn) => rows.filter(fn).length;
const hits = (rows, method) => count(rows, r => r[method] === r.truth);
const rate = (rows, method) => 100 * hits(rows,method) / rows.length;
const signed = n => (n > 0 ? '+' : '') + n.toFixed(2);
const esc = x => String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const table = (headers, rows) => `<table class="data3"><thead><tr>${headers.map(x=>`<th>${x}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(x=>`<td>${x}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
const panel = (title, content, note='') => `<section class="panel box3"><h2>${title}</h2>${content}${note ? `<p class="hint3">${note}</p>` : ''}</section>`;
const chip = (label, color) => `<span class="chip3" style="--ink:${color}">${label}</span>`;
const bar = (value, color) => `<span class="track3"><i style="width:${Math.max(0,Math.min(100,value))}%;background:${color}"></i></span>`;
function group(id, key, selected) {
  for (const b of $(id).children) b.setAttribute('aria-pressed', String(b.dataset[key]===selected));
}

// The legend and the reference caption live outside the plotting area.
function plot(title, labels, series, risk=false, chosen=-1) {
  const values=series.flatMap(s=>s.values);
  const low=risk ? 0 : Math.max(0,Math.floor((Math.min(...values)-1)/5)*5);
  const high=risk ? Math.max(5,Math.ceil(Math.max(...values)/5)*5) : Math.min(100,Math.ceil((Math.max(...values)+1)/5)*5);
  const x=i=>55+456*(risk ? (i+1)/labels.length : i/(labels.length-1));
  const y=v=>179-155*(v-low)/(high-low);
  let svg='';
  for (let i=0;i<=4;i++) {
    const v=low+(high-low)*i/4;
    svg+=`<path d="M55 ${y(v)} H511" stroke="#e5e9f2"/><text x="47" y="${y(v)+4}" text-anchor="end">${pct(v)}</text>`;
  }
  labels.forEach((label,i)=>{
    if (!risk || (i+1)%(labels.length/5)===0)
      svg+=`<text x="${x(i)}" y="202" text-anchor="middle">${label}</text>`;
  });
  if(chosen>=0) svg+=`<path d="M${x(chosen)} 15 V181" stroke="#b3771a" stroke-dasharray="4 4"/>`;
  series.forEach(({name,values,color,dash},j)=>{
    const points=values.map((v,i)=>`${x(i)},${y(v)}`).join(' ');
    svg+=`<polyline points="${points}" fill="none" stroke="${color}" stroke-width="2.6" stroke-dasharray="${dash||'none'}" stroke-linejoin="round"/>`;
    if(!risk) values.forEach((v,i)=>{
      svg+=`<circle cx="${x(i)}" cy="${y(v)}" r="${j?3:5}" stroke="${color}" stroke-width="2" fill="white"><title>${name} · ${labels[i]} · ${pct(v)}</title></circle>`;
    });
  });
  return `<div class="legend3">${series.map(s=>chip(s.name,s.color)).join('')}</div>
    <svg class="plot3" viewBox="0 0 544 216" role="img" aria-label="${title}">${svg}</svg>`;
}

function scorePanel(label, rows, alt, color) {
  const n=rows.length;
  const fixed=count(rows,r=>r.E0!==r.truth && r.Cascade===r.truth);
  const added=count(rows,r=>r.E0===r.truth && r.Cascade!==r.truth);
  const changed=hits(rows,'Cascade')-hits(rows,'E6');
  const failures=rows.filter(r=>r.Cascade!==r.truth && r.E6===r.truth);
  return `<section class="panel box3 score3" style="--accent:${color}">
    <div class="title3"><h2>${label}</h2>${chip('级联相对 E0',color)}</div>
    <div class="hero3"><strong>${pct(rate(rows,'Cascade'))}</strong><span>${hits(rows,'Cascade')} / ${n} 命中</span><b>${signed(rate(rows,'Cascade')-rate(rows,'E0'))} pp</b></div>
    <div class="metrics3">${[['纠正',fixed],['新增误判',added],['几何调用',count(rows,r=>r.called)],['加权兜底',count(rows,r=>r.stage==='weighted_fallback')]].map(([k,v])=>`<div>${k}<b>${v}</b></div>`).join('')}</div>
    <p class="hint3">与 E6 相比，级联${changed===0?'命中数相同':(changed>0?'多':'少')+'命中 '+Math.abs(changed)+' 张'}。${failures.length?`<button class="jump3" data-id="${failures[0].id}" data-model="${rows[0].model}">查看误改 ${failures[0].id} ›</button>`:''}</p>
    ${table(['方法', '当前命中率', '纠正 / 误改',alt[0].gallery==='cross'?'跨视角':'完整库'],modes.map((k,i)=>{
      const a=count(rows,r=>r.E0!==r.truth&&r[k]===r.truth), b=count(rows,r=>r.E0===r.truth&&r[k]!==r.truth);
      return [`<b>${k}</b><small>${names[i]}</small>`,`<b>${pct(rate(rows,k))}</b>${bar(rate(rows,k),color)}`,i?`+${a} / −${b}`:'基线',`${pct(rate(alt,k))}`];
    }))}
    <p class="hint3">纠正与误改相对 E0 统计。全量匹配 E3 命中 ${hits(rows,"E3")}/${n}，局部调用 ${n} 次。</p></section>`;
}

function quality(label, rows, places) {
  const bins=[['高置信直出','#087964',r=>r.level==='high'],['几何复核','#236ac3',r=>r.level==='verified'&&r.stage==='sift_ransac'],
    ['加权复核','#7043c5',r=>r.level==='verified'&&r.stage==='weighted_fallback'],['低置信预警','#b74429',r=>r.level==='low']];
  const errors=rows.filter(r=>r.Cascade!==r.truth);
  const stats=bins.map(([name,color,fn])=>{
    const g=rows.filter(fn);
    return [chip(name,color),g.length?`${hits(g,'Cascade')}/${g.length}`:'—',g.length?pct(rate(g,'Cascade')):'—',pct(100*g.length/rows.length)+bar(100*g.length/rows.length,color)];
  });
  const sorted=[...rows].sort((a,b)=>b.gap-a.gap||a.id.localeCompare(b.id));
  const num=sorted.length*.8;
  const series=modes.map((k,i)=>{
    let misses=0;
    return {name:k,color:[colors[3],'#b83a5e',colors[2],'#2273b6',colors[0],colors[1]][i],dash:['','3 4','5 4','1 3','7 4',''][i],
      values:sorted.map((r,j)=>100*(misses+=Number(r[k]!==r.truth))/(j+1))};
  });
  const spatial=modes.map(k=>{
    const bad=rows.filter(r=>r[k]!==r.truth);
    const same=count(bad,r=>places[r.truth].route===places[r[k]].route);
    const dist=bad.reduce((total,r)=>{
      const a=places[r.truth],b=places[r[k]];
      return total+Math.hypot(a.map_x_px-b.map_x_px,a.map_y_px-b.map_y_px);
    },0);
    return [k,bad.length,same,bad.length-same,bad.length?(dist/bad.length).toFixed(1):'—'];
  });
  return `<div class="stack3">`+
    panel(label+' · 级联置信度',table(['提示','命中','准确率','覆盖率'],stats),
      `级联误判 ${errors.length} 张，其中低置信预警 ${count(errors,r=>r.level==='low')} 张，高置信误判 ${count(errors,r=>r.level==='high')} 张。置信等级是经验提示。`)+
    panel(label+' · 风险与覆盖率',plot('横轴为覆盖率，纵轴为已覆盖样本错误率',sorted.map((_,i)=>pct(100*(i+1)/sorted.length)),series,true,num-1),
      `按异地点分差从大到小纳入查询。虚线标记 80% 覆盖率，此时级联错误率为 ${pct(series.at(-1).values[num-1])}。实际未触发几何验证的比例为 ${pct(100*count(rows,r=>!r.called)/rows.length)}。`)+
    panel(label+' · 空间误判',table(['方法','误判','同路线','跨路线','均距 px'],spatial),'仅对误判计算底图平均偏移。无误判时不计算距离。')+'</div>';
}

function parameters(label, scans) {
  return '<div class="stack3">'+['tau','k'].map(field=>{
    const tau=field==='tau', ref=tau ? .05 : 5;
    const group=scans.filter(r=>tau?r.k===5:r.tau===.05).sort((a,b)=>a[field]-b[field]);
    const ticks=group.filter(r=>r.method==='E2').map(r=>r[field]);
    const lines=['E2','Cascade'].map((name,i)=>({name,color:colors[i],dash:i?'':'5 3',
      values:group.filter(r=>r.method===name).map(r=>r.accuracy_pct)}));
    const title=label+(tau?' · 温度 τ（K = 5）':' · 候选数 K（τ = 0.05）');
    return panel(title,plot(title,ticks,lines,false,ticks.indexOf(ref))+
      table([tau?'τ':'K','E2','Cascade','级联纠正 / 误改'],ticks.map((t,i)=>{
        const r=group.find(r=>r.method==='Cascade'&&r[field]===t);
        return [t===ref?chip(t+' 正式',colors[0]):t,pct(lines[0].values[i]),pct(lines[1].values[i]),`+${r.corrected} / −${r.introduced}`];
      })), '纵轴为命中率，横轴按试验取值等距排列。仅作敏感性分析，正式参数保持不变。');
  }).join('')+'</div>';
}
function speed(data, subset) {
  if(!data.times.length) return panel('CPU 测速数据不可用','请核对 results/benchmark 中的查询明细与环境文件。');
  const ids=new Set(subset.map(r=>r.id));
  const modes=['E0','E2','E3','E4','E6','Cascade'];
  const stats=modes.map(mode=>{
    const g=data.times.filter(t=>ids.has(t.query_id)&&t.mode===mode);
    const t=g.map(r=>+r.combined_ms).sort((a,b)=>a-b);
    const quantile=p=>{
      const j=(t.length-1)*p, lo=Math.floor(j);
      return t[lo]+(j-lo)*(t[Math.ceil(j)]-t[lo]);
    };
    return {mode,mean:t.reduce((a,b)=>a+b)/t.length,median:quantile(.5),p95:quantile(.95),
      calls:count(g,r=>+r.called),hits:count(g,r=>r.prediction===r.truth),diff:count(g,r=>r.prediction!==r.offline)};
  });
  const max=Math.max(...stats.map(s=>s.mean)),e3=stats[2],cas=stats[5];
  const env=data.environment;
  const title=`ResNet50 · 完整库 · ${ids.size} 张`;
  return '<div class="grid3">'+panel('ResNet50 · 平均组合耗时与命中率',stats.map(s=>`<div class="time3"><b>${s.mode}</b>${bar(100*s.mean/max,s.mode==='Cascade'?colors[1]:colors[0])}<span>${s.mean.toFixed(1)} ms</span><b>${pct(100*s.hits/ids.size)}</b></div>`).join(''),
    `E3 命中 ${e3.hits} 张，Cascade 命中 ${cas.hits} 张。级联的平均组合耗时相对 E3 变化 ${signed(100*(cas.mean/e3.mean-1))}%。`)+
    panel(title,table(['方法','调用','中位 ms','P95 ms','命中'],stats.map(s=>[s.mode,s.calls,s.median.toFixed(1),s.p95.toFixed(1),s.hits])),
      `${esc(env.os)} · ${env.threads} 线程 · 预热 ${env.warmup} 张 · ${env.rounds} 轮。每张图共享一次检索，各策略分别运行后处理。与离线预测不同的记录共 ${stats.reduce((n,r)=>n+r.diff,0)} 条。仅反映记录环境。`)+'</div>';
}

export function setupResults(catalog,place,replay) {
  const data=catalog.dashboard;
  const state={model:'both',period:'all',gallery:'full',tab:'quality',outcome:'improved'};
  const controls={model:'resultModel',period:'period',gallery:'gallery',tab:'topics',outcome:'outcome'};
  let page=0;
  const size=8;
  const models=()=>state.model==='both'?Object.keys(catalog.models):[state.model];
  const inPeriod=r=>state.period==='all'||r.split===state.period;
  const subset=(m,g=state.gallery)=>data.rows.filter(r=>r.model===m&&r.gallery===g&&inPeriod(r));
  const label=m=>catalog.models[m].label;
  function cases() {
    const m=$('caseModelFilter').value;
    const rows=subset(m).filter(r=>{
      switch(state.outcome) {
        case 'high':return r.level==='high'&&r.Cascade!==r.truth;
        case 'miss':return r.Cascade!==r.truth;
        case 'vote':return r.E1!==r.truth;
        case 'triggered':return r.called;
        case 'improved':return (r.Cascade===r.truth&&[r.E0,r.E1,r.E6].some(x=>x!==r.truth)) ||
          (r.E2===r.truth&&[r.E0,r.E1].some(x=>x!==r.truth));
        default:return true;
      }
    });
    $('caseCount').textContent=label(m)+' · '+rows.length+' 张';
    $('cases').replaceChildren();
    for(const r of rows.slice(page*size,(page+1)*size)) {
      const btn=el('button',undefined,'case panel'), img=el('img'), meta=el('span');
      img.src=photo(r.id)+'&size=small'; img.alt=''; img.loading='lazy';
      meta.append(el('small',r.id+' · '+periodName[r.split]),el('strong',r.truth+' '+place(r.truth)),
        el('span','级联'+(r.Cascade===r.truth?'命中 ':'误判为 ')+place(r.Cascade),r.Cascade===r.truth?'ok':'wrong'));
      btn.append(img,meta,el('span','›','arrow'));
      btn.onclick=()=>replay(r.id,m,r.gallery);
      $('cases').append(btn);
    }
    if(!rows.length) $('cases').append(el('p','当前筛选没有对应案例，可切换到“全部”。','muted'));
    const n=Math.ceil(rows.length/size);
    $('pager').hidden=n<=1;
    $('pageCount').textContent=`${page+1} / ${n}`;
    $('prev').disabled=page===0; $('next').disabled=page>=n-1;
  }
  function render() {
    for(const [key,id] of Object.entries(controls)) group(id,key,state[key]);
    const ms=models(), full=state.gallery==='full';
    $('scopeInfo').textContent=`${full?'完整参考库':'跨视角子库'} · ${periodName[state.period]} · 每模型 ${subset(ms[0]).length} 张`;
    $('board3').innerHTML=ms.map(m=>scorePanel(label(m),subset(m),subset(m,full?'cross':'full'),m==='dinov2-small'?colors[0]:colors[1])).join('');
    for(const btn of $('board3').querySelectorAll('.jump3')) btn.onclick=()=>replay(btn.dataset.id,btn.dataset.model,state.gallery);
    const section=$('diagnosis');
    if(state.tab==='speed') {
      section.innerHTML=full&&ms.includes('resnet50-v2')?speed(data,subset('resnet50-v2')):
        panel('当前组合没有 CPU 实测记录','<button id="showTiming" class="download">查看 ResNet50 完整库测速 →</button>','保留当前时段。没有对应实测的组合不填入推算耗时。');
      if($('showTiming')) $('showTiming').onclick=()=>{state.model='resnet50-v2';state.gallery='full';render();};
    } else {
      section.innerHTML=ms.map(m=>state.tab==='quality'?quality(label(m),subset(m),catalog.places):
        parameters(label(m),data.scans.filter(r=>r.model===m&&r.condition===state.gallery&&r.split===state.period))).join('');
    }
    $('caseModelFilter').hidden=ms.length===1;
    if(ms.length===1) $('caseModelFilter').value=ms[0];
    page=0; cases();
  }
  for(const [key,id] of Object.entries(controls)) {
    for(const b of $(id).children) b.onclick=()=>{
      state[key]=b.dataset[key];
      if(key==='outcome') {page=0;group(id,key,state[key]);cases();}
      else render();
    };
  }
  $('prev').onclick=()=>{page--;cases();}; $('next').onclick=()=>{page++;cases();};
  $('caseModelFilter').onchange=()=>{page=0;cases();};
  $('exportRows').onclick=()=>{
    const rows=models().flatMap(m=>subset(m)), fields=Object.keys(rows[0]);
    const csv=[fields.join(','),...rows.map(r=>fields.map(f=>'"'+String(r[f]).replaceAll('"','""')+'"').join(','))].join('\r\n');
    const a=el('a');
    a.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));
    a.download=`campus-${state.model}-${state.gallery}-${state.period}.csv`; a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),3000);
  };
  render();
}
