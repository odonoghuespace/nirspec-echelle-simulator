"""Export the desktop line lists and SkyCalc emission peaks for the web app."""

import ast
import json
from pathlib import Path
import sys

from scipy.signal import find_peaks


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / 'src' / 'nirspec_echelle_simulator'
sys.path.insert(0, str(PACKAGE / 'lib' / 'echelle_simulator_data'))
from data.skycalc_lines import load_skycalc_spectrum


def main():
    parsed = ast.parse((PACKAGE / 'app.py').read_text(encoding='utf-8-sig'))
    names = {'H3P_LINES_700K', 'ARC_LINES'}
    lists = {n.targets[0].id: ast.literal_eval(n.value) for n in parsed.body
             if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in names}
    wave, flux = load_skycalc_spectrum(wl_min=0.95, wl_max=5.5)
    peaks, _ = find_peaks(flux, distance=3, height=0)
    export = {'h3': sorted(lists['H3P_LINES_700K']), 'arc': lists['ARC_LINES'],
              'eso': [[round(float(wave[i]), 8), float(f'{flux[i]:.6g}')] for i in peaks]}
    target = ROOT / 'docs' / 'spectral-lines.json'
    target.write_text(json.dumps(export, separators=(',', ':')) + '\n', encoding='utf-8')
    print(f'{len(peaks)} SkyCalc peaks, {target.stat().st_size:,} bytes')


if __name__ == '__main__':
    main()
