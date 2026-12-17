# NIRSPEC Echelle Simulator

An interactive echelle-format simulator for the Keck NIRSPEC spectrograph.
It supports the pre-upgrade 1024 x 1024 Aladdin III detector and the
post-upgrade 2048 x 2048 H2RG detector.

## Run in your browser

[Open the web simulator](https://odonoghuespace.github.io/nirspec-echelle-simulator/).
No installation or account is needed. **Angle** starts with the full order
pattern for the selected configuration. **Full angle range** opens a 0–90°
overview; **Detector** shows only the projected chip. Drag the yellow footprint
to scan across the fixed order pattern and update the detector coverage. Direct
entry in the Echelle field rebuilds the order pattern at that setting. Drag
elsewhere or use the arrow keys to pan, and
scroll, pinch, or use the zoom buttons to zoom. The **Move detector footprint**
tool also lets you click anywhere in Angle view to reposition it.
Values outside the desktop's angle range are exploratory model output, not
verified hardware settings.

The browser also includes a detector coverage table, shareable settings in the
URL, local FITS/FITS.gz header loading, and PNG export. H3+ (the desktop's 700 K
list), arc lamps and ESO SkyCalc emission peaks are available in both views.
The sky overlay uses the same 0.95–5.0 µm Paranal model at airmass 1.4 as the
desktop app, not a measured Maunakea sky. See the [ESO SkyCalc references](https://www.eso.org/sci/software/pipelines/skytools/skycalc).
`python tools/export_web_lines.py` regenerates the overlay asset from the
desktop package's lists and SkyCalc data.

The site is served from `docs/`. To test locally, run
`python -m http.server 8000 --directory docs` and open `http://localhost:8000`.
To compare the models and exercise the UI, install `playwright` with the Python
package's dependencies, run `python -m playwright install chromium`, then run
`python tools/test_web.py http://localhost:8000`.

## Install from GitHub

```bash
python -m pip install "git+https://github.com/odonoghuespace/nirspec-echelle-simulator.git"
```

If Git is not installed, install directly from GitHub's source archive:

```bash
python -m pip install "https://github.com/odonoghuespace/nirspec-echelle-simulator/archive/refs/heads/main.zip"
```

Launch the application with:

```bash
nirspec-echelle-simulator
```

You can also launch it as a Python module:

```bash
python -m nirspec_echelle_simulator
```

## Install for development

```bash
git clone https://github.com/odonoghuespace/nirspec-echelle-simulator.git
cd nirspec-echelle-simulator
python -m venv .venv
```

On Windows:

```powershell
.venv\Scripts\activate
python -m pip install -e .
nirspec-echelle-simulator
```

On macOS or Linux:

```bash
source .venv/bin/activate
python -m pip install -e .
nirspec-echelle-simulator
```

## Features

- Pre- and post-2018 NIRSPEC detector profiles
- Angle-space and detector-box views
- ECHLPOS and DISPPOS controls
- NIRSPEC filter and slit selection
- H3+ line, arc-line, and ESO SkyCalc overlays
- FITS-header loading and automatic detector-era selection
- Interactive wavelength and order readout
- Plot zoom, pan, and image export

## FITS configuration

Use **File > Load NIRSPEC FITS...** to read the detector dimensions,
observation date, ECHLPOS, DISPPOS, filter, and slit from a NIRSPEC FITS
header. The FITS data are not uploaded or transmitted anywhere.

## Attribution

The simulator is a Python port and extension of NIRSPEC echelle-format
routines originally developed by James Larkin/UCLA and Greg Doppmann/Keck.
Please cite the relevant NIRSPEC instrument documentation when using it in
research.

This repository does not currently declare an open-source licence. Add the
licence agreed by the code owners before making the repository public.
