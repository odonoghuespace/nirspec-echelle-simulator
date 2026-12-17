// Optical geometry ported from the desktop setup_echellogram and angle_to_pixel.
const DEG = Math.PI / 180;
const ECH = 2 * Math.cos(5 * DEG) / (23.21 * 1.00396);
const HALF = 25 * DEG;
const XD = 2 * Math.cos(HALF) / (75.465 * 1.00396);
const SIN = Math.sin(5.079 * DEG), COS = Math.cos(5.079 * DEG);
const DIST_X = [486.682, 444.050, 451.472, 494.105];
const DIST_Y = [421.442, 404.167, 405.943, 423.218];
const mean = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;
const AVG_X = mean(DIST_X), AVG_Y = mean(DIST_Y);

export const profiles = {
  pre: { pixels: 1024, pitch: 0.027, spatial: 0.144, spectral: 0.144, name: 'Aladdin III InSb' },
  post: { pixels: 2048, pitch: 0.018, spatial: 0.133, spectral: 0.107, name: 'H2RG' },
};

// Passbands in micrometres, followed by cross-disperser order and display aspect.
export const filters = Object.fromEntries([
  ['NIRSPEC-1', .947, 1.121, 4, .9], ['NIRSPEC-2', 1.089, 1.293, 4, 1.1],
  ['NIRSPEC-3(J)', 1.143, 1.375, 3, 1.1], ['NIRSPEC-4', 1.241, 1.593, 3, 1.1],
  ['NIRSPEC-5(H)', 1.431, 1.808, 3, 1.1], ['NIRSPEC-6', 1.558, 2.315, 2, 1],
  ['NIRSPEC-7', 1.839, 2.630, 2, 1.3], ['CO(2.3)', 2.281, 2.305, 2, 37],
  ['K', 1.996, 2.382, 2, 2.5], ['K-PRIME', 1.95, 2.295, 2, 2.5],
  ['L-PRIME', 3.42, 4.12, 1, 4], ['M-PRIME', 4.57, 4.81, 1, 14],
  ['KL', 2.134, 4.228, 1, .8], ['HeI(1.08)', 1.0776, 1.0884, 4, 20],
  ['PA-BETA(1.28)', 1.2757, 1.2888, 4, 18], ['FeII(1.64)', 1.639, 1.654, 3, 18],
  ['H2(2.12)', 2.110, 2.129, 2, 35], ['M-WIDE', 4.420, 5.530, 1, 3],
].map(([name, ...args]) => [name, args]));

export const slits = Object.fromEntries([
  ['0.144x12', 12, .144], ['0.288x12', 12, .288], ['0.432x12', 12, .432],
  ['0.576x12', 12, .576], ['0.720x12', 12, .720], ['0.288x24', 24, .288],
  ['0.432x24', 24, .432], ['OPEN', 24, .576], ['PINHOLE', 24, .720],
  ['42x0.380', 42, .38], ['42x0.570', 42, .57], ['42x0.760', 42, .76],
].map(([name, ...args]) => [name, args]));

export const defaults = { era: 'post', filter: 'KL', slit: '0.432x24', ech: 61.2, xd: 33.65, view: 'angle', h3: false, eso: false, arc: false, contrast: 1 };
// Exploratory model domain, not the mechanical travel limits of the instrument.
export const limits = { ech: [1, 89], xd: [0, 89] };
export const clamp = (x, lo, hi) => Math.max(lo, Math.min(x, hi));

export function centerDisperser(filter) {
  const [a, b, m] = filters[filter];
  return Math.round((25 + Math.asin((a + (b - a) * 499 / 999) * m / (1000 * XD)) / DEG) * 100) / 100;
}

function corner(pitch, ex, gx, x, y, fx, fy) {
  const de = Math.atan((x * COS - y * SIN) * pitch / fx);
  const dg = Math.atan((x * SIN + y * COS) * pitch / fy);
  return [Math.asin((Math.sin(ex) + Math.sin(ex + de)) / 2),
    Math.asin((Math.sin(gx + HALF) + Math.sin(gx - HALF + dg)) / (2 * Math.cos(HALF)))];
}

function toPixel(profile, ex, gx, x, y) {
  const dx = Math.tan(2 * (x - ex)) * AVG_X / profile.pitch;
  const dy = Math.tan(2 * (y - gx)) * AVG_Y / profile.pitch;
  return [dx * COS + dy * SIN + profile.pixels / 2, -dx * SIN + dy * COS + profile.pixels / 2];
}

const toAngle = ([x, y]) => [x / DEG, (y + HALF) / DEG];
const lerp = (a, b, t) => a.map((x, i) => x + t * (b[i] - x));
const cross = (a, b, p) => (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]);

function clipToDetector(points, size, [x, y]) {
  // Carry the wavelength on each vertex while clipping all four detector edges.
  for (const [axis, bound, sign] of [[0, x, 1], [0, x + size, -1], [1, y, 1], [1, y + size, -1]]) {
    const input = points;
    points = [];
    for (let i = 0; i < input.length; i++) {
      const a = input[(i + input.length - 1) % input.length], b = input[i];
      const insideA = sign * (a[axis] - bound) >= 0, insideB = sign * (b[axis] - bound) >= 0;
      if (insideA !== insideB) points.push(lerp(a, b, (bound - a[axis]) / (b[axis] - a[axis])));
      if (insideB) points.push(b);
    }
  }
  return points.length >= 3 && points.some((p) => Math.abs(cross(points[0], points[1], p)) > 1e-8) ? points : [];
}

export function pointingAtPixel({ profile, pixelCenter, patternCenter, patternEch }, x, y) {
  const u = x - profile.pixels / 2, v = y - profile.pixels / 2;
  const ex = pixelCenter[0] + Math.atan((u * COS - v * SIN) * profile.pitch / AVG_X) / 2;
  const gx = pixelCenter[1] + Math.atan((u * SIN + v * COS) * profile.pitch / AVG_Y) / 2;
  return [patternEch + (ex - patternCenter) / DEG, gx / DEG + 25];
}

export function wavelengthAt(points, x, y) {
  // The order quadrilateral is represented by two triangles, both linear in wavelength.
  const [a, b, c, d] = points, p = [x, y];
  for (const [q, r] of [[b, c], [c, d]]) {
    const area = cross(a, q, r);
    if (Math.abs(area) < 1e-12) continue;
    const s = cross(a, p, r) / area, t = cross(a, q, p) / area;
    if (s >= -1e-9 && t >= -1e-9 && s + t <= 1 + 1e-9) return a[2] + s * (q[2] - a[2]) + t * (r[2] - a[2]);
  }
  return null;
}

export function lineAcrossOrder(points, wavelength) {
  const [a, b, c, d] = points;
  const t = (wavelength - a[2]) / (b[2] - a[2]);
  return [lerp(a, b, t), lerp(a, c, t), lerp(d, c, t)];
}

export function simulate({ era, filter, slit, ech, xd, patternEch = ech, refEch = ech, refXd = xd }) {
  const profile = profiles[era];
  const [lo, hi, m, aspect] = filters[filter];
  const halfSlit = slits[slit][0] / (2 * profile.spatial);
  const blaze = 1000 * ECH * Math.sin(patternEch * DEG);
  const orderOf = (w) => Math.floor(blaze / w + .5);
  const eAngle = (w, n) => Math.asin(w * n / (1000 * ECH));
  const gAngle = (w) => Math.asin(w * m / (1000 * XD));
  let ex0 = Infinity, ex1 = -Infinity;
  for (let i = 0; i < 1000; i++) {
    const w = lo + (hi - lo) * i / 999;
    const order = orderOf(w);
    if (order <= 0) continue;
    const angle = eAngle(w, order);
    if (Number.isFinite(angle)) { ex0 = Math.min(ex0, angle); ex1 = Math.max(ex1, angle); }
  }
  const patternCenter = Number.isFinite(ex0 + ex1) ? (ex0 + ex1) / 2 : patternEch * DEG;
  // Scanning the footprint offsets the detector projection, not the order geometry.
  const ex = patternCenter + (ech - patternEch) * DEG;
  const gx = (xd - 25) * DEG;
  // Detector view can keep its projection anchored while the chip scans across it.
  const pixelCenter = [patternCenter + (refEch - patternEch) * DEG, (refXd - 25) * DEG];
  const origin = toPixel(profile, ...pixelCenter, ex, gx).map((value) => value - profile.pixels / 2);
  const gy0 = gAngle(lo), gy1 = gAngle(hi), gy = (gy0 + gy1) / 2;
  const h = (gy1 - gy0) * .75 * Math.max(1, aspect) / DEG;
  const w = Number.isFinite(ex0 + ex1) ? (ex1 - ex0) * .75 / Math.min(1, aspect) / DEG : 1;
  const half = profile.pixels / 2;
  const detector = [[-half, -half], [half, -half], [half, half], [-half, half]].map(([x, y], i) =>
    toAngle(corner(profile.pitch, ex, gx, x, y, DIST_X[i], DIST_Y[i])));
  const orders = [];
  for (let n = orderOf(hi); n <= orderOf(lo); n++) {
    if (n <= 0) continue;
    const left = Math.max(lo, blaze / (n + .5));
    // At exploratory grazing angles, truncate a band at the real diffraction domain.
    const right = Math.min(hi, blaze / (n - .5), patternEch > 80 ? 1000 * ECH / n : Infinity);
    const el = eAngle(left, n), er = eAngle(right, n), gl = gAngle(left), gr = gAngle(right);
    if (![el, er, gl, gr].every(Number.isFinite) || right <= left) continue;
    const vertices = [[el, gl, -halfSlit, left], [er, gr, -halfSlit, right],
      [er, gr, halfSlit, right], [el, gl, halfSlit, left]].map(([e, g, y, lam]) =>
      [...corner(profile.pitch, e, g, 0, y, 465, 406), lam]);
    const angle = vertices.map(([x, y, lam]) => [...toAngle([x, y]), lam]);
    // The inverse projection is local. Reject the far side of its tangent singularity.
    const projects = vertices.every(([x, y]) => Math.max(Math.abs(x - pixelCenter[0]), Math.abs(y - pixelCenter[1])) < Math.PI / 4);
    const pixel = projects ? vertices.map(([x, y, lam]) => [...toPixel(profile, ...pixelCenter, x, y), lam]) : [];
    const visible = pixel.length ? clipToDetector(pixel, profile.pixels, origin) : [];
    const wave = visible.map((p) => p[2]);
    orders.push({ n, left, right, angle, pixel, visible, coverage: wave.length ? [Math.min(...wave), Math.max(...wave)] : null });
  }
  return { profile, orders, blaze, detector, passband: [lo, hi], center: [ex, gx], origin, pixelCenter, patternCenter, patternEch,
    bounds: [patternCenter / DEG - w, patternCenter / DEG + w, gy / DEG + 25 - h, gy / DEG + 25 + h] };
}
