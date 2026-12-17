"""Export Earth-centre range rates at 00:00 UTC from JPL/NAIF SPICE."""

import argparse
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import spiceypy as spice

START, END = date(1900, 1, 1), date(2101, 1, 1)
PLANETS = {'jupiter': (599, 'jup365.bsp'), 'saturn': (699, 'sat441.bsp'),
           'uranus': (799, 'ura182.bsp'), 'neptune': (899, 'nep097.bsp')}


def radial(target, et):
    states, _ = spice.spkezr(str(target), et, 'J2000', 'CN', 'EARTH')
    states = np.asarray(states)
    return np.sum(states[:, :3] * states[:, 3:], axis=1) / np.linalg.norm(states[:, :3], axis=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--de440', required=True, type=Path)
    parser.add_argument('--leapseconds', required=True, type=Path)
    parser.add_argument('--planet-kernels', required=True, type=Path)
    args = parser.parse_args()
    for kernel in [args.de440, args.leapseconds, *(args.planet_kernels / file for _, file in PLANETS.values())]:
        spice.furnsh(str(kernel.resolve()))
    count = (END - START).days + 1
    dates = [START + timedelta(days=i) for i in range(count)]
    utc = np.asarray(spice.str2et([str(d) + 'T00:00:00' for d in dates]))
    # Compare interpolation with independent evaluations at UTC noon, including leap days.
    indices = np.unique(np.r_[np.arange(0, count - 1, 19), np.flatnonzero([d.month == 2 and d.day == 29 for d in dates])])
    noon = np.asarray(spice.str2et([str(dates[i]) + 'T12:00:00' for i in indices]))
    root = Path(__file__).resolve().parents[1]
    targets = (root / 'docs' / 'doppler-data', root / 'src' / 'nirspec_echelle_simulator' / 'doppler_data')
    for target in targets:
        target.mkdir(exist_ok=True)
    for name, (code, _) in PLANETS.items():
        velocity = radial(code, utc).astype('<f4')
        assert np.isfinite(velocity).all() and np.max(np.abs(velocity)) < 50
        error = float(np.max(np.abs(radial(code, noon) - (velocity[indices] + velocity[indices + 1]) / 2)))
        assert error < .005, (name, error)
        for target in targets:
            velocity.tofile(target / f'{name}.f32')
        print(f'{name}: {count:,} daily samples, UTC noon interpolation max error {1000 * error:.2f} m/s', flush=True)


if __name__ == '__main__':
    main()
