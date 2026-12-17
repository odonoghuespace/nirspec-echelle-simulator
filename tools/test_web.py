"""Compare the static simulator against the Python model and smoke-test the UI."""

import argparse
import gzip
import sys
from pathlib import Path

import numpy as np
from astropy.io import fits
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from nirspec_echelle_simulator import app as desktop


def compare_model(page):
    cases = [
        {'era': era, 'filter': f.name, 'slit': slit, 'ech': angle, 'xd': xd}
        for era in ('pre', 'post')
        for f in desktop.FILTERARR if f.name != 'BLANK'
        for slit, angle, xd in [('0.432x24', 61.2, 33.65), ('0.288x12', 58.92, 34.22), ('42x0.570', 76.31, 37.11)]
    ]
    models = page.evaluate('async (cases) => { const {simulate} = await import("./model.js"); return cases.map(simulate); }', cases)
    corners = ('lleft', 'lright', 'uright', 'uleft')
    for case, browser in zip(cases, models, strict=True):
        profile = desktop.INSTRUMENT_PROFILES[case['era']]
        desktop.activate_instrument_profile(profile)
        py = desktop.setup_echellogram(case['filter'], case['ech'], case['xd'], case['slit'])
        assert browser['profile']['pixels'] == profile.npix
        np.testing.assert_allclose(browser['blaze'], py['blazelam'] * 1000, rtol=0, atol=1e-12)
        np.testing.assert_allclose(browser['passband'], [py['l1'] * 1000, py['l2'] * 1000], rtol=0, atol=1e-12)
        center = py['echphi_center'], py['graphi_center']
        np.testing.assert_allclose(browser['center'], center, atol=1e-12, rtol=0)
        footprint = np.asarray(desktop.calculate_detector_box_angles(*center))
        np.testing.assert_allclose(browser['detector'], np.degrees(footprint) + [0, 25], atol=1e-10, rtol=0)
        assert [o['n'] for o in browser['orders']] == [o['order'] for o in py['orders']], case
        for a, b in zip(browser['orders'], py['orders'], strict=True):
            expected_waves = [b['leftlam_um'], b['rightlam_um']]
            np.testing.assert_allclose([a['left'], a['right']], expected_waves, atol=1e-12, rtol=0)
            expected_pixels = [desktop.angle_to_pixel(*b[k], *center) for k in corners]
            np.testing.assert_allclose(np.asarray(a['pixel'])[:, :2], expected_pixels, atol=1e-7, rtol=0)
            if a['visible']:
                xyz = np.asarray(a['visible'])
                assert (xyz[:, :2] >= -1e-8).all() and (xyz[:, :2] <= profile.npix + 1e-8).all()
                assert b['leftlam_um'] - 1e-10 <= a['coverage'][0] <= a['coverage'][1] <= b['rightlam_um'] + 1e-10
    print(f'Desktop/browser parity: {len(cases)} configurations across both NIRSPEC eras.', flush=True)


def fits_payload():
    hdr = fits.Header()
    for key, value in [('SIMPLE', True), ('BITPIX', -32), ('NAXIS', 2), ('NAXIS1', 1024), ('NAXIS2', 1024),
                       ('DATE-OBS', '2013-04-23'), ('ECHLPOS', 62.25), ('XDISPPOS', 34.35), ('FILTER', 'K'),
                       ('SLITNAME', '0.288x12')]:
        hdr[key] = value
    return hdr.tostring().encode('ascii')


def image_has_orders(page):
    return page.locator('#plot').evaluate('''canvas => {
      const {data} = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height);
      let color = 0;
      for (let i = 0; i < data.length; i += 16) {
        if (Math.max(data[i], data[i+1], data[i+2]) - Math.min(data[i], data[i+1], data[i+2]) > 32) color++;
      }
      return color > 100;
    }''')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    parser.add_argument('--browser')
    parser.add_argument('--out', type=Path, default=Path('test-results'))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    failures = []
    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path=args.browser)
        desktop_page = browser.new_page(viewport={'width': 1440, 'height': 900}, accept_downloads=True)
        mobile = browser.new_page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
        for page in (desktop_page, mobile):
            page.on('pageerror', lambda error: failures.append(str(error)))
            page.goto(args.url)
            page.wait_for_function('document.querySelector("#coverage tr[data-order]") !== null')
            assert image_has_orders(page)
            assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
        compare_model(desktop_page)
        desktop_page.screenshot(path=args.out / 'desktop-detector.png')
        mobile.screenshot(path=args.out / 'mobile-detector.png', full_page=True)

        page = desktop_page
        page.locator('#era').select_option('pre')
        assert '1024' in page.locator('#detector-info').inner_text()
        page.get_by_role('button', name='Angle', exact=True).click()
        assert page.locator('#outline').is_visible() and image_has_orders(page)
        assert 'era=pre' in page.url and 'view=angle' in page.url
        page.screenshot(path=args.out / 'desktop-angle.png')
        def center_readout():
            chart = page.locator('#plot')
            box = chart.bounding_box()
            chart.hover(position={'x': round(box['width'] * .55), 'y': round(box['height'] * .42)})
            result = page.locator('#cursor').inner_text()
            page.get_by_role('button', name='Reset plot view').hover()
            return result

        def state():
            return page.locator('#plot').evaluate('''async el => {
                await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
                return el.toDataURL();
            }''')
        initial_readout = center_readout()
        assert 'Order ' in initial_readout and 'µm' in initial_readout
        image = state()
        page.get_by_role('button', name='Zoom in').click()
        assert image != state()
        page.locator('#plot').focus()
        zoomed = state()
        page.keyboard.press('ArrowRight')
        assert zoomed != state()
        page.get_by_role('button', name='Reset plot view').click()
        assert center_readout() == initial_readout, 'Reset did not restore the original view'
        with page.expect_download() as dl:
            page.get_by_role('button', name='Download plot as PNG').click()
        assert dl.value.suggested_filename == 'nirspec-pre-KL-angle.png'
        dl.value.save_as(args.out / 'export.png')
        assert (args.out / 'export.png').read_bytes()[:8] == b'\x89PNG\r\n\x1a\n'
        for gz in (False, True):
            name = 'sample.fits.gz' if gz else 'sample.fits'
            data = gzip.compress(fits_payload()) if gz else fits_payload()
            page.locator('#era').select_option('post')
            with page.expect_file_chooser() as picker:
                page.get_by_role('button', name='Load FITS').click()
            picker.value.set_files({'name': name, 'mimeType': 'application/octet-stream', 'buffer': data})
            page.wait_for_function('(name) => document.querySelector("#status").textContent.startsWith(name + " (")', arg=name)
            got = {k: page.locator(f'#{k}').input_value() for k in ['era', 'filter', 'slit', 'ech', 'xd']}
            assert got == dict(era='pre', filter='K', slit='0.288x12', ech='62.25', xd='34.35'), got
        page.locator('#fits').set_input_files({'name': 'bad.fits', 'mimeType': 'application/octet-stream', 'buffer': b'a' * 80})
        page.wait_for_function('document.querySelector("#status").textContent.startsWith("Cannot read bad.fits")')
        page.get_by_role('button', name='Center cross-disperser').click()
        page.get_by_role('button', name='Detector', exact=True).click()
        assert image_has_orders(page)
        mobile.get_by_role('button', name='Angle', exact=True).tap()
        assert mobile.locator('#outline').is_visible() and image_has_orders(mobile)
        mobile.screenshot(path=args.out / 'mobile-angle.png', full_page=True)
        assert not failures, failures
    print('Desktop/mobile rendering, controls, FITS and gzip import, zoom, and PNG export passed.')


if __name__ == '__main__':
    main()
