/* 美股研究台 — front end. Reads site/data/*.json produced by the Python pipeline. */
'use strict';

const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const NA = '<span class="muted">—</span>';
const isNum = v => typeof v === 'number' && isFinite(v);

const fmt = {
  pct: (v, d = 1) => isNum(v) ? `${v > 0 ? '+' : ''}${(v * 100).toFixed(d)}%` : '—',
  pct0: (v, d = 1) => isNum(v) ? `${(v * 100).toFixed(d)}%` : '—',
  num: (v, d = 2) => isNum(v) ? v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }) : '—',
  price: v => isNum(v) ? '$' + v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—',
  cap: v => !isNum(v) ? '—' : v >= 1e12 ? `$${(v / 1e12).toFixed(2)} 兆` : `$${(v / 1e9).toFixed(0)}0 億`.replace(/(\d)0 億/, (m, a) => `${a}0 億`),
  md: s => s ? s.slice(5).replace('-', '/') : '',
};
fmt.cap = v => !isNum(v) ? '—' : v >= 1e12 ? `$${(v / 1e12).toFixed(2)} 兆` : `$${Math.round(v / 1e8).toLocaleString('en-US')} 億`;
const cls = v => !isNum(v) || v === 0 ? '' : v > 0 ? 'up' : 'down';
const arrow = v => !isNum(v) || v === 0 ? '' : v > 0 ? '▲ ' : '▼ ';
const delta = (v, d = 1) => isNum(v) ? `<span class="num ${cls(v)}">${arrow(v)}${fmt.pct(v, d)}</span>` : NA;

const D = {};          // loaded data
const SERIES = ['--s1', '--s2', '--s3', '--s4', '--s5', '--s6'];
const state = {
  period: 'ytd',
  window: '10y',
  slots: ['mom', 'ew', '6040', 'trend', 'analyst', null],   // strategy id per colour slot
  stock: null,
  stSort: { k: 'topUp', dir: -1 }, guSort: { k: 'held', dir: -1 }, gyRange: '10', alSlots: ['mom', 'upside', 'resid', 'ptrev', 'combo', null], alSort: { k: 'cagr', dir: -1 }, btSort: { k: 'cagr', dir: -1 }, firmSort: { k: 'rank', dir: 1 },
};

/* ------------------------------------------------------------------ helpers */
function sparkSvg(vals, color) {
  const w = 120, h = 30, min = Math.min(...vals), max = Math.max(...vals), r = max - min || 1;
  const pts = vals.map((v, i) => `${(i / (vals.length - 1) * w).toFixed(1)},${(h - 2 - (v - min) / r * (h - 4)).toFixed(1)}`).join(' ');
  return `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="${color}" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg>`;
}

function seg(el, options, current, onPick) {
  el.innerHTML = options.map(([v, label]) => `<button type="button" data-v="${v}" aria-pressed="${v === current}">${label}</button>`).join('');
  el.onclick = e => {
    const b = e.target.closest('button'); if (!b) return;
    el.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x === b));
    onPick(b.dataset.v);
  };
}

/* Sortable table. cols: [{k, label, r (right-align), val(row) for sorting, html(row)}] */
function table(el, cols, rows, sort, opts = {}) {
  const col = cols.find(c => c.k === sort.k);
  if (col && col.val) {
    rows = [...rows].sort((a, b) => {
      const x = col.val(a), y = col.val(b);
      const xn = x == null || (typeof x === 'number' && !isFinite(x)), yn = y == null || (typeof y === 'number' && !isFinite(y));
      if (xn || yn) return xn - yn;                      // missing values always last
      return (typeof x === 'string' ? x.localeCompare(y) : x - y) * sort.dir;
    });
  }
  const head = cols.map(c => {
    const s = c.k === sort.k ? ` aria-sort="${sort.dir > 0 ? 'ascending' : 'descending'}"` : '';
    const mark = c.k === sort.k ? (sort.dir > 0 ? ' ↑' : ' ↓') : '';
    return `<th class="${c.r ? 'r' : ''}"${c.val ? ` data-k="${c.k}" tabindex="0"` : ''}${s}${c.title ? ` title="${esc(c.title)}"` : ''}>${c.label}${mark}</th>`;
  }).join('');
  const body = rows.map(r => `<tr${opts.rowAttr ? ' ' + opts.rowAttr(r) : ''}>${cols.map(c => `<td class="${c.r ? 'r' : ''}">${c.html(r)}</td>`).join('')}</tr>`).join('');
  el.innerHTML = `<thead><tr>${head}</tr></thead><tbody>${body || `<tr><td colspan="${cols.length}" class="muted">沒有符合條件的資料</td></tr>`}</tbody>`;
  const pick = th => {
    const k = th.dataset.k; if (!k) return;
    const c = cols.find(x => x.k === k);
    if (sort.k === k) sort.dir *= -1; else { sort.k = k; sort.dir = c.asc ? 1 : -1; }
    opts.rerender();
  };
  el.tHead.onclick = e => { const th = e.target.closest('th'); if (th) pick(th); };
  el.tHead.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { const th = e.target.closest('th'); if (th) { e.preventDefault(); pick(th); } } };
}

function stanceBar(s) {
  if (!s || !s.n) return NA;
  const f = k => s[k] ? `<i class="${k[0] === 'b' && k[1] === 'u' ? 'b' : k[0] === 'n' ? 'n' : 's'}" style="flex:${s[k]}"></i>` : '';
  return `<span class="sbar" aria-hidden="true">${f('bull')}${f('neutral')}${f('bear')}</span><span class="num">${s.bull} 買 ${s.neutral} 持 ${s.bear} 賣</span>`;
}
const recLabel = r => !isNum(r) ? '—' : r <= 1.5 ? '強力買進' : r <= 2.5 ? '買進' : r <= 3.5 ? '持有' : r <= 4.5 ? '賣出' : '強力賣出';
const ACTION = { up: '升評', down: '降評', init: '初次評等', main: '維持', reit: '重申' };
const stanceCls = s => s > 0 ? 'up' : s < 0 ? 'down' : '';

/* ------------------------------------------------------------------ line chart
   opts: {dates, series:[{name,color,values,dash,width}], height, log, fmtY, fmtTip, yMax0} */
function lineChart(el, opts) {
  const draw = () => {
    const W = Math.max(el.clientWidth, 260), H = opts.height || 320;
    const m = { l: 6, r: 52, t: 10, b: 24 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const n = opts.dates.length;
    const all = opts.series.flatMap(s => s.values).filter(isNum);
    let lo = Math.min(...all), hi = Math.max(...all);
    if (opts.yMax0) hi = 0;
    const T = opts.log ? Math.log : v => v;
    if (!opts.log) { const pad = (hi - lo) * 0.05 || 1; lo -= pad; if (!opts.yMax0) hi += pad; } else { lo *= 0.96; hi *= 1.04; }
    const x = i => m.l + (n === 1 ? 0 : i / (n - 1) * iw);
    const y = v => m.t + (1 - (T(v) - T(lo)) / (T(hi) - T(lo))) * ih;

    let ticks;
    if (opts.log) {
      ticks = [25, 50, 75, 100, 150, 200, 300, 400, 600, 800, 1200, 1600, 2400, 3200].filter(t => t >= lo && t <= hi);
      if (ticks.length > 6) ticks = ticks.filter((t, i) => i % 2 === ticks.length % 2 || t === 100);
    } else {
      const raw = (hi - lo) / 5, p = Math.pow(10, Math.floor(Math.log10(raw))), step = [1, 2, 2.5, 5, 10].map(k => k * p).find(s => s >= raw);
      ticks = []; for (let t = Math.ceil(lo / step) * step; t <= hi + 1e-9; t += step) ticks.push(+t.toFixed(6));
    }
    // x ticks: year boundaries, or months when the window is short
    const xt = []; const short = n < 80;
    for (let i = 1; i < n; i++) {
      const a = opts.dates[i - 1], b = opts.dates[i];
      if (short ? a.slice(0, 7) !== b.slice(0, 7) && (+b.slice(5, 7)) % 2 === 1 : a.slice(0, 4) !== b.slice(0, 4))
        xt.push([i, short ? `${b.slice(2, 4)}/${b.slice(5, 7)}` : b.slice(0, 4)]);
    }
    const minGap = 44; let lastX = -1e9;
    const xtv = xt.filter(([i]) => { const px = x(i); if (px - lastX < minGap || px > W - m.r - 10) return false; lastX = px; return true; });

    const path = s => { let d = '', pen = false; s.values.forEach((v, i) => { if (!isNum(v)) { pen = false; return; } d += `${pen ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`; pen = true; }); return d; };
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="${esc(opts.label || '')}">
      ${ticks.map(t => `<line x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}" stroke="var(--hair)"/><text x="${W - m.r + 6}" y="${y(t) + 4}">${opts.fmtY(t)}</text>`).join('')}
      ${xtv.map(([i, l]) => `<text x="${x(i)}" y="${H - 6}" text-anchor="middle">${l}</text>`).join('')}
      <line x1="${m.l}" x2="${W - m.r}" y1="${m.t + ih}" y2="${m.t + ih}" stroke="var(--axis)"/>
      ${opts.series.map(s => `<path d="${path(s)}" fill="none" stroke="${s.color}" stroke-width="${s.width || 2}" stroke-linejoin="round" stroke-linecap="round"${s.dash ? ` stroke-dasharray="${s.dash}"` : ''}/>`).join('')}
      <line class="xh" y1="${m.t}" y2="${m.t + ih}" stroke="var(--ink2)" stroke-width="1" visibility="hidden"/>
      <g class="dots"></g>
      <rect x="${m.l}" y="${m.t}" width="${iw}" height="${ih}" fill="transparent" style="touch-action:pan-y"/>
    </svg><div class="tip" hidden></div>`;
    const svg = $('svg', el), tip = $('.tip', el), xh = $('.xh', el), dots = $('.dots', el);
    const move = ev => {
      const rect = svg.getBoundingClientRect();
      const px = (ev.clientX - rect.left) / rect.width * W;
      const i = Math.max(0, Math.min(n - 1, Math.round((px - m.l) / iw * (n - 1))));
      xh.setAttribute('x1', x(i)); xh.setAttribute('x2', x(i)); xh.setAttribute('visibility', 'visible');
      const rows = opts.series.filter(s => isNum(s.values[i])).sort((a, b) => b.values[i] - a.values[i]);
      dots.innerHTML = rows.map(s => `<circle cx="${x(i)}" cy="${y(s.values[i])}" r="4" fill="${s.color}" stroke="var(--surface)" stroke-width="2"/>`).join('');
      tip.innerHTML = `<div class="hd">${opts.dates[i]}</div>` + rows.map(s => `<div class="row"><span class="key" style="border-color:${s.color}"></span><span>${esc(s.name)}</span><b>${opts.fmtTip(s.values[i])}</b></div>`).join('');
      tip.hidden = false;
      const tw = tip.offsetWidth, cx = x(i) / W * rect.width;
      tip.style.left = `${cx + 14 + tw > rect.width ? Math.max(0, cx - tw - 14) : cx + 14}px`;
      tip.style.top = `${m.t}px`;
    };
    const leave = () => { tip.hidden = true; xh.setAttribute('visibility', 'hidden'); dots.innerHTML = ''; };
    svg.addEventListener('pointermove', move); svg.addEventListener('pointerdown', move);
    svg.addEventListener('pointerleave', leave);
  };
  draw();
  if (el._ro) el._ro.disconnect();
  let w = el.clientWidth;
  el._ro = new ResizeObserver(() => { if (el.clientWidth !== w && el.clientWidth > 0) { w = el.clientWidth; draw(); } });
  el._ro.observe(el);
}

/* ------------------------------------------------------------------ overview */
function renderOverview() {
  const m = D.market, stocks = D.stocks;
  const spy = m.indices[0];
  const adv = stocks.filter(s => s.d1 > 0).length;
  $('#ov-lede').textContent = `${D.meta.price_date} 收盤：S&P 500 ${fmt.pct(spy.d1, 2)}，今年以來 ${fmt.pct(spy.ytd)}；追蹤的 ${stocks.length} 檔個股中 ${adv} 檔上漲。`;
  $('#ov-indices').innerHTML = m.indices.map(x => `
    <div class="tile"><div class="k">${esc(x.name)} <span class="muted">${x.t}</span></div>
      <div class="v num">${fmt.num(x.price)}</div>
      <div class="sub">${delta(x.d1, 2)} <span class="muted">今年 ${fmt.pct(x.ytd)}</span></div>
      ${sparkSvg(x.spark, 'var(--bench)')}</div>`).join('');

  seg($('#ov-period'), [['d1', '1 日'], ['m1', '1 月'], ['m3', '3 月'], ['ytd', '今年'], ['y1', '1 年']], state.period, v => { state.period = v; sectors(); });
  const sectors = () => {
    const rows = [...m.sectors].sort((a, b) => b[state.period] - a[state.period]);
    const vals = rows.map(r => r[state.period]);
    const pos = Math.max(0, ...vals), neg = Math.max(0, ...vals.map(v => -v)), span = pos + neg || 1;
    const zero = neg / span * 100;                       // zero line sits where the data puts it
    $('#ov-sectors').innerHTML = `<div class="bars" style="--zero:${zero.toFixed(1)}%">${rows.map(r => {
      const v = r[state.period], w = Math.abs(v) / span * 100;
      return `<div class="row" title="${esc(r.name)} ${r.t}：${fmt.pct(v, 2)}"><span>${esc(r.name)} <span class="muted">${r.t}</span></span>
        <span class="track"><span class="bar ${v >= 0 ? 'pos' : 'neg'}" style="width:${w.toFixed(1)}%"></span></span>
        <span class="num ${cls(v)}" style="text-align:right">${fmt.pct(v)}</span></div>`;
    }).join('')}</div>`;
  };
  sectors();

  const picks = stocks.filter(s => s.top.n >= 3 && isNum(s.top.upside)).sort((a, b) => b.top.upside - a.top.upside).slice(0, 8);
  $('#ov-toppicks').innerHTML = `<ul class="list">${picks.map(s => `
    <li><a class="tk" href="#stock/${s.t}">${s.t}</a><span class="grow muted">${esc(s.name)}</span>
      <span class="num muted">${s.top.bull}/${s.top.n} 家看多</span>
      <span class="num">目標 ${fmt.price(s.top.pt)}</span>${delta(s.top.upside, 0)}</li>`).join('')}</ul>`;

  const chg = D.analysts.feed.filter(f => f.action === 'up' || f.action === 'down').slice(0, 9);
  $('#ov-feed').innerHTML = `<ul class="list">${chg.map(f => `
    <li><span class="date">${fmt.md(f.date)}</span><a class="tk" href="#stock/${f.t}">${f.t}</a>
      <span class="${f.action === 'up' ? 'up' : 'down'}">${f.action === 'up' ? '▲ 升評' : '▼ 降評'}</span>
      <span class="grow">${esc(f.firm)}${f.top ? ' <span class="badge">頂尖</span>' : ''} <span class="muted">${esc(f.from || '')} → ${esc(f.to || '')}</span></span>
      ${isNum(f.pt) ? `<span class="num muted">${fmt.price(f.pt)}</span>` : ''}</li>`).join('')}</ul>`;

  const show = ['trend', 'gem', 'sector', 'mom', 'analyst', 'lowvol'];
  $('#ov-signals').innerHTML = `<ul class="list">${show.map(id => {
    const s = D.bt.strategies.find(x => x.id === id);
    return `<li style="display:block"><strong>${esc(s.name)}</strong><br>${Object.keys(s.holdings).map(t => `<span class="hold">${esc(t)}</span>`).join('')}</li>`;
  }).join('')}</ul><p class="note">依 ${D.bt.strategies.find(x => x.id === 'mom').holdings_asof} 月底訊號，每月更新一次。</p>`;
}

/* ------------------------------------------------------------------ analysts */
function renderAnalysts() {
  const sectors = [...new Set(D.stocks.map(s => s.sector))].sort();
  const sel = $('#st-sector');
  if (!sel.options.length) {
    sel.innerHTML = `<option value="">全部類股</option>` + sectors.map(s => `<option>${esc(s)}</option>`).join('');
    sel.onchange = $('#st-q').oninput = stocksTable;
    $('#fd-type').onchange = $('#fd-top').onchange = feedTable;
  }
  stocksTable(); feedTable(); firmTable();
}

function stocksTable() {
  const q = $('#st-q').value.trim().toLowerCase(), sec = $('#st-sector').value;
  const rows = D.stocks.filter(s => (!sec || s.sector === sec) && (!q || s.t.toLowerCase().includes(q) || s.name.toLowerCase().includes(q)));
  const cols = [
    { k: 't', label: '個股', asc: true, val: r => r.t, html: r => `<span class="tk">${r.t}</span><span class="sub">${esc(r.name)}</span>` },
    { k: 'sector', label: '類股', asc: true, val: r => r.sector, html: r => esc(r.sector) },
    { k: 'price', label: '股價', r: 1, val: r => r.price, html: r => fmt.price(r.price) },
    { k: 'd1', label: '1 日', r: 1, val: r => r.d1, html: r => delta(r.d1, 2) },
    { k: 'ytd', label: '今年', r: 1, val: r => r.ytd, html: r => delta(r.ytd) },
    { k: 'rec', label: '華爾街共識', asc: true, title: 'Yahoo 彙整的全體分析師平均評等，1 = 強力買進，5 = 強力賣出', val: r => r.yahoo.rec,
      html: r => isNum(r.yahoo.rec) ? `${recLabel(r.yahoo.rec)} <span class="muted num">${r.yahoo.rec.toFixed(2)}・${r.yahoo.n ?? '—'} 位</span>` : NA },
    { k: 'up', label: '共識目標空間', r: 1, title: '全體分析師平均目標價相對現價', val: r => r.yahoo.upside, html: r => delta(r.yahoo.upside, 0) },
    { k: 'topBull', label: '頂尖券商看法', val: r => r.top.n ? r.top.bull / r.top.n + r.top.n / 1000 : null, html: r => stanceBar(r.top) },
    { k: 'topUp', label: '頂尖券商目標空間', r: 1, val: r => r.top.upside, html: r => delta(r.top.upside, 0) },
    { k: 'net90', label: '90 天淨升評', r: 1, title: '近 90 天升評次數減降評次數', val: r => r.net90, html: r => r.net90 ? `<span class="num ${cls(r.net90)}">${r.net90 > 0 ? '+' : ''}${r.net90}</span>` : '<span class="muted">0</span>' },
    { k: 'eps', label: 'EPS 上修／下修', r: 1, title: '近 30 天上修與下修本年度 EPS 預估的分析師人數', val: r => isNum(r.eps_up30) ? r.eps_up30 - (r.eps_down30 || 0) : null,
      html: r => isNum(r.eps_up30) ? `<span class="up">${r.eps_up30}</span> ／ <span class="down">${r.eps_down30 ?? 0}</span>` : NA },
  ];
  table($('#st-table'), cols, rows, state.stSort, { rerender: stocksTable, rowAttr: r => `class="click" data-t="${r.t}"` });
  $('#st-table').tBodies[0].onclick = e => { const tr = e.target.closest('tr[data-t]'); if (tr) location.hash = `#stock/${tr.dataset.t}`; };
}

function feedTable() {
  const type = $('#fd-type').value, onlyTop = $('#fd-top').checked;
  const rows = D.analysts.feed.filter(f => (type === 'all' || ['up', 'down', 'init'].includes(f.action)) && (!onlyTop || f.top)).slice(0, 300);
  const cols = [
    { k: 'date', label: '日期', html: r => `<span class="num">${fmt.md(r.date)}</span>` },
    { k: 't', label: '個股', html: r => `<a class="tk" href="#stock/${r.t}">${r.t}</a>` },
    { k: 'firm', label: '券商', html: r => `${esc(r.firm)}${r.top ? ' <span class="badge">頂尖</span>' : ''}` },
    { k: 'act', label: '動作', html: r => `<span class="${r.action === 'up' ? 'up' : r.action === 'down' ? 'down' : ''}">${r.action === 'up' ? '▲ ' : r.action === 'down' ? '▼ ' : ''}${ACTION[r.action] || esc(r.action)}</span>` },
    { k: 'grade', label: '評等', html: r => `${r.from && r.from !== r.to ? `<span class="muted">${esc(r.from)} → </span>` : ''}<span class="${stanceCls(r.stance)}">${esc(r.to || '—')}</span>` },
    { k: 'pt', label: '目標價', r: 1, html: r => isNum(r.pt) ? `${isNum(r.prior_pt) && r.prior_pt !== r.pt ? `<span class="muted">${fmt.price(r.prior_pt)} → </span>` : ''}${fmt.price(r.pt)}` : NA },
  ];
  table($('#fd-table'), cols, rows, { k: null, dir: 1 }, { rerender: feedTable });
}

function firmTable() {
  const fm = D.meta.firm_method;
  $('#firm-note').textContent = `每次升評、降評或初次給出多空評等後，看該股接下來約 6 個月（${fm.horizon_days} 個交易日）相對股票池平均的超額報酬；方向對了算命中。至少 ${fm.min_calls} 次評等才列入，依次數加權後的平均超額報酬排序，前 ${fm.top_n} 名標為頂尖。`;
  const cols = [
    { k: 'rank', label: '#', r: 1, asc: true, val: r => r.rank, html: r => r.rank },
    { k: 'firm', label: '券商', asc: true, val: r => r.firm, html: r => `${esc(r.firm)}${r.top ? ' <span class="badge">頂尖</span>' : ''}` },
    { k: 'calls', label: '評等次數', r: 1, val: r => r.calls, html: r => r.calls },
    { k: 'hit', label: '命中率', r: 1, val: r => r.hit_rate, html: r => fmt.pct0(r.hit_rate, 0) },
    { k: 'ex', label: '平均超額報酬', r: 1, val: r => r.avg_excess, html: r => delta(r.avg_excess) },
  ];
  table($('#firm-table'), cols, D.analysts.firms, state.firmSort, { rerender: firmTable });
}

/* ------------------------------------------------------------------ gurus (13F) */
/* ------------------------------------------------------------------ alpha picks */
const alColor = id => id === 'ew' ? 'var(--bench)' : (i => i < 0 ? null : `var(${SERIES[i]})`)(state.alSlots.indexOf(id));
const alVal = (s, v) => s.unit === 'num' ? fmt.num(v) : s.unit === 'pct0' ? fmt.pct0(v) : fmt.pct(v);

function renderAlpha() {
  const al = D.alpha;
  if (!al) { $('#al-lede').textContent = '目前沒有選股資料，請執行 ./update.sh。'; return; }
  const S = al.strategies, byId = Object.fromEntries(S.map(s => [s.id, s]));
  const stock = Object.fromEntries(D.stocks.map(s => [s.t, s]));
  const beat = S.filter(s => s.excess > 0).length;
  $('#al-lede').textContent = `十種選股邏輯各自從 ${D.meta.n_stocks} 檔個股裡挑出現在分數最高的 ${al.top} 檔，依 ${al.end} 收盤資料計算。過去 ${al.years} 年照同樣規則每月換股，${S.length} 個策略裡有 ${beat} 個贏過「全部都買」。`;

  const cons = al.consensus.filter(c => c.n >= 3);
  table($('#al-consensus'), [
    { k: 't', label: '代號', html: r => `<a class="tk" href="#stock/${r.t}">${r.t}</a>` },
    { k: 'name', label: '公司', html: r => `<span class="muted">${esc(stock[r.t] ? stock[r.t].name : '')}</span>` },
    { k: 'n', label: '入選策略數', html: r => `<span class="votes"><span class="vbar" style="width:${r.n / 9 * 100}%"></span></span> <span class="num">${r.n}</span>` },
    { k: 'by', label: '被哪些策略選中', html: r => r.by.map(id => `<span class="hold">${esc(byId[id].name)}</span>`).join('') + (r.combo ? '<span class="badge">綜合評分前十</span>' : '') },
    { k: 'm1', label: '近 1 月', r: 1, html: r => delta(stock[r.t] && stock[r.t].m1) },
    { k: 'y1', label: '近 1 年', r: 1, html: r => delta(stock[r.t] && stock[r.t].y1, 0) },
  ], cons, { k: null, dir: 1 }, { rerender: () => {} });

  $('#al-picks-note').textContent = `排名每次更新都會重算。標「新」的是 ${al.last_rebalance} 月底還不在名單上的股票。每張卡片右邊的數字是該策略用來排名的分數。`;
  $('#al-cards').innerHTML = S.map(s => `
    <div class="card"><h4>${esc(s.name)} <span class="badge">${esc(s.kind)}</span></h4>
      <p>${esc(s.desc)}</p><p class="rule">規則：${esc(s.rule)}</p>
      <p>${al.years} 年年化 ${delta(s.metrics.cagr)}，比等權重 ${delta(s.excess)}，最大回撤 ${fmt.pct0(s.metrics.mdd)}</p>
      <ol class="picks">${s.picks.map(p => `<li><a class="tk" href="#stock/${p.t}">${p.t}</a>
        <span class="pname">${esc(stock[p.t] ? stock[p.t].name : '')}${p.new ? ' <span class="badge">新</span>' : ''}</span>
        <span class="num" title="${esc(s.label)}">${alVal(s, p.v)}</span></li>`).join('')}</ol>
      ${s.picks.length < al.top ? `<p class="muted">目前只有 ${s.picks.length} 檔符合條件。</p>` : ''}</div>`).join('');

  alChips(); alChart(); alTable(); alYears();
  $('#al-caveats').innerHTML = [
    `<strong>沒有任何策略能預知哪檔會飆漲。</strong>這些名單是「歷史上這類股票平均表現較好」的統計結果，單一個股、單一月份的結果幾乎是隨機的。看月勝率就知道：最好的策略也只有五成多。`,
    `<strong>回測績效偏樂觀。</strong>股票池是「今天」的 ${D.meta.n_stocks} 檔大型股，五年前沒人知道它們都會活下來並長大。所以請看「贏過等權重」那一欄，不要看絕對報酬。`,
    `<strong>五年只涵蓋一種市場環境。</strong>這段期間是 AI 帶動的大型股多頭，動能類策略特別吃香；遇到 2022 年那種急速反轉，它們會跌得比大盤重。`,
    `<strong>十檔很集中。</strong>名單常擠在同一個產業（例如半導體或能源），一檔出事就影響一成資金。`,
    `<strong>十個策略都列出來了，包含輸給大盤的。</strong>策略是在看回測結果之前選定的，沒有事後挑選；但參數（90 天、12 個月等）沿用文獻常見設定，仍不保證未來有效。`,
    `每月最後一個交易日產生訊號，下一個交易日收盤成交，單邊成本 ${al.cost_bps / 100}%；未計稅。本頁不構成投資建議。`,
  ].map(t => `<li>${t}</li>`).join('');
}

function alChips() {
  const full = state.alSlots.every(Boolean);
  $('#al-chips').innerHTML = `<button type="button" class="chip fixed" aria-pressed="true" tabindex="-1"><span class="key" style="border-color:var(--bench)"></span>股票池等權重</button>` +
    D.alpha.strategies.map(s => {
      const c = alColor(s.id);
      return `<button type="button" class="chip" data-id="${s.id}" aria-pressed="${!!c}"${!c && full ? ' disabled title="最多同時比較 6 個"' : ''}><span class="key"${c ? ` style="border-color:${c}"` : ''}></span>${esc(s.name)}</button>`;
    }).join('');
  $('#al-chips').onclick = e => {
    const b = e.target.closest('.chip[data-id]'); if (!b || b.disabled) return;
    const id = b.dataset.id, i = state.alSlots.indexOf(id);
    if (i >= 0) state.alSlots[i] = null; else state.alSlots[state.alSlots.indexOf(null)] = id;
    alChips(); alChart(); alTable();
  };
}

function alChart() {
  const al = D.alpha, ids = ['ew', ...state.alSlots.filter(Boolean)];
  const name = id => id === 'ew' ? '股票池等權重' : al.strategies.find(s => s.id === id).name;
  lineChart($('#al-equity'), {
    label: '各選股策略資產成長曲線', dates: al.dates, log: true, height: Math.min(380, Math.max(260, innerHeight * 0.45)),
    series: ids.map(id => ({ name: name(id), color: alColor(id), values: al.equity[id], width: id === 'ew' ? 1.5 : 2 })),
    fmtY: v => v.toFixed(0), fmtTip: v => v.toFixed(1),
  });
}

function alRows() {
  const al = D.alpha;
  return [...al.strategies,
    { id: 'ew', name: '股票池等權重（基準）', kind: '基準', ...al.bench.ew, excess: 0 },
    { id: 'spy', name: 'S&P 500（參考）', kind: '基準', ...al.bench.spy, excess: al.bench.spy.metrics.cagr - al.bench.ew.metrics.cagr }];
}

function alTable() {
  const M = r => r.metrics;
  table($('#al-table'), [
    { k: 'name', label: '策略', asc: true, val: r => r.name, html: r => `<span style="display:inline-block;width:14px;border-top:3px solid ${alColor(r.id) || 'transparent'};vertical-align:middle;margin-right:8px"></span>${esc(r.name)}` },
    { k: 'kind', label: '類型', asc: true, val: r => r.kind, html: r => `<span class="muted">${esc(r.kind)}</span>` },
    { k: 'cagr', label: '年化報酬', r: 1, val: r => M(r).cagr, html: r => delta(M(r).cagr) },
    { k: 'excess', label: '贏過等權重', r: 1, val: r => r.excess, html: r => r.id === 'ew' ? NA : delta(r.excess) },
    { k: 'sharpe', label: 'Sharpe', r: 1, val: r => M(r).sharpe, html: r => fmt.num(M(r).sharpe) },
    { k: 'mdd', label: '最大回撤', r: 1, val: r => M(r).mdd, html: r => fmt.pct0(M(r).mdd) },
    { k: 'beat', label: '月勝率', r: 1, title: '單月報酬高於股票池等權重的比例', val: r => r.beat_months, html: r => fmt.pct0(r.beat_months, 0) },
    { k: 'to', label: '年換手率', r: 1, asc: true, val: r => r.turnover, html: r => fmt.pct0(r.turnover, 0) },
    { k: 'final', label: '1 萬美元變成', r: 1, val: r => M(r).total, html: r => '$' + Math.round(10000 * (1 + M(r).total)).toLocaleString('en-US') },
  ], alRows(), state.alSort, { rerender: alTable });
}

function alYears() {
  const R = alRows(), years = Object.keys(R[0].yearly);
  const lastYear = D.alpha.end.slice(0, 4), partial = !D.alpha.end.endsWith('12-31');
  const cell = v => {
    if (!isNum(v)) return `<td class="r">${NA}</td>`;
    const a = Math.min(Math.abs(v) / 0.4, 1) * 0.55;
    return `<td class="r"><span style="background:color-mix(in srgb, var(--${v >= 0 ? 'up' : 'down'}) ${(a * 100).toFixed(0)}%, transparent)">${fmt.pct(v, 0)}</span></td>`;
  };
  $('#al-years').innerHTML = `<thead><tr><th>策略</th>${years.map(y => `<th class="r">${y}${y === lastYear && partial ? ' 至今' : ''}</th>`).join('')}</tr></thead><tbody>` +
    R.map(s => `<tr><td>${esc(s.name)}</td>${years.map(y => cell(s.yearly[y])).join('')}</tr>`).join('') + '</tbody>';
}

/* ------------------------------------------------------------------ gurus */
const GACT = { new: ['up', '▲ 新進'], add: ['up', '▲ 加碼'], trim: ['down', '▼ 減碼'], exit: ['down', '▼ 出清'], hold: ['muted', '不變'] };
const gact = (a, chg) => { const g = GACT[a]; if (!g) return NA; return `<span class="${g[0]}">${g[1]}${isNum(chg) && a !== 'hold' ? ` ${fmt.pct(chg, 0)}` : ''}</span>`; };
const fmtB = v => v >= 1e9 ? `$${(v / 1e9).toFixed(1)}B` : `$${(v / 1e6).toFixed(0)}M`;
const personZh = p => p.split(' ')[0];

function renderGurus() {
  if (!D.gurus) { $('#gu-lede').textContent = '目前沒有 13F 資料，請執行 ./update.sh。'; return; }
  const M = D.gurus.managers;
  const periods = [...new Set(M.map(m => m.period))].sort();
  $('#gu-lede').textContent = `${M.length} 位知名投資人向美國證管會申報的持股（13F），季底日 ${periods[periods.length - 1]}。看他們實際把錢放在哪，以及上一季買賣了什麼。`;

  const rows = D.stocks.filter(s => s.gurus.length).map(s => {
    const held = s.gurus.filter(g => g.action !== 'exit');
    return { s, held: held.length, buy: s.gurus.filter(g => g.action === 'new' || g.action === 'add').length,
      sell: s.gurus.filter(g => g.action === 'trim' || g.action === 'exit').length, who: held };
  });
  const cols = [
    { k: 't', label: '個股', asc: true, val: r => r.s.t, html: r => `<span class="tk">${r.s.t}</span><span class="sub">${esc(r.s.name)}</span>` },
    { k: 'held', label: '持有家數', r: 1, val: r => r.held + r.buy / 100, html: r => r.held },
    { k: 'buy', label: '新進或加碼', r: 1, val: r => r.buy, html: r => r.buy ? `<span class="up">▲ ${r.buy}</span>` : '<span class="muted">0</span>' },
    { k: 'sell', label: '減碼或出清', r: 1, val: r => r.sell, html: r => r.sell ? `<span class="down">▼ ${r.sell}</span>` : '<span class="muted">0</span>' },
    { k: 'who', label: '持有者（佔其組合比例）', html: r => r.who.slice(0, 6).map(g => `<span class="hold">${esc(personZh(g.person))} ${(g.pct * 100).toFixed(g.pct < 0.01 ? 1 : 0)}%</span>`).join('') + (r.who.length > 6 ? `<span class="muted">…共 ${r.who.length} 家</span>` : '') },
  ];
  const draw = () => {
    table($('#gu-table'), cols, rows, state.guSort, { rerender: draw, rowAttr: r => `class="click" data-t="${r.s.t}"` });
    $('#gu-table').tBodies[0].onclick = e => { const tr = e.target.closest('tr[data-t]'); if (tr) location.hash = `#stock/${tr.dataset.t}`; };
  };
  draw();

  const hname = h => h.t ? `<a class="tk" href="#stock/${h.t}">${h.t}</a> <span class="muted">${esc(h.name)}</span>` : esc(h.name);
  $('#gu-cards').innerHTML = M.map(m => `
    <div class="panel guru">
      <h2>${esc(m.person)}</h2>
      <p class="note">${esc(m.fund)}：${esc(m.desc)}。申報組合 ${fmtB(m.total)}，共 ${m.n} 檔，${m.filed} 公布。</p>
      <table class="tbl"><thead><tr><th>前 10 大持股</th><th class="r">佔比</th><th class="r">上季變動</th></tr></thead><tbody>
        ${m.top.slice(0, 10).map(h => `<tr><td>${hname(h)}</td><td class="r">${(h.pct * 100).toFixed(1)}%</td><td class="r">${gact(h.action, h.chg)}</td></tr>`).join('')}
      </tbody></table>
      ${m.new.length ? `<p class="gline"><span class="up">▲ 新進</span> ${m.new.map(h => `<span class="hold">${esc(h.t || h.name)}</span>`).join('')}</p>` : ''}
      ${m.exits.length ? `<p class="gline"><span class="down">▼ 出清</span> ${m.exits.map(h => `<span class="hold">${esc(h.t || h.name)}</span>`).join('')}</p>` : ''}
    </div>`).join('');
}

/* ------------------------------------------------------------------ gooaye podcast mentions */
function renderGooaye() {
  if (!D.gooaye) { $('#gy-lede').textContent = '目前沒有股癌資料，請執行 ./update.sh。'; return; }
  const E = D.gooaye.episodes;
  $('#gy-lede').textContent = `股癌 Podcast 最近 ${E.length} 集（EP${E[E.length - 1].n} 到 EP${E[0].n}，最新 ${E[0].date || ''}）裡，哪些個股被拿出來講、講了幾次。`;
  seg($('#gy-range'), [['10', '近 10 集'], ['20', '近 20 集'], ['all', `全部 ${E.length} 集`]], state.gyRange, v => { state.gyRange = v; top(); });
  const top = () => {
    const eps = state.gyRange === 'all' ? E : E.slice(0, +state.gyRange);
    const agg = {};
    eps.forEach(e => e.mentions.forEach(m => { const a = agg[m.t] = agg[m.t] || { t: m.t, eps: 0, hits: 0, tracked: m.tracked }; a.eps++; a.hits += m.count; }));
    const rows = Object.values(agg).sort((a, b) => b.eps - a.eps || b.hits - a.hits).slice(0, 15);
    const max = rows.length ? rows[0].eps : 1;
    $('#gy-top').innerHTML = rows.length ? `<div class="bars" style="--zero:0%">${rows.map(r => `
      <div class="row" title="${r.t}：${r.eps} 集提到，共 ${r.hits} 次">
        <span>${r.tracked ? `<a class="tk" href="#stock/${r.t}">${r.t}</a>` : `<span class="tk">${r.t}</span>`}</span>
        <span class="track"><span class="bar gy" style="width:${(r.eps / max * 100).toFixed(1)}%"></span></span>
        <span class="num" style="text-align:right">${r.eps} 集 <span class="muted">${r.hits} 次</span></span></div>`).join('')}</div>` : '<p class="note">這段期間沒有比對到個股。</p>';
  };
  top();

  $('#gy-eps').innerHTML = E.map(e => `
    <div class="gyep">
      <div class="gyh"><span class="num muted">${fmt.md(e.date)}</span>
        <a href="${esc(e.url)}" target="_blank" rel="noopener"><strong>EP${e.n}</strong> ${esc(e.title)}</a></div>
      ${e.mentions.length ? e.mentions.map(m => `<details><summary><span class="hold">${esc(m.t)} <span class="muted">${m.count}</span></span></summary><p class="quote">「${esc(m.quote)}」</p></details>`).join('') : '<span class="muted">這集沒有比對到個股</span>'}
    </div>`).join('');
}

/* ------------------------------------------------------------------ backtest */
const WINDOWS = [['10y', '10 年'], ['5y', '5 年'], ['3y', '3 年'], ['1y', '1 年']];
const slotColor = id => id === 'spy' ? 'var(--bench)' : (i => i < 0 ? null : `var(${SERIES[i]})`)(state.slots.indexOf(id));

function renderBacktest() {
  const bt = D.bt;
  $('#bt-lede').textContent = `${bt.start} 到 ${bt.end}，共 ${bt.strategies.length} 個策略。每筆交易扣 ${bt.cost_bps / 100}% 成本，訊號出現後隔一個交易日才成交。`;
  seg($('#bt-window'), WINDOWS, state.window, v => { state.window = v; btCharts(); btTable(); });
  btChips(); btCharts(); btTable(); btYears(); btCards();
  $('#bt-caveats').innerHTML = [
    `<strong>選股策略有存活者偏差。</strong>股票池是「今天」的 ${D.meta.n_stocks} 檔大型股，十年前沒人知道它們會是贏家。所以個股動能、低波動、分析師升評這三個策略的絕對報酬偏高，請拿它們跟「股票池等權重」比，而不是跟 S&P 500 比。ETF 策略沒有這個問題。`,
    `<strong>分析師評等資料在 2019 年以前不完整</strong>，部分個股缺了好幾年，所以「分析師升評動能」請看 5 年以內的績效。`,
    `<strong>成本只算了手續費與滑價</strong>（單邊 ${bt.cost_bps / 100}%），沒有算稅。高換手策略在應稅帳戶裡的實際報酬會更低。`,
    `<strong>十年只有一個完整的多空循環。</strong>這段期間美股大型成長股特別強，趨勢與避險型策略看起來吃虧，換一個十年結論可能相反。`,
    `所有價格皆為還原股息後的調整收盤價；月底產生訊號，下一個交易日收盤成交（RSI(2) 策略例外，以訊號當日收盤成交）。`,
  ].map(t => `<li>${t}</li>`).join('');
}

function btChips() {
  const full = state.slots.every(Boolean);
  $('#bt-chips').innerHTML = `<button type="button" class="chip fixed" aria-pressed="true" tabindex="-1"><span class="key" style="border-color:var(--bench)"></span>S&amp;P 500 買進持有</button>` +
    D.bt.strategies.filter(s => s.id !== 'spy').map(s => {
      const c = slotColor(s.id);
      return `<button type="button" class="chip" data-id="${s.id}" aria-pressed="${!!c}"${!c && full ? ' disabled title="最多同時比較 6 個"' : ''}><span class="key"${c ? ` style="border-color:${c}"` : ''}></span>${esc(s.name)}</button>`;
    }).join('');
  $('#bt-chips').onclick = e => {
    const b = e.target.closest('.chip[data-id]'); if (!b || b.disabled) return;
    const id = b.dataset.id, i = state.slots.indexOf(id);
    if (i >= 0) state.slots[i] = null; else state.slots[state.slots.indexOf(null)] = id;   // colour stays with the strategy
    btChips(); btCharts(); btTable(); btYears();
  };
}

function btCharts() {
  const bt = D.bt, ddw = bt.drawdown[state.window];
  const off = bt.dates.length - ddw.spy.length;
  const dates = bt.dates.slice(off);
  const ids = ['spy', ...state.slots.filter(Boolean)];
  const name = id => bt.strategies.find(s => s.id === id).name;
  const mk = (id, values) => ({ name: name(id), color: slotColor(id), values, width: id === 'spy' ? 1.5 : 2 });
  lineChart($('#bt-equity'), {
    label: '各策略資產成長曲線', dates, log: true, height: Math.min(380, Math.max(260, innerHeight * 0.45)),
    series: ids.map(id => { const e = bt.equity[id], base = off > 0 ? e[off - 1] : 100; return mk(id, e.slice(off).map(v => v / base * 100)); }),
    fmtY: v => v.toFixed(0), fmtTip: v => v.toFixed(1),
  });
  lineChart($('#bt-dd'), {
    label: '各策略從高點回落幅度', dates, height: 190, yMax0: true,
    series: ids.map(id => mk(id, ddw[id])),
    fmtY: v => `${v.toFixed(0)}%`, fmtTip: v => `${v.toFixed(1)}%`,
  });
}

function btTable() {
  const w = state.window, M = r => r.metrics[w] || {};
  const cols = [
    { k: 'name', label: '策略', asc: true, val: r => r.name, html: r => { const c = slotColor(r.id); return `<span class="chip-key" style="display:inline-block;width:14px;border-top:3px solid ${c || 'transparent'};vertical-align:middle;margin-right:8px"></span>${esc(r.name)}`; } },
    { k: 'cat', label: '類型', asc: true, val: r => r.category, html: r => `<span class="muted">${esc(r.category)}</span>` },
    { k: 'cagr', label: '年化報酬', r: 1, val: r => M(r).cagr, html: r => delta(M(r).cagr) },
    { k: 'vol', label: '年化波動', r: 1, asc: true, val: r => M(r).vol, html: r => fmt.pct0(M(r).vol) },
    { k: 'sharpe', label: 'Sharpe', r: 1, val: r => M(r).sharpe, html: r => fmt.num(M(r).sharpe) },
    { k: 'sortino', label: 'Sortino', r: 1, val: r => M(r).sortino, html: r => fmt.num(M(r).sortino) },
    { k: 'mdd', label: '最大回撤', r: 1, val: r => M(r).mdd, html: r => fmt.pct0(M(r).mdd) },
    { k: 'win', label: '月勝率', r: 1, val: r => M(r).win_months, html: r => fmt.pct0(M(r).win_months, 0) },
    { k: 'worst', label: '最差單月', r: 1, val: r => M(r).worst_month, html: r => fmt.pct0(M(r).worst_month) },
    { k: 'to', label: '年換手率', r: 1, asc: true, title: '10 年平均', val: r => r.turnover, html: r => fmt.pct0(r.turnover, 0) },
    { k: 'final', label: '1 萬美元變成', r: 1, val: r => M(r).total, html: r => isNum(M(r).total) ? '$' + Math.round(10000 * (1 + M(r).total)).toLocaleString('en-US') : '—' },
  ];
  table($('#bt-table'), cols, D.bt.strategies, state.btSort, { rerender: btTable });
}

function btYears() {
  const S = D.bt.strategies, years = Object.keys(S[0].yearly);
  const lastYear = D.bt.end.slice(0, 4), partial = !D.bt.end.endsWith('12-31');
  const cell = v => {
    if (!isNum(v)) return `<td class="r">${NA}</td>`;
    const a = Math.min(Math.abs(v) / 0.4, 1) * 0.55;
    return `<td class="r"><span style="background:color-mix(in srgb, var(--${v >= 0 ? 'up' : 'down'}) ${(a * 100).toFixed(0)}%, transparent)">${fmt.pct(v, 0)}</span></td>`;
  };
  $('#bt-years').innerHTML = `<thead><tr><th>策略</th>${years.map(y => `<th class="r">${y}${y === lastYear && partial ? ' 至今' : ''}</th>`).join('')}</tr></thead><tbody>` +
    S.map(s => `<tr><td>${esc(s.name)}</td>${years.map(y => cell(s.yearly[y])).join('')}</tr>`).join('') + '</tbody>';
}

function btCards() {
  $('#bt-cards').innerHTML = D.bt.strategies.map(s => `
    <div class="card"><h4>${esc(s.name)} <span class="badge">${esc(s.category)}</span></h4>
      <p>${esc(s.desc)}</p><p class="rule">規則：${esc(s.rule)}</p>
      <p>${Object.entries(s.holdings).slice(0, 12).map(([t, w]) => `<span class="hold">${esc(t)} ${(w * 100).toFixed(0)}%</span>`).join('')}${Object.keys(s.holdings).length > 12 ? `<span class="muted">…等 ${Object.keys(s.holdings).length} 檔</span>` : ''}</p>
      <p>持有訊號日期：${s.holdings_asof}</p></div>`).join('');
}

/* ------------------------------------------------------------------ stock detail */
function renderStock(t) {
  const sel = $('#sk-select');
  if (!sel.options.length) {
    sel.innerHTML = [...D.stocks].sort((a, b) => a.t.localeCompare(b.t)).map(s => `<option value="${s.t}">${s.t}　${esc(s.name)}</option>`).join('');
    sel.onchange = () => { location.hash = `#stock/${sel.value}`; };
  }
  const s = D.stocks.find(x => x.t === t) || D.stocks.find(x => x.t === state.stock) || D.stocks[0];
  state.stock = s.t; sel.value = s.t;
  $('#sk-title').textContent = `${s.name}`;
  const tile = (k, v, sub = '') => `<div class="tile"><div class="k">${k}</div><div class="v num">${v}</div><div class="sub">${sub}</div></div>`;
  $('#sk-stats').innerHTML = [
    tile('股價', fmt.price(s.price), `${delta(s.d1, 2)} <span class="muted">今年 ${fmt.pct(s.ytd)}</span>`),
    tile('華爾街共識', recLabel(s.yahoo.rec), `${s.yahoo.n ?? '—'} 位分析師，平均 ${isNum(s.yahoo.rec) ? s.yahoo.rec.toFixed(2) : '—'}`),
    tile('共識目標價', fmt.price(s.yahoo.pt), `${delta(s.yahoo.upside, 0)} <span class="muted">${fmt.price(s.yahoo.pt_lo)} – ${fmt.price(s.yahoo.pt_hi)}</span>`),
    tile('頂尖券商目標價', s.top.pt ? fmt.price(s.top.pt) : '—', s.top.n ? `${delta(s.top.upside, 0)} <span class="muted">${s.top.bull}/${s.top.n} 家看多</span>` : '無頂尖券商覆蓋'),
    tile('本益比', isNum(s.pe) ? s.pe.toFixed(1) : '—', `預估 ${isNum(s.fpe) ? s.fpe.toFixed(1) : '—'}`),
    tile('市值', fmt.cap(s.mcap), esc(s.sector)),
    tile('12-1 月動能', fmt.pct(s.mom, 0), `股票池第 ${s.mom_rank ?? '—'} 名`),
    tile('相對 200 日均線', fmt.pct(s.vs_sma200), s.vs_sma200 >= 0 ? '多頭排列' : '跌破均線'),
  ].join('');

  // price: weekly-ish samples over the last year
  const n = s.spark.length, end = new Date(D.meta.price_date);
  const dates = s.spark.map((_, i) => { const d = new Date(end); d.setDate(d.getDate() - Math.round((n - 1 - i) * 7.25)); return d.toISOString().slice(0, 10); });
  lineChart($('#sk-price'), { label: `${s.t} 近一年股價`, dates, height: 240, series: [{ name: s.t, color: 'var(--s1)', values: s.spark }], fmtY: v => v.toFixed(0), fmtTip: v => fmt.price(v) });

  $('#sk-gooaye').innerHTML = (() => {
    const eps = D.gooaye ? D.gooaye.episodes.map(e => ({ e, m: e.mentions.find(x => x.t === s.t) })).filter(x => x.m).slice(0, 6) : [];
    return eps.length
      ? `<ul class="list">${eps.map(({ e, m }) => `<li style="display:block"><span class="num muted">${fmt.md(e.date)}</span>
          <a href="${esc(e.url)}" target="_blank" rel="noopener">EP${e.n} ${esc(e.title)}</a> <span class="muted">提到 ${m.count} 次</span>
          <p class="quote">「${esc(m.quote)}」</p></li>`).join('')}</ul><p class="note">關鍵字比對，不代表看多或看空。</p>`
      : '<p class="note">最近幾十集沒有比對到這檔股票。</p>';
  })();
  ptStrip($('#sk-pt'), s);
  $('#sk-gurus').innerHTML = s.gurus.length
    ? `<ul class="list">${s.gurus.map(g => `<li><strong>${esc(g.person)}</strong><span class="grow muted">${esc(g.fund)}</span>
        <span class="num">${g.action === 'exit' ? '' : `佔組合 ${(g.pct * 100).toFixed(1)}%`}</span>${gact(g.action)}</li>`).join('')}</ul>`
    : '<p class="note">本站追蹤的名家最新一季都沒有申報持有這檔股票。</p>';
  const cols = [
    { k: 'date', label: '日期', html: r => `<span class="num">${r.date.slice(2).replace(/-/g, '/')}</span>` },
    { k: 'firm', label: '券商', html: r => `${esc(r.firm)}${r.top ? ' <span class="badge">頂尖</span>' : ''}` },
    { k: 'grade', label: '評等', html: r => `<span class="${stanceCls(r.stance)}">${esc(r.grade)}</span>` },
    { k: 'pt', label: '目標價', r: 1, html: r => isNum(r.pt) ? fmt.price(r.pt) : NA },
    { k: 'up', label: '相對現價', r: 1, html: r => isNum(r.pt) ? delta(r.pt / s.price - 1, 0) : NA },
  ];
  table($('#sk-views'), cols, s.views, { k: null, dir: 1 }, { rerender() {} });
}

function ptStrip(el, s) {
  const pts = s.views.filter(v => isNum(v.pt));
  if (!pts.length) { el.innerHTML = '<p class="note">過去一年沒有券商公布目標價。</p>'; return; }
  const draw = () => {
    const W = Math.max(el.clientWidth, 260), H = 150, m = { l: 12, r: 12, t: 34, b: 30 };
    const vals = [...pts.map(p => p.pt), s.price];
    let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo) * 0.08 || 1; lo -= pad; hi += pad;
    const x = v => m.l + (v - lo) / (hi - lo) * (W - m.l - m.r), cy = m.t + (H - m.t - m.b) / 2;
    // beeswarm-lite: stack dots that would overlap
    const placed = [];
    const dots = [...pts].sort((a, b) => a.pt - b.pt).map(p => {
      const px = x(p.pt); let row = 0;
      while (placed.some(q => q.row === row && Math.abs(q.px - px) < 11)) row++;
      placed.push({ px, row });
      const py = cy + (row % 2 ? -1 : 1) * Math.ceil(row / 2) * 11;
      return `<circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="5" fill="${p.top ? 'var(--accent)' : 'var(--surface)'}" stroke="${p.top ? 'var(--surface)' : 'var(--ink2)'}" stroke-width="${p.top ? 2 : 1.5}"><title>${esc(p.firm)}：${fmt.price(p.pt)}（${esc(p.grade)}）</title></circle>`;
    });
    const tick = v => `<text x="${x(v)}" y="${H - 8}" text-anchor="middle">${fmt.price(v)}</text>`;
    const mean = s.all.pt, px = x(s.price), anchor = px < 70 ? 'start' : px > W - 70 ? 'end' : 'middle';
    el.innerHTML = `<div class="chart"><svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="${esc(s.t)} 各券商目標價分布">
      <line x1="${m.l}" x2="${W - m.r}" y1="${H - m.b + 6}" y2="${H - m.b + 6}" stroke="var(--axis)"/>
      <line x1="${px}" x2="${px}" y1="${m.t - 8}" y2="${H - m.b + 6}" stroke="var(--ink)" stroke-width="1.5"/>
      <text x="${px}" y="${m.t - 14}" text-anchor="${anchor}" style="fill:var(--ink);font-weight:700">現價 ${fmt.price(s.price)}</text>
      ${dots.join('')}${tick(Math.min(...pts.map(p => p.pt)))}${tick(Math.max(...pts.map(p => p.pt)))}
    </svg></div><p class="note">${pts.length} 家券商平均 ${fmt.price(mean)}（${fmt.pct(s.all.upside, 0)}）${s.top.pt ? `；頂尖券商平均 ${fmt.price(s.top.pt)}（${fmt.pct(s.top.upside, 0)}）` : ''}。完整數字見下表。</p>`;
  };
  draw();
  if (el._ro) el._ro.disconnect();
  let w = el.clientWidth;
  el._ro = new ResizeObserver(() => { if (el.clientWidth !== w && el.clientWidth > 0) { w = el.clientWidth; draw(); } });
  el._ro.observe(el);
}

/* ------------------------------------------------------------------ routing & boot */
const PAGES = { overview: renderOverview, alpha: renderAlpha, analysts: renderAnalysts, gurus: renderGurus, gooaye: renderGooaye, backtest: renderBacktest, stock: renderStock };
function route() {
  const [page, arg] = (location.hash.slice(1) || 'overview').split('/');
  const p = PAGES[page] ? page : 'overview';
  document.querySelectorAll('.page').forEach(s => { s.hidden = s.id !== `p-${p}`; });
  document.querySelectorAll('#nav a').forEach(a => a.getAttribute('href') === `#${p}` ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  PAGES[p](arg);
  window.scrollTo(0, 0);
}

function initUpDown() {
  const btn = $('#updown');
  const apply = v => { document.body.dataset.updown = v; btn.textContent = v === 'tw' ? '漲紅跌綠' : '漲綠跌紅'; };
  let v = 'us';
  try { v = localStorage.getItem('updown') || 'us'; } catch (e) { /* storage unavailable */ }
  apply(v);
  btn.onclick = () => { v = v === 'tw' ? 'us' : 'tw'; apply(v); try { localStorage.setItem('updown', v); } catch (e) { /* ignore */ } };
}

/* One-click refresh: asks GitHub to run the update workflow, waits for it, then reloads.
   The site is static, so this needs the visitor's own GitHub token, kept in this browser only. */
const REPO = 'xpick-ed/stock_analysis', WORKFLOW = 'update.yml';
function initRefresh() {
  const btn = $('#refresh'), dlg = $('#rf-dlg'), input = $('#rf-token'), msg = $('#rf-msg');
  const api = `https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}`;
  const idle = btn.textContent;
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const getToken = () => { try { return localStorage.getItem('gh_token'); } catch (e) { return null; } };
  const setToken = t => { try { t ? localStorage.setItem('gh_token', t) : localStorage.removeItem('gh_token'); } catch (e) { /* ignore */ } };
  const ask = text => { if (text) msg.textContent = text; input.value = ''; dlg.showModal(); };
  const done = text => { btn.disabled = false; btn.textContent = idle; if (text) $('#stamp').textContent = text; };

  async function run(token) {
    const headers = { Authorization: `Bearer ${token}`, Accept: 'application/vnd.github+json' };
    btn.disabled = true; btn.textContent = '啟動中…';
    const started = Date.now() - 15000;   // allow for clock skew between this device and GitHub
    let r;
    try { r = await fetch(`${api}/dispatches`, { method: 'POST', headers, body: JSON.stringify({ ref: 'main' }) }); }
    catch (e) { return done('連不上 GitHub，請檢查網路後再試'); }
    if (r.status !== 204) {
      done();
      if (r.status === 401) setToken(null);
      return ask(r.status === 401 ? '這組權杖無效或已過期，請重新產生一組。'
        : `GitHub 拒絕了這個請求（${r.status}）。請確認權杖只選了 stock_analysis，且 Actions 權限是 Read and write。`);
    }
    btn.textContent = '更新中，約 1 分鐘…';
    for (let i = 0; i < 60; i++) {          // up to ~8 minutes
      await sleep(8000);
      let run;
      try {
        const j = await fetch(`${api}/runs?event=workflow_dispatch&per_page=5`, { headers }).then(x => x.json());
        run = (j.workflow_runs || []).find(w => new Date(w.created_at).getTime() >= started);
      } catch (e) { continue; }
      if (!run || run.status !== 'completed') continue;
      if (run.conclusion !== 'success') return done('更新失敗，請到 GitHub 的 Actions 頁面看原因');
      btn.textContent = '完成，載入新資料…';
      const old = D.meta && D.meta.generated;
      for (let k = 0; k < 15; k++) {        // the new files take a few seconds to reach the web server
        const m = await fetch(`data/meta.json?t=${Date.now()}`, { cache: 'no-store' }).then(x => x.json()).catch(() => null);
        if (m && m.generated !== old) break;
        await sleep(4000);
      }
      return location.reload();
    }
    done('等太久了，請稍後重新整理頁面');
  }

  btn.onclick = () => { const t = getToken(); t ? run(t) : ask(); };
  $('#rf-save').onclick = () => {
    const t = input.value.trim();
    if (!t) { msg.textContent = '請先貼上權杖。'; return; }
    setToken(t); dlg.close(); run(t);
  };
  $('#rf-forget').onclick = () => { setToken(null); msg.textContent = '已清除這個瀏覽器裡的權杖。'; };
}

async function boot() {
  initUpDown();
  initRefresh();
  try {
    const get = f => fetch(`data/${f}.json`, { cache: 'no-cache' }).then(r => { if (!r.ok) throw new Error(`${f}.json ${r.status}`); return r.json(); });
    [D.meta, D.market, D.stocks, D.analysts, D.bt] = await Promise.all(['meta', 'market', 'stocks', 'analysts', 'backtest'].map(get));
  } catch (e) {
    const el = $('#err'); el.hidden = false;
    el.textContent = `讀不到資料檔（${e.message}）。請先執行 ./update.sh 產生資料，並用 ./serve.sh 開啟網站，不要直接點開 index.html。`;
    $('#stamp').textContent = '資料未載入';
    return;
  }
  D.gurus = await fetch('data/gurus.json', { cache: 'no-cache' }).then(r => r.ok ? r.json() : null).catch(() => null);
  D.stocks.forEach(s => { s.gurus = s.gurus || []; });
  D.alpha = await fetch('data/alpha.json', { cache: 'no-cache' }).then(r => r.ok ? r.json() : null).catch(() => null);
  D.gooaye = await fetch('data/gooaye.json', { cache: 'no-cache' }).then(r => r.ok ? r.json() : null).catch(() => null);
  const g = new Date(D.meta.generated);
  $('#stamp').textContent = `股價 ${D.meta.price_date} 收盤・更新於 ${g.toLocaleString('zh-TW', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })}`;
  window.addEventListener('hashchange', route);
  route();
}
boot();
