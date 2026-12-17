"""Qt controls and plot overlay shared by both desktop entry points."""

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from matplotlib.collections import LineCollection
from PyQt5.QtCore import QDate, QTime
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
                            QFileDialog, QFormLayout, QLabel, QPushButton, QTimeEdit)

from .spectral_data import END, PLANETS, START, doppler_factor, epoch_from_header, load_spectrum, range_rate


class SpectralControls(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('Spectral overlays and Doppler shift')
        self.setMinimumWidth(390)
        self.spectrum = None
        self.factor = 1.0
        self.status = QLabel('No spectrum loaded')
        self.status.setWordWrap(True)
        layout = QFormLayout(self)
        self.kind = QComboBox()
        self.kind.addItems(['Line list', 'Sampled spectrum'])
        layout.addRow('Data type', self.kind)
        self.units = QComboBox()
        for title, unit in [('Micrometres (\u00b5m)', 'um'), ('Nanometres (nm)', 'nm'), ('Angstrom (\u00c5)', 'angstrom')]:
            self.units.addItem(title, unit)
        layout.addRow('Vacuum wavelength', self.units)
        self.frame = QComboBox()
        self.frame.addItems(['Target rest frame', 'Observed / no shift'])
        layout.addRow('Wavelength frame', self.frame)
        load = QPushButton('Load spectrum...')
        load.setToolTip('CSV, TSV, or whitespace: wavelength, then optional line strength or required flux.')
        load.clicked.connect(self.browse)
        self.remove = QPushButton('Remove')
        self.remove.clicked.connect(self.clear)
        layout.addRow(load, self.remove)
        self.show_import = QCheckBox('Show imported overlay')
        self.show_import.setChecked(True)
        self.show_import.toggled.connect(self.redraw)
        layout.addRow(self.show_import)
        layout.addRow(self.status)

        self.planet = QComboBox()
        self.planet.addItems(['Off', *PLANETS])
        self.date = QDateEdit(QDate.currentDate())
        self.date.setDisplayFormat('yyyy-MM-dd')
        self.date.setCalendarPopup(True)
        self.date.setDateRange(QDate(START.year, 1, 1), QDate(END.year - 1, 12, 31))
        self.time = QTimeEdit(QTime(0, 0))
        self.time.setDisplayFormat('HH:mm:ss')
        now = datetime.now(timezone.utc)
        self.date.setDate(QDate(now.year, now.month, now.day))
        layout.addRow('Doppler target', self.planet)
        layout.addRow('UTC date', self.date)
        layout.addRow('UTC time', self.time)
        self.velocity = QLabel()
        self.velocity.setWordWrap(True)
        self.velocity.setToolTip('Earth-centre range rate from daily JPL ephemerides. Positive means receding. '
                                 'No observatory or planetary rotation correction.')
        layout.addRow(self.velocity)
        for signal in (self.planet.currentIndexChanged, self.date.dateChanged, self.time.timeChanged):
            signal.connect(self.update_doppler)
        self.frame.currentIndexChanged.connect(self.change_frame)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.close)
        layout.addRow(buttons)
        self.sync_import()
        self.update_doppler(redraw=False)

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Import spectral overlay', '', 'Text spectra (*.csv *.tsv *.txt *.dat);;All files (*)')
        if path:
            try:
                self.import_path(Path(path))
            except (ValueError, OSError) as error:
                self.status.setText(f'Could not import: {error}')

    def import_path(self, path):
        self.spectrum = load_spectrum(path, self.units.currentData(), self.kind.currentIndex() == 1,
                                      self.frame.currentIndex() == 0)
        self.show_import.setChecked(True)
        self.sync_import()
        self.redraw()

    def sync_import(self):
        self.remove.setEnabled(self.spectrum is not None)
        self.show_import.setEnabled(self.spectrum is not None)
        if self.spectrum:
            frame = 'rest frame' if self.spectrum.rest_frame else 'observed frame'
            self.status.setText(f'{self.spectrum.name} | {self.spectrum.wavelength.size:,} rows | {frame}')
        else:
            self.status.setText('No spectrum loaded')

    def change_frame(self, index):
        if self.spectrum:
            from dataclasses import replace
            self.spectrum = replace(self.spectrum, rest_frame=index == 0)
            self.sync_import()
            self.redraw()

    def clear(self):
        self.spectrum = None
        self.sync_import()
        self.redraw()

    def apply_header(self, header):
        epoch = epoch_from_header(header)
        if epoch:
            for widget in (self.date, self.time):
                widget.blockSignals(True)
            try:
                self.date.setDate(QDate(epoch.year, epoch.month, epoch.day))
                self.time.setTime(QTime(epoch.hour, epoch.minute, epoch.second))
            finally:
                for widget in (self.date, self.time):
                    widget.blockSignals(False)
            self.update_doppler(redraw=False)

    def update_doppler(self, *_args, redraw=True):
        planet = self.planet.currentText()
        self.factor = 1.0
        enabled = planet != 'Off'
        self.date.setEnabled(enabled)
        self.time.setEnabled(enabled)
        self.velocity.setText('Doppler shift off')
        if enabled:
            date, time = self.date.date(), self.time.time()
            epoch = datetime(date.year(), date.month(), date.day(), time.hour(), time.minute(), time.second(), tzinfo=timezone.utc)
            try:
                value = range_rate(planet, epoch)
                self.factor = doppler_factor(value)
                self.velocity.setText(f'{value:+.3f} km/s | {3960 * (self.factor - 1):+.3f} nm at 3.960 \u00b5m')
            except (ValueError, OSError) as error:
                self.velocity.setText(str(error))
        if redraw:
            self.redraw()

    def redraw(self, *_args):
        window = self.parentWidget()
        canvas = window.canvas
        canvas.target_doppler = self.factor
        canvas.imported_spectrum = self.spectrum if self.show_import.isChecked() else None
        if window.config is None:
            return
        xlim, ylim = canvas.axes.get_xlim(), canvas.axes.get_ylim()
        if canvas.is_angle_space:
            canvas.plot_angle_space(window.config)
        else:
            canvas.plot_pixel_space(window.config)
        canvas.axes.set_xlim(xlim)
        canvas.axes.set_ylim(ylim)
        canvas.draw_idle()


def draw_imported_spectrum(canvas, orders, projection):
    spectrum = canvas.imported_spectrum
    if spectrum is None:
        return
    segments, colors = [], []
    max_strength = max(np.max(np.abs(spectrum.strength)), 1e-30)
    for order in orders:
        lo, hi = order['leftlam_um'], order['rightlam_um']
        if hi <= lo:
            continue
        wave, strength = spectrum.in_band(lo, hi, canvas.target_doppler)
        if not wave.size:
            continue
        if spectrum.sampled and wave.size > 600:
            bins = np.array_split(np.arange(wave.size), 600)
            indices = [b[np.argmax(np.abs(strength[b]))] for b in bins]
            wave, strength = wave[indices], strength[indices]
        a, b, c, d = (np.asarray(projection(order[k])) for k in ('lleft', 'lright', 'uright', 'uleft'))
        for lam, intensity in zip(wave, strength):
            u = (lam - lo) / (hi - lo)
            lower, upper = a + u * (b - a), d + u * (c - d)
            start, end = lower + .1 * (upper - lower), lower + .9 * (upper - lower)
            alpha = .23 + .77 * np.sqrt(abs(intensity) / max_strength)
            colors.append((.68, .76, 1.0, alpha) if spectrum.sampled and intensity < 0 else (.72, .96, .50, alpha))
            segments.append([start, end])
            canvas.all_drawn_lines.append(dict(x=(start[0] + end[0]) / 2, x_start=start[0], x_end=end[0],
                                               y_start=start[1], y_end=end[1], wavelength=lam,
                                               species='Imported spectrum' if spectrum.sampled else 'Imported line', type='custom'))
    if segments:
        canvas.axes.add_collection(LineCollection(segments, colors=colors, linewidths=1.05, zorder=11))
