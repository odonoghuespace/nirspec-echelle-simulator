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
    models = page.evaluate('async (cases) => { const {simulate} = await import("./model.js?v=7"); return cases.map(simulate); }', cases)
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
    assert page.evaluate('''async () => {
        const {simulate, defaults, wavelengthAt, lineAcrossOrder, pointingAtPixel} = await import('./model.js?v=7');
        for (const ech of [1, 24, 48, 81, 89]) for (const xd of [0, 20, 54, 89]) {
          const model = simulate({...defaults, ech, xd});
          if (!model.bounds.every(Number.isFinite) || model.orders.some(o => o.n < 1)) return false;
        }
        const order = simulate(defaults).orders.find(o => o.n === 19);
        for (const era of ['pre', 'post']) {
          const base = simulate({...defaults, era});
          const scan = simulate({...defaults, era, ech: defaults.ech + .6, patternEch: defaults.ech});
          if (!base.orders.every((o, i) => JSON.stringify(o.angle) === JSON.stringify(scan.orders[i].angle))) return false;
          const meanX = m => m.detector.reduce((sum, [x]) => sum + x, 0) / 4;
          if (Math.abs(meanX(scan) - meanX(base) - .6) > .001) return false;
          if (JSON.stringify(base.orders.map(o => o.coverage)) === JSON.stringify(scan.orders.map(o => o.coverage))) return false;
          const half = base.profile.pixels / 2;
          const [ech, xd] = pointingAtPixel(base, half + 350, half - 120);
          const moved = simulate({...defaults, era, ech, xd, patternEch: defaults.ech, refEch: defaults.ech, refXd: defaults.xd});
          if (Math.abs(moved.origin[0] - 350) > 1e-7 || Math.abs(moved.origin[1] + 120) > 1e-7) return false;
          if (!base.orders.every((o, i) => JSON.stringify(o.pixel) === JSON.stringify(moved.orders[i].pixel))) return false;
          if (JSON.stringify(base.orders.map(o => o.coverage)) === JSON.stringify(moved.orders.map(o => o.coverage))) return false;
        }
        const lambda = (order.left + order.right) / 2;
        return [order.angle, order.pixel].every(vertices => lineAcrossOrder(vertices, lambda).every(([x, y]) =>
          Math.abs(wavelengthAt(vertices, x, y) - lambda) < 1e-10));
    }''')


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


def check_doppler_and_import(page, out):
    assert page.evaluate('''async () => {
      const {rangeRate, dopplerFactor, dayIndex} = await import('./doppler.js?v=1');
      const reference = {jupiter: 19.286186, saturn: -2.821121, uranus: -11.181133, neptune: -24.814705};
      for (const [planet, expected] of Object.entries(reference)) {
        const a = await rangeRate(planet, '2013-04-23', '00:00');
        const b = await rangeRate(planet, '2013-04-24', '00:00');
        const noon = await rangeRate(planet, '2013-04-23', '12:00');
        if (Math.abs(a - expected) > 1e-6 || noon !== (a + b) / 2) return false;
        if (Math.sign(dopplerFactor(a) - 1) !== Math.sign(a)) return false;
      }
      return !Number.isFinite(dayIndex('2013-02-29')) && Number.isFinite(dayIndex('2024-02-29')) &&
        Number.isFinite(await rangeRate('neptune', '2100-12-31', '23:59'));
    }''')
    chart = page.locator('#plot')

    def raster():
        return chart.evaluate('el => el.toDataURL()')

    page.get_by_role('button', name='Detector', exact=True).click()
    assert page.get_by_role('button', name='Fit full chip').is_visible()
    assert page.locator('#outside').is_checked()
    coverage = page.locator('#coverage').inner_text()
    home = raster()
    page.get_by_role('button', name='Zoom out').click()
    zoomed = raster()
    assert zoomed != home
    chart.focus()
    page.keyboard.press('ArrowLeft')
    assert raster() != zoomed
    page.get_by_role('button', name='Fit all projected orders').click()
    assert image_has_orders(page)
    all_orders = raster()
    page.screenshot(path=out / 'off-chip.png')
    page.locator('#outside').uncheck()
    assert raster() != all_orders and page.locator('#coverage').inner_text() == coverage
    page.locator('#outside').check()
    chart.scroll_into_view_if_needed()
    x, y = chart.evaluate('''async el => {
      const {simulate, defaults} = await import('./model.js?v=7');
      const model = simulate(defaults), n = model.profile.pixels;
      const points = model.orders.flatMap(o => o.pixel);
      const min = [0, 1].map(i => Math.min(0, ...points.map(p => p[i])));
      const max = [0, 1].map(i => Math.max(n, ...points.map(p => p[i])));
      const span = 1.06 * Math.max(max[0] - min[0], max[1] - min[1]);
      const [x, y] = min.map((v, i) => (n / 2 - (v + max[i]) / 2) / span);
      const rect = el.getBoundingClientRect(), size = Math.min(rect.width - 77, rect.height - 66);
      return [rect.left + 57 + (rect.width - 77) / 2 + x * size,
              rect.top + 16 + (rect.height - 66) / 2 - y * size];
    }''')
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 51, y + 22, steps=6)
    page.mouse.up()
    assert chart.evaluate("() => new URLSearchParams(location.search).get('refEch')") == '61.2'
    assert page.locator('#coverage').inner_text() != coverage
    page.screenshot(path=out / 'detector-dragged.png')
    page.locator('#ech').fill('61.2')
    page.locator('#xd').fill('33.65')
    page.get_by_role('button', name='Fit full chip').click()

    page.get_by_role('button', name='Angle', exact=True).click()
    for key in ('h3', 'eso', 'arc'):
        page.locator(f'#{key}').uncheck()
    page.get_by_role('button', name='Load spectrum').click()
    page.locator('#spectrum-unit').select_option('nm')
    page.locator('#spectrum-file').set_input_files({'name': 'invalid.csv', 'mimeType': 'text/csv', 'buffer': b'bad,data'})
    page.get_by_role('button', name='Import', exact=True).click()
    page.wait_for_function('document.querySelector("#spectrum-status").textContent.includes("Invalid")')
    page.locator('#spectrum-file').set_input_files({'name': 'lines.csv', 'mimeType': 'text/csv', 'buffer': b'wavelength_nm,strength\n3953,1\n4014,0.7'})
    page.get_by_role('button', name='Import', exact=True).click()
    page.locator('#custom-toggle').wait_for(state='visible')
    page.locator('#utc-date').evaluate('(el) => {el.value = "2013-04-23"; el.dispatchEvent(new Event("change"));}')
    page.locator('#utc-time').evaluate('(el) => {el.value = "00:00"; el.dispatchEvent(new Event("change"));}')
    off = raster()
    page.locator('#planet').select_option('jupiter')
    page.wait_for_function('document.querySelector("#velocity").textContent.includes("+19.286")')
    assert raster() != off and 'planet=jupiter' in page.url
    page.locator('#planet').select_option('saturn')
    page.wait_for_function('document.querySelector("#velocity").textContent.includes("-2.821")')
    page.get_by_role('button', name='Load spectrum').click()
    page.locator('#spectrum-type').select_option('spectrum')
    page.locator('#spectrum-frame').select_option('observed')
    page.locator('#spectrum-file').set_input_files({'name': 'spectrum.tsv', 'mimeType': 'text/plain',
        'buffer': b'wavelength\tflux\n3951\t-1\n3953\t3\n3955\t-2\n3957\t1\n'})
    page.get_by_role('button', name='Import', exact=True).click()
    page.wait_for_function('document.querySelector("#custom-toggle").title.includes("spectrum.tsv")')
    observed = raster()
    page.locator('#planet').select_option('neptune')
    page.wait_for_function('document.querySelector("#velocity").textContent.includes("-24.815")')
    # Canvas antialiasing can vary slightly between frames; compare actual RGB values.
    assert page.evaluate('''async previous => {
      const current = document.querySelector('#plot'), ctx = current.getContext('2d');
      const other = document.createElement('canvas');
      other.width = current.width; other.height = current.height;
      const image = new Image(); image.src = previous; await image.decode();
      const compare = other.getContext('2d'); compare.drawImage(image, 0, 0);
      const a = ctx.getImageData(0, 0, current.width, current.height).data;
      const b = compare.getImageData(0, 0, other.width, other.height).data;
      return a.length === b.length && !a.some((v, i) => Math.abs(v - b[i]) > 4);
    }''', observed), 'Observer-frame spectrum moved when the selected planet changed'
    page.screenshot(path=out / 'doppler-spectrum.png')
    page.get_by_role('button', name='Load spectrum').click()
    page.get_by_role('button', name='Remove current').click()
    assert not page.locator('#custom-toggle').is_visible()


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
        page = desktop_page
        assert page.locator('#outline').is_visible()
        page.get_by_role('button', name='Detector', exact=True).click()
        desktop_page.screenshot(path=args.out / 'desktop-detector.png')
        mobile.get_by_role('button', name='Detector', exact=True).tap()
        mobile.screenshot(path=args.out / 'mobile-detector.png', full_page=True)

        page.locator('#era').select_option('pre')
        assert '1024' in page.locator('#detector-info').inner_text()
        page.get_by_role('button', name='Angle', exact=True).click()
        assert page.locator('#outline').is_visible() and image_has_orders(page)
        assert 'era=pre' in page.url and 'view=detector' not in page.url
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

        chart = page.locator('#plot')
        box = chart.bounding_box()
        x, y = box['x'] + box['width'] * .20, box['y'] + box['height'] * .45
        assert chart.evaluate('el => getComputedStyle(el).cursor') == 'grab'
        angles = lambda: tuple(float(page.locator(f'#{k}').input_value()) for k in ('ech', 'xd'))
        original_angles = angles()
        page.mouse.move(x, y)
        page.mouse.down()
        assert chart.evaluate('el => getComputedStyle(el).cursor') == 'grabbing'
        page.mouse.move(x + 84, y + 37, steps=5)
        page.mouse.up()
        assert angles() == original_angles
        panned = center_readout()
        assert panned != initial_readout

        page.get_by_role('button', name='Reset plot view').click()
        fx, fy = chart.evaluate('''async el => {
          const { simulate, defaults } = await import('./model.js?v=7');
          const m = simulate({...defaults, era: 'pre'});
          const b = [...m.bounds];
          for (const [x, y] of [...m.detector, ...m.orders.flatMap(o => o.angle)]) {
            b[0] = Math.min(b[0], x - .12); b[1] = Math.max(b[1], x + .12);
            b[2] = Math.min(b[2], y - .12); b[3] = Math.max(b[3], y + .12);
          }
          const [cx, cy] = [0, 1].map(i => m.detector.reduce((s, p) => s + p[i], 0) / 4);
          const {width, height, left, top} = el.getBoundingClientRect();
          return [left + 57 + (cx - b[0]) / (b[1] - b[0]) * (width - 77),
                  top + 16 + (b[3] - cy) / (b[3] - b[2]) * (height - 66)];
        }''')
        page.mouse.click(fx, fy)
        assert angles() == original_angles
        original_coverage = page.locator('#coverage').inner_text()
        page.mouse.move(fx, fy)
        page.mouse.down()
        page.mouse.move(fx + 55, fy, steps=5)
        page.mouse.up()
        assert angles()[0] > original_angles[0] and angles()[1] == original_angles[1]
        assert center_readout() == initial_readout, 'Horizontal footprint drag moved the orders or axes'
        assert page.locator('#coverage').inner_text() != original_coverage
        assert 'patternEch=61.2' in page.url
        assert page.locator('#pattern-reference').is_visible()
        page.screenshot(path=args.out / 'desktop-footprint-shift.png')

        panned = center_readout()
        page.locator('#xd').fill('33.85')
        assert center_readout().split('  ·  ')[-1] == panned.split('  ·  ')[-1]
        page.get_by_role('button', name='Full angle range').click()
        full = center_readout()
        assert full != panned
        page.get_by_role('button', name='Move detector footprint').click()
        x = box['x'] + box['width'] * .5
        page.mouse.click(x, y)
        assert 1 < float(page.locator('#ech').input_value()) < 50
        assert page.locator('#model-warning').is_visible()
        assert center_readout() == full  # moving the footprint does not move the axes
        old_ech = float(page.locator('#ech').input_value())
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 50, y, steps=3)
        page.mouse.up()
        assert float(page.locator('#ech').input_value()) > old_ech
        page.get_by_role('button', name='Move detector footprint').click()
        page.locator('#ech').fill('61.2')
        page.locator('#xd').fill('33.65')
        assert not page.locator('#pattern-reference').is_visible()
        page.get_by_role('button', name='Reset plot view').click()
        before_lines = state()
        with page.expect_response(lambda response: 'spectral-lines.json' in response.url) as data:
            page.locator('#h3').check()
        assert data.value.ok and len(data.value.json()['h3']) == len(desktop.H3P_LINES_700K)
        page.wait_for_function('document.querySelector("#line-status").textContent === ""')
        assert before_lines != state()
        before_sky = state()
        page.locator('#eso').check()
        assert page.locator('#contrast').is_visible() and before_sky != state()
        page.locator('#arc').check()
        settings_url = page.url
        assert all(f'{key}=1' in settings_url for key in ['eso', 'h3', 'arc'])
        page.screenshot(path=args.out / 'desktop-overlays.png')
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
        mobile.goto(settings_url)
        mobile.wait_for_function('document.querySelector("#eso").checked && document.querySelector("#line-status").textContent === ""')
        assert image_has_orders(mobile) and mobile.evaluate('document.documentElement.scrollWidth === innerWidth')
        mobile.screenshot(path=args.out / 'mobile-angle.png', full_page=True)
        mobile_chart = mobile.locator('#plot')
        mobile_chart.scroll_into_view_if_needed()
        bounds = mobile_chart.bounding_box()
        x, y = round(bounds['x'] + bounds['width'] / 2), round(bounds['y'] + bounds['height'] / 2)
        before_pinch = mobile_chart.evaluate('el => el.toDataURL()')
        cdp = mobile.context.new_cdp_session(mobile)
        for kind, spread in [('touchStart', 25), ('touchMove', 65), ('touchEnd', 0)]:
            points = [{'x': x + sign * spread, 'y': y, 'id': i} for i, sign in enumerate((-1, 1))] if spread else []
            cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': points})
        assert mobile_chart.evaluate('el => el.toDataURL()') != before_pinch
        desktop_page.goto(args.url)
        desktop_page.wait_for_function('document.querySelector("#coverage tr[data-order]") !== null')
        check_doppler_and_import(desktop_page, args.out)
        mobile.goto(args.url)
        mobile.locator('#planet').select_option('neptune')
        mobile.wait_for_function('document.querySelector("#velocity").textContent.includes("km/s")')
        assert mobile.evaluate('document.documentElement.scrollWidth === innerWidth')
        mobile.screenshot(path=args.out / 'mobile-doppler.png', full_page=True)
        assert not failures, failures
    print('Desktop/mobile rendering, detector navigation, spectral imports, Doppler, FITS, and PNG export passed.')


if __name__ == '__main__':
    main()
