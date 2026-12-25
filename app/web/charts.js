// Small chart helpers shared by the three pages. All text is added with textContent, never as HTML.
const inr = (v, d) => '\u20B9' + v.toLocaleString('en-IN', {minimumFractionDigits: d, maximumFractionDigits: d});
const fixed = (d, unit = '') => v => v == null ? 'No data' : v.toFixed(d) + unit;
const fmt = {
  int: v => Math.round(v).toLocaleString('en-IN'), inr: v => inr(v, 0), inr2: v => inr(v, 2),
  pct: fixed(2, '%'), pct0: fixed(0, '%'), times: fixed(2, 'x'), dec: fixed(2),
};
const dayText = d => d.toLocaleDateString('en-GB', {day: 'numeric', month: 'short', timeZone: 'UTC'});
const dayLabel = iso => dayText(new Date(iso.slice(0, 10) + 'T00:00:00Z'));
const weekLabel = n => `Week ${n}, from ${dayText(new Date(Date.UTC(2026, 3, 6 + 7 * (n - 1))))}`;

async function get(url) {
  const reply = await fetch(url);
  if (!reply.ok) throw new Error('Could not load the data.');
  return reply.json();
}
const fail = id => error => { console.error(error); document.getElementById(id).textContent = 'Could not load the data. Please reload the page.'; };

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function svg(tag, attrs, parent, text) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const key in attrs) node.setAttribute(key, attrs[key]);
  if (text !== undefined) node.textContent = text;
  if (parent) parent.append(node);
  return node;
}
function tile(label, value, note) {
  const node = el('div', undefined, 'tile');
  node.append(el('span', label), el('b', value));
  if (note) node.append(el('small', note));
  return node;
}
function tableView(head, rows) {
  const box = el('details'), scroll = el('div', undefined, 'scroll'), table = el('table'), top = el('tr');
  head.forEach(h => top.append(el('th', h)));
  table.append(top);
  rows.forEach(r => { const tr = el('tr'); r.forEach(c => tr.append(el('td', c))); table.append(tr); });
  scroll.append(table);
  box.append(el('summary', 'Table'), scroll);
  return box;
}

// Round axis steps: 1, 2 or 5 times a power of 10.
function ticks(low, high) {
  const raw = (high - low || 1) / 4, power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map(m => m * power).find(s => s >= raw), out = [];
  for (let i = Math.floor(low / step); i <= Math.ceil(high / step); i++) out.push(+(i * step).toPrecision(12));
  return out;
}
const axisText = (v, top) => top >= 1e7 ? v / 1e7 + ' Cr' : top >= 1e5 ? v / 1e5 + ' L' : v.toLocaleString('en-IN');

const redraw = new Map();
addEventListener('resize', () => redraw.forEach(draw => draw()));

// Shared frame for the line and column charts: axes, labels and the tooltip.
function frame(target, points, options, extent, drawMarks, tipRows, table) {
  const box = typeof target === 'string' ? document.getElementById(target) : target;
  const area = el('div', undefined, 'chart');
  box.replaceChildren(area);
  if (options.names && options.names.length > 1) {
    const legend = el('div', undefined, 'legend');
    options.names.forEach((n, i) => { const item = el('span'), key = el('i'); key.style.background = `var(--s${i + 1})`; item.append(key, n); legend.append(item); });
    box.prepend(legend);
  }
  if (options.table !== false) box.append(table());
  const draw = () => {
    if (!area.isConnected) return redraw.delete(box);
    const width = area.clientWidth, height = 230, left = 44, right = 12, top = 18, bottom = options.xTitle ? 40 : 24;
    const marks = ticks(...extent), low = marks[0], high = marks[marks.length - 1];
    const y = v => top + (high - v) / (high - low) * (height - top - bottom);
    const slot = (width - left - right) / points.length, x = i => left + slot * (i + .5);
    const root = svg('svg', {viewBox: `0 0 ${width} ${height}`, height, role: 'img', tabindex: 0, 'aria-label': (options.name || options.names.join(' and ')) + '. Use the arrow keys to read values.'});
    marks.forEach(v => {
      svg('line', {x1: left, x2: width - right, y1: y(v), y2: y(v), stroke: v === 0 ? 'var(--axis)' : 'var(--grid)'}, root);
      svg('text', {x: left - 8, y: y(v) + 4, 'text-anchor': 'end'}, root, axisText(v, Math.max(Math.abs(low), high)));
    });
    const longest = Math.max(...points.map(p => String(p.short).length)) * 7 + 10, every = Math.ceil(longest / slot);
    points.forEach((p, i) => { if (i % every === 0) svg('text', {x: x(i), y: height - bottom + 18, 'text-anchor': 'middle'}, root, p.short); });
    if (options.xTitle) svg('text', {x: (left + width - right) / 2, y: height - 3, 'text-anchor': 'middle'}, root, options.xTitle);
    if (options.marker) {
      const at = left + slot * options.marker.index;
      svg('line', {x1: at, x2: at, y1: top, y2: height - bottom, stroke: 'var(--ink-2)', 'stroke-width': 1.5, 'stroke-dasharray': '6 4'}, root);
      svg('text', {x: at + 6, y: top + 2}, root, options.marker.text);
    }
    const cross = svg('line', {y1: top, y2: height - bottom, stroke: 'var(--axis)', visibility: 'hidden'}, root);
    drawMarks(root, x, y, slot);
    const tip = el('div', undefined, 'tip');
    tip.hidden = true;
    let current = -1;
    const show = i => {
      current = i = Math.max(0, Math.min(points.length - 1, i));
      cross.setAttribute('x1', x(i)); cross.setAttribute('x2', x(i)); cross.setAttribute('visibility', 'visible');
      tip.replaceChildren(el('div', points[i].x), ...tipRows(points[i]).map(([color, value, name]) => {
        const row = el('div');
        if (color) { const key = el('i'); key.style.background = color; row.append(key); }
        row.append(el('b', value), ' ', el('span', name));
        return row;
      }));
      tip.hidden = false;
      tip.style.top = '0px';
      tip.style.left = (x(i) > width / 2 ? x(i) - tip.offsetWidth - 10 : x(i) + 10) + 'px';
    };
    const hide = () => { tip.hidden = true; current = -1; cross.setAttribute('visibility', 'hidden'); };
    root.addEventListener('pointermove', e => show(Math.floor((e.clientX - root.getBoundingClientRect().left - left) / slot)));
    root.addEventListener('pointerleave', hide);
    root.addEventListener('blur', hide);
    root.addEventListener('focus', () => root.matches(':focus-visible') && show(0));
    root.addEventListener('keydown', e => {
      const move = {ArrowLeft: -1, ArrowRight: 1}[e.key];
      if (move) { e.preventDefault(); show(current + move); }
    });
    area.replaceChildren(root, tip);
  };
  redraw.set(box, draw);
  draw();
}

// points: [{x, short, y, low, high}]. low and high are optional and draw a shaded range.
function lineChart(target, points, options) {
  points = points.filter(p => p.y != null);
  const band = points.length && points[0].low !== undefined;
  const values = points.flatMap(p => band ? [p.low, p.high] : [p.y]);
  const extent = [Math.min(...values, ...(options.zero || band ? [0] : [])), Math.max(...values)];
  frame(target, points, options, extent, (root, x, y) => {
    const path = key => points.map((p, i) => `${x(i)},${y(p[key])}`);
    if (band) svg('polygon', {points: [...path('high'), ...path('low').reverse()].join(' '), fill: 'var(--s1)', opacity: .12}, root);
    svg('polyline', {points: path('y').join(' '), fill: 'none', stroke: 'var(--s1)', 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round'}, root);
    const last = points.length - 1;
    svg('circle', {cx: x(last), cy: y(points[last].y), r: 5, fill: 'var(--s1)', stroke: 'var(--surface)', 'stroke-width': 2}, root);
  }, p => [['var(--s1)', options.format(p.y), options.name], ...(band ? [[null, `${options.format(p.low)} to ${options.format(p.high)}`, '95% range']] : [])],
  () => tableView(['', options.name, ...(band ? ['95% range'] : [])], points.map(p => [p.x, options.format(p.y), ...(band ? [`${options.format(p.low)} to ${options.format(p.high)}`] : [])])));
}

// points: [{x, short, values: [one number per series]}], stacked from the bottom.
function columns(target, points, options) {
  const total = p => p.values.reduce((a, b) => a + b, 0);
  frame(target, points, options, [0, Math.max(...points.map(total))], (root, x, y, slot) => {
    const width = Math.min(24, Math.max(2, slot - 3));
    points.forEach((p, i) => {
      let base = 0;
      const top = p.values.reduce((found, v, k) => v > 0 ? k : found, -1);
      p.values.forEach((v, k) => {
        if (v <= 0) return;
        const low = y(base) - (base > 0 ? 2 : 0), high = Math.min(y(base + v), low - 1), left = x(i) - width / 2;
        const r = k === top ? Math.min(4, width / 2, low - high) : 0;
        svg('path', {fill: `var(--s${k + 1})`, d: `M${left},${low}V${high + r}Q${left},${high} ${left + r},${high}H${left + width - r}Q${left + width},${high} ${left + width},${high + r}V${low}Z`}, root);
        base += v;
      });
    });
  }, p => p.values.map((v, k) => [`var(--s${k + 1})`, options.format(v), options.names[k]]),
  () => tableView(['', ...options.names], points.map(p => [p.x, ...p.values.map(options.format)])));
}

// rows: [{label, value}]. Every bar shows its value, so no axis is needed.
function bars(target, rows, options) {
  const box = typeof target === 'string' ? document.getElementById(target) : target;
  rows = rows.filter(r => r.value != null);
  if (!options.keepOrder) rows = [...rows].sort((a, b) => b.value - a.value);
  const most = Math.max(...rows.map(r => Math.abs(r.value))) || 1;
  const area = el('div', undefined, 'chart');
  rows.forEach(r => {
    const row = el('div', undefined, 'bar' + (options.highlight && options.highlight !== r.label ? ' muted' : ''));
    const track = el('div'), fill = el('i');
    row.title = `${r.label}: ${options.format(r.value)}`;
    fill.style.width = `calc((100% - 80px) * ${Math.abs(r.value) / most})`;
    track.append(fill, el('b', options.format(r.value)));
    row.append(el('span', r.label), track);
    area.append(row);
  });
  box.replaceChildren(area);
  if (options.table !== false) box.append(tableView(['', options.name], rows.map(r => [r.label, options.format(r.value)])));
}
