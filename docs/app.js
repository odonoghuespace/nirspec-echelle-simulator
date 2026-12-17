import { defaults, profiles, filters, slits, limits, simulate, centerDisperser, clamp, wavelengthAt } from './model.js';
import { readFitsHeader, headerSettings } from './fits.js';

const $ = (id) => document.getElementById(id);
const canvas = $('plot'), ctx = canvas.getContext('2d');
const controls = ['era', 'filter', 'slit', 'ech', 'xd'];
const viewButtons = [...document.querySelectorAll('[data-view]')];
const finite = (v) => Number.isFinite(v);
const colors = [[116, 167, 241], [95, 204, 178], [239, 194, 102], [230, 142, 117]];
const palette = (t) => {
  const i = Math.min(2, Math.floor(t * 3)), f = t * 3 - i;
  return `rgb(${colors[i].map((c, j) => Math.round(c + f * (colors[i + 1][j] - c))).join(',')})`;
};

let settings = { ...defaults }, model, width, height, frame, home, bounds;
let highlighted = null, selected = null, drag = null, fitTicket = 0;

function readURL() {
  const q = new URLSearchParams(location.search);
  for (const [key, choices] of [['era', profiles], ['filter', filters], ['slit', slits]]) {
    if (Object.hasOwn(choices, q.get(key))) settings[key] = q.get(key);
  }
  for (const key of Object.keys(limits)) {
    const value = Number(q.get(key));
    if (q.has(key) && value >= limits[key][0] && value <= limits[key][1]) settings[key] = Math.round(value * 100) / 100;
  }
  if (q.get('view') === 'angle') settings.view = 'angle';
}

function syncControls(activeInput = null) {
  for (const key of controls) if (key !== activeInput) $(key).value = settings[key];
  for (const btn of viewButtons) btn.setAttribute('aria-pressed', btn.dataset.view === settings.view);
  const url = new URL(location.href);
  for (const key of Object.keys(settings)) {
    if (settings[key] === defaults[key]) url.searchParams.delete(key);
    else url.searchParams.set(key, settings[key]);
  }
  history.replaceState(null, '', url);
}

function orderColor(order) {
  const shortest = model.orders.at(-1), longest = model.orders[0];
  const mid = (o) => (o.left + o.right) / 2;
  return palette(shortest === longest ? .5 : clamp((mid(order) - mid(shortest)) / (mid(longest) - mid(shortest)), 0, 1));
}

function updateRows() {
  const rows = $('coverage');
  rows.replaceChildren();
  const orders = model.orders.filter((o) => o.coverage);
  $('coverage-caption').textContent = `${orders.length} ${orders.length === 1 ? 'order' : 'orders'}`;
  if (!orders.length) {
    const cell = rows.insertRow().insertCell();
    cell.colSpan = 4;
    cell.textContent = 'No orders on detector';
    return;
  }
  for (const order of orders) {
    const row = rows.insertRow(), title = document.createElement('th'), btn = document.createElement('button');
    const swatch = document.createElement('span');
    title.scope = 'row';
    btn.type = 'button';
    btn.setAttribute('aria-label', `Highlight order ${order.n}`);
    swatch.className = 'swatch';
    btn.append(swatch, String(order.n));
    title.append(btn);
    row.append(title);
    row.dataset.order = order.n;
    row.style.setProperty('--order', orderColor(order));
    for (const wavelength of order.coverage) row.insertCell().textContent = wavelength.toFixed(4);
    const bar = document.createElement('span'), fill = document.createElement('i');
    const [a, b] = model.passband;
    bar.className = 'mini';
    bar.setAttribute('aria-hidden', 'true');
    fill.style.left = `${100 * (order.coverage[0] - a) / (b - a)}%`;
    fill.style.width = `${100 * (order.coverage[1] - order.coverage[0]) / (b - a)}%`;
    bar.append(fill);
    row.insertCell().append(bar);
    btn.onclick = () => { selected = selected === order.n ? null : order.n; highlight(null); };
    row.onpointerenter = () => highlight(order.n);
    row.onpointerleave = () => highlight(null);
  }
}

function highlight(n) {
  highlighted = n;
  for (const row of $('coverage').rows) {
    const order = Number(row.dataset.order);
    row.classList.toggle('highlight', order === (highlighted ?? selected));
    row.querySelector('button')?.setAttribute('aria-pressed', order === selected);
  }
  draw();
}

function resetBounds() {
  bounds = [...home];
  $('cursor').textContent = '\u2014';
  highlight(null);
}

function compute(reset = false) {
  model = simulate(settings);
  const { profile, passband, detector } = model;
  $('detector-info').textContent = `${profile.pixels} \u00d7 ${profile.pixels} px \u00b7 ${profile.spatial}\u2033/px spatial`;
  $('band').textContent = `${passband[0].toFixed(3)}\u2013${passband[1].toFixed(3)} \u00b5m`;
  $('order-count').textContent = model.orders.filter((o) => o.coverage).length;
  $('outline').hidden = settings.view !== 'angle';
  for (const btn of viewButtons) btn.setAttribute('aria-pressed', btn.dataset.view === settings.view);
  home = settings.view === 'detector' ? [0, profile.pixels, 0, profile.pixels] : [...model.bounds];
  if (settings.view === 'angle') {
    for (const [x, y] of detector) {
      home[0] = Math.min(home[0], x - .08); home[1] = Math.max(home[1], x + .08);
      home[2] = Math.min(home[2], y - .08); home[3] = Math.max(home[3], y + .08);
    }
  }
  updateRows();
  if (!model.orders.some((o) => o.n === selected && o.coverage)) selected = null;
  if (reset) resetBounds();
  highlight(null);
}

function resize() {
  const rect = canvas.getBoundingClientRect();
  width = rect.width; height = rect.height;
  const scale = Math.min(3, window.devicePixelRatio || 1);
  canvas.width = Math.max(1, Math.round(width * scale));
  canvas.height = Math.max(1, Math.round(height * scale));
  draw();
}

function toScreen([x, y]) {
  const { left, bottom, w, h } = frame;
  return [left + (x - bounds[0]) / (bounds[1] - bounds[0]) * w, bottom - (y - bounds[2]) / (bounds[3] - bounds[2]) * h];
}

function toData(x, y) {
  const { left, bottom, w, h } = frame;
  return [bounds[0] + (x - left) / w * (bounds[1] - bounds[0]), bounds[2] + (bottom - y) / h * (bounds[3] - bounds[2])];
}

function polygon(c, points) {
  c.beginPath();
  points.forEach((p, i) => c[i ? 'lineTo' : 'moveTo'](...toScreen(p)));
  c.closePath();
}

function ticks(a, b, spacing) {
  const step = (b - a) / Math.max(2, spacing), pow = 10 ** Math.floor(Math.log10(step));
  const rounded = pow * [1, 2, 2.5, 5, 10].find((v) => v >= step / pow);
  const values = [];
  for (let i = Math.ceil(a / rounded - 1e-9); i <= Math.floor(b / rounded + 1e-9); i++) values.push(i * rounded);
  return values;
}

function draw(c = ctx, backing = canvas) {
  if (!bounds || !(width > 0 && height > 0)) return;
  c.setTransform(backing.width / width, 0, 0, backing.height / height, 0, 0);
  c.fillStyle = '#121619'; c.fillRect(0, 0, width, height);
  const detectorView = settings.view === 'detector';
  let w = width - 77, h = height - 66;
  if (detectorView) w = h = Math.min(w, h);
  if (w <= 0 || h <= 0) return;
  const left = 57 + (width - 77 - w) / 2, top = 16 + (height - 66 - h) / 2;
  frame = { left, top, bottom: top + h, w, h };
  c.fillStyle = '#191f23'; c.fillRect(left, top, w, h);
  c.font = '11px system-ui, sans-serif';
  c.textBaseline = 'alphabetic';
  c.lineWidth = 1;
  const tickLabel = (v) => Number(v.toPrecision(6)).toString();
  const xTicks = ticks(bounds[0], bounds[1], w / 58);
  const yTicks = ticks(bounds[2], bounds[3], h / 43);
  // Keep the familiar detector edge labels prominent at full view.
  if (detectorView && bounds.every((v, i) => v === home[i])) {
    for (const values of [xTicks, yTicks]) {
      values.length = 0;
      const divisions = w < 400 ? 4 : 8;
      for (let i = 0; i <= divisions; i++) values.push(i * model.profile.pixels / divisions);
    }
  }
  c.strokeStyle = '#2b373d'; c.fillStyle = '#aab9c2';
  c.textAlign = 'center';
  for (const value of xTicks) {
    const [x] = toScreen([value, 0]);
    c.beginPath(); c.moveTo(x, top); c.lineTo(x, top + h); c.stroke();
    c.fillText(tickLabel(value), x, top + h + 17);
  }
  c.textAlign = 'right';
  for (const value of yTicks) {
    const [, y] = toScreen([0, value]);
    c.beginPath(); c.moveTo(left, y); c.lineTo(left + w, y); c.stroke();
    c.fillText(tickLabel(value), left - 7, y + 4);
  }
  c.save();
  c.beginPath(); c.rect(left, top, w, h); c.clip();
  if (detectorView) {
    const p = model.profile.pixels;
    polygon(c, [[0, 0], [p, 0], [p, p], [0, p]]); c.clip();
  }
  const labels = [];
  for (const order of model.orders) {
    const points = detectorView ? order.visible : order.angle;
    if (!points.length) continue;
    const active = order.n === (highlighted ?? selected), color = orderColor(order);
    polygon(c, points);
    c.fillStyle = color; c.globalAlpha = active ? .86 : .57; c.fill();
    c.globalAlpha = 1; c.strokeStyle = active ? '#fff' : color; c.lineWidth = active ? 2 : .7; c.stroke();
    const [x, y] = toScreen([0, 1].map((k) => points.reduce((sum, p) => sum + p[k], 0) / points.length));
    const xs = points.map((p) => toScreen(p)[0]);
    if (Math.max(...xs) - Math.min(...xs) > 27 && x >= left + 13 && x <= left + w - 13 && y > top + 6 && y < top + h - 6) labels.push({ x, y, n: order.n, active });
  }
  const placed = [];
  c.font = '600 11px system-ui, sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle';
  c.fillStyle = '#fff'; c.strokeStyle = '#172023'; c.lineWidth = 2.5;
  for (const tag of labels.sort((a, b) => Number(b.active) - Number(a.active))) {
    if (placed.some(({ x, y }) => Math.abs(x - tag.x) < 23 && Math.abs(y - tag.y) < 14)) continue;
    c.strokeText(tag.n, tag.x, tag.y); c.fillText(tag.n, tag.x, tag.y);
    placed.push(tag);
  }
  if (!detectorView) {
    polygon(c, model.detector); c.strokeStyle = '#f3cf7c'; c.lineWidth = 1.7; c.stroke();
  }
  c.restore();
  c.strokeStyle = '#65757d'; c.lineWidth = 1; c.strokeRect(left, top, w, h);
  c.font = '12px system-ui, sans-serif'; c.fillStyle = '#e3eaee'; c.textAlign = 'center';
  c.fillText(detectorView ? 'Spectral direction (px)' : 'Echelle angle (\u00b0)', left + w / 2, top + h + 36);
  c.save(); c.translate(left - 43, top + h / 2); c.rotate(-Math.PI / 2);
  c.fillText(detectorView ? 'Cross-dispersion (px)' : 'Cross-disperser angle (\u00b0)', 0, 0); c.restore();
}

function zoom(factor, x, y) {
  const scale = (bounds[1] - bounds[0]) / (home[1] - home[0]);
  const m = clamp(scale * factor, .025, 3) / scale;
  const pivot = frame && x != null ? toData(x, y) : [ (bounds[0] + bounds[1]) / 2, (bounds[2] + bounds[3]) / 2 ];
  bounds = bounds.map((v, i) => pivot[i >> 1] + (v - pivot[i >> 1]) * m);
  draw();
}

function pan(dx, dy) {
  const original = toData(0, 0), next = toData(dx, dy);
  bounds = bounds.map((v, i) => v + original[i >> 1] - next[i >> 1]);
  draw();
}

function inspect(event) {
  const { offsetX: x, offsetY: y } = event;
  if (!frame || x < frame.left || x > frame.left + frame.w || y < frame.top || y > frame.bottom) {
    $('cursor').textContent = '\u2014'; highlight(null); return;
  }
  const [a, b] = toData(x, y), detector = settings.view === 'detector';
  const places = detector ? 1 : 3, suffix = detector ? ' px' : '\u00b0';
  const pos = `${a.toFixed(places)}${suffix}, ${b.toFixed(places)}${suffix}`;
  for (const o of model.orders) {
    if (detector && (!o.coverage || a < 0 || b < 0 || a > model.profile.pixels || b > model.profile.pixels)) continue;
    const wavelength = wavelengthAt(detector ? o.pixel : o.angle, a, b);
    if (wavelength != null) {
      $('cursor').textContent = `Order ${o.n}  \u00b7  ${wavelength.toFixed(5)} \u00b5m  \u00b7  ${pos}`;
      highlight(o.n); return;
    }
  }
  $('cursor').textContent = pos;
  highlight(null);
}

$('settings').onsubmit = (event) => event.preventDefault();
for (const [id, values] of [['filter', filters], ['slit', slits]]) {
  $(id).replaceChildren(...Object.keys(values).map((value) => new Option(value, value)));
}
readURL(); syncControls(); compute(true);
new ResizeObserver(resize).observe(canvas);
for (const key of controls) {
  const input = $(key);
  input.oninput = () => {
    const value = limits[key] ? input.valueAsNumber : input.value;
    if (limits[key] && (!finite(value) || value < limits[key][0] || value > limits[key][1])) return;
    if (value === settings[key]) return;
    settings[key] = value;
    if (key === 'filter' || key === 'era') $('status').textContent = '';
    syncControls(key);
    compute(key === 'era' || (settings.view === 'angle' && ['filter', 'ech', 'xd'].includes(key)));
  };
  if (limits[key]) input.onchange = () => {
    const v = input.valueAsNumber;
    const value = finite(v) ? Math.round(clamp(v, ...limits[key]) * 100) / 100 : settings[key];
    const changed = settings[key] !== value;
    settings[key] = value; syncControls();
    if (changed) compute(settings.view === 'angle');
  };
}
for (const btn of viewButtons) btn.onclick = () => {
  if (settings.view === btn.dataset.view) return;
  settings.view = btn.dataset.view; syncControls(); compute(true);
};
$('center').onclick = () => { settings.xd = centerDisperser(settings.filter); syncControls(); compute(settings.view === 'angle'); };
$('zoom-in').onclick = () => zoom(.7);
$('zoom-out').onclick = () => zoom(1 / .7);
$('reset').onclick = resetBounds;
canvas.addEventListener('wheel', (event) => {
  event.preventDefault(); zoom(Math.exp(clamp(event.deltaY * (event.deltaMode ? .07 : .002), -.5, .5)), event.offsetX, event.offsetY);
}, { passive: false });
canvas.onpointerdown = (event) => {
  if (drag || event.button !== 0) return;
  canvas.setPointerCapture(event.pointerId);
  drag = { id: event.pointerId, x: event.clientX, y: event.clientY };
};
canvas.onpointermove = (event) => {
  if (drag && event.pointerId === drag.id) {
    pan(event.clientX - drag.x, event.clientY - drag.y);
    drag.x = event.clientX; drag.y = event.clientY;
  } else if (!drag) inspect(event);
};
canvas.onpointerup = (event) => { if (drag?.id === event.pointerId) { drag = null; inspect(event); } };
canvas.onlostpointercapture = () => { drag = null; };
canvas.onpointerleave = () => { $('cursor').textContent = '\u2014'; highlight(null); };
canvas.onkeydown = (event) => {
  const actions = { ArrowLeft: () => pan(32, 0), ArrowRight: () => pan(-32, 0),
    ArrowUp: () => pan(0, 32), ArrowDown: () => pan(0, -32), '+': () => zoom(.7), '=': () => zoom(.7),
    '-': () => zoom(1 / .7), Home: resetBounds };
  if (Object.hasOwn(actions, event.key)) { event.preventDefault(); actions[event.key](); }
};
$('save').onclick = () => {
  const output = document.createElement('canvas');
  output.width = Math.round(width * 2); output.height = Math.round(height * 2);
  draw(output.getContext('2d'), output);
  const name = `nirspec-${settings.era}-${settings.filter}-${settings.view}.png`;
  output.toBlob((blob) => {
    if (!blob) return;
    const url = URL.createObjectURL(blob), link = document.createElement('a');
    link.href = url; link.download = name; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
};
$('load').onclick = () => $('fits').click();
$('fits').onchange = async ({ target }) => {
  const file = target.files[0]; target.value = '';
  if (!file) return;
  const ticket = ++fitTicket;
  $('status').textContent = `Reading ${file.name}\u2026`;
  try {
    const header = await readFitsHeader(file);
    if (ticket !== fitTicket) return;
    const { settings: next, missing } = headerSettings(header);
    Object.assign(settings, next); syncControls(); compute(true);
    const warning = missing.length ? ` Set manually: ${missing.join(', ')}.` : '';
    $('status').textContent = `${file.name}${header['DATE-OBS'] ? ` (${header['DATE-OBS']})` : ''}.${warning}`;
  } catch (error) {
    if (ticket === fitTicket) $('status').textContent = `Cannot read ${file.name}: ${error.message}`;
  }
};
