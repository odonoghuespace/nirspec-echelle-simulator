const units = { um: 1, nm: .001, angstrom: .0001 };
const headers = new Set(['wavelength', 'wavelengthum', 'wavelengthnm', 'wavelengthangstrom', 'lambda', 'lambdaum', 'lambdanm', 'lambdaangstrom', 'wl']);

export function parseSpectrum(text, unit, kind) {
  const scale = units[unit];
  if (!scale || !['lines', 'spectrum'].includes(kind)) throw Error('Choose a wavelength unit and data type.');
  const points = [];
  let seenHeader = false;
  for (const [i, raw] of text.replace(/^\ufeff/, '').split(/\r?\n/).entries()) {
    const row = raw.trim();
    if (!row || row.startsWith('#')) continue;
    const columns = row.split(row.includes(',') ? /\s*,\s*/ : row.includes('\t') ? /\s*\t\s*/ : /\s+/, 2)
      .map((value) => value.replace(/^"|"$/g, ''));
    const [wave, flux] = columns;
    if (!points.length && !seenHeader && headers.has(wave.toLowerCase().replace(/[^a-z]/g, ''))) {
      seenHeader = true;
      continue;
    }
    const wavelength = Number(wave) * scale;
    const strength = flux == null || flux === '' ? (kind === 'lines' ? 1 : NaN) : Number(flux);
    if (!(Number.isFinite(wavelength) && wavelength > 0 && Number.isFinite(strength))) {
      throw Error(`Invalid ${kind === 'lines' ? 'wavelength or strength' : 'wavelength or flux'} on row ${i + 1}.`);
    }
    points.push([wavelength, strength]);
    if (points.length > 250000) throw Error('Maximum 250,000 data rows.');
  }
  if (points.length < (kind === 'spectrum' ? 2 : 1)) throw Error('Not enough data rows.');
  points.sort((a, b) => a[0] - b[0]);
  if (kind === 'spectrum' && points.at(-1)[0] === points[0][0]) throw Error('A spectrum needs at least two distinct wavelengths.');
  return points;
}
