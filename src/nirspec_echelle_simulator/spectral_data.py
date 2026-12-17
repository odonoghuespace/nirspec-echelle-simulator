"""Imported vacuum wavelengths and the shared Earth-centre Doppler tables."""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from functools import lru_cache
from importlib.resources import files
import csv
import math
import re

import numpy as np


START, END = date(1900, 1, 1), date(2101, 1, 1)
PLANETS = ('Jupiter', 'Saturn', 'Uranus', 'Neptune')


@lru_cache(maxsize=4)
def daily_table(planet):
    if planet not in PLANETS:
        raise ValueError(f'Unknown planet: {planet}')
    table = files(__package__).joinpath('doppler_data', f'{planet.lower()}.f32')
    values = np.frombuffer(table.read_bytes(), dtype='<f4')
    if values.size != (END - START).days + 1:
        raise ValueError('Incomplete ephemeris table.')
    return values


def range_rate(planet, epoch):
    if epoch.tzinfo is None:
        raise ValueError('Epoch must include a time zone.')
    epoch = epoch.astimezone(timezone.utc)
    index = (epoch.date() - START).days
    if not 0 <= index < (END - START).days:
        raise ValueError('Ephemeris covers 1900 through 2100 UTC.')
    fraction = (epoch.hour * 3600 + epoch.minute * 60 + epoch.second + epoch.microsecond / 1e6) / 86400
    a, b = map(float, daily_table(planet)[index:index + 2])
    return a + (b - a) * fraction


def doppler_factor(velocity):
    beta = velocity / 299792.458
    return math.sqrt((1 + beta) / (1 - beta))


def epoch_from_header(header):
    stamp = str(header.get('DATE-OBS', '')).strip()
    if len(stamp) == 10:
        time = re.match(r'\d\d:\d\d(?::\d\d(?:\.\d+)?)?', str(header.get('UTSTART', '')).strip())
        stamp += 'T' + (time[0] if time else '00:00')
    try:
        epoch = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
    except ValueError:
        return None
    epoch = epoch.replace(tzinfo=timezone.utc) if epoch.tzinfo is None else epoch.astimezone(timezone.utc)
    return epoch if START <= epoch.date() < END else None


@dataclass(frozen=True)
class Spectrum:
    wavelength: np.ndarray
    strength: np.ndarray
    sampled: bool
    rest_frame: bool
    name: str

    def in_band(self, lo, hi, factor):
        factor = factor if self.rest_frame else 1.0
        left = self.wavelength.searchsorted(lo / factor)
        right = self.wavelength.searchsorted(hi / factor, side='right')
        return self.wavelength[left:right] * factor, self.strength[left:right]


def load_spectrum(path, unit, sampled, rest_frame):
    units = {'um': 1, 'nm': .001, 'angstrom': .0001}
    headers = {'wavelength', 'wavelengthum', 'wavelengthnm', 'wavelengthangstrom',
               'lambda', 'lambdaum', 'lambdanm', 'lambdaangstrom', 'wl'}
    if path.stat().st_size > 16 * 1024**2:
        raise ValueError('Maximum file size is 16 MiB.')
    rows = []
    seen_header = False
    with path.open(encoding='utf-8-sig', newline='') as stream:
        for line_no, line in enumerate(stream, 1):
            text = line.strip()
            if not text or text.startswith('#'):
                continue
            cols = next(csv.reader([text], skipinitialspace=True)) if ',' in text else (
                next(csv.reader([text], delimiter='\t')) if '\t' in text else text.split())
            if not rows and not seen_header and re.sub(r'[^a-z]', '', cols[0].lower()) in headers:
                seen_header = True
                continue
            try:
                wave = float(cols[0]) * units[unit]
                strength = float(cols[1]) if len(cols) > 1 and cols[1].strip() else (math.nan if sampled else 1)
                if not (math.isfinite(wave) and wave > 0 and math.isfinite(strength)):
                    raise ValueError
            except ValueError:
                raise ValueError(f'Invalid wavelength or signal on row {line_no}.') from None
            rows.append((wave, strength))
            if len(rows) > 250000:
                raise ValueError('Maximum 250,000 data rows.')
    if len(rows) < (2 if sampled else 1):
        raise ValueError('Not enough data rows.')
    rows.sort(key=lambda row: row[0])
    wave, strength = np.asarray(rows).T
    if sampled and wave[0] == wave[-1]:
        raise ValueError('A sampled spectrum needs at least two distinct wavelengths.')
    return Spectrum(wave, strength, sampled, rest_frame, path.name)
