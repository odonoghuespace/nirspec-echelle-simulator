export const planets = { jupiter: 'Jupiter', saturn: 'Saturn', uranus: 'Uranus', neptune: 'Neptune' };
export const firstDate = '1900-01-01';
export const lastDate = '2100-12-31';
const DAY = 86400000, EPOCH = Date.parse(firstDate), END = Date.parse('2101-01-01');
const tables = new Map();

export function dayIndex(date, time = '00:00') {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) return NaN;
  const t = Date.parse(`${date}T${time}:00Z`);
  if (!Number.isFinite(t) || t < EPOCH || t >= END || new Date(t).toISOString().slice(0, 10) !== date) return NaN;
  return (t - EPOCH) / DAY;
}

export async function rangeRate(planet, date, time) {
  const day = dayIndex(date, time);
  if (!Object.hasOwn(planets, planet) || !Number.isFinite(day)) throw Error('Choose a valid UTC date and time.');
  if (!tables.has(planet)) tables.set(planet, fetch(`./doppler-data/${planet}.f32?v=1`).then(async (r) => {
    if (!r.ok) throw Error(`Ephemeris unavailable (HTTP ${r.status}).`);
    const table = new DataView(await r.arrayBuffer());
    if (table.byteLength !== ((END - EPOCH) / DAY + 1) * 4) throw Error('Incomplete ephemeris table.');
    return table;
  }).catch((error) => { tables.delete(planet); throw error; }));
  const table = await tables.get(planet), i = Math.floor(day);
  const a = table.getFloat32(i * 4, true), b = table.getFloat32((i + 1) * 4, true);
  return a + (b - a) * (day - i);
}

export function dopplerFactor(velocity) {
  const beta = velocity / 299792.458;
  return Math.sqrt((1 + beta) / (1 - beta));
}
