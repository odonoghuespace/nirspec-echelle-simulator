# NIRSPEC Echelle Simulator

An interactive echelle-format simulator for the Keck NIRSPEC spectrograph.
It supports the pre-upgrade 1024 x 1024 Aladdin III detector and the
post-upgrade 2048 x 2048 H2RG detector.

## Run in your browser

[Open the web simulator](https://odonoghuespace.github.io/nirspec-echelle-simulator/).
No installation or account is needed. The web version has interactive detector
and angle views, a table of on-detector wavelength coverage, shareable settings
in the URL, local FITS and FITS.gz header loading, and PNG export. Spectral-line
overlays (H3+, arc, and SkyCalc) remain in the desktop version.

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
