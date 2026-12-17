"""Smoke-test desktop overlay controls with the packaged app or a local launcher."""

import argparse
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from astropy.io import fits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--launcher', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.launcher:
        name = 'nirspec_echelle_simulator'
        spec = importlib.util.spec_from_file_location(name, args.launcher)
        app = importlib.util.module_from_spec(spec)
        sys.modules[name] = app
        spec.loader.exec_module(app)
        from _redspec_nirspec import spectral_data as model
    else:
        sys.path.insert(0, str(root / 'src'))
        from nirspec_echelle_simulator import app, spectral_data as model

    for name, expected in [('Jupiter', 19.286186), ('Saturn', -2.821121), ('Uranus', -11.181133), ('Neptune', -24.814705)]:
        epoch = datetime(2013, 4, 23, tzinfo=timezone.utc)
        assert abs(model.range_rate(name, epoch) - expected) < 1e-6
        packaged = root / 'src' / 'nirspec_echelle_simulator' / 'doppler_data' / f'{name.lower()}.f32'
        assert packaged.read_bytes() == (root / 'docs' / 'doppler-data' / packaged.name).read_bytes()

    qt = app.QApplication([])
    w = app.NIRSPECSimulatorGUI()
    w.show()
    w.open_spectral_controls()
    qt.processEvents()
    dialog = w.spectral_controls
    assert dialog.isVisible()
    dialog.units.setCurrentIndex(1)
    with TemporaryDirectory() as directory:
        path = Path(directory) / 'demo.csv'
        path.write_text('wavelength_nm,strength\n3941,1\n3944,0.6\n', encoding='ascii')
        dialog.import_path(path)
        dialog.apply_header({'DATE-OBS': '2013-04-23', 'UTSTART': '09:04:31'})
        assert dialog.date.date().toString('yyyy-MM-dd') == '2013-04-23'
        assert dialog.time.time().toString('HH:mm:ss') == '09:04:31'
        hdu = fits.PrimaryHDU(data=np.zeros((1024, 1024), dtype=np.int16))
        hdu.header.update({'DATE-OBS': '2013-04-23', 'UTSTART': '00:00:00', 'ECHLPOS': 61.2,
                           'DISPPOS': 33.65, 'FILNAME': 'KL', 'SLITNAME': '0.432x24'})
        fits_path = Path(directory) / 'date.fits.gz'
        hdu.writeto(fits_path)
        if hasattr(w, 'apply_fits_configuration'):
            assert not w.apply_fits_configuration(str(fits_path), warn_missing=False)
        else:
            app.QFileDialog.getOpenFileName = staticmethod(lambda *_: (str(fits_path), ''))
            w.load_fits_configuration()
        assert w.era_combo.currentData() == 'pre'
        assert dialog.time.time().hour() == 0
        w.h3p_checkbox.setChecked(True)
        w.arc_checkbox.setChecked(True)

        def wavelengths(kind):
            return sorted(item['wavelength'] for item in w.canvas.all_drawn_lines if item['type'] == kind)

        for view in ('Angle View', 'Box View'):
            w.view_combo.setCurrentText(view)
            dialog.planet.setCurrentText('Off')
            dialog.frame.setCurrentIndex(0)
            rest = wavelengths('custom')
            h3 = wavelengths('H3+')
            refs = sorted(item['wavelength'] for item in w.canvas.all_drawn_lines if item['type'] not in ('custom', 'H3+'))
            assert len(rest) == 2 and h3 and refs
            a, b = w.canvas.axes.get_xlim()
            w.canvas.axes.set_xlim(a + (b - a) * .1, b - (b - a) * .15)
            xlim = w.canvas.axes.get_xlim()
            dialog.planet.setCurrentText('Saturn')
            assert '-2.821 km/s' in dialog.velocity.text()
            assert w.canvas.axes.get_xlim() == xlim
            np.testing.assert_allclose(wavelengths('custom'), np.asarray(rest) * dialog.factor, rtol=0, atol=1e-12)
            assert wavelengths('H3+') != h3
            assert sorted(item['wavelength'] for item in w.canvas.all_drawn_lines if item['type'] not in ('custom', 'H3+')) == refs
            dialog.frame.setCurrentIndex(1)
            assert wavelengths('custom') == rest
        dialog.kind.setCurrentIndex(1)
        dialog.import_path(path)
        assert dialog.spectrum.sampled and wavelengths('custom')
        if args.out:
            args.out.mkdir(exist_ok=True, parents=True)
            w.grab().save(str(args.out / 'simulator.png'))
            dialog.grab().save(str(args.out / 'spectrum-doppler.png'))
        dialog.clear()
        assert not wavelengths('custom')
    dialog.close()
    w.close()
    qt.processEvents()
    print('Desktop FITS timestamps, preset and imported lines, Doppler, zoom, and both plot views passed.')


if __name__ == '__main__':
    main()
