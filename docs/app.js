import { defaults, profiles, filters, slits, limits, simulate, centerDisperser, clamp, wavelengthAt, lineAcrossOrder, pointingAtPixel } from './model.js?v=7';
import { readFitsHeader, headerSettings } from './fits.js?v=7';
import { parseSpectrum } from './spectrum.js?v=1';
import { planets, firstDate, lastDate, dayIndex, rangeRate, dopplerFactor } from './doppler.js?v=1';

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
let viewFixed = false, moveDetector = false, lines, lineRequest, overlayByOrder = new Map();
let footprintHovered = false;
let outside = true, custom = null, doppler = 1, dopplerTicket = 0;
const lineKeys = ['h3', 'eso', 'arc'];
const pointers = new Map();
const fullAngles = [0, 90, 0, 90];

function readURL() {
  const q = new URLSearchParams(location.search);
  for (const [key, choices] of [['era', profiles], ['filter', filters], ['slit', slits]]) {
    if (Object.hasOwn(choices, q.get(key))) settings[key] = q.get(key);
  }
  for (const key of Object.keys(limits)) {
    const value = Number(q.get(key));
    if (q.has(key) && value >= limits[key][0] && value <= limits[key][1]) settings[key] = Math.round(value * 100) / 100;
  }
  const pattern = Number(q.get('patternEch'));
  if (pattern >= limits.ech[0] && pattern <= limits.ech[1]) settings.patternEch = pattern;
  const e0 = Number(q.get('refEch')), x0 = Number(q.get('refXd'));
  if (q.has('refEch') && q.has('refXd') && e0 >= limits.ech[0] && e0 <= limits.ech[1] && x0 >= limits.xd[0] && x0 <= limits.xd[1] &&
      Math.abs(e0 - settings.ech) <= 40 && Math.abs(x0 - settings.xd) <= 40) {
    settings.refEch = e0; settings.refXd = x0;
  }
  if (q.get('view') === 'detector') settings.view = 'detector';
  for (const key of lineKeys) settings[key] = q.get(key) === '1';
  if (+q.get('contrast') >= .5 && +q.get('contrast') <= 3) settings.contrast = +q.get('contrast');
  if (Object.hasOwn(planets, q.get('planet'))) $('planet').value = q.get('planet');
  if (finite(dayIndex(q.get('date'), q.get('utc') || '00:00'))) {
    $('utc-date').value = q.get('date');
    $('utc-time').value = q.get('utc') || '00:00';
  }
}

function syncControls(activeInput = null) {
  for (const key of controls) if (key !== activeInput) $(key).value = settings[key];
  for (const key of lineKeys) $(key).checked = settings[key];
  $('contrast').value = settings.contrast;
  $('contrast-value').textContent = settings.contrast.toFixed(1);
  $('sky-contrast').hidden = !settings.eso;
  for (const btn of viewButtons) btn.setAttribute('aria-pressed', btn.dataset.view === settings.view);
  const url = new URL(location.href);
  for (const key of ['patternEch', 'refEch', 'refXd']) url.searchParams.delete(key);
  for (const key of Object.keys(settings)) {
    if (key === 'patternEch' && settings[key] === settings.ech) continue;
    if (settings[key] === defaults[key]) url.searchParams.delete(key);
    else url.searchParams.set(key, settings[key] === true ? '1' : settings[key]);
  }
  const target = $('planet').value;
  for (const [key, value] of [['planet', target], ['date', $('utc-date').value], ['utc', $('utc-time').value]]) {
    if (target && value) url.searchParams.set(key, value); else url.searchParams.delete(key);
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
  viewFixed = false;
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
  $('model-warning').hidden = settings.ech >= 50 && settings.ech <= 80 && settings.xd >= 25 && settings.xd <= 50;
  $('pattern-reference').hidden = settings.patternEch == null || settings.patternEch === settings.ech;
  if (!$('pattern-reference').hidden) $('pattern-reference').textContent = `Order pattern fixed at ${settings.patternEch.toFixed(2)}\u00b0`;
  $('outline').textContent = settings.view === 'angle' ? 'Detector footprint' : 'Detector boundary';
  $('move-detector').hidden = settings.view !== 'angle';
  const fit = settings.view === 'angle' ? 'Full angle range' : 'Fit all projected orders';
  $('full-angles').title = fit;
  $('full-angles').setAttribute('aria-label', fit);
  $('fit-chip').hidden = $('outside-toggle').hidden = settings.view !== 'detector';
  for (const btn of viewButtons) btn.setAttribute('aria-pressed', btn.dataset.view === settings.view);
  home = settings.view === 'detector' ? model.origin.flatMap((v) => [v, v + profile.pixels]) : [...model.bounds];
  if (settings.view === 'angle') {
    for (const [x, y] of [...detector, ...model.orders.flatMap((o) => o.angle)]) {
      home[0] = Math.min(home[0], x - .12); home[1] = Math.max(home[1], x + .12);
      home[2] = Math.min(home[2], y - .12); home[3] = Math.max(home[3], y + .12);
    }
  }
  cacheOverlays();
  updateLineStatus();
  updateRows();
  if (!model.orders.some((o) => o.n === selected && o.coverage)) selected = null;
  if (reset || !viewFixed) resetBounds();
  else highlight(null);
}

async function refreshOverlays() {
  if (!lineKeys.some((key) => settings[key])) { $('line-status').textContent = ''; draw(); return; }
  if (!lines) {
    $('line-status').textContent = 'Loading line lists\u2026';
    try {
      lineRequest ??= fetch('./spectral-lines.json?v=2').then((response) => {
        if (!response.ok) throw Error(`HTTP ${response.status}`);
        return response.json();
      });
      lines = await lineRequest;
    } catch (e) {
      lineRequest = null;
      $('line-status').textContent = `Line lists unavailable (${e.message}).`;
      return;
    }
  }
  updateLineStatus();
  cacheOverlays(); draw();
}

function updateLineStatus() {
  if (lines) $('line-status').textContent = settings.eso && (model.passband[0] < .95 || model.passband[1] > 5)
    ? 'SkyCalc reference covers 0.95\u20135.00 \u00b5m.' : '';
}

function lineSlice(list, min, max) {
  function lowerBound(value) {
    let start = 0, end = list.length;
    while (start < end) {
      const mid = (start + end) >> 1;
      if (list[mid][0] < value) start = mid + 1; else end = mid;
    }
    return start;
  }
  return list.slice(lowerBound(min), lowerBound(max + 1e-10));
}

function cacheOverlays() {
  overlayByOrder.clear();
  const detector = settings.view === 'detector';
  if (!(custom?.shown || (lines && lineKeys.some((key) => settings[key])))) return;
  for (const o of model.orders) {
    if (detector && !(outside ? o.pixel.length : o.coverage)) continue;
    const [min, max] = detector && !outside ? o.coverage : [o.left, o.right];
    const result = {};
    const shifted = (points, factor, title, scale = 1) => lineSlice(points, min / factor, max / factor)
      .map(([w, s]) => [w * factor, s / scale, title, s]);
    if (lines && settings.h3) result.h3 = shifted(lines.h3, doppler, 'H\u2083\u207a');
    if (custom?.shown) result.custom = shifted(custom.points, custom.rest ? doppler : 1, custom.kind === 'spectrum' ? 'Imported spectrum' : 'Imported line', custom.max);
    if (lines && settings.arc) {
      result.arc = Object.entries(lines.arc).flatMap(([name, list]) =>
        list.filter(([w]) => w >= min && w <= max).map(([w, s]) => [w, s, name]));
    }
    if (lines && settings.eso) {
      const sky = lineSlice(lines.eso, min, max);
      const peak = sky.reduce((top, [, s]) => Math.max(top, s), 0);
      if (peak > 0) result.eso = sky.map(([w, s]) => [w, s / peak, 'ESO SkyCalc']);
    }
    overlayByOrder.set(o.n, result);
  }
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

function footprint() {
  if (settings.view === 'angle') return model.detector;
  const [x, y] = model.origin, p = model.profile.pixels;
  return [[x, y], [x + p, y], [x + p, y + p], [x, y + p]];
}

const styles = { h3: '#ffa9ed', arc: '#ffe09b', eso: '#89e4fa', custom: '#bcf88a' };

function strengthOf(key, flux) {
  return key === 'eso' ? flux ** (1 / settings.contrast) : Math.sqrt(Math.abs(flux));
}

function drawOverlay(c, order, detector) {
  const linesOfOrder = overlayByOrder.get(order.n);
  if (!linesOfOrder) return;
  const points = detector ? order.pixel : order.angle;
  for (const key of ['eso', 'custom', 'arc', 'h3']) {
    c.strokeStyle = styles[key];
    let segments = linesOfOrder[key] || [];
    const spectrum = key === 'custom' && custom?.kind === 'spectrum';
    if ((key === 'eso' || spectrum) && segments.length > 1) {
      // At overview zoom, show the brightest line per screen bin rather than
      // painting a solid band. Zoom resolves the individual peaks again.
      const [a, b] = toScreen(points[0]), [x, y] = toScreen(points[1]);
      const pixelsPerUm = Math.hypot(x - a, y - b) / (order.right - order.left);
      const bins = new Map();
      for (const line of segments) {
        const bin = Math.floor((line[0] - order.left) * pixelsPerUm / 1.6);
        if (!bins.has(bin) || Math.abs(bins.get(bin)[1]) < Math.abs(line[1])) bins.set(bin, line);
      }
      segments = bins.values();
    }
    for (const [w, flux] of segments) {
      const strength = strengthOf(key, flux);
      if ((key === 'eso' || spectrum) && strength < .045) continue;
      const p = lineAcrossOrder(points, w).map(toScreen);
      if (p.every(([x]) => x < frame.left) || p.every(([x]) => x > frame.left + frame.w) ||
          p.every(([, y]) => y < frame.top) || p.every(([, y]) => y > frame.bottom)) continue;
      c.globalAlpha = key === 'eso' ? .13 + .67 * strength : .36 + .64 * strength;
      if (spectrum) c.strokeStyle = flux < 0 ? '#a8b7ff' : styles[key];
      c.lineWidth = key === 'eso' ? .65 + .9 * strength : .9 + .8 * strength;
      c.beginPath(); c.moveTo(...p[0]); c.lineTo(...p[1]); c.lineTo(...p[2]); c.stroke();
    }
  }
  c.globalAlpha = 1;
}

function distToSegment(x, y, a, b) {
  const dx = b[0] - a[0], dy = b[1] - a[1];
  const t = clamp(((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy || 1), 0, 1);
  return Math.hypot(a[0] + t * dx - x, a[1] + t * dy - y);
}

function closestLine(order, detector, x, y, wave) {
  const list = overlayByOrder.get(order.n);
  const points = detector ? order.pixel : order.angle;
  if (!list) return '';
  let distance = 5, result = '';
  for (const [key, entries] of Object.entries(list)) {
    // Bound the search with local wavelength scale, then compare actual screen-space distance.
    const w0 = wavelengthAt(points, ...toData(x + 5, y));
    const w1 = wavelengthAt(points, ...toData(x, y + 5));
    const span = Math.abs((w0 ?? wave) - wave) + Math.abs((w1 ?? wave) - wave);
    const candidates = (key === 'eso' || key === 'custom') && span > 0 ? lineSlice(entries, wave - span * 2, wave + span * 2) : entries;
    for (const [w, s, name, value] of candidates) {
      if (key === 'eso' && strengthOf(key, s) < .045) continue;
      const [a, b, c] = lineAcrossOrder(points, w).map(toScreen);
      const d = Math.min(distToSegment(x, y, a, b), distToSegment(x, y, b, c));
      if (d < distance) {
        distance = d;
        const flux = key === 'custom' && custom.kind === 'spectrum' ? ` (flux ${value.toPrecision(4)})` : '';
        result = `${name} ${w.toFixed(5)} \u00b5m${flux}  \u00b7  `;
      }
    }
  }
  return result;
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
  if (detectorView && model.origin.every((v) => v === 0) && bounds.every((v, i) => v === home[i])) {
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
    polygon(c, footprint());
    if (!outside) c.clip();
  }
  const labels = [];
  for (const order of model.orders) {
    const points = detectorView ? (outside ? order.pixel : order.visible) : order.angle;
    if (!points.length) continue;
    const active = order.n === (highlighted ?? selected), color = orderColor(order);
    polygon(c, points);
    c.fillStyle = color; c.globalAlpha = active ? .86 : .57; c.fill();
    c.globalAlpha = 1; c.strokeStyle = active ? '#fff' : color; c.lineWidth = active ? 2 : .7; c.stroke();
    drawOverlay(c, order, detectorView);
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
  if (!detectorView || outside || bounds.some((v, i) => v !== home[i])) {
    polygon(c, footprint());
    const active = c === ctx && (footprintHovered || drag?.box);
    if (active) { c.fillStyle = '#f3cf7c18'; c.fill(); }
    c.strokeStyle = active ? '#ffe5a9' : '#f3cf7c'; c.lineWidth = active ? 2.2 : 1.7; c.stroke();
  }
  c.restore();
  c.strokeStyle = '#65757d'; c.lineWidth = 1; c.strokeRect(left, top, w, h);
  c.font = '12px system-ui, sans-serif'; c.fillStyle = '#e3eaee'; c.textAlign = 'center';
  c.fillText(detectorView ? 'Spectral direction (px)' : 'Echelle angle (\u00b0)', left + w / 2, top + h + 36);
  c.save(); c.translate(left - 43, top + h / 2); c.rotate(-Math.PI / 2);
  c.fillText(detectorView ? 'Cross-dispersion (px)' : 'Cross-disperser angle (\u00b0)', 0, 0); c.restore();
}

function zoom(factor, x, y) {
  const span = bounds[1] - bounds[0];
  const detector = settings.view === 'detector';
  const maxSpan = detector ? Math.max(model.profile.pixels * 6, outside ? projectedBounds()[1] - projectedBounds()[0] : 0) : 130;
  const m = clamp(span * factor, detector ? 8 : .03, maxSpan) / span;
  const pivot = frame && x != null ? toData(x, y) : [ (bounds[0] + bounds[1]) / 2, (bounds[2] + bounds[3]) / 2 ];
  bounds = bounds.map((v, i) => pivot[i >> 1] + (v - pivot[i >> 1]) * m);
  viewFixed = true;
  draw();
}

function projectedBounds() {
  const n = model.profile.pixels;
  const min = [...model.origin], max = min.map((v) => v + n);
  for (const o of model.orders) for (const p of o.pixel) for (let i = 0; i < 2; i++) {
    min[i] = Math.min(min[i], p[i]); max[i] = Math.max(max[i], p[i]);
  }
  const half = Math.max(max[0] - min[0], max[1] - min[1]) * .53;
  return min.flatMap((a, i) => [(a + max[i]) / 2 - half, (a + max[i]) / 2 + half]);
}

function pan(dx, dy) {
  const original = toData(0, 0), next = toData(dx, dy);
  bounds = bounds.map((v, i) => v + original[i >> 1] - next[i >> 1]);
  viewFixed = true;
  draw();
}

function inspect(event) {
  const { offsetX: x, offsetY: y } = event;
  footprintHovered = overFootprint(x, y);
  if (!frame || x < frame.left || x > frame.left + frame.w || y < frame.top || y > frame.bottom) {
    $('cursor').textContent = '\u2014'; highlight(null); return;
  }
  const [a, b] = toData(x, y), detector = settings.view === 'detector';
  const [dx, dy] = model.origin;
  const places = detector ? 1 : 3, suffix = detector ? ' px' : '\u00b0';
  const pos = `${a.toFixed(places)}${suffix}, ${b.toFixed(places)}${suffix}`;
  for (const o of model.orders) {
    if (detector && (outside ? !o.pixel.length : (!o.coverage || a < dx || b < dy || a > dx + model.profile.pixels || b > dy + model.profile.pixels))) continue;
    const wavelength = wavelengthAt(detector ? o.pixel : o.angle, a, b);
    if (wavelength != null) {
      $('cursor').textContent = `${closestLine(o, detector, x, y, wavelength)}Order ${o.n}  \u00b7  ${wavelength.toFixed(5)} \u00b5m  \u00b7  ${pos}`;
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
$('planet').append(...Object.entries(planets).map(([id, name]) => new Option(name, id)));
$('utc-date').min = firstDate; $('utc-date').max = lastDate;
$('utc-date').value = new Date().toISOString().slice(0, 10);
readURL(); syncControls(); compute(true); refreshOverlays(); updateDoppler();
new ResizeObserver(resize).observe(canvas);
for (const key of controls) {
  const input = $(key);
  if (limits[key]) [input.min, input.max] = limits[key];
  input.oninput = () => {
    const value = limits[key] ? input.valueAsNumber : input.value;
    if (limits[key] && (!finite(value) || value < limits[key][0] || value > limits[key][1])) return;
    if (value === settings[key]) return;
    settings[key] = value;
    if (key === 'ech') delete settings.patternEch;
    if (key === 'ech' || key === 'xd') clearPixelReference();
    if (key === 'filter' || key === 'era') $('status').textContent = '';
    syncControls(key);
    compute(key === 'era' && settings.view === 'detector');
  };
  if (limits[key]) input.onchange = () => {
    const v = input.valueAsNumber;
    const value = finite(v) ? Math.round(clamp(v, ...limits[key]) * 100) / 100 : settings[key];
    const changed = settings[key] !== value;
    if (changed) {
      if (key === 'ech') delete settings.patternEch;
      clearPixelReference();
    }
    settings[key] = value; syncControls();
    if (changed) compute();
  };
}
for (const key of lineKeys) $(key).onchange = () => {
  settings[key] = $(key).checked; syncControls(); refreshOverlays();
};
$('contrast').oninput = () => {
  settings.contrast = $('contrast').valueAsNumber;
  $('contrast-value').textContent = settings.contrast.toFixed(1); draw();
};
$('contrast').onchange = () => syncControls();

async function updateDoppler() {
  const target = $('planet').value, date = $('utc-date').value, time = $('utc-time').value;
  const ticket = ++dopplerTicket;
  const output = $('velocity');
  $('doppler-epoch').hidden = !target;
  output.textContent = target ? 'Loading geocentric velocity\u2026' : '';
  if (doppler !== 1) { doppler = 1; cacheOverlays(); draw(); }
  if (!target) return;
  try {
    const v = await rangeRate(target, date, time);
    if (ticket !== dopplerTicket) return;
    doppler = dopplerFactor(v);
    const delta = 3960 * (doppler - 1);
    const sign = (n) => (n >= 0 ? '+' : '') + n.toFixed(3);
    output.textContent = `${sign(v)} km/s \u00b7 ${v < 0 ? 'approaching' : 'receding'}\n${sign(delta)} nm at 3.960 \u00b5m`;
    cacheOverlays(); draw();
  } catch (e) {
    if (ticket === dopplerTicket) output.textContent = e.message;
  }
}

for (const id of ['planet', 'utc-date', 'utc-time']) $(id).onchange = () => { syncControls(); updateDoppler(); };

const spectrumDialog = $('spectrum-dialog');
$('load-spectrum').onclick = () => {
  $('spectrum-file').value = '';
  $('spectrum-status').textContent = custom ? `Loaded: ${custom.name}` : '';
  $('remove-spectrum').hidden = !custom;
  spectrumDialog.showModal();
};
$('cancel-spectrum').onclick = () => spectrumDialog.close();
$('remove-spectrum').onclick = () => {
  custom = null; updateSpectrum(); spectrumDialog.close();
};
$('custom').onchange = () => { if (custom) custom.shown = $('custom').checked; updateSpectrum(); };
$('spectrum-form').onsubmit = async (event) => {
  event.preventDefault();
  const file = $('spectrum-file').files[0];
  if (!file) return;
  const kind = $('spectrum-type').value, unit = $('spectrum-unit').value, rest = $('spectrum-frame').value === 'rest';
  try {
    if (file.size > 16 * 1024 ** 2) throw Error('Maximum file size is 16 MiB.');
    const points = parseSpectrum(await file.text(), unit, kind);
    if (!spectrumDialog.open) return;
    const max = points.reduce((largest, [, strength]) => Math.max(largest, Math.abs(strength)), 0) || 1;
    custom = { points, max, rest, kind, name: file.name, shown: true };
    updateSpectrum(); spectrumDialog.close();
  } catch (e) {
    $('spectrum-status').textContent = e.message;
  }
};

function updateSpectrum() {
  $('custom-toggle').hidden = !custom;
  if (custom) {
    $('custom').checked = custom.shown;
    $('custom-toggle').title = `${custom.name} \u00b7 ${custom.points.length.toLocaleString()} rows \u00b7 ${custom.rest ? 'target rest frame' : 'observer frame'}`;
  }
  cacheOverlays(); draw();
}

function setMoveDetector(state) {
  moveDetector = state;
  $('move-detector').setAttribute('aria-pressed', state);
}

function clearPixelReference() {
  delete settings.refEch;
  delete settings.refXd;
}

function setAngles(ech, xd, sync = true) {
  settings.patternEch ??= settings.ech;
  if (settings.view === 'angle') clearPixelReference();
  for (const [key, value] of [['ech', ech], ['xd', xd]]) {
    const ref = key === 'ech' ? settings.refEch : settings.refXd;
    const [lo, hi] = limits[key];
    settings[key] = Math.round(clamp(value, Math.max(lo, (ref ?? -Infinity) - 40), Math.min(hi, (ref ?? Infinity) + 40)) * 100) / 100;
  }
  if (sync) syncControls();
  else for (const key of ['ech', 'xd']) $(key).value = settings[key];
  viewFixed = true; compute();
}

for (const btn of viewButtons) btn.onclick = () => {
  if (settings.view === btn.dataset.view) return;
  setMoveDetector(false);
  footprintHovered = false;
  settings.view = btn.dataset.view; syncControls(); compute(true);
};
$('center').onclick = () => { clearPixelReference(); settings.xd = centerDisperser(settings.filter); syncControls(); compute(); };
$('full-angles').onclick = () => {
  if (settings.view === 'detector') {
    outside = $('outside').checked = true;
    cacheOverlays();
    bounds = projectedBounds();
  } else bounds = [...fullAngles];
  viewFixed = true; highlight(null);
};
$('fit-chip').onclick = resetBounds;
$('outside').onchange = () => {
  outside = $('outside').checked;
  cacheOverlays();
  highlight(null);
};
$('move-detector').onclick = () => setMoveDetector(!moveDetector);
$('zoom-in').onclick = () => zoom(.7);
$('zoom-out').onclick = () => zoom(1 / .7);
$('reset').onclick = resetBounds;
canvas.addEventListener('wheel', (event) => {
  event.preventDefault();
  if (event.shiftKey || (Math.abs(event.deltaX) > Math.abs(event.deltaY) && !event.ctrlKey)) {
    pan(-(event.deltaX || event.deltaY), event.shiftKey ? 0 : -event.deltaY); return;
  }
  zoom(Math.exp(clamp(event.deltaY * (event.deltaMode ? .07 : .002), -.5, .5)), event.offsetX, event.offsetY);
}, { passive: false });

function gesture() {
  const [a, b] = pointers.values();
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, distance: Math.hypot(a.x - b.x, a.y - b.y) };
}

function insidePlot(x, y) {
  return x >= frame.left && x <= frame.left + frame.w && y >= frame.top && y <= frame.bottom;
}

function overFootprint(x, y) {
  if (!frame || !insidePlot(x, y)) return false;
  const corners = footprint().map(toScreen);
  if (!corners.every((p) => p.every(Number.isFinite))) return false;
  const edges = corners.map((a, i) => [a, corners[(i + 1) % corners.length]]);
  const signs = edges.map(([a, b]) => (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]));
  return signs.every((v) => v >= 0) || signs.every((v) => v <= 0) ||
    edges.some(([a, b]) => distToSegment(x, y, a, b) <= 5);
}

canvas.onpointerdown = (event) => {
  if (event.button !== 0 || pointers.size >= 2 || !frame) return;
  canvas.setPointerCapture(event.pointerId);
  const pos = { x: event.offsetX, y: event.offsetY };
  pointers.set(event.pointerId, pos);
  if (pointers.size === 2) {
    if (drag?.box && drag.moved) syncControls();
    drag = null; footprintHovered = false; return;
  }
  footprintHovered = overFootprint(pos.x, pos.y);
  const place = moveDetector && insidePlot(pos.x, pos.y);
  drag = { start: pos, last: pos, ech: settings.ech, xd: settings.xd,
    box: !event.shiftKey && (place || footprintHovered), place: place && !footprintHovered,
    origin: model.origin, moved: false };
  draw();
};
canvas.onpointermove = (event) => {
  if (!pointers.has(event.pointerId)) { if (!pointers.size) inspect(event); return; }
  const before = pointers.size === 2 ? gesture() : null;
  const pos = { x: event.offsetX, y: event.offsetY };
  pointers.set(event.pointerId, pos);
  if (before) {
    const next = gesture();
    if (before.distance > 0 && next.distance > 0) {
      zoom(before.distance / next.distance, before.x, before.y);
      pan(next.x - before.x, next.y - before.y);
    }
  } else if (drag) {
    if (Math.hypot(pos.x - drag.start.x, pos.y - drag.start.y) > 3) drag.moved = true;
    if (drag.box && drag.moved) {
      const start = toData(drag.start.x, drag.start.y), point = toData(pos.x, pos.y);
      const dx = point[0] - start[0], dy = point[1] - start[1];
      if (settings.view === 'detector') {
        settings.refEch ??= drag.ech; settings.refXd ??= drag.xd;
        const half = model.profile.pixels / 2;
        setAngles(...pointingAtPixel(model, drag.origin[0] + half + dx, drag.origin[1] + half + dy), false);
      } else setAngles(drag.ech + dx, drag.xd + dy, false);
    } else if (!drag.box && drag.moved) pan(pos.x - drag.last.x, pos.y - drag.last.y);
    drag.last = pos;
  }
};
canvas.onpointerup = (event) => {
  if (!pointers.delete(event.pointerId)) return;
  if (drag?.box) {
    if (drag.place && !drag.moved && insidePlot(event.offsetX, event.offsetY)) {
      const [x, y] = toData(event.offsetX, event.offsetY);
      const center = model.center[0] * 180 / Math.PI;
      setAngles(settings.ech + x - center, y);
    }
    else syncControls();
  }
  drag = null;
  if (!pointers.size) inspect(event);
};
canvas.onlostpointercapture = (event) => {
  if (pointers.delete(event.pointerId)) {
    if (drag?.box) syncControls();
    drag = null; footprintHovered = false; draw();
  }
};
canvas.onpointerleave = () => { footprintHovered = false; $('cursor').textContent = '\u2014'; highlight(null); };
canvas.onkeydown = (event) => {
  const actions = { ArrowLeft: () => pan(32, 0), ArrowRight: () => pan(-32, 0),
    ArrowUp: () => pan(0, 32), ArrowDown: () => pan(0, -32), '+': () => zoom(.7), '=': () => zoom(.7),
    '-': () => zoom(1 / .7), Home: resetBounds, Escape: () => setMoveDetector(false) };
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
    const date = header['DATE-OBS']?.slice(0, 10);
    const time = /\d\d:\d\d/.exec(header['DATE-OBS']?.slice(10) || '')?.[0] || /\d\d:\d\d/.exec(header.UTSTART || '')?.[0];
    if (finite(dayIndex(date))) { $('utc-date').value = date; $('utc-time').value = time || '00:00'; }
    if (Object.hasOwn(next, 'ech')) delete settings.patternEch;
    clearPixelReference();
    Object.assign(settings, next); syncControls(); compute(true); updateDoppler();
    const warning = missing.length ? ` Set manually: ${missing.join(', ')}.` : '';
    $('status').textContent = `${file.name}${header['DATE-OBS'] ? ` (${header['DATE-OBS']})` : ''}.${warning}`;
  } catch (error) {
    if (ticket === fitTicket) $('status').textContent = `Cannot read ${file.name}: ${error.message}`;
  }
};
