import { filters, slits, limits } from './model.js?v=2';

function valueOf(card) {
  const text = card.slice(10).trimStart();
  if (text.startsWith("'")) return /^'((?:''|[^'])*)'/.exec(text)?.[1].replaceAll("''", "'").trim();
  return text.split('/', 1)[0].trim();
}

export async function readFitsHeader(file) {
  const magic = new Uint8Array(await file.slice(0, 2).arrayBuffer());
  const compressed = magic[0] === 31 && magic[1] === 139;
  const stream = compressed ? file.stream().pipeThrough(new DecompressionStream('gzip')) : file.stream();
  const reader = stream.getReader();
  const decoder = new TextDecoder('ascii');
  const header = {};
  let pending = '', cards = 0;
  try {
    while (cards < 4096) {
      const { value, done } = await reader.read();
      if (done) break;
      const chunk = pending + decoder.decode(value);
      let i = 0;
      for (; i + 80 <= chunk.length && cards < 4096; i += 80, cards++) {
        const card = chunk.slice(i, i + 80), key = card.slice(0, 8).trim();
        if (!cards && (key !== 'SIMPLE' || valueOf(card) !== 'T')) throw Error('Not a standard FITS primary header.');
        if (key === 'END') return header;
        if (/^[A-Z0-9_-]+$/.test(key) && card.slice(8, 10) === '= ') header[key] = valueOf(card);
      }
      pending = chunk.slice(i);
    }
    throw Error('No END card found in the FITS primary header.');
  } finally {
    await reader.cancel().catch(() => {});
  }
}

export function headerSettings(header) {
  const settings = {}, missing = [];
  const size = Math.max(Number(header.NAXIS1) || 0, Number(header.NAXIS2) || 0);
  const date = /^\d{4}-\d{2}-\d{2}/.exec(header['DATE-OBS'])?.[0];
  if (size === 1024 || size === 2048) settings.era = size === 2048 ? 'post' : 'pre';
  else if (date) settings.era = date >= '2018-12-14' ? 'post' : 'pre';
  else missing.push('detector era');
  for (const [key, names] of [['ech', ['ECHLPOS']], ['xd', ['DISPPOS', 'XDISPPOS']]]) {
    const raw = names.map((name) => header[name]).find((v) => v != null && v !== '');
    const n = Number(raw?.replace(/d/i, 'e'));
    if (n >= limits[key][0] && n <= limits[key][1]) settings[key] = Math.round(n * 100) / 100;
    else missing.push(names.join('/'));
  }
  const filter = (header.FILNAME || header.FILTER || '').toUpperCase();
  settings.filter = Object.keys(filters).find((name) => name.toUpperCase() === filter) ||
    Object.keys(filters).find((name) => name.toUpperCase().split('(')[0] === filter);
  settings.slit = Object.keys(slits).find((name) => name.toLowerCase() === (header.SLITNAME || '').toLowerCase());
  for (const key of ['filter', 'slit']) {
    if (!settings[key]) { delete settings[key]; missing.push(key); }
  }
  return { settings, missing };
}
