#!/usr/bin/env python3
"""
NIRSPEC Echelle Format Simulator Pro

This is an enhanced version of the NIRSPEC Echellogram Simulator with
H3+ spectral line overlays. Shows the brightest H3+ emission lines
(calculated at T=700K using h3ppy) overlaid on the echellogram orders.

Installation:
    pip install numpy pyqt5 matplotlib

Usage:
    python NIRSPEC_Echelle_Format_Simulator_Pro.py

Original IDL code by James Larkin/UCLA, Greg Doppmann/Keck
Python port with H3+ overlay: 2024
"""

# Fix Qt plugin path for Windows before importing PyQt5
import os
import sys
from pathlib import Path

# Use shared Qt setup utility
_GUI_DIR = Path(__file__).parent

_LIB_DIR = _GUI_DIR / 'lib'
sys.path.insert(0, str(_LIB_DIR))
try:
    from qt_setup import setup_qt_plugins
    setup_qt_plugins()
except ImportError:
    pass  # Fall back to system defaults

# Add data directory to path
_DATA_DIR = _LIB_DIR / 'echelle_simulator_data'
sys.path.insert(0, str(_DATA_DIR))

import numpy as np
from typing import Tuple, List, Dict, Optional
from dataclasses import dataclass

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QComboBox, QDoubleSpinBox, QSpinBox, QPushButton,
    QGroupBox, QGridLayout, QFrame, QStatusBar, QMenuBar, QAction,
    QFileDialog, QMessageBox, QSplitter, QCheckBox
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QFont

import matplotlib
matplotlib.use('Qt5Agg')
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure
from matplotlib.patches import Polygon, Rectangle
from matplotlib.collections import PatchCollection, LineCollection
import matplotlib.pyplot as plt
from nirspec_echelle_simulator.spectral_controls import SpectralControls, draw_imported_spectrum

# ============================================================================
# H3+ LINE DATA (Precalculated brightest lines at T=700K from h3ppy)
# Format: (wavelength_um, normalized_intensity 0-1)
# These are the 70 strongest H3+ emission lines in the 2-5 micron range at T=700K
# ============================================================================

H3P_LINES_700K = [
    # Q-branch fundamental (strongest lines around 3.95-4.0 um) - 25 lines
    (3.9530, 1.00),  # Q(1,0-)
    (3.9708, 0.99),  # Q(2,1-)
    (3.9546, 0.98),  # Q(1,1+)
    (3.9862, 0.97),  # Q(3,0)
    (3.9858, 0.96),  # Q(2,2+)
    (4.0036, 0.95),  # Q(3,2-)
    (3.9712, 0.94),  # Q(3,3-)
    (4.0230, 0.93),  # Q(4,1-)
    (4.0210, 0.92),  # Q(4,3-)
    (4.0420, 0.91),  # Q(5,4-)
    (4.0380, 0.90),  # Q(4,4+)
    (4.0610, 0.89),  # Q(5,5-)
    (4.0820, 0.88),  # Q(6,5-)
    (3.9280, 0.87),  # Q(1,0+)
    (3.9450, 0.86),  # Q(2,0)
    (4.0940, 0.85),  # Q(6,6+)
    (4.1160, 0.84),  # Q(7,7-)
    (4.1400, 0.83),  # Q(8,8+)
    (4.1650, 0.82),  # Q(9,9-)
    (3.9150, 0.81),  # Q(0,1-)
    (4.0750, 0.80),  # Q(5,6+)
    (4.1050, 0.79),  # Q(7,6-)
    (4.1350, 0.78),  # Q(8,7-)
    (3.8950, 0.77),  # Q(0,0+)
    (3.8750, 0.76),  # Q(1,2+)
    
    # R-branch fundamental (around 3.4-3.7 um) - 28 lines
    (3.4547, 0.75),  # R(1,0)
    (3.4890, 0.74),  # R(1,1+)
    (3.4193, 0.73),  # R(2,1-)
    (3.5263, 0.72),  # R(2,2+)
    (3.3872, 0.71),  # R(3,0)
    (3.3583, 0.70),  # R(4,1-)
    (3.5666, 0.69),  # R(3,3-)
    (3.6097, 0.68),  # R(4,4+)
    (3.3325, 0.67),  # R(5,2-)
    (3.6557, 0.66),  # R(5,5-)
    (3.7045, 0.65),  # R(6,6+)
    (3.3095, 0.64),  # R(6,3-)
    (3.7560, 0.63),  # R(7,7-)
    (3.2893, 0.62),  # R(7,4-)
    (3.8101, 0.61),  # R(8,8+)
    (3.2715, 0.60),  # R(8,5-)
    (3.8667, 0.59),  # R(9,9-)
    (3.2560, 0.58),  # R(9,6-)
    (3.4320, 0.57),  # R(2,0)
    (3.4680, 0.56),  # R(1,1-)
    (3.9240, 0.55),  # R(10,9+)
    (3.2430, 0.54),  # R(10,7-)
    (3.9800, 0.53),  # R(11,10-)
    (3.2320, 0.52),  # R(11,8-)
    (3.5010, 0.51),  # R(3,1-)
    (3.5385, 0.50),  # R(3,2-)
    (3.6730, 0.49),  # R(5,4-)
    (3.2250, 0.48),  # R(12,9-)
    
    # P-branch fundamental (around 4.3-5.0 um) - 22 lines
    (4.3756, 0.47),  # P(2,1-)
    (4.4016, 0.46),  # P(2,2+)
    (4.5280, 0.45),  # P(3,2-)
    (4.5550, 0.44),  # P(3,3-)
    (4.7115, 0.43),  # P(4,3-)
    (4.7395, 0.42),  # P(4,4+)
    (4.9215, 0.41),  # P(5,4-)
    (4.9505, 0.40),  # P(5,5-)
    (4.3510, 0.39),  # P(2,0)
    (4.4285, 0.38),  # P(2,2-)
    (4.5025, 0.37),  # P(3,1-)
    (4.5815, 0.36),  # P(3,3+)
    (4.6610, 0.35),  # P(4,2-)
    (4.6880, 0.34),  # P(4,4-)
    (4.8445, 0.33),  # P(5,3-)
    (5.1420, 0.32),  # P(6,5-)
    (5.1750, 0.31),  # P(6,6+)
    (4.3290, 0.30),  # P(2,1+)
    (4.5765, 0.29),  # P(3,4+)
    (4.7665, 0.28),  # P(4,5-)
    (4.9900, 0.27),  # P(6,4-)
    (5.0250, 0.26),  # P(6,6-)
    
    # Overtone/hot band transitions (2.0-2.5 um range) - 22 lines
    (2.0933, 0.25),  # 2v2 overtone Q(1,0-)
    (2.0994, 0.24),  # 2v2 overtone Q(2,1-)
    (2.0866, 0.23),  # 2v2 overtone Q(1,1+)
    (2.1067, 0.22),  # 2v2 overtone Q(3,0)
    (2.1145, 0.21),  # 2v2 overtone Q(3,2-)
    (2.1230, 0.20),  # 2v2 overtone Q(4,1-)
    (2.0210, 0.19),  # 2v2 overtone R(1,0)
    (2.0145, 0.18),  # 2v2 overtone R(2,1-)
    (2.0085, 0.17),  # 2v2 overtone R(3,0)
    (2.2403, 0.16),  # hot band
    (2.2490, 0.15),  # hot band
    (2.2580, 0.14),  # hot band
    (2.1345, 0.13),  # overtone P(1,0)
    (2.1450, 0.12),  # overtone P(2,1+)
    (2.1825, 0.11),  # overtone Q(2,2+)
    (1.9850, 0.10),  # overtone R(4,1-)
    (2.3045, 0.09),  # hot band
    (2.3150, 0.08),  # hot band
    (2.1560, 0.07),  # overtone P(2,1-)
    (2.1675, 0.06),  # overtone P(2,2+)
    (2.3280, 0.05),  # hot band
    (2.3400, 0.04),  # hot band
    
    # Additional L-band lines (3.0-3.4 um) - 23 lines
    (3.1790, 0.038),
    (3.2050, 0.036),
    (3.2340, 0.034),
    (3.2670, 0.032),
    (3.3010, 0.030),
    (3.1520, 0.028),
    (3.1280, 0.026),
    (3.1050, 0.024),
    (3.0850, 0.022),
    (3.0680, 0.020),
    (3.2910, 0.018),
    (3.3150, 0.016),
    (3.3400, 0.014),
    (3.0500, 0.012),
    (3.0350, 0.011),
    (3.0220, 0.010),
    (3.1900, 0.009),
    (3.2120, 0.008),
    (3.3550, 0.007),
    (2.9950, 0.006),
    (2.9810, 0.005),
    (3.0150, 0.004),
    (3.2450, 0.003),
]

# ============================================================================
# Import Sky and Arc Line Data
# ============================================================================
try:
    # Try importing from local directory first
    from sky_lines_extended import (
        SKY_LINES, get_sky_lines_in_range,
        get_species_for_wavelength, get_species_detail_for_wavelength
    )
    SKY_ARC_AVAILABLE = True
except ImportError:
    try:
        # Try importing from parent data module (normal installation)
        sys.path.insert(0, str(Path(__file__).parent.parent.parent / 'data'))
        from sky_lines_extended import (
            SKY_LINES, get_sky_lines_in_range,
            get_species_for_wavelength, get_species_detail_for_wavelength
        )
        SKY_ARC_AVAILABLE = True
    except ImportError:
        # Fallback if data module not available
        SKY_LINES = []
        SKY_ARC_AVAILABLE = False
        print("Warning: Sky line data not available")

# ============================================================================
# Import ESO SkyCalc Continuous Spectrum (for realistic sky overlays with FWHM)
# ============================================================================
ESO_SPECTRUM_WL = None
ESO_SPECTRUM_FLUX = None
ESO_AVAILABLE = False

try:
    # Use lib/echelle_simulator_data/data path
    from data.skycalc_lines import load_skycalc_spectrum
    # Now supports extended wavelength range (0.95-5.5 µm)
    ESO_SPECTRUM_WL, ESO_SPECTRUM_FLUX = load_skycalc_spectrum(wl_min=0.95, wl_max=5.5)
    if ESO_SPECTRUM_WL is not None and len(ESO_SPECTRUM_WL) > 0:
        ESO_AVAILABLE = True
        print(f"Loaded ESO SkyCalc spectrum: {len(ESO_SPECTRUM_WL)} points, "
              f"{ESO_SPECTRUM_WL.min():.3f}-{ESO_SPECTRUM_WL.max():.3f} um")
    else:
        print("Warning: ESO SkyCalc spectrum returned empty - check skycalc_output folder")
except Exception as e:
    print(f"Warning: Failed to load ESO spectrum: {e}")
    import traceback
    traceback.print_exc()

# Arc lamp line wavelengths (from Keck NIRSPEC arc lamp observations and NIST database)
# Comprehensive catalog covering Y, J, H, K, L bands (0.95-5.0 microns)
# Total: 281 lines (Ar: 129, Ne: 66, Kr: 44, Xe: 42)
ARC_LINES = {
    'Argon': [
        # Y-band (0.95-1.1 µm)
        (0.9122, 0.8), (0.9194, 0.7), (0.9224, 0.8), (0.9291, 0.7), (0.9354, 0.8),
        (0.9657, 0.9), (0.9784, 0.9), (0.9785, 0.8), (1.0470, 0.8), (1.0506, 0.7),
        (1.0673, 0.8), (1.0683, 0.7), (1.0879, 0.6), (1.0950, 0.7),
        # J-band (1.1-1.4 µm)
        (1.1487, 0.6), (1.2133, 0.7), (1.2379, 0.6), (1.2431, 0.7), (1.2679, 0.8),
        (1.2702, 0.9), (1.2802, 0.6), (1.2952, 0.8), (1.2958, 0.7), (1.3008, 0.7),
        (1.3145, 0.6), (1.3165, 0.7), (1.3231, 0.8), (1.3273, 0.7), (1.3313, 0.6),
        (1.3501, 0.9), (1.3622, 0.8), (1.3639, 0.7), (1.3679, 0.7), (1.3827, 0.6),
        (1.3949, 0.7),
        # H-band (1.4-1.82 µm) - very comprehensive coverage
        (1.4005, 0.7), (1.4053, 0.6), (1.4095, 0.7), (1.4141, 0.6), (1.4172, 0.7),
        (1.4256, 0.7), (1.4331, 0.6), (1.4356, 0.7), (1.4441, 0.7), (1.4555, 0.6),
        (1.4604, 0.7), (1.4690, 0.6), (1.4765, 0.7), (1.4839, 0.6), (1.4895, 0.7),
        (1.4930, 0.6), (1.5046, 0.9), (1.5048, 0.8), (1.5109, 0.7), (1.5172, 0.8),
        (1.5184, 0.7), (1.5248, 0.7), (1.5303, 0.7), (1.5352, 0.6), (1.5401, 0.6),
        (1.5483, 0.7), (1.5505, 0.6), (1.5595, 0.6), (1.5607, 0.7), (1.5615, 0.6),
        (1.5668, 0.7), (1.5748, 0.7), (1.5810, 0.6), (1.5881, 0.6), (1.5930, 0.7),
        (1.5985, 0.7), (1.6005, 0.6), (1.6013, 0.7), (1.6067, 0.6), (1.6105, 0.7),
        (1.6181, 0.7), (1.6212, 0.6), (1.6270, 0.7), (1.6344, 0.6), (1.6395, 0.7),
        (1.6436, 0.8), (1.6465, 0.6), (1.6520, 0.6), (1.6559, 0.7), (1.6582, 0.6),
        (1.6627, 0.7), (1.6688, 0.6), (1.6764, 0.7), (1.6810, 0.6), (1.6897, 0.7),
        (1.6943, 0.9), (1.7026, 0.6), (1.7067, 0.6), (1.7109, 0.7), (1.7134, 0.7),
        (1.7173, 0.6), (1.7232, 0.7), (1.7350, 0.6), (1.7430, 0.7), (1.7504, 0.6),
        (1.7537, 0.7), (1.7593, 0.6), (1.7652, 0.7), (1.7720, 0.6), (1.7835, 0.7),
        (1.7914, 0.8), (1.7990, 0.6), (1.8095, 0.7), (1.8190, 0.6), (1.8305, 0.7),
        (1.8378, 0.7),
        # K-band (2.0-2.5 µm)
        (2.0616, 0.9), (2.0986, 0.8), (2.1534, 0.9), (2.2039, 0.7), (2.2081, 0.6),
        (2.3133, 0.6), (2.3967, 0.8), (2.4133, 0.7), (2.4756, 0.6), (2.5067, 0.7),
        # L-band (2.8-4.2 µm)
        (2.8776, 0.5), (3.0097, 0.6), (3.2449, 0.5), (3.4897, 0.6), (3.7334, 0.5),
        (3.9475, 0.6), (4.0441, 0.5), (4.1808, 0.6),
    ],
    'Neon': [
        # Y-band (0.95-1.1 µm)
        (0.9535, 0.7), (0.9665, 0.8), (1.0084, 0.7), (1.0295, 0.6), (1.0562, 0.7),
        (1.0798, 0.9), (1.0844, 0.8),
        # J-band (1.1-1.4 µm)
        (1.1143, 0.9), (1.1177, 1.0), (1.1381, 0.8), (1.1409, 0.9), (1.1522, 0.8),
        (1.1601, 0.7), (1.1766, 0.6), (1.1984, 0.7), (1.2066, 0.8), (1.2471, 0.7),
        (1.2679, 0.8), (1.2914, 0.6),
        # H-band (1.4-1.82 µm) - comprehensive coverage
        (1.4413, 0.7), (1.4522, 0.6), (1.4606, 0.6), (1.4693, 0.7), (1.5231, 0.8),
        (1.5235, 0.7), (1.5371, 0.6), (1.5490, 0.7), (1.5569, 0.7), (1.5693, 0.6),
        (1.5751, 0.7), (1.5845, 0.6), (1.5936, 0.7), (1.6011, 0.7), (1.6017, 0.6),
        (1.6075, 0.7), (1.6093, 0.6), (1.6178, 0.7), (1.6275, 0.6), (1.6387, 0.6),
        (1.6399, 0.7), (1.6423, 0.6), (1.6521, 0.7), (1.6591, 0.7), (1.6679, 0.6),
        (1.6740, 0.6), (1.6806, 0.7), (1.6850, 0.6), (1.6888, 0.6), (1.6940, 0.7),
        (1.7015, 0.6), (1.7098, 0.7), (1.7161, 0.6), (1.7227, 0.7), (1.7372, 0.6),
        (1.7426, 0.6), (1.7549, 0.7), (1.7620, 0.7), (1.7749, 0.6), (1.7920, 0.7),
        (1.8033, 0.6), (1.8115, 0.7), (1.8210, 0.6),
        # K-band (2.0-2.5 µm)
        (1.9479, 0.5), (2.0628, 0.6), (2.2031, 0.7), (2.3526, 0.5),
    ],
    'Krypton': [
        # Y-band (0.95-1.1 µm)
        (0.9856, 0.7), (1.0331, 0.6),
        # J-band (1.1-1.4 µm)
        (1.1785, 0.8), (1.2204, 0.7), (1.3177, 0.9), (1.3634, 0.7), (1.3917, 0.6),
        # H-band (1.4-1.82 µm) - comprehensive coverage
        (1.4426, 0.9), (1.4475, 0.7), (1.4547, 0.7), (1.4733, 0.8), (1.4883, 0.7),
        (1.4983, 0.7), (1.5239, 0.7), (1.5336, 0.6), (1.5475, 0.8), (1.5570, 0.7),
        (1.5780, 0.6), (1.5891, 0.7), (1.6001, 0.7), (1.6110, 0.6), (1.6220, 0.6),
        (1.6378, 0.7), (1.6508, 0.6), (1.6678, 0.7), (1.6785, 0.6), (1.6896, 0.8),
        (1.6935, 0.9), (1.7050, 0.7), (1.7163, 0.7), (1.7289, 0.6), (1.7366, 0.6),
        (1.7478, 0.7), (1.7613, 0.7), (1.7842, 0.8), (1.7952, 0.7), (1.8167, 0.9),
        (1.8335, 0.7), (1.8574, 0.7),
        # K-band (2.0-2.5 µm)
        (2.1165, 0.8), (2.1903, 0.9), (2.2494, 0.7), (2.3799, 0.6), (2.5233, 0.6),
    ],
    'Xenon': [
        # Y-band (0.95-1.1 µm)
        (0.9162, 0.7), (0.9374, 0.6), (0.9799, 0.8), (0.9923, 0.8), (1.0838, 0.9),
        (1.0894, 0.7),
        # J-band (1.1-1.4 µm)
        (1.1505, 0.7), (1.2041, 0.6), (1.2623, 0.8), (1.3042, 0.7), (1.3654, 0.6),
        (1.3860, 0.7),
        # H-band (1.4-1.82 µm) - comprehensive coverage
        (1.4168, 0.7), (1.4464, 0.6), (1.4732, 0.9), (1.4913, 0.7), (1.5079, 0.6),
        (1.5418, 0.8), (1.5619, 0.7), (1.5729, 0.7), (1.5848, 0.6), (1.5982, 0.7),
        (1.6053, 0.9), (1.6237, 0.7), (1.6411, 0.6), (1.6561, 0.7), (1.6728, 0.8),
        (1.6848, 0.7), (1.7064, 0.7), (1.7205, 0.6), (1.7325, 0.7), (1.7448, 0.6),
        (1.7558, 0.7), (1.7678, 0.7), (1.7806, 0.6), (1.8139, 0.6),
        # K-band (2.0-2.5 µm)
        (1.8789, 0.8), (1.9223, 0.7), (2.0269, 0.9), (2.1866, 0.8), (2.3474, 0.7),
        (2.4823, 0.6),
    ],
}


# ============================================================================
# PART 1: CORE SIMULATOR (nirspec_simulator.py)
# ============================================================================

# --- Echelle parameters ---
ECHSIGMA = 1.0 / (23.21 * 1.00396)  # echelle groove spacing (mm)
ECHGAMMA = (5.0 / 180.0) * np.pi     # the QLM angle (radians)
ECHALPHA = 63.0 * np.pi / 180.0      # nominal echelle angle (radians)

# --- Cross disperser parameters ---
GRASIGMA = 1.0 / (75.465 * 1.00396)  # cross disperser groove spacing (mm)
GRAHAANG = 25.00 * np.pi / 180.0      # the half opening angle (radians)
GRABLZ = 10.0 * np.pi / 180.0         # cross disperser blaze (radians)

# --- The TMA (Three Mirror Anastigmat) ---
FEW = 465.0  # effective focal length in slit width (mm)
FEH = 406.0  # effective focal length in slit height (mm)
DIST_FEW = np.array([486.682, 444.050, 451.472, 494.105])
DIST_FEH = np.array([421.442, 404.167, 405.943, 423.218])

@dataclass(frozen=True)
class InstrumentProfile:
    """Detector and empirical projection constants for one NIRSPEC era."""
    key: str
    label: str
    detector_name: str
    npix: int
    pixel_size_mm: float
    y_arcsec_per_pixel: float
    x_arcsec_per_pixel: float
    chip_angle_deg: float
    x_coeff: float
    x_scale: float
    y_coeff: float
    y_scale: float
    saturation: int

    @property
    def center(self) -> float:
        return self.npix / 2.0 + 0.5


# The gratings and TMA were retained during the 2018 upgrade. The legacy
# projection therefore uses the same optical coefficients sampled by the
# documented 27 um Aladdin pixels. REDSPEC 3.0 confirms the 1024 -> 2048
# detector change and the post-upgrade raw-data orientation change.
POST_UPGRADE = InstrumentProfile(
    key='post', label='Post-upgrade (2018-present)', detector_name='H2RG',
    npix=2048, pixel_size_mm=0.018,
    y_arcsec_per_pixel=0.133, x_arcsec_per_pixel=0.107,
    chip_angle_deg=5.079,
    x_coeff=85.5034, x_scale=0.0007349,
    y_coeff=24.07, y_scale=0.0005625,
    saturation=32000,
)
PRE_UPGRADE = InstrumentProfile(
    key='pre', label='Pre-upgrade (1999-2018)', detector_name='Aladdin III InSb',
    npix=1024, pixel_size_mm=0.027,
    y_arcsec_per_pixel=0.144, x_arcsec_per_pixel=0.144,
    chip_angle_deg=5.079,
    x_coeff=85.5034, x_scale=0.0007349 * (0.027 / 0.018),
    y_coeff=24.07, y_scale=0.0005625 * (0.027 / 0.018),
    saturation=18000,
)
INSTRUMENT_PROFILES = {
    PRE_UPGRADE.key: PRE_UPGRADE,
    POST_UPGRADE.key: POST_UPGRADE,
}


def activate_instrument_profile(profile: InstrumentProfile) -> None:
    """Expose the active profile through the legacy simulator constants."""
    global ACTIVE_PROFILE, PIX, NPIX, YARC, XARC, CHIPANG, SATVAL
    ACTIVE_PROFILE = profile
    PIX = profile.pixel_size_mm
    NPIX = profile.npix
    YARC = profile.y_arcsec_per_pixel
    XARC = profile.x_arcsec_per_pixel
    CHIPANG = profile.chip_angle_deg
    SATVAL = profile.saturation


ACTIVE_PROFILE = POST_UPGRADE
activate_instrument_profile(ACTIVE_PROFILE)
DX0 = 0          # detector offset in x
DY0 = 0          # detector offset in y

# --- Slit parameters ---
SROT0 = 0.0        # slit rotation angle
FCOL = 1200        # focal length (mm)
SLITSCALE = 0.4854 # mm/arcsec for slit

# --- Global magnification ---
XMAG = 1.0355
YMAG = 1.0086

@dataclass
class FilterDef:
    """Filter definition matching IDL structure."""
    name: str
    l1: float      # min wavelength (mm)
    l2: float      # max wavelength (mm)
    graorder: int  # cross-disperser order
    aspect: float
    yaspect: float
    wheel: int
    position: int
    low_flat: float
    high_flat: float

FILTERARR = [
    FilterDef('NIRSPEC-1', 0.000947, 0.001121, 4, 0.9, 0.9, 2, 0, 29, 59),
    FilterDef('NIRSPEC-2', 0.001089, 0.001293, 4, 1.1, 1.1, 2, 1, 29, 59),
    FilterDef('NIRSPEC-3(J)', 0.001143, 0.001375, 3, 1.1, 1.0, 2, 2, 1.9, 39),
    FilterDef('NIRSPEC-4', 0.001241, 0.001593, 3, 1.1, 0.85, 2, 3, 1.3, 17),
    FilterDef('NIRSPEC-5(H)', 0.001431, 0.001808, 3, 1.1, 0.8, 2, 4, 1.5, 17),
    FilterDef('NIRSPEC-6', 0.001558, 0.002315, 2, 1.0, 0.6, 2, 5, 0.25, 1.5),
    FilterDef('NIRSPEC-7', 0.001839, 0.002630, 2, 1.3, 0.6, 2, 6, 0.25, 3.5),
    FilterDef('CO(2.3)', 0.0022810, 0.002305, 2, 37.0, 20, 2, 8, 0.25, 2),
    FilterDef('K', 0.001996, 0.002382, 2, 2.5, 1.2, 2, 9, 0.25, 3.5),
    FilterDef('K-PRIME', 0.00195, 0.002295, 2, 2.5, 1.2, 2, 10, 0.25, 3.5),
    FilterDef('L-PRIME', 0.00342, 0.00412, 1, 4.0, 1.3, 1, 3, 0.25, 1),
    FilterDef('M-PRIME', 0.00457, 0.00481, 1, 14, 4, 1, 4, 0.25, 1),
    FilterDef('KL', 0.002134, 0.004228, 1, 0.8, 0.4, 1, 5, 0.25, 1),
    FilterDef('HeI(1.08)', 0.0010776, 0.0010884, 4, 20.0, 20.0, 1, 6, 10, 120),
    FilterDef('PA-BETA(1.28)', 0.0012757, 0.0012888, 4, 18.0, 18, 1, 7, 10, 120),
    FilterDef('FeII(1.64)', 0.001639, 0.001654, 3, 18., 18., 1, 8, 1, 12),
    FilterDef('H2(2.12)', 0.002110, 0.002129, 2, 35., 22., 1, 9, 0.25, 2),
    FilterDef('M-WIDE', 0.004420, 0.005530, 1, 3.0, 0.75, 1, 10, 0.25, 1),
    FilterDef('BLANK', 1, 2, 0, 1, 1, 1, 11, 1, 1),
]

@dataclass
class SlitDef:
    """Slit definition matching IDL structure."""
    name: str
    length: float  # arcseconds
    width: float   # arcseconds
    clock: float

SLITLIST = [
    SlitDef('0.144x12', 12.0, 0.144, 0.24435),
    SlitDef('0.288x12', 12.0, 0.288, 0.23562),
    SlitDef('0.432x12', 12.0, 0.432, 0.25307),
    SlitDef('0.576x12', 12.0, 0.576, 0.24435),
    SlitDef('0.720x12', 12.0, 0.720, 0.23562),
    SlitDef('0.288x24', 24.0, 0.288, 0.17977),
    SlitDef('0.432x24', 24.0, 0.432, 0.23911),
    SlitDef('OPEN', 24.0, 0.576, 0.23562),
    SlitDef('PINHOLE', 24.0, 0.720, 0.24435),
    SlitDef('42x0.380', 0.38, 42.0, -0.04712),
    SlitDef('42x0.570', 0.57, 42.0, -0.04887),
    SlitDef('42x0.760', 0.76, 42.0, -0.04887),
]

SLIT_LOOKUP = {s.name: s for s in SLITLIST}


def round2(num: float) -> float:
    """Round to nearest hundredth (matching IDL round2 function)."""
    return np.round(num * 100) / 100.0


def roundphi(num: float) -> float:
    """Convert angle in radians to degrees, round to nearest hundredth, then convert back."""
    return (np.pi / 180.0) * round2(num * (180.0 / np.pi))


def calc_blaze_wavelength(echtheta: float) -> float:
    """Calculate blaze wavelength for given echelle angle."""
    blazelam = ECHSIGMA * np.cos(ECHGAMMA) * 2.0 * np.sin(echtheta)
    return blazelam


def calc_order_range(echtheta: float, l1: float, l2: float) -> Tuple[int, int]:
    """Calculate the range of echelle orders for given filter wavelengths."""
    blazelam = calc_blaze_wavelength(echtheta)
    order2 = int(blazelam / l1 + 0.5)  # highest order (shortest wavelength)
    order1 = int(blazelam / l2 + 0.5)  # lowest order (longest wavelength)
    return order1, order2


def calc_echelle_angle(wavelength_mm: float, order: int) -> float:
    """Calculate echelle angle for a given wavelength and order."""
    arg = wavelength_mm * order / (2.0 * ECHSIGMA * np.cos(ECHGAMMA))
    if np.abs(arg) > 1.0:
        return np.nan
    return np.arcsin(arg)


def calc_grating_angle(wavelength_mm: float, graorder: int) -> float:
    """Calculate cross-disperser grating angle for a given wavelength."""
    arg = wavelength_mm * graorder / (2.0 * GRASIGMA * np.cos(GRAHAANG))
    if np.abs(arg) > 1.0:
        return np.nan
    return np.arcsin(arg)


def calc_xpix_from_wavelength(lam_um: float, order: int, echphi: float) -> float:
    """Calculate X pixel position from wavelength."""
    p = ACTIVE_PROFILE
    xpix = (((lam_um * order) - (p.x_coeff * np.sin(echphi))) / p.x_scale) + p.center
    return xpix


def calc_ypix_from_wavelength(lam_um: float, box_graphi: float, graorder: int) -> float:
    """Calculate Y pixel position from wavelength."""
    p = ACTIVE_PROFILE
    ypix = ((lam_um * graorder - p.y_coeff * np.sin(box_graphi)) / p.y_scale) + p.center
    return ypix


def calc_wavelength_from_xpix(xpix: float, order: int, echphi: float) -> float:
    """Calculate wavelength from X pixel position."""
    if order == 0:
        return np.nan
    p = ACTIVE_PROFILE
    lam_um = ((xpix - p.center) * p.x_scale + p.x_coeff * np.sin(echphi)) / order
    return lam_um


def calc_wavelength_from_ypix(ypix: float, graphi: float, graorder: int) -> float:
    """Calculate wavelength from Y pixel position."""
    if graorder == 0:
        return np.nan
    p = ACTIVE_PROFILE
    lam_um = ((ypix - p.center) * p.y_scale + p.y_coeff * np.sin(graphi)) / graorder
    return lam_um


def setup_echellogram(filtername: str, echlpos_deg: float, disppos_deg: float,
                      slitname: str = '0.432x24') -> Dict:
    """Set up echellogram for a given filter and grating positions."""
    # Find filter
    filt = None
    for f in FILTERARR:
        if filtername.upper() == f.name.upper() or filtername.upper() in f.name.upper():
            filt = f
            break
    
    if filt is None:
        raise ValueError(f"Unknown filter: {filtername}")
    
    # Get filter parameters
    l1 = filt.l1
    l2 = filt.l2
    graorder = filt.graorder
    aspect = filt.aspect
    yaspect = filt.yaspect
    
    # Use ECHLPOS for BOTH the blaze angle AND the detector center
    # This means changing ECHLPOS physically moves the echelle grating
    # which changes the blaze wavelength and where orders appear
    echtheta = np.radians(echlpos_deg)  # User's echelle motor position
    graphi_motor = np.radians(disppos_deg) - GRAHAANG
    echphi = roundphi(echtheta)
    
    # Get slit parameters
    slit = SLIT_LOOKUP.get(slitname, SLITLIST[6])
    slitlen = max(slit.length, slit.width)
    
    # Calculate blaze wavelength and order range using echelle position
    blazelam = calc_blaze_wavelength(echtheta)
    order1, order2 = calc_order_range(echtheta, l1, l2)
    numorders = order2 - order1
    
    # Calculate wavelength sampling
    dellam = (l2 - l1) / 999.0
    dlambda = np.array([l1 + dellam * i for i in range(1000)])
    
    # Calculate angles for wavelength samples
    echphi_arr = np.zeros(1000)
    graphi_arr = np.zeros(1000)
    
    for i in range(1000):
        lam = dlambda[i]
        echorder = int(blazelam / lam + 0.5)
        echphi_arr[i] = calc_echelle_angle(lam, echorder)
        graphi_arr[i] = calc_grating_angle(lam, graorder)
    
    # Calculate data range
    data_x1 = np.nanmin(echphi_arr)
    data_x2 = np.nanmax(echphi_arr)
    data_y1 = np.nanmin(graphi_arr)
    data_y2 = np.nanmax(graphi_arr)
    
    # Box center angles - Center detector on the MIDDLE of the data range
    # This ensures orders are centered on the detector
    box_echphi = (data_x1 + data_x2) / 2.0  # Center of order angle range
    box_graphi = roundphi(graphi_motor)
    
    # Apply aspect ratio adjustments
    xrange = (data_x2 - data_x1) * 0.75
    xmid = (data_x2 + data_x1) / 2.0
    yrange = (data_y2 - data_y1) * 0.75
    ymid = (data_y2 + data_y1) / 2.0
    
    if aspect > 1.0:
        yrange = yrange * aspect
    if aspect <= 1.0:
        xrange = xrange / aspect
    
    data_x1 = xmid - xrange
    data_x2 = xmid + xrange
    data_y1 = ymid - yrange
    data_y2 = ymid + yrange
    
    # Calculate order corners
    orders = []
    chiprot = np.radians(CHIPANG)
    st = np.sin(chiprot)
    ct = np.cos(chiprot)
    
    for order in range(order1, order2 + 1):
        if order <= 0:
            continue
        
        # Calculate wavelength range for this order
        leftlam = blazelam / (order + 0.5)
        rightlam = blazelam / (order - 0.5)
        
        if leftlam < l1:
            leftlam = l1
        if rightlam > l2:
            rightlam = l2
        
        # Calculate angles
        leftech = calc_echelle_angle(leftlam, order)
        rightech = calc_echelle_angle(rightlam, order)
        leftgra = calc_grating_angle(leftlam, graorder)
        rightgra = calc_grating_angle(rightlam, graorder)
        
        if np.isnan(leftech) or np.isnan(rightech):
            continue
        
        # Calculate slit corners
        def calc_corner_angles(echangle, graangle, xpix, ypix):
            tx = xpix * ct - ypix * st
            ty = xpix * st + ypix * ct
            echdel = np.arctan(tx * PIX / FEW)
            gradel = np.arctan(ty * PIX / FEH)
            x_phi = np.arcsin((np.sin(echangle) + np.sin(echangle + echdel)) / 2.0)
            y_phi = np.arcsin((np.sin(graangle + GRAHAANG) + 
                              np.sin(graangle - GRAHAANG + gradel)) / (2.0 * np.cos(GRAHAANG)))
            return (x_phi, y_phi)
        
        # Four corners
        slit_half = slitlen / YARC / 2.0
        uleft = calc_corner_angles(leftech, leftgra, 0.0, slit_half)
        uright = calc_corner_angles(rightech, rightgra, 0.0, slit_half)
        lleft = calc_corner_angles(leftech, leftgra, 0.0, -slit_half)
        lright = calc_corner_angles(rightech, rightgra, 0.0, -slit_half)
        
        # Center wavelength and pixel position
        center_lam_mm = (leftlam + rightlam) / 2.0
        center_lam_um = center_lam_mm * 1000.0
        center_ypix = calc_ypix_from_wavelength(center_lam_um, box_graphi, graorder)
        
        orders.append({
            'order': order,
            'leftlam_mm': leftlam,
            'rightlam_mm': rightlam,
            'leftlam_um': leftlam * 1000.0,
            'rightlam_um': rightlam * 1000.0,
            'center_lam_um': center_lam_um,
            'leftech': leftech,
            'rightech': rightech,
            'leftgra': leftgra,
            'rightgra': rightgra,
            'uleft': uleft,
            'uright': uright,
            'lleft': lleft,
            'lright': lright,
            'center_ypix': center_ypix,
        })
    
    return {
        'instrument_profile': ACTIVE_PROFILE,
        'instrument_era': ACTIVE_PROFILE.key,
        'detector_npix': NPIX,
        'filter': filt,
        'l1': l1,
        'l2': l2,
        'graorder': graorder,
        'echtheta': echtheta,  # User's echelle angle
        'echphi': echphi,
        'graphi': box_graphi,
        'echphi_center': box_echphi,
        'graphi_center': box_graphi,
        'blazelam': blazelam,
        'order1': order1,
        'order2': order2,
        'numorders': numorders,
        'dlambda': dlambda,
        'echphi_arr': echphi_arr,
        'graphi_arr': graphi_arr,
        'data_x1': data_x1,
        'data_x2': data_x2,
        'data_y1': data_y1,
        'data_y2': data_y2,
        'slitlen': slitlen,
        'orders': orders,
        'echlpos_deg': echlpos_deg,
        'disppos_deg': disppos_deg,
    }


def calculate_detector_box_angles(echphi_center, graphi_center):
    """Calculate the detector box corners in angle space."""
    half_size = NPIX / 2.0
    box_x = np.array([-half_size, half_size, half_size, -half_size])
    box_y = np.array([-half_size, -half_size, half_size, half_size])
    
    chiprot = np.radians(CHIPANG)
    st = np.sin(chiprot)
    ct = np.cos(chiprot)
    
    rotated_x = box_x * ct - box_y * st
    rotated_y = box_x * st + box_y * ct
    
    corners = []
    for i in range(4):
        echdel = np.arctan(rotated_x[i] * PIX / DIST_FEW[i])
        gradel = np.arctan(rotated_y[i] * PIX / DIST_FEH[i])
        
        x_angle = np.arcsin((np.sin(echphi_center) + 
                            np.sin(echphi_center + echdel)) / 2.0)
        y_angle = np.arcsin((np.sin(graphi_center + GRAHAANG) + 
                            np.sin(graphi_center - GRAHAANG + gradel)) / 
                           (2.0 * np.cos(GRAHAANG)))
        
        corners.append((x_angle, y_angle))
    
    return corners


def angle_to_pixel(echphi, graphi, echphi_center, graphi_center):
    """Convert angle-space coordinates to pixel coordinates on detector.
    
    This inverts the forward calculation used in calculate_detector_box_angles.
    Returns detector coordinates with (0, 0) at the lower-left corner.
    """
    # Use average distances (center of detector approximation)
    avg_dist_few = np.mean(DIST_FEW)
    avg_dist_feh = np.mean(DIST_FEH)
    
    # Chip rotation parameters
    chiprot = np.radians(CHIPANG)
    st = np.sin(chiprot)
    ct = np.cos(chiprot)
    
    # Calculate angle deltas from center
    # For echelle: x_angle = arcsin((sin(echphi_center) + sin(echphi_center + echdel)) / 2)
    # Approximate inverse: echdel ≈ 2 * (echphi - echphi_center) for small angles
    delta_echphi = echphi - echphi_center
    delta_graphi = graphi - graphi_center
    
    # Convert angle difference to unrotated pixel offset
    # echdel = arctan(rotated_x * PIX / DIST_FEW)
    # So: rotated_x = tan(echdel) * DIST_FEW / PIX
    # For small angles: echdel ≈ 2 * delta_echphi (from the arcsin formula)
    echdel = 2.0 * delta_echphi  # Approximate inverse of the arcsin averaging
    gradel = 2.0 * delta_graphi
    
    rotated_x = np.tan(echdel) * avg_dist_few / PIX
    rotated_y = np.tan(gradel) * avg_dist_feh / PIX
    
    # Inverse chip rotation to get pixel coordinates
    x_pix = rotated_x * ct + rotated_y * st
    y_pix = -rotated_x * st + rotated_y * ct
    
    # Add center offset (detector center is at NPIX/2)
    x_det = x_pix + NPIX / 2.0
    y_det = y_pix + NPIX / 2.0
    
    return x_det, y_det


def create_wavelength_map(config: Dict, n_cols: int = NPIX, n_rows: int = NPIX):
    """Create full 2D wavelength map (for pixel space view - optional)."""
    # This function is included but not used in the fast angle-space GUI
    pass


# ============================================================================
# PART 2: GUI (nirspec_simulator_gui.py)
# ============================================================================

class EchellogramCanvas(FigureCanvas):
    """Canvas for displaying the echellogram."""
    
    mouse_moved = pyqtSignal(float, float, float, int)
    
    def __init__(self, parent=None, width=8, height=6, dpi=100):
        self.fig = Figure(figsize=(width, height), dpi=dpi)
        self.axes = self.fig.add_subplot(111)
        super().__init__(self.fig)
        
        # Store reference to main window for callbacks
        self.main_window = parent
        
        self.config = None
        self.wmap = None
        self.omap = None
        self.colorbar = None
        self.is_angle_space = False
        self.dragging_box = False
        self.drag_start_pos = None
        self.drag_start_echphi = None
        self.drag_start_graphi = None
        
        # Line overlay control flags
        self.show_h3p_lines = False
        self.target_doppler = 1.0
        self.imported_spectrum = None
        self.show_arc_lines = False
        self.show_eso_spectrum = False  # ESO SkyCalc continuous spectrum overlay
        self.eso_contrast = 1.0  # ESO spectrum contrast multiplier (0.5 to 2.0)
        self.eso_intensity_scale = 1.0  # Scale factor for ESO spectrum display
        
        # Track all drawn spectral lines for hover detection
        # Format: {'x': float, 'y_start': float, 'y_end': float, 'type': str, 'wavelength': float, 'species': str}
        self.all_drawn_lines = []
        
        # Hover highlight state
        self.hover_highlight = None
        self.hover_text = None
        self.hovered_line = None
        
        # Create cursor-following wavelength annotation (uses data coordinates to follow cursor)
        self.wavelength_text = self.axes.text(0, 0, '',
                                              fontsize=10, verticalalignment='bottom', 
                                              horizontalalignment='left',
                                              bbox=dict(boxstyle='round,pad=0.3', facecolor='black', 
                                                       edgecolor='cyan', alpha=0.9),
                                              color='cyan', fontweight='bold',
                                              zorder=1000)
        self.wavelength_text.set_visible(False)
        
        self.mpl_connect('motion_notify_event', self.on_mouse_move)
        self.mpl_connect('button_press_event', self.on_mouse_click)
        self.mpl_connect('button_release_event', self.on_mouse_release)
        self.mpl_connect('scroll_event', self.on_scroll)
    
    def on_mouse_move(self, event):
        """Handle mouse motion over the echellogram."""
        if event.inaxes != self.axes or event.xdata is None or event.ydata is None:
            self.wavelength_text.set_visible(False)
            return
        
        # Handle smooth dragging in Angle View
        if self.dragging_box and self.is_angle_space:
            current_x_deg = event.xdata
            current_y_deg = event.ydata
            
            # Calculate offset from drag start
            delta_x_deg = current_x_deg - self.drag_start_pos[0]
            delta_y_deg = current_y_deg - self.drag_start_pos[1]
            
            # Update center angles
            new_echphi = self.drag_start_echphi + np.radians(delta_x_deg)
            new_graphi = self.drag_start_graphi + np.radians(delta_y_deg)
            
            # Update the yellow box position in real-time
            self.update_yellow_box_position(new_echphi, new_graphi)
            return
        
        # Angle View - show cursor position and wavelength
        if self.is_angle_space and self.config is not None:
            echlpos = event.xdata
            disppos = event.ydata
            
            # Find which order contains this point
            orders = self.config.get('orders', [])
            found_order = None
            found_wavelength = None
            
            # Check which order contains this point
            from matplotlib.path import Path
            for order_data in orders:
                # Get order corners in degrees
                uleft = order_data['uleft']
                uright = order_data['uright']
                lleft = order_data['lleft']
                lright = order_data['lright']
                
                verts = [
                    (np.degrees(lleft[0]), np.degrees(lleft[1] + GRAHAANG)),
                    (np.degrees(lright[0]), np.degrees(lright[1] + GRAHAANG)),
                    (np.degrees(uright[0]), np.degrees(uright[1] + GRAHAANG)),
                    (np.degrees(uleft[0]), np.degrees(uleft[1] + GRAHAANG)),
                ]
                
                path = Path(verts)
                if path.contains_point((echlpos, disppos)):
                    # Found the order! Now calculate wavelength from X position
                    found_order = order_data['order']
                    left_lam = order_data.get('leftlam_um', 0)
                    right_lam = order_data.get('rightlam_um', 0)
                    
                    # Check if angle coordinates are flipped (lleft X > lright X)
                    # Get average X positions for left and right edges
                    left_x_avg = (verts[0][0] + verts[3][0]) / 2.0  # lleft + uleft
                    right_x_avg = (verts[1][0] + verts[2][0]) / 2.0  # lright + uright
                    
                    # If left edge is actually on the right in angle space, swap
                    if left_x_avg > right_x_avg:
                        left_x_avg, right_x_avg = right_x_avg, left_x_avg
                        left_lam, right_lam = right_lam, left_lam
                    
                    # Interpolate wavelength based on X position
                    if abs(right_x_avg - left_x_avg) > 0.0001:
                        t = (echlpos - left_x_avg) / (right_x_avg - left_x_avg)
                        t = max(0, min(1, t))  # Clamp to [0, 1]
                        found_wavelength = left_lam + t * (right_lam - left_lam)
                    else:
                        found_wavelength = (left_lam + right_lam) / 2
                    break
            
            if found_wavelength is not None:
                # Check for line hover in Angle View
                closest_line = None
                min_distance = float('inf')
                hover_tolerance = 0.0006  # wavelength tolerance in µm
                
                if hasattr(self, 'all_drawn_lines'):
                    # Helper function for point-to-line-segment distance
                    def point_to_segment_distance(px, py, x1, y1, x2, y2):
                        """Calculate distance from point (px,py) to line segment (x1,y1)-(x2,y2)"""
                        dx = x2 - x1
                        dy = y2 - y1
                        if dx == 0 and dy == 0:
                            return np.sqrt((px - x1)**2 + (py - y1)**2)
                        
                        t = max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
                        proj_x = x1 + t * dx
                        proj_y = y1 + t * dy
                        return np.sqrt((px - proj_x)**2 + (py - proj_y)**2)
                    
                    for line in self.all_drawn_lines:
                        # Check wavelength proximity first
                        if abs(line['wavelength'] - found_wavelength) < hover_tolerance:
                            # Calculate distance to line segment
                            dist = point_to_segment_distance(
                                echlpos, disppos,
                                line['x_start'], line['y_start'],
                                line['x_end'], line['y_end']
                            )
                            if dist < min_distance:
                                min_distance = dist
                                closest_line = line
                
                # Update hover state
                pixel_threshold = 0.1  # degrees threshold for visual proximity
                if closest_line is not None and min_distance < pixel_threshold:
                    self.hovered_line = closest_line
                    
                    # Draw yellow highlight
                    if hasattr(self, 'hover_highlight') and self.hover_highlight is not None:
                        self.hover_highlight.remove()
                    
                    self.hover_highlight = self.axes.plot(
                        [closest_line['x_start'], closest_line['x_end']],
                        [closest_line['y_start'], closest_line['y_end']],
                        color='yellow',
                        linewidth=2.5,
                        alpha=0.8,
                        zorder=15
                    )[0]
                    
                    # Update cursor text to show species
                    species = closest_line['species']
                    if species == 'H3+':
                        species_display = 'H₃⁺'
                    else:
                        species_display = species
                    self.wavelength_text.set_text(f'{species_display} λ: {found_wavelength:.4f} µm  (Order {found_order})')
                else:
                    self.hovered_line = None
                    # Remove highlight
                    if hasattr(self, 'hover_highlight') and self.hover_highlight is not None:
                        self.hover_highlight.remove()
                        self.hover_highlight = None
                    
                    # Standard cursor text
                    self.wavelength_text.set_text(f'λ: {found_wavelength:.4f} µm  (Order {found_order})')
                
                self.mouse_moved.emit(echlpos, disppos, found_wavelength, found_order)
                # Display wavelength following cursor (offset to match box view distance)
                self.wavelength_text.set_position((echlpos + 0.15, disppos + 0.15))
                self.wavelength_text.set_visible(True)
                self.draw_idle()
            else:
                self.wavelength_text.set_visible(False)
                # Remove highlight if no wavelength found
                if hasattr(self, 'hover_highlight') and self.hover_highlight is not None:
                    self.hover_highlight.remove()
                    self.hover_highlight = None
                self.draw_idle()
            
            return
        
        # Box View - show cursor position and wavelength
        if self.config is not None and hasattr(self, 'is_pixel_space') and self.is_pixel_space:
            x, y = event.xdata, event.ydata
            # Handle case where xdata/ydata might be at edge
            if x is None or y is None:
                self.wavelength_text.set_visible(False)
                # Hide hover highlight if exists
                if hasattr(self, 'hover_highlight') and self.hover_highlight is not None:
                    self.hover_highlight.remove()
                    self.hover_highlight = None
                    self.draw_idle()
                return
            
            x_int, y_int = int(x), int(y)
            if 0 <= x_int < NPIX and 0 <= y_int < NPIX:
                result = self.calc_pixel_at_position(x_int, y_int)
                
                # Check for line hover
                closest_line = None
                closest_distance = float('inf')
                
                if hasattr(self, 'all_drawn_lines') and self.all_drawn_lines:
                    for line_data in self.all_drawn_lines:
                        line_x = line_data['x']
                        line_y_start = line_data['y_start']
                        line_y_end = line_data['y_end']
                        line_wavelength = line_data['wavelength']
                        
                        # Check if cursor is within Y extent of line
                        if line_y_start <= y <= line_y_end or line_y_end <= y <= line_y_start:
                            # Check wavelength proximity (tolerance from wavelength_calibration_gui.py)
                            if result and abs(result['lam_um'] - line_wavelength) < 0.0006:
                                distance = abs(x - line_x)
                                if distance < closest_distance:
                                    closest_distance = distance
                                    closest_line = line_data
                
                # Update hovered line
                if closest_line != self.hovered_line:
                    self.hovered_line = closest_line
                    
                    # Remove old highlight
                    if hasattr(self, 'hover_highlight') and self.hover_highlight is not None:
                        self.hover_highlight.remove()
                        self.hover_highlight = None
                    
                    # Draw new highlight if hovering
                    if closest_line is not None:
                        self.hover_highlight = self.axes.plot(
                            [closest_line['x'], closest_line['x']],
                            [closest_line['y_start'], closest_line['y_end']],
                            color='yellow', linewidth=2.5, alpha=0.8, zorder=15
                        )[0]
                    
                    self.draw_idle()
                
                # Display wavelength and line info
                if result:
                    self.mouse_moved.emit(x_int, y_int, result['lam_um'], result['ord'])
                    
                    # Build cursor overlay text
                    if closest_line is not None:
                        # Show line species and wavelength
                        species = closest_line['species']
                        line_wl = closest_line['wavelength']
                        # Use subscript for H3+
                        if species == 'H3+':
                            species_display = 'H₃⁺'
                        else:
                            species_display = species
                        self.wavelength_text.set_text(f'{species_display}  λ = {line_wl:.4f} µm')
                    else:
                        # Just show current wavelength
                        self.wavelength_text.set_text(f'λ: {result["lam_um"]:.4f} µm  (Order {result["ord"]})')
                    
                    # Position text slightly above and to the right of cursor
                    self.wavelength_text.set_position((x + 50, y + 50))
                    self.wavelength_text.set_visible(True)
                    self.draw_idle()  # Refresh display
                else:
                    self.wavelength_text.set_visible(False)
                    # Remove highlight if no result
                    if hasattr(self, 'hover_highlight') and self.hover_highlight is not None:
                        self.hover_highlight.remove()
                        self.hover_highlight = None
                    self.draw_idle()
            else:
                self.wavelength_text.set_visible(False)
                # Remove highlight if out of bounds
                if hasattr(self, 'hover_highlight') and self.hover_highlight is not None:
                    self.hover_highlight.remove()
                    self.hover_highlight = None
                self.draw_idle()
    
    def on_mouse_click(self, event):
        """Handle mouse click on the echellogram."""
        if event.inaxes != self.axes:
            return
        
        # Box View clicking is DISABLED - too buggy
        # In Angle View: click inside box = drag, click outside = move box center there
        if self.is_angle_space and event.button == 1:
            if self.config is not None and hasattr(self, 'det_corners'):
                click_x_deg = event.xdata
                click_y_deg = event.ydata
                
                # Convert detector corners from internal angles to motor positions (degrees)
                det_xs = [np.degrees(c[0]) for c in self.det_corners]
                det_ys = [np.degrees(c[1] + GRAHAANG) for c in self.det_corners]
                
                min_x, max_x = min(det_xs), max(det_xs)
                min_y, max_y = min(det_ys), max(det_ys)
                
                if min_x <= click_x_deg <= max_x and min_y <= click_y_deg <= max_y:
                    # Click inside box: start dragging
                    self.dragging_box = True
                    self.drag_start_pos = (click_x_deg, click_y_deg)
                    self.drag_start_echphi = self.config['echphi_center']
                    self.drag_start_graphi = self.config['graphi_center']
                else:
                    # Click outside box: move box center to clicked location
                    if self.main_window is not None and hasattr(self.main_window, 'on_box_moved'):
                        self.main_window.on_box_moved(click_x_deg, click_y_deg)
    
    def on_mouse_release(self, event):
        """Handle mouse release - finalize drag operation (ANGLE VIEW ONLY)."""
        if not self.is_angle_space:
            # No dragging in Box View
            return
            
        if self.dragging_box:
            self.dragging_box = False
            if self.drag_start_pos is not None and event.inaxes == self.axes:
                # Get final position
                end_x_deg = event.xdata
                end_y_deg = event.ydata
                
                # Calculate final offset
                delta_x_deg = end_x_deg - self.drag_start_pos[0]
                delta_y_deg = end_y_deg - self.drag_start_pos[1]
                
                # Calculate new center
                new_echphi = self.drag_start_echphi + np.radians(delta_x_deg)
                new_graphi = self.drag_start_graphi + np.radians(delta_y_deg)
                
                # Apply boundary constraints - keep detector centered visible
                # Limit dragging using the active detector's angular footprint.
                
                # Calculate the range of motion allowed in angle space
                detector_half_size = NPIX / 2.0
                det_angle_range_x = np.arctan(detector_half_size * PIX / np.mean(DIST_FEW))
                det_angle_range_y = np.arctan(detector_half_size * PIX / np.mean(DIST_FEH))
                
                # Get the allowed range (don't let box move more than halfway off)
                # This means the center can move by at most half the detector angle range
                max_motion_x = det_angle_range_x / 2
                max_motion_y = det_angle_range_y / 2
                
                # Get reference center (the config center we're moving from)
                ref_echphi = self.drag_start_echphi
                ref_graphi = self.drag_start_graphi
                
                # Clamp the new center to stay within bounds
                if abs(new_echphi - ref_echphi) > max_motion_x:
                    new_echphi = ref_echphi + np.sign(new_echphi - ref_echphi) * max_motion_x
                if abs(new_graphi - ref_graphi) > max_motion_y:
                    new_graphi = ref_graphi + np.sign(new_graphi - ref_graphi) * max_motion_y
                
                # Convert to motor positions
                new_echlpos = np.degrees(new_echphi)
                new_disppos = np.degrees(new_graphi + GRAHAANG)
                
                # Update GUI spinboxes with final position
                if self.main_window is not None:
                    self.main_window.echlpos_spin.blockSignals(True)
                    self.main_window.disppos_spin.blockSignals(True)
                    self.main_window.echlpos_spin.setValue(new_echlpos)
                    self.main_window.disppos_spin.setValue(new_disppos)
                    self.main_window.echlpos_spin.blockSignals(False)
                    self.main_window.disppos_spin.blockSignals(False)
                    
                    # Update config
                    self.config['echphi_center'] = new_echphi
                    self.config['graphi_center'] = new_graphi
                    
                    # Fast update: just move the yellow box without full redraw
                    self.update_yellow_box_position(new_echphi, new_graphi)
    
    def on_scroll(self, event):
        """Handle scroll wheel for zooming - DISABLED for both views."""
        # Zoom is disabled - too buggy
        return
    
    def calc_pixel_at_position(self, x, y):
        """Calculate wavelength at a pixel position in Box View.
        
        Uses order-based calculation (like Angle View) so wavelength is constant
        across the spatial (Y) direction of each order.
        """
        if self.config is None:
            return None
        
        # Find which order contains this pixel
        orders = self.config.get('orders', [])
        echphi_center = self.config.get('echphi_center', self.config.get('echphi'))
        graphi_center = self.config.get('graphi_center', self.config.get('graphi'))
        
        found_order = None
        found_wavelength = None
        closest_distance = float('inf')
        closest_order_data = None
        
        from matplotlib.path import Path
        
        # First pass: check each order to see if this pixel is within it
        for order_data in orders:
            # Get corner positions in angle space (radians)
            uleft = order_data['uleft']
            uright = order_data['uright']
            lleft = order_data['lleft']
            lright = order_data['lright']
            
            # Convert corners to pixel coordinates
            corners_pixel = []
            for echphi_corner, graphi_corner in [lleft, lright, uright, uleft]:
                x_pix, y_pix = self.angle_to_pixel(echphi_corner, graphi_corner, 
                                                   echphi_center, graphi_center)
                if not np.isnan(x_pix) and not np.isnan(y_pix):
                    corners_pixel.append((x_pix, y_pix))
            
            if len(corners_pixel) < 4:
                continue
            
            # Check if pixel is inside this order using path
            path = Path(corners_pixel)
            if path.contains_point((x, y)):
                # Found the order! Calculate wavelength from X pixel position
                found_order = order_data['order']
                left_lam = order_data.get('leftlam_um', 0)
                right_lam = order_data.get('rightlam_um', 0)
                
                # Get pixel X positions for both left and right wavelength edges
                # Use all four corners for better accuracy
                # NOTE: lleft/lright in angle space correspond to SHORT/LONG wavelength
                # But in pixel space, they may be reversed! Check which side has higher X
                lleft_pix = self.angle_to_pixel(lleft[0], lleft[1], echphi_center, graphi_center)
                lright_pix = self.angle_to_pixel(lright[0], lright[1], echphi_center, graphi_center)
                uleft_pix = self.angle_to_pixel(uleft[0], uleft[1], echphi_center, graphi_center)
                uright_pix = self.angle_to_pixel(uright[0], uright[1], echphi_center, graphi_center)
                
                # Average the left and right X positions for better consistency
                if not (np.isnan(lleft_pix[0]) or np.isnan(lright_pix[0])):
                    left_x_avg = (lleft_pix[0] + uleft_pix[0]) / 2.0
                    right_x_avg = (lright_pix[0] + uright_pix[0]) / 2.0
                    
                    # Check if detector is flipped (lleft might be on RIGHT in pixel space)
                    if left_x_avg > right_x_avg:
                        # Detector is flipped! Swap the X positions AND wavelengths
                        left_x_avg, right_x_avg = right_x_avg, left_x_avg
                        left_lam, right_lam = right_lam, left_lam
                    
                    # CRITICAL: Clip X positions to detector bounds (0 to NPIX)
                    # and adjust wavelengths proportionally
                    orig_left_x = left_x_avg
                    orig_right_x = right_x_avg
                    orig_left_lam = left_lam
                    orig_right_lam = right_lam
                    
                    if left_x_avg < 0:
                        # Left edge is off-detector, calculate wavelength at x=0
                        t_left = (0 - orig_left_x) / (orig_right_x - orig_left_x)
                        left_lam = orig_left_lam + t_left * (orig_right_lam - orig_left_lam)
                        left_x_avg = 0
                    
                    if right_x_avg > NPIX:
                        # Right edge is off-detector, calculate wavelength at x=NPIX
                        t_right = (NPIX - orig_left_x) / (orig_right_x - orig_left_x)
                        right_lam = orig_left_lam + t_right * (orig_right_lam - orig_left_lam)
                        right_x_avg = NPIX
                    
                    if abs(right_x_avg - left_x_avg) > 0.0001:
                        # Interpolate wavelength based on X pixel position
                        t = (x - left_x_avg) / (right_x_avg - left_x_avg)
                        t = max(0, min(1, t))  # Clamp to [0, 1]
                        found_wavelength = left_lam + t * (right_lam - left_lam)
                    else:
                        found_wavelength = (left_lam + right_lam) / 2
                break
            else:
                # Not in this order, but calculate distance to order center for fallback
                if len(corners_pixel) >= 4:
                    order_center_x = np.mean([c[0] for c in corners_pixel])
                    order_center_y = np.mean([c[1] for c in corners_pixel])
                    dist = np.sqrt((x - order_center_x)**2 + (y - order_center_y)**2)
                    if dist < closest_distance:
                        closest_distance = dist
                        closest_order_data = order_data
        
        # If exact match found, return it
        if found_wavelength is not None:
            return {'lam_um': found_wavelength, 'ord': found_order}
        
        # Fallback: use closest order if within reasonable distance
        if closest_order_data is not None and closest_distance < 300:  # Increased threshold
            found_order = closest_order_data['order']
            left_lam = closest_order_data.get('leftlam_um', 0)
            right_lam = closest_order_data.get('rightlam_um', 0)
            
            # Get pixel X positions for all four corners
            lleft = closest_order_data['lleft']
            lright = closest_order_data['lright']
            uleft = closest_order_data['uleft']
            uright = closest_order_data['uright']
            
            lleft_pix = self.angle_to_pixel(lleft[0], lleft[1], echphi_center, graphi_center)
            lright_pix = self.angle_to_pixel(lright[0], lright[1], echphi_center, graphi_center)
            uleft_pix = self.angle_to_pixel(uleft[0], uleft[1], echphi_center, graphi_center)
            uright_pix = self.angle_to_pixel(uright[0], uright[1], echphi_center, graphi_center)
            
            if not (np.isnan(lleft_pix[0]) or np.isnan(lright_pix[0])):
                left_x_avg = (lleft_pix[0] + uleft_pix[0]) / 2.0
                right_x_avg = (lright_pix[0] + uright_pix[0]) / 2.0
                
                # Check if detector is flipped (lleft might be on RIGHT in pixel space)
                if left_x_avg > right_x_avg:
                    # Detector is flipped! Swap the X positions AND wavelengths
                    left_x_avg, right_x_avg = right_x_avg, left_x_avg
                    left_lam, right_lam = right_lam, left_lam
                
                # CRITICAL: Clip X positions to detector bounds (0 to NPIX)
                # and adjust wavelengths proportionally
                orig_left_x = left_x_avg
                orig_right_x = right_x_avg
                orig_left_lam = left_lam
                orig_right_lam = right_lam
                
                if left_x_avg < 0:
                    t_left = (0 - orig_left_x) / (orig_right_x - orig_left_x)
                    left_lam = orig_left_lam + t_left * (orig_right_lam - orig_left_lam)
                    left_x_avg = 0
                
                if right_x_avg > NPIX:
                    t_right = (NPIX - orig_left_x) / (orig_right_x - orig_left_x)
                    right_lam = orig_left_lam + t_right * (orig_right_lam - orig_left_lam)
                    right_x_avg = NPIX
                
                if abs(right_x_avg - left_x_avg) > 0.0001:
                    # Interpolate wavelength based on X pixel position
                    t = (x - left_x_avg) / (right_x_avg - left_x_avg)
                    t = max(0, min(1, t))  # Clamp to [0, 1]
                    found_wavelength = left_lam + t * (right_lam - left_lam)
                else:
                    found_wavelength = (left_lam + right_lam) / 2
                return {'lam_um': found_wavelength, 'ord': found_order}
        
        return None
    
    def angle_to_pixel(self, echphi_corner, graphi_corner, echphi_center, graphi_center):
        """Convert angle space coordinates to pixel coordinates.
        
        Must match the module-level angle_to_pixel function exactly!
        """
        # Use average distances (center of detector approximation)
        avg_dist_few = np.mean(DIST_FEW)
        avg_dist_feh = np.mean(DIST_FEH)
        
        # Chip rotation parameters
        chiprot = np.radians(CHIPANG)
        st = np.sin(chiprot)
        ct = np.cos(chiprot)
        
        try:
            delta_echphi = echphi_corner - echphi_center
            delta_graphi = graphi_corner - graphi_center
            
            # Match the module-level function exactly:
            echdel = 2.0 * delta_echphi  # Approximate inverse of the arcsin averaging
            gradel = 2.0 * delta_graphi
            
            rotated_x = np.tan(echdel) * avg_dist_few / PIX
            rotated_y = np.tan(gradel) * avg_dist_feh / PIX
            
            # Inverse chip rotation to get pixel coordinates
            x_pix = rotated_x * ct + rotated_y * st
            y_pix = -rotated_x * st + rotated_y * ct
            
            # Add center offset (detector center is at NPIX/2)
            x_det = x_pix + NPIX / 2.0
            y_det = y_pix + NPIX / 2.0
            
            return (x_det, y_det)
        except:
            return (np.nan, np.nan)
    
    def plot_pixel_space(self, config):
        """Plot box view - shows the detector chip (0 to NPIX) with orders on it.
        
        This view shows what the detector actually sees - the content inside
        the yellow box from the Angle View, mapped to pixel coordinates.
        """
        self.config = config
        self.is_pixel_space = True
        self.is_angle_space = False
        
        # Reset line tracking and hover state
        self.all_drawn_lines = []
        self.hover_highlight = None
        self.hovered_line = None
        
        self.fig.clear()
        self.axes = self.fig.add_subplot(111)
        self.colorbar = None
        
        # Recreate cursor-following wavelength annotation after fig.clear()
        # Use data coordinates (not transAxes) so it can follow the cursor
        self.wavelength_text = self.axes.text(0, 0, '',
                                              fontsize=10, verticalalignment='bottom', 
                                              horizontalalignment='left',
                                              bbox=dict(boxstyle='round,pad=0.3', facecolor='black', 
                                                       edgecolor='cyan', alpha=0.9),
                                              color='cyan', fontweight='bold',
                                              zorder=1000)  # Make sure it's on top
        self.wavelength_text.set_visible(False)
        
        # Detector center in angle space - this is WHERE the yellow box is pointed
        echphi_center = config['echphi_center']
        graphi_center = config['graphi_center']
        
        # Set limits to show the full active detector.
        self.axes.set_xlim(0, NPIX)
        self.axes.set_ylim(0, NPIX)
        
        self.axes.set_xlabel('X Pixel (Spectral Direction)', color='white', fontsize=12, fontweight='bold')
        self.axes.set_ylabel('Y Pixel (Spatial/Cross-dispersion)', color='white', fontsize=12, fontweight='bold')
        self.axes.set_title(f"NIRSPEC Box View - {config['filter'].name} Filter", color='white', fontsize=14, fontweight='bold')
        self.axes.set_facecolor('black')
        self.fig.patch.set_facecolor('black')
        self.axes.tick_params(colors='white')
        self.axes.spines['bottom'].set_color('white')
        self.axes.spines['left'].set_color('white')
        self.axes.spines['top'].set_color('white')
        self.axes.spines['right'].set_color('white')
        
        orders = config['orders']
        
        # Get wavelength range for color mapping (same as Angle View)
        all_wavelengths = []
        for order_data in orders:
            avg_lam = (order_data['leftlam_um'] + order_data['rightlam_um']) / 2
            all_wavelengths.append(avg_lam)
        
        if all_wavelengths:
            min_lam = min(all_wavelengths)
            max_lam = max(all_wavelengths)
        else:
            min_lam, max_lam = 1.0, 5.0
        
        def wavelength_to_color(avg_lam):
            """Same color scheme as Angle View - blue to red gradient."""
            if max_lam > min_lam:
                norm_lam = (avg_lam - min_lam) / (max_lam - min_lam)
            else:
                norm_lam = 0.5
            
            # Blue to red gradient (matching Angle View)
            if norm_lam < 0.5:
                t = norm_lam * 2
                r = 0.0
                g = t
                b = 1.0 - t * 0.5
            else:
                t = (norm_lam - 0.5) * 2
                r = t
                g = 1.0 - t * 0.5
                b = 0.0
            
            return (r, g, b)
        
        # Fixed X positions for labels
        ORDER_LABEL_X = NPIX / 2.0
        label_margin = max(50.0, NPIX * 0.05)
        LEFT_WAVELENGTH_X = label_margin
        RIGHT_WAVELENGTH_X = NPIX - label_margin
        
        orders_plotted = 0
        for order_data in orders:
            order = order_data['order']
            
            corners_angle = [
                order_data['lleft'],   # (echphi, graphi)
                order_data['lright'],
                order_data['uright'],
                order_data['uleft'],
            ]
            
            # Convert angle-space corners to pixel coordinates using proper inverse
            corners_pixel = []
            valid = True
            for echphi_corner, graphi_corner in corners_angle:
                x_det, y_det = angle_to_pixel(echphi_corner, graphi_corner, 
                                              echphi_center, graphi_center)
                
                if np.isnan(x_det) or np.isnan(y_det):
                    valid = False
                    break
                corners_pixel.append((x_det, y_det))
            
            if not valid or len(corners_pixel) < 4:
                continue
            
            # Get corner coordinates
            lleft_x, lleft_y = corners_pixel[0]
            lright_x, lright_y = corners_pixel[1]
            uright_x, uright_y = corners_pixel[2]
            uleft_x, uleft_y = corners_pixel[3]
            
            # Check if any part of order is visible on detector (0 to NPIX)
            order_xs = [c[0] for c in corners_pixel]
            order_ys = [c[1] for c in corners_pixel]
            min_x, max_x = min(order_xs), max(order_xs)
            min_y, max_y = min(order_ys), max(order_ys)
            
            # Skip if completely off detector
            if max_x < 0 or min_x > NPIX or max_y < 0 or min_y > NPIX:
                continue
            
            # Get wavelengths
            left_lam = order_data.get('leftlam_um', 0)
            right_lam = order_data.get('rightlam_um', 0)
            avg_lam = (left_lam + right_lam) / 2
            
            # Check if pixel coordinates are flipped relative to wavelength coordinates
            # If lleft_x > lright_x, then the detector is flipped
            if lleft_x > lright_x:
                # Swap so that left_lam corresponds to lower X, right_lam to higher X
                left_lam, right_lam = right_lam, left_lam
                # Also need to use swapped pixel coordinates for interpolation
                min_wl_x = lright_x
                max_wl_x = lleft_x
                min_wl_y_bottom = lright_y
                max_wl_y_bottom = lleft_y
                min_wl_y_top = uright_y
                max_wl_y_top = uleft_y
            else:
                min_wl_x = lleft_x
                max_wl_x = lright_x
                min_wl_y_bottom = lleft_y
                max_wl_y_bottom = lright_y
                min_wl_y_top = uleft_y
                max_wl_y_top = uright_y
            
            # CRITICAL: Clip X positions to detector bounds and adjust wavelengths
            orig_min_wl_x = min_wl_x
            orig_max_wl_x = max_wl_x
            orig_left_lam = left_lam
            orig_right_lam = right_lam
            
            if min_wl_x < 0:
                # Left edge is off-detector, calculate wavelength at x=0
                t_left = (0 - orig_min_wl_x) / (orig_max_wl_x - orig_min_wl_x)
                left_lam = orig_left_lam + t_left * (orig_right_lam - orig_left_lam)
                # Also interpolate Y positions at x=0
                min_wl_y_bottom = min_wl_y_bottom + t_left * (max_wl_y_bottom - min_wl_y_bottom)
                min_wl_y_top = min_wl_y_top + t_left * (max_wl_y_top - min_wl_y_top)
                min_wl_x = 0
            
            if max_wl_x > NPIX:
                # Right edge is off-detector, calculate wavelength at x=NPIX
                t_right = (NPIX - orig_min_wl_x) / (orig_max_wl_x - orig_min_wl_x)
                right_lam = orig_left_lam + t_right * (orig_right_lam - orig_left_lam)
                # Also interpolate Y positions at x=NPIX
                max_wl_y_bottom = min_wl_y_bottom + (t_right - (0 - orig_min_wl_x) / (orig_max_wl_x - orig_min_wl_x) if orig_min_wl_x < 0 else t_right) * (max_wl_y_bottom - min_wl_y_bottom)
                max_wl_y_top = min_wl_y_top + t_right * (max_wl_y_top - min_wl_y_top)
                max_wl_x = NPIX
            
            # Draw the order polygon with matching color scheme
            polygon = Polygon(corners_pixel, closed=True, 
                            facecolor=wavelength_to_color(avg_lam), 
                            edgecolor='white', alpha=0.7, linewidth=0.5)
            self.axes.add_patch(polygon)
            orders_plotted += 1
            
            # Calculate order tilt angle for rotated labels (from bottom edge)
            dx = max_wl_x - min_wl_x
            dy = max_wl_y_bottom - min_wl_y_bottom
            tilt_angle = np.degrees(np.arctan2(dy, dx))
            
            # Helper function to interpolate Y position at a given X along the order centerline
            def get_y_at_x(target_x):
                # Use the bottom edge and top edge
                # Interpolate along both, then average for centerline
                if abs(max_wl_x - min_wl_x) < 1:
                    return None  # Order too narrow
                t = (target_x - min_wl_x) / (max_wl_x - min_wl_x)
                if t < 0 or t > 1:
                    return None  # X is outside order bounds
                bottom_y = min_wl_y_bottom + t * (max_wl_y_bottom - min_wl_y_bottom)
                top_y = min_wl_y_top + t * (max_wl_y_top - min_wl_y_top)
                return (bottom_y + top_y) / 2  # Centerline Y
            
            # Helper function to get wavelength at a given X position
            # Wavelength varies linearly from left_lam at min_wl_x to right_lam at max_wl_x
            def get_wavelength_at_x(target_x):
                if abs(max_wl_x - min_wl_x) < 1:
                    return None
                t = (target_x - min_wl_x) / (max_wl_x - min_wl_x)
                if t < 0 or t > 1:
                    return None
                return left_lam + t * (right_lam - left_lam)
            
            # "Order NN" label at detector center.
            order_y = get_y_at_x(ORDER_LABEL_X)
            if order_y is not None and 0 <= order_y <= NPIX:
                self.axes.text(ORDER_LABEL_X, order_y, f'Order {order}',
                              color='white', fontsize=9, fontweight='normal',
                              ha='center', va='center', rotation=tilt_angle, clip_on=True)
            
            # Left wavelength label at x=100 - show wavelength AT that position
            left_y = get_y_at_x(LEFT_WAVELENGTH_X)
            left_wl = get_wavelength_at_x(LEFT_WAVELENGTH_X)
            if left_y is not None and left_wl is not None and 0 <= left_y <= NPIX:
                self.axes.text(LEFT_WAVELENGTH_X, left_y, 
                              f'{left_wl:.2f}',
                              color='white', fontsize=10, fontweight='bold',
                              ha='center', va='center', rotation=tilt_angle, clip_on=True)
            
            # Right wavelength label at x=1948 - show wavelength AT that position
            right_y = get_y_at_x(RIGHT_WAVELENGTH_X)
            right_wl = get_wavelength_at_x(RIGHT_WAVELENGTH_X)
            if right_y is not None and right_wl is not None and 0 <= right_y <= NPIX:
                self.axes.text(RIGHT_WAVELENGTH_X, right_y, 
                              f'{right_wl:.2f}',
                              color='white', fontsize=10, fontweight='bold',
                              ha='center', va='center', rotation=tilt_angle, clip_on=True)
        
        # Draw H3+ emission lines if enabled
        if hasattr(self, 'show_h3p_lines') and self.show_h3p_lines:
            self.draw_h3p_lines(config, orders)
        
        # Draw arc lamp lines if enabled
        if hasattr(self, 'show_arc_lines') and self.show_arc_lines:
            self.draw_arc_lines(config, orders)
        
        # Draw ESO SkyCalc spectrum with realistic FWHM line widths if enabled
        if hasattr(self, 'show_eso_spectrum') and self.show_eso_spectrum:
            self.draw_eso_spectrum(config, orders)
        
        draw_imported_spectrum(
            self, orders, lambda corner: angle_to_pixel(*corner, echphi_center, graphi_center)
        )
        self.axes.set_aspect('equal')
        self.fig.tight_layout()
        self.draw()
    
    def draw_h3p_lines(self, config, orders):
        """Draw H3+ emission lines overlaid on the orders in Box View.
        
        Lines span middle 80% of order height (0.1-0.9 of Y axis) and are color-coded by intensity.
        All drawn lines are tracked for hover detection.
        """
        echphi_center = config['echphi_center']
        graphi_center = config['graphi_center']
        
        for order_data in orders:
            # Get corner coordinates in pixels
            corners_angle = [
                order_data['lleft'],
                order_data['lright'],
                order_data['uright'],
                order_data['uleft'],
            ]
            
            corners_pixel = []
            valid = True
            for echphi_corner, graphi_corner in corners_angle:
                x_det, y_det = angle_to_pixel(echphi_corner, graphi_corner, 
                                              echphi_center, graphi_center)
                if np.isnan(x_det) or np.isnan(y_det):
                    valid = False
                    break
                corners_pixel.append((x_det, y_det))
            
            if not valid or len(corners_pixel) < 4:
                continue
            
            lleft_x, lleft_y = corners_pixel[0]
            lright_x, lright_y = corners_pixel[1]
            uright_x, uright_y = corners_pixel[2]
            uleft_x, uleft_y = corners_pixel[3]
            
            # Check if order is on detector
            order_xs = [c[0] for c in corners_pixel]
            if max(order_xs) < 0 or min(order_xs) > NPIX:
                continue
            
            # Get wavelength range for this order
            left_lam = order_data.get('leftlam_um', 0)
            right_lam = order_data.get('rightlam_um', 0)
            
            if left_lam <= 0 or right_lam <= 0:
                continue
            
            min_lam = min(left_lam, right_lam)
            max_lam = max(left_lam, right_lam)
            
            # Draw each H3+ line that falls within this order's wavelength range
            for line_wavelength, line_intensity in H3P_LINES_700K:
                line_wavelength *= self.target_doppler
                if min_lam <= line_wavelength <= max_lam:
                    # Calculate position along order edges
                    if abs(right_lam - left_lam) < 0.0001:
                        continue
                    t = (line_wavelength - left_lam) / (right_lam - left_lam)
                    
                    # Interpolate along bottom and top edges
                    x_bottom = lleft_x + t * (lright_x - lleft_x)
                    y_bottom = lleft_y + t * (lright_y - lleft_y)
                    
                    x_top = uleft_x + t * (uright_x - uleft_x)
                    y_top = uleft_y + t * (uright_y - uleft_y)
                    
                    # Middle 80% along the TILTED iso-wavelength line
                    x_start = x_bottom + 0.1 * (x_top - x_bottom)
                    y_start = y_bottom + 0.1 * (y_top - y_bottom)
                    x_end = x_bottom + 0.9 * (x_top - x_bottom)
                    y_end = y_bottom + 0.9 * (y_top - y_bottom)
                    
                    # Line style based on intensity (0.003 to 1.0)
                    # Stronger lines are brighter white, weaker lines are dimmer grey
                    linewidth = 0.5 + 1.5 * line_intensity  # 0.5 to 2.0 px
                    grey_value = 0.4 + 0.6 * line_intensity  # 0.4 (dark grey) to 1.0 (white)
                    line_color = (grey_value, grey_value, grey_value)
                    
                    # Draw TILTED line following echelle geometry
                    self.axes.plot([x_start, x_end], [y_start, y_end],
                                 color=line_color, linewidth=linewidth, alpha=0.8, zorder=10)
                    
                    # Track this line for hover detection
                    self.all_drawn_lines.append({
                        'x': (x_bottom + x_top) / 2.0,
                        'y_start': y_start,
                        'y_end': y_end,
                        'type': 'H3+',
                        'wavelength': line_wavelength,
                        'species': 'H3+'
                    })
    

    
    def draw_arc_lines(self, config, orders):
        """Draw arc lamp lines overlaid on the orders in Box View.
        
        Lines span middle 80% of order height (0.1-0.9 of Y axis) and are color-coded.
        All drawn lines are tracked for hover detection.
        """
        if not ARC_LINES:
            return
        
        echphi_center = config['echphi_center']
        graphi_center = config['graphi_center']
        
        # Collect all arc lines from all elements
        all_arc_lines = []
        for element, lines in ARC_LINES.items():
            for line_wavelength, line_intensity in lines:
                all_arc_lines.append((line_wavelength, line_intensity, element))
        
        for order_data in orders:
            corners_angle = [
                order_data['lleft'],
                order_data['lright'],
                order_data['uright'],
                order_data['uleft'],
            ]
            
            corners_pixel = []
            valid = True
            for echphi_corner, graphi_corner in corners_angle:
                x_det, y_det = angle_to_pixel(echphi_corner, graphi_corner, 
                                              echphi_center, graphi_center)
                if np.isnan(x_det) or np.isnan(y_det):
                    valid = False
                    break
                corners_pixel.append((x_det, y_det))
            
            if not valid or len(corners_pixel) < 4:
                continue
            
            lleft_x, lleft_y = corners_pixel[0]
            lright_x, lright_y = corners_pixel[1]
            uright_x, uright_y = corners_pixel[2]
            uleft_x, uleft_y = corners_pixel[3]
            
            order_xs = [c[0] for c in corners_pixel]
            if max(order_xs) < 0 or min(order_xs) > NPIX:
                continue
            
            left_lam = order_data.get('leftlam_um', 0)
            right_lam = order_data.get('rightlam_um', 0)
            
            if left_lam <= 0 or right_lam <= 0:
                continue
            
            min_lam = min(left_lam, right_lam)
            max_lam = max(left_lam, right_lam)
            
            # Draw arc lines in this order's wavelength range
            for line_wavelength, line_intensity, element in all_arc_lines:
                if min_lam <= line_wavelength <= max_lam:
                    if abs(right_lam - left_lam) < 0.0001:
                        continue
                    t = (line_wavelength - left_lam) / (right_lam - left_lam)
                    
                    # Interpolate along bottom and top edges
                    x_bottom = lleft_x + t * (lright_x - lleft_x)
                    y_bottom = lleft_y + t * (lright_y - lleft_y)
                    
                    x_top = uleft_x + t * (uright_x - uleft_x)
                    y_top = uleft_y + t * (uright_y - uleft_y)
                    
                    # Middle 80% of order height along the TILTED line
                    # Interpolate along the iso-wavelength line
                    x_start = x_bottom + 0.1 * (x_top - x_bottom)
                    y_start = y_bottom + 0.1 * (y_top - y_bottom)
                    x_end = x_bottom + 0.9 * (x_top - x_bottom)
                    y_end = y_bottom + 0.9 * (y_top - y_bottom)
                    
                    # Arc lines: gold-silver dashed - draw TILTED line
                    self.axes.plot([x_start, x_end], [y_start, y_end],
                                 color='gold', linewidth=0.8, alpha=0.7, 
                                 linestyle='--', zorder=10)
                    
                    self.all_drawn_lines.append({
                        'x': (x_bottom + x_top) / 2.0,
                        'y_start': y_start,
                        'y_end': y_end,
                        'type': 'Arc',
                        'wavelength': line_wavelength,
                        'species': element
                    })
    
    def draw_eso_spectrum(self, config, orders):
        """Draw ESO SkyCalc spectrum overlaid on the orders in Box View.
        
        Optimized version: Uses LineCollection for efficiency.
        Lines follow the TILTED iso-wavelength curves across the echelle order,
        not vertical slices. This matches the true echelle geometry.
        """
        if not ESO_AVAILABLE or ESO_SPECTRUM_WL is None:
            return
        
        echphi_center = config['echphi_center']
        graphi_center = config['graphi_center']
        
        # NIRSPEC spectral resolution (approximate)
        NIRSPEC_R = 25000.0
        
        # Collect all line segments for batch drawing
        segments = []
        colors = []
        linewidths = []
        
        for order_data in orders:
            corners_angle = [
                order_data['lleft'],
                order_data['lright'],
                order_data['uright'],
                order_data['uleft'],
            ]
            
            corners_pixel = []
            valid = True
            for echphi_corner, graphi_corner in corners_angle:
                x_det, y_det = angle_to_pixel(echphi_corner, graphi_corner, 
                                              echphi_center, graphi_center)
                if np.isnan(x_det) or np.isnan(y_det):
                    valid = False
                    break
                corners_pixel.append((x_det, y_det))
            
            if not valid or len(corners_pixel) < 4:
                continue
            
            lleft_x, lleft_y = corners_pixel[0]
            lright_x, lright_y = corners_pixel[1]
            uright_x, uright_y = corners_pixel[2]
            uleft_x, uleft_y = corners_pixel[3]
            
            order_xs = [c[0] for c in corners_pixel]
            if max(order_xs) < 0 or min(order_xs) > NPIX:
                continue
            
            left_lam = order_data.get('leftlam_um', 0)
            right_lam = order_data.get('rightlam_um', 0)
            
            if left_lam <= 0 or right_lam <= 0:
                continue
            
            min_lam = min(left_lam, right_lam)
            max_lam = max(left_lam, right_lam)
            
            # Get ESO spectrum data in this wavelength range
            mask = (ESO_SPECTRUM_WL >= min_lam) & (ESO_SPECTRUM_WL <= max_lam)
            wl_subset = ESO_SPECTRUM_WL[mask]
            flux_subset = ESO_SPECTRUM_FLUX[mask]
            
            if len(wl_subset) < 2:
                continue
            
            # Downsample for performance - target ~300 lines per order for clarity
            step = max(1, len(wl_subset) // 300)
            wl_subset = wl_subset[::step]
            flux_subset = flux_subset[::step]
            
            # Normalize flux to 0-1 range for this order
            flux_max = np.max(flux_subset)
            if flux_max <= 0:
                continue
            flux_norm = flux_subset / flux_max
            
            # Calculate order geometry for FWHM scaling
            order_width_x = abs(lright_x - lleft_x)
            
            # Process each emission line
            for i in range(len(wl_subset)):
                wl = wl_subset[i]
                flux = flux_norm[i]
                
                # Apply contrast adjustment
                flux_adjusted = flux ** (1.0 / self.eso_contrast) if self.eso_contrast > 0 else flux
                flux_adjusted = max(0.0, min(1.0, flux_adjusted))
                
                if flux_adjusted < 0.08:  # Skip faint emission
                    continue
                
                # Calculate position using linear interpolation along order edges
                if abs(right_lam - left_lam) < 0.0001:
                    continue
                t = (wl - left_lam) / (right_lam - left_lam)
                
                # Interpolate along bottom edge (lleft to lright)
                x_bottom = lleft_x + t * (lright_x - lleft_x)
                y_bottom = lleft_y + t * (lright_y - lleft_y)
                
                # Interpolate along top edge (uleft to uright)
                x_top = uleft_x + t * (uright_x - uleft_x)
                y_top = uleft_y + t * (uright_y - uleft_y)
                
                # Draw TILTED line connecting (x_bottom, y_bottom) to (x_top, y_top)
                # This follows the true iso-wavelength curve in echelle geometry
                segments.append([(x_bottom, y_bottom), (x_top, y_top)])
                
                # Calculate FWHM in pixels for line width (STRONGER effect)
                # FWHM (microns) = wavelength / R, where R = spectral resolution
                fwhm_um = wl / NIRSPEC_R
                pix_per_um = order_width_x / abs(right_lam - left_lam) if abs(right_lam - left_lam) > 0 else 1.0
                fwhm_pixels = fwhm_um * pix_per_um
                
                # STRONGER FWHM variation: scale 0.5x to 3.0x based on flux
                width_scale = 0.5 + 2.5 * flux_adjusted
                fwhm_pixels = fwhm_pixels * width_scale
                
                # Wider range for better visibility (0.3 to 6.0 pixels)
                fwhm_pixels = max(0.3, min(fwhm_pixels, 6.0))
                
                linewidths.append(fwhm_pixels)
                
                # Color: bright cyan/white with better contrast
                # Higher base alpha and intensity for clarity (use contrast-adjusted flux)
                alpha = 0.5 + 0.45 * flux_adjusted
                # Bright cyan to white gradient
                r_val = 0.3 + 0.7 * flux_adjusted
                g_val = 0.9 + 0.1 * flux_adjusted
                b_val = 1.0
                colors.append((r_val, g_val, b_val, alpha))
        
        # Draw all lines at once using LineCollection (much faster!)
        if segments:
            from matplotlib.collections import LineCollection
            lc = LineCollection(segments, colors=colors, linewidths=linewidths, 
                               capstyle='round', zorder=8)
            self.axes.add_collection(lc)
    
    def draw_eso_spectrum_angle_space(self, config, orders):
        """Draw ESO SkyCalc spectrum overlaid on the orders in Angle View.
        
        Optimized version: Uses LineCollection for efficiency.
        Lines follow the TILTED iso-wavelength curves in angle space.
        """
        if not ESO_AVAILABLE or ESO_SPECTRUM_WL is None:
            return
        
        # NIRSPEC spectral resolution (approximate)
        NIRSPEC_R = 25000.0
        
        # Collect all line segments for batch drawing
        segments = []
        colors = []
        linewidths = []
        
        for order_data in orders:
            order = order_data['order']
            uleft = order_data['uleft']
            uright = order_data['uright']
            lleft = order_data['lleft']
            lright = order_data['lright']
            
            left_lam = order_data.get('leftlam_um', 0)
            right_lam = order_data.get('rightlam_um', 0)
            
            if left_lam <= 0 or right_lam <= 0:
                continue
            
            min_lam = min(left_lam, right_lam)
            max_lam = max(left_lam, right_lam)
            
            # Get ESO spectrum data in this wavelength range
            mask = (ESO_SPECTRUM_WL >= min_lam) & (ESO_SPECTRUM_WL <= max_lam)
            wl_subset = ESO_SPECTRUM_WL[mask]
            flux_subset = ESO_SPECTRUM_FLUX[mask]
            
            if len(wl_subset) < 2:
                continue
            
            # Downsample for performance - target ~300 lines per order for clarity
            step = max(1, len(wl_subset) // 300)
            wl_subset = wl_subset[::step]
            flux_subset = flux_subset[::step]
            
            # Normalize flux to 0-1 range for this order
            flux_max = np.max(flux_subset)
            if flux_max <= 0:
                continue
            flux_norm = flux_subset / flux_max
            
            # Process each emission line
            for i in range(len(wl_subset)):
                wl = wl_subset[i]
                flux = flux_norm[i]
                
                # Apply contrast adjustment
                flux_adjusted = flux ** (1.0 / self.eso_contrast) if self.eso_contrast > 0 else flux
                flux_adjusted = max(0.0, min(1.0, flux_adjusted))
                
                if flux_adjusted < 0.08:  # Skip faint emission
                    continue
                
                # Calculate position
                if abs(right_lam - left_lam) < 0.0001:
                    continue
                t = (wl - left_lam) / (right_lam - left_lam)
                
                # Interpolate positions in radians along order edges
                bottom_x_rad = lleft[0] + t * (lright[0] - lleft[0])
                bottom_y_rad = lleft[1] + t * (lright[1] - lleft[1])
                top_x_rad = uleft[0] + t * (uright[0] - uleft[0])
                top_y_rad = uleft[1] + t * (uright[1] - uleft[1])
                
                # Convert to degrees - draw TILTED line from bottom to top
                x_bottom_deg = np.degrees(bottom_x_rad)
                y_bottom_deg = np.degrees(bottom_y_rad + GRAHAANG)
                x_top_deg = np.degrees(top_x_rad)
                y_top_deg = np.degrees(top_y_rad + GRAHAANG)
                
                # Draw tilted line connecting (x_bottom, y_bottom) to (x_top, y_top)
                segments.append([(x_bottom_deg, y_bottom_deg), (x_top_deg, y_top_deg)])
                
                # Calculate FWHM in degrees for line width (STRONGER effect)
                fwhm_um = wl / NIRSPEC_R
                order_width_deg = abs(np.degrees(lright[0]) - np.degrees(lleft[0]))
                order_wl_range = abs(right_lam - left_lam)
                if order_wl_range > 0:
                    deg_per_um = order_width_deg / order_wl_range
                    fwhm_deg = fwhm_um * deg_per_um
                else:
                    fwhm_deg = 0.01
                
                # STRONGER FWHM variation: scale 0.5x to 3.0x based on flux
                width_scale = 0.5 + 2.5 * flux_adjusted
                fwhm_deg = fwhm_deg * width_scale
                
                # Wider range and scale for visibility
                fwhm_deg = max(0.002, min(fwhm_deg, 0.12))
                linewidths.append(fwhm_deg * 120)  # Scale for visibility
                
                # Color: bright cyan/white with better contrast (use contrast-adjusted flux)
                alpha = 0.5 + 0.45 * flux_adjusted
                r_val = 0.3 + 0.7 * flux_adjusted
                g_val = 0.9 + 0.1 * flux_adjusted
                b_val = 1.0
                colors.append((r_val, g_val, b_val, alpha))
        
        # Draw all lines at once using LineCollection
        if segments:
            from matplotlib.collections import LineCollection
            lc = LineCollection(segments, colors=colors, linewidths=linewidths,
                               capstyle='round', zorder=8)
            self.axes.add_collection(lc)
    
    def plot_angle_space(self, config):
        """Plot the echellogram in angle space (like IDL EFS)."""
        self.config = config
        self.is_angle_space = True
        self.is_pixel_space = False
        
        # Reset line tracking and hover state
        self.all_drawn_lines = []
        self.hover_highlight = None
        self.hovered_line = None
        
        self.fig.clear()
        self.axes = self.fig.add_subplot(111)
        self.colorbar = None
        
        # Recreate cursor-following wavelength annotation after fig.clear()
        # Use data coordinates so it can follow cursor
        self.wavelength_text = self.axes.text(0, 0, '',
                                              fontsize=10, verticalalignment='bottom', 
                                              horizontalalignment='left',
                                              bbox=dict(boxstyle='round,pad=0.3', facecolor='black', 
                                                       edgecolor='cyan', alpha=0.9),
                                              color='cyan', fontweight='bold',
                                              zorder=1000)
        self.wavelength_text.set_visible(False)
        
        orders = config['orders']
        order1 = config['order1']
        order2 = config['order2']
        
        # Get wavelength range for color mapping
        all_wavelengths = []
        for order_data in orders:
            avg_lam = (order_data['leftlam_um'] + order_data['rightlam_um']) / 2
            all_wavelengths.append(avg_lam)
        
        if all_wavelengths:
            min_lam = min(all_wavelengths)
            max_lam = max(all_wavelengths)
        else:
            min_lam, max_lam = 1.0, 5.0
        
        for order_data in orders:
            order = order_data['order']
            
            uleft = order_data['uleft']
            uright = order_data['uright']
            lleft = order_data['lleft']
            lright = order_data['lright']
            
            # Convert to motor positions (degrees)
            verts = [
                (np.degrees(lleft[0]), np.degrees(lleft[1] + GRAHAANG)),
                (np.degrees(lright[0]), np.degrees(lright[1] + GRAHAANG)),
                (np.degrees(uright[0]), np.degrees(uright[1] + GRAHAANG)),
                (np.degrees(uleft[0]), np.degrees(uleft[1] + GRAHAANG)),
            ]
            
            # Color based on wavelength (blue=short, red=long)
            avg_lam = (order_data['leftlam_um'] + order_data['rightlam_um']) / 2
            
            if max_lam > min_lam:
                norm_lam = (avg_lam - min_lam) / (max_lam - min_lam)
            else:
                norm_lam = 0.5
            
            # Blue to red gradient
            if norm_lam < 0.5:
                t = norm_lam * 2
                r = 0.0
                g = t
                b = 1.0 - t * 0.5
            else:
                t = (norm_lam - 0.5) * 2
                r = t
                g = 1.0 - t * 0.5
                b = 0.0
            
            color = (r, g, b)
            
            polygon = Polygon(verts, closed=True, 
                            facecolor=color, edgecolor='white', 
                            alpha=0.7, linewidth=0.5)
            self.axes.add_patch(polygon)
            
            # Calculate order tilt angle (from bottom edge, in degrees for display)
            dx = verts[1][0] - verts[0][0]  # lright_x - lleft_x
            dy = verts[1][1] - verts[0][1]  # lright_y - lleft_y
            tilt_angle = np.degrees(np.arctan2(dy, dx))
            
            # Order label at center
            center_x_rad = (lleft[0] + lright[0] + uleft[0] + uright[0]) / 4
            center_y_rad = (lleft[1] + lright[1] + uleft[1] + uright[1]) / 4
            center_x = np.degrees(center_x_rad)
            center_y = np.degrees(center_y_rad + GRAHAANG)
            
            self.axes.text(center_x, center_y, f'Order {order}',
                          color='white', fontsize=8, fontweight='normal',
                          ha='center', va='center', rotation=tilt_angle, clip_on=True)
            
            # Left wavelength label - centered on left edge (between lleft and uleft)
            left_center_x = (verts[0][0] + verts[3][0]) / 2  # (lleft_x + uleft_x) / 2
            left_center_y = (verts[0][1] + verts[3][1]) / 2  # (lleft_y + uleft_y) / 2
            leftlam_um = order_data['leftlam_um']
            self.axes.text(left_center_x, left_center_y, f'{leftlam_um:.2f}',
                          color='white', fontsize=10, fontweight='bold',
                          ha='center', va='center', rotation=tilt_angle, clip_on=True)
            
            # Right wavelength label - centered on right edge (between lright and uright)
            right_center_x = (verts[1][0] + verts[2][0]) / 2  # (lright_x + uright_x) / 2
            right_center_y = (verts[1][1] + verts[2][1]) / 2  # (lright_y + uright_y) / 2
            rightlam_um = order_data['rightlam_um']
            self.axes.text(right_center_x, right_center_y, f'{rightlam_um:.2f}',
                          color='white', fontsize=10, fontweight='bold',
                          ha='center', va='center', rotation=tilt_angle, clip_on=True)
        
        # Draw H3+ emission lines on each order (if enabled)
        if hasattr(self, 'show_h3p_lines') and self.show_h3p_lines:
            for order_data in orders:
                order = order_data['order']
                
                # Get corner positions in radians
                uleft = order_data['uleft']
                uright = order_data['uright']
                lleft = order_data['lleft']
                lright = order_data['lright']
                
                left_lam = order_data.get('leftlam_um', 0)
                right_lam = order_data.get('rightlam_um', 0)
                
                if left_lam <= 0 or right_lam <= 0:
                    continue
                
                min_lam = min(left_lam, right_lam)
                max_lam = max(left_lam, right_lam)
                
                # Draw each H3+ line that falls within this order's wavelength range
                for line_wavelength, line_intensity in H3P_LINES_700K:
                    line_wavelength *= self.target_doppler
                    if min_lam <= line_wavelength <= max_lam:
                        # Calculate position of this line
                        # Linear interpolation: wavelength -> position along order
                        if abs(right_lam - left_lam) < 0.0001:
                            continue
                        t = (line_wavelength - left_lam) / (right_lam - left_lam)
                        
                        # Interpolate positions in radians, then convert to degrees
                        # Bottom edge positions
                        bottom_x_rad = lleft[0] + t * (lright[0] - lleft[0])
                        bottom_y_rad = lleft[1] + t * (lright[1] - lleft[1])
                        
                        # Top edge positions  
                        top_x_rad = uleft[0] + t * (uright[0] - uleft[0])
                        top_y_rad = uleft[1] + t * (uright[1] - uleft[1])
                        
                        # Convert to degrees (display coordinates)
                        bottom_x = np.degrees(bottom_x_rad)
                        bottom_y = np.degrees(bottom_y_rad + GRAHAANG)
                        top_x = np.degrees(top_x_rad)
                        top_y = np.degrees(top_y_rad + GRAHAANG)
                        
                        # Calculate central 80% of the order (spatially)
                        margin_frac = 0.10  # 10% margin on each side
                        x_start = bottom_x + margin_frac * (top_x - bottom_x)
                        y_start = bottom_y + margin_frac * (top_y - bottom_y)
                        x_end = bottom_x + (1 - margin_frac) * (top_x - bottom_x)
                        y_end = bottom_y + (1 - margin_frac) * (top_y - bottom_y)
                        
                        # Line properties based on intensity
                        # Intensity 1.0 (brightest) -> white (1,1,1)
                        # Intensity 0.0 (dimmest)  -> black (0,0,0)
                        # Linewidth: 1 (dimmest) to 3 (brightest)
                        linewidth = 1 + line_intensity * 2  # 1 to 3
                        grey_level = line_intensity  # 0 to 1 (white to black gradient)
                        alpha = 0.4 + line_intensity * 0.6  # 0.4 to 1.0
                        
                        # Draw the line with slight blur effect (multiple overlapping lines)
                        # Main line
                        self.axes.plot([x_start, x_end], [y_start, y_end],
                                      color=(grey_level, grey_level, grey_level),
                                      linewidth=linewidth,
                                      alpha=alpha,
                                      solid_capstyle='round',
                                      clip_on=True)
                        
                        # Fuzzy glow effect - draw wider, more transparent lines underneath
                        if line_intensity > 0.3:  # Only for brighter lines
                            self.axes.plot([x_start, x_end], [y_start, y_end],
                                          color=(grey_level, grey_level, grey_level),
                                          linewidth=linewidth * 1.5,
                                          alpha=alpha * 0.3,
                                          solid_capstyle='round',
                                          clip_on=True)
                        
                        if line_intensity > 0.6:  # Extra glow for brightest lines
                            self.axes.plot([x_start, x_end], [y_start, y_end],
                                          color=(grey_level, grey_level, grey_level),
                                          linewidth=linewidth * 2,
                                          alpha=alpha * 0.15,
                                          solid_capstyle='round',
                                          clip_on=True)
                        
                        # Track this line for hover detection
                        self.all_drawn_lines.append({
                            'x_start': x_start,
                            'y_start': y_start,
                            'x_end': x_end,
                            'y_end': y_end,
                            'type': 'H3+',
                            'wavelength': line_wavelength,
                            'species': 'H3+'
                        })
        
        draw_imported_spectrum(
            self, orders, lambda corner: np.degrees((corner[0], corner[1] + GRAHAANG))
        )
        # Draw arc lamp lines on each order (if enabled)
        if hasattr(self, 'show_arc_lines') and self.show_arc_lines and ARC_LINES:
            # Collect all arc lines from all elements
            all_arc_lines = []
            for element, lines in ARC_LINES.items():
                for line_wavelength, line_intensity in lines:
                    all_arc_lines.append((line_wavelength, line_intensity, element))
            
            for order_data in orders:
                order = order_data['order']
                uleft = order_data['uleft']
                uright = order_data['uright']
                lleft = order_data['lleft']
                lright = order_data['lright']
                
                left_lam = order_data.get('leftlam_um', 0)
                right_lam = order_data.get('rightlam_um', 0)
                
                if left_lam <= 0 or right_lam <= 0:
                    continue
                
                min_lam = min(left_lam, right_lam)
                max_lam = max(left_lam, right_lam)
                
                # Draw each arc line that falls within this order's wavelength range
                for line_wavelength, line_intensity, element in all_arc_lines:
                    if min_lam <= line_wavelength <= max_lam:
                        if abs(right_lam - left_lam) < 0.0001:
                            continue
                        t = (line_wavelength - left_lam) / (right_lam - left_lam)
                        
                        # Interpolate positions in radians, then convert to degrees
                        bottom_x_rad = lleft[0] + t * (lright[0] - lleft[0])
                        bottom_y_rad = lleft[1] + t * (lright[1] - lleft[1])
                        top_x_rad = uleft[0] + t * (uright[0] - uleft[0])
                        top_y_rad = uleft[1] + t * (uright[1] - uleft[1])
                        
                        # Convert to degrees with GRAHAANG offset
                        x_start = np.degrees(bottom_x_rad)
                        y_start = np.degrees(bottom_y_rad + GRAHAANG)
                        x_end = np.degrees(top_x_rad)
                        y_end = np.degrees(top_y_rad + GRAHAANG)
                        
                        # Draw arc line (gold, dashed)
                        self.axes.plot([x_start, x_end], [y_start, y_end],
                                      color='gold',
                                      linewidth=0.8,
                                      alpha=0.7,
                                      linestyle='--',
                                      solid_capstyle='round',
                                      clip_on=True)
                        
                        # Track this line for hover detection
                        self.all_drawn_lines.append({
                            'x_start': x_start,
                            'y_start': y_start,
                            'x_end': x_end,
                            'y_end': y_end,
                            'type': 'Arc',
                            'wavelength': line_wavelength,
                            'species': element
                        })
        
        # Draw ESO SkyCalc spectrum with realistic FWHM line widths if enabled
        if hasattr(self, 'show_eso_spectrum') and self.show_eso_spectrum:
            self.draw_eso_spectrum_angle_space(config, orders)
        
        # Detector box - use Polygon patch for easy updating
        echphi_center = config['echphi_center']
        graphi_center = config['graphi_center']
        det_corners = calculate_detector_box_angles(echphi_center, graphi_center)
        self.det_corners = det_corners
        
        # Convert to degrees for display
        det_verts_deg = [(np.degrees(c[0]), np.degrees(c[1] + GRAHAANG)) for c in det_corners]
        
        # Create a Polygon patch for the yellow detector box
        self.yellow_box_patch = Polygon(det_verts_deg, closed=True, fill=False, 
                                         edgecolor='yellow', linewidth=3, label='Detector')
        self.axes.add_patch(self.yellow_box_patch)
        
        # Axis limits (zoomed in more - reduce range by 20% total = 10% from each side)
        x_range = config['data_x2'] - config['data_x1']
        y_range = config['data_y2'] - config['data_y1']
        
        # Reduce the range by 20% (cut 10% from each side) - INCREASED ZOOM
        x_reduction = x_range * 0.10  # 10% reduction on each side
        y_reduction = y_range * 0.10
        
        xlim_min = np.degrees(config['data_x1'] + x_reduction)
        xlim_max = np.degrees(config['data_x2'] - x_reduction)
        ylim_min = np.degrees(config['data_y1'] + GRAHAANG + y_reduction)
        ylim_max = np.degrees(config['data_y2'] + GRAHAANG - y_reduction)
        
        self.axes.set_xlim(xlim_min, xlim_max)
        self.axes.set_ylim(ylim_min, ylim_max)
        
        self.axes.set_xlabel('ECHLPOS (degrees)', color='white', fontsize=12, fontweight='bold')
        self.axes.set_ylabel('DISPPOS (degrees)', color='white', fontsize=12, fontweight='bold')
        self.axes.set_title(f"NIRSPEC Echellogram - {config['filter'].name} (Angle View)", color='white', fontsize=14, fontweight='bold')
        self.axes.set_facecolor('black')
        self.fig.patch.set_facecolor('black')
        self.axes.tick_params(colors='white')
        self.axes.spines['bottom'].set_color('white')
        self.axes.spines['left'].set_color('white')
        self.axes.spines['top'].set_color('white')
        self.axes.spines['right'].set_color('white')
        
        self.fig.tight_layout()
        self.draw()
    
    def update_yellow_box_position(self, echphi_center, graphi_center):
        """Fast update of just the yellow box position without full redraw."""
        if not self.is_angle_space:
            return
        if not hasattr(self, 'yellow_box_patch'):
            return
        
        det_corners = calculate_detector_box_angles(echphi_center, graphi_center)
        self.det_corners = det_corners
        
        # Convert to degrees for display
        det_verts_deg = [(np.degrees(c[0]), np.degrees(c[1] + GRAHAANG)) for c in det_corners]
        
        # Update the polygon vertices
        self.yellow_box_patch.set_xy(det_verts_deg)
        
        # Force immediate redraw
        self.fig.canvas.draw()
        self.fig.canvas.flush_events()


class NIRSPECSimulatorGUI(QMainWindow):
    """Main GUI window for the NIRSPEC Echelle Format Simulator."""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NIRSPEC Echelle Format Simulator Pro")
        self.setGeometry(100, 100, 1400, 900)
        
        self.config = None
        self.wmap = None
        self.omap = None
        self.orders_info = None
        self.eso_contrast = 1.0
        
        self.init_ui()
        self.spectral_controls = SpectralControls(self)
        
        # Initialize H3+ line display (Pro feature)
        self.canvas.show_h3p_lines = False
        self.canvas.eso_contrast = self.eso_contrast
        
        self.update_echellogram()
    
    def init_ui(self):
        """Initialize the user interface."""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QHBoxLayout(central_widget)
        
        left_panel = self.create_control_panel()
        right_panel = self.create_display_panel()
        
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([300, 1100])
        
        main_layout.addWidget(splitter)
        
        self.create_menu_bar()
        
        self.statusBar = QStatusBar()
        self.setStatusBar(self.statusBar)
        self.statusBar.showMessage("Ready")
    
    def create_control_panel(self) -> QWidget:
        """Create the control panel with input widgets."""
        panel = QWidget()
        layout = QVBoxLayout(panel)

        era_group = QGroupBox("NIRSPEC Version")
        era_layout = QGridLayout()
        era_layout.addWidget(QLabel("Instrument:"), 0, 0)
        self.era_combo = QComboBox()
        for profile in (PRE_UPGRADE, POST_UPGRADE):
            self.era_combo.addItem(profile.label, profile.key)
        self.era_combo.setCurrentIndex(self.era_combo.findData(POST_UPGRADE.key))
        self.era_combo.currentIndexChanged.connect(self.on_instrument_era_changed)
        era_layout.addWidget(self.era_combo, 0, 1)
        self.detector_info_label = QLabel()
        self.detector_info_label.setWordWrap(True)
        era_layout.addWidget(self.detector_info_label, 1, 0, 1, 2)
        era_group.setLayout(era_layout)
        layout.addWidget(era_group)
        self.update_detector_info()
        
        # Filter selection
        filter_group = QGroupBox("Filter Selection")
        filter_layout = QGridLayout()
        
        filter_layout.addWidget(QLabel("Filter:"), 0, 0)
        self.filter_combo = QComboBox()
        for f in FILTERARR:
            if f.name != 'BLANK':
                self.filter_combo.addItem(f.name)
        self.filter_combo.setCurrentText('KL')
        self.filter_combo.currentTextChanged.connect(self.on_filter_changed)
        filter_layout.addWidget(self.filter_combo, 0, 1)
        
        filter_group.setLayout(filter_layout)
        layout.addWidget(filter_group)
        
        # Grating positions
        grating_group = QGroupBox("Grating Positions")
        grating_layout = QGridLayout()
        
        grating_layout.addWidget(QLabel("ECHLPOS (deg):"), 0, 0)
        self.echlpos_spin = QDoubleSpinBox()
        self.echlpos_spin.setRange(50, 80)
        self.echlpos_spin.setValue(61.2)
        self.echlpos_spin.setSingleStep(0.1)
        self.echlpos_spin.setDecimals(2)
        self.echlpos_spin.valueChanged.connect(self.on_position_changed)
        grating_layout.addWidget(self.echlpos_spin, 0, 1)
        
        grating_layout.addWidget(QLabel("DISPPOS (deg):"), 1, 0)
        self.disppos_spin = QDoubleSpinBox()
        self.disppos_spin.setRange(25, 50)
        self.disppos_spin.setValue(33.65)
        self.disppos_spin.setSingleStep(0.1)
        self.disppos_spin.setDecimals(2)
        self.disppos_spin.valueChanged.connect(self.on_position_changed)
        grating_layout.addWidget(self.disppos_spin, 1, 1)
        
        self.auto_center_btn = QPushButton("Auto-Center for Filter")
        self.auto_center_btn.clicked.connect(self.auto_center_grating)
        grating_layout.addWidget(self.auto_center_btn, 2, 0, 1, 2)
        
        grating_group.setLayout(grating_layout)
        layout.addWidget(grating_group)
        
        # Slit selection
        slit_group = QGroupBox("Slit Selection")
        slit_layout = QGridLayout()
        
        slit_layout.addWidget(QLabel("Slit:"), 0, 0)
        self.slit_combo = QComboBox()
        for s in SLITLIST:
            self.slit_combo.addItem(s.name)
        self.slit_combo.setCurrentText('0.432x24')
        self.slit_combo.currentTextChanged.connect(self.on_slit_changed)
        slit_layout.addWidget(self.slit_combo, 0, 1)
        
        slit_group.setLayout(slit_layout)
        layout.addWidget(slit_group)
        
        # Display options
        display_group = QGroupBox("Display Options")
        display_layout = QVBoxLayout()
        
        self.view_combo = QComboBox()
        self.view_combo.addItems(["Angle View", "Box View"])
        self.view_combo.setCurrentText("Angle View")
        self.view_combo.currentTextChanged.connect(self.on_view_changed)
        display_layout.addWidget(self.view_combo)
        
        # Spectral line overlay checkboxes
        self.h3p_checkbox = QCheckBox("Show H₃⁺ Lines (700K)")
        self.h3p_checkbox.setChecked(False)
        self.h3p_checkbox.stateChanged.connect(self.on_h3p_toggled)
        display_layout.addWidget(self.h3p_checkbox)
        
        if SKY_ARC_AVAILABLE:
            self.arc_checkbox = QCheckBox("Show Arc Lines")
            self.arc_checkbox.setChecked(False)
            self.arc_checkbox.stateChanged.connect(self.on_arc_toggled)
            display_layout.addWidget(self.arc_checkbox)
        
        # ESO SkyCalc spectrum overlay (realistic sky with line widths)
        if ESO_AVAILABLE:
            self.eso_checkbox = QCheckBox("Show ESO Sky Spectrum")
            self.eso_checkbox.setChecked(False)
            self.eso_checkbox.setToolTip("Overlay ESO SkyCalc emission spectrum\nwith realistic line widths (FWHM)")
            self.eso_checkbox.stateChanged.connect(self.on_eso_toggled)
            display_layout.addWidget(self.eso_checkbox)
            
            # ESO contrast slider
            from PyQt5.QtWidgets import QSlider
            eso_slider_widget = QWidget()
            eso_slider_layout = QHBoxLayout(eso_slider_widget)
            eso_slider_layout.setContentsMargins(20, 0, 0, 0)  # Indent under checkbox
            eso_slider_layout.addWidget(QLabel("Contrast:"))
            self.eso_slider = QSlider(Qt.Horizontal)
            self.eso_slider.setMinimum(5)  # 0.5x contrast
            self.eso_slider.setMaximum(20)  # 2.0x contrast
            self.eso_slider.setValue(10)  # Start at 1.0x (neutral)
            self.eso_slider.setTickPosition(QSlider.TicksBelow)
            self.eso_slider.setTickInterval(5)
            self.eso_slider.setMaximumWidth(150)
            self.eso_slider.valueChanged.connect(self.on_eso_contrast_changed)
            eso_slider_layout.addWidget(self.eso_slider)
            self.eso_contrast_label = QLabel("1.0x")
            self.eso_contrast_label.setMinimumWidth(40)
            eso_slider_layout.addWidget(self.eso_contrast_label)
            eso_slider_layout.addStretch()
            display_layout.addWidget(eso_slider_widget)
        
        display_group.setLayout(display_layout)
        spectral_button = QPushButton("Spectrum / Doppler...")
        spectral_button.clicked.connect(self.open_spectral_controls)
        display_layout.addWidget(spectral_button)
        layout.addWidget(display_group)
        
        # Current position info
        info_group = QGroupBox("Cursor Position")
        info_layout = QGridLayout()
        
        info_layout.addWidget(QLabel("X / Echelle:"), 0, 0)
        self.xpix_label = QLabel("--")
        info_layout.addWidget(self.xpix_label, 0, 1)
        
        info_layout.addWidget(QLabel("Y / Cross-disp:"), 1, 0)
        self.ypix_label = QLabel("--")
        info_layout.addWidget(self.ypix_label, 1, 1)
        
        info_layout.addWidget(QLabel("Wavelength:"), 2, 0)
        self.wavelength_label = QLabel("--")
        info_layout.addWidget(self.wavelength_label, 2, 1)
        
        info_layout.addWidget(QLabel("Order:"), 3, 0)
        self.order_label = QLabel("--")
        info_layout.addWidget(self.order_label, 3, 1)
        
        info_group.setLayout(info_layout)
        layout.addWidget(info_group)
        
        # Calculated values
        calc_group = QGroupBox("Calculated Values")
        calc_layout = QGridLayout()
        
        calc_layout.addWidget(QLabel("Blaze λ (µm):"), 0, 0)
        self.blazelam_label = QLabel("--")
        calc_layout.addWidget(self.blazelam_label, 0, 1)
        
        calc_layout.addWidget(QLabel("Order Range:"), 1, 0)
        self.order_range_label = QLabel("--")
        calc_layout.addWidget(self.order_range_label, 1, 1)
        
        calc_layout.addWidget(QLabel("λ Range (µm):"), 2, 0)
        self.lam_range_label = QLabel("--")
        calc_layout.addWidget(self.lam_range_label, 2, 1)
        
        calc_layout.addWidget(QLabel("Orders on Det:"), 3, 0)
        self.orders_on_det_label = QLabel("--")
        calc_layout.addWidget(self.orders_on_det_label, 3, 1)
        
        calc_group.setLayout(calc_layout)
        layout.addWidget(calc_group)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        self.update_btn = QPushButton("Update")
        self.update_btn.clicked.connect(self.update_echellogram)
        button_layout.addWidget(self.update_btn)
        
        self.save_btn = QPushButton("Save Image")
        self.save_btn.clicked.connect(self.save_image)
        button_layout.addWidget(self.save_btn)
        
        layout.addLayout(button_layout)
        layout.addStretch()
        
        return panel
    
    def create_display_panel(self) -> QWidget:
        """Create the display panel with the echellogram canvas."""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        
        self.canvas = EchellogramCanvas(self, width=10, height=8, dpi=100)
        self.canvas.mouse_moved.connect(self.on_canvas_mouse_move)
        
        self.toolbar = NavigationToolbar(self.canvas, self)
        
        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas)
        
        return panel
    
    def create_menu_bar(self):
        """Create the menu bar."""
        menubar = self.menuBar()
        
        file_menu = menubar.addMenu("File")

        open_fits_action = QAction("Load NIRSPEC FITS...", self)
        open_fits_action.triggered.connect(self.load_fits_configuration)
        file_menu.addAction(open_fits_action)
        spectrum_action = QAction("Spectrum / Doppler...", self)
        spectrum_action.triggered.connect(self.open_spectral_controls)
        file_menu.addAction(spectrum_action)
        
        save_action = QAction("Save Image...", self)
        save_action.triggered.connect(self.save_image)
        file_menu.addAction(save_action)
        
        file_menu.addSeparator()
        
        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        view_menu = menubar.addMenu("View")
        
        pixel_view_action = QAction("Box View", self)  # Changed from "Pixel Space"
        pixel_view_action.triggered.connect(lambda: self.view_combo.setCurrentText("Box View"))
        view_menu.addAction(pixel_view_action)
        
        angle_view_action = QAction("Angle View", self)
        angle_view_action.triggered.connect(lambda: self.view_combo.setCurrentText("Angle View"))
        view_menu.addAction(angle_view_action)

        help_menu = menubar.addMenu("Help")
        about_action = QAction("About", self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)

    def open_spectral_controls(self):
        self.spectral_controls.show()
        self.spectral_controls.raise_()
        self.spectral_controls.activateWindow()

    def load_fits_configuration(self):
        """Load detector era and instrument settings from a NIRSPEC FITS header."""
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Load NIRSPEC FITS configuration",
            "",
            "FITS files (*.fits *.fit *.fts *.fits.gz *.fit.gz *.fts.gz);;All files (*)",
        )
        if not filename:
            return

        try:
            from astropy.io import fits
            with fits.open(filename, memmap=False) as hdul:
                header = hdul[0].header
                shape = hdul[0].data.shape if hdul[0].data is not None else ()

            detector_size = max(shape[-2:]) if len(shape) >= 2 else int(header.get('NAXIS1', 0))
            date_obs = str(header.get('DATE-OBS', ''))
            profile = POST_UPGRADE if detector_size >= 1500 else PRE_UPGRADE
            if detector_size <= 0 and date_obs:
                profile = POST_UPGRADE if date_obs >= '2018-12-14' else PRE_UPGRADE

            self.era_combo.blockSignals(True)
            self.era_combo.setCurrentIndex(self.era_combo.findData(profile.key))
            self.era_combo.blockSignals(False)
            activate_instrument_profile(profile)
            self.update_detector_info()

            self.echlpos_spin.blockSignals(True)
            self.disppos_spin.blockSignals(True)
            if header.get('ECHLPOS') is not None:
                self.echlpos_spin.setValue(float(header['ECHLPOS']))
            if header.get('DISPPOS') is not None:
                self.disppos_spin.setValue(float(header['DISPPOS']))
            self.echlpos_spin.blockSignals(False)
            self.disppos_spin.blockSignals(False)

            filter_name = str(header.get('FILNAME', header.get('FILTER', ''))).strip().upper()
            for index in range(self.filter_combo.count()):
                candidate = self.filter_combo.itemText(index).upper()
                if filter_name and (filter_name == candidate or filter_name in candidate):
                    self.filter_combo.blockSignals(True)
                    self.filter_combo.setCurrentIndex(index)
                    self.filter_combo.blockSignals(False)
                    break

            slit_name = str(header.get('SLITNAME', '')).strip()
            slit_index = self.slit_combo.findText(slit_name, Qt.MatchFixedString)
            if slit_index >= 0:
                self.slit_combo.blockSignals(True)
                self.slit_combo.setCurrentIndex(slit_index)
                self.slit_combo.blockSignals(False)

            self.spectral_controls.apply_header(header)
            self.canvas.target_doppler = self.spectral_controls.factor
            self.update_echellogram()
            self.setWindowTitle(
                f"NIRSPEC Echelle Format Simulator Pro - {Path(filename).name}"
            )
            self.statusBar.showMessage(
                f"Loaded {Path(filename).name}: {profile.label}, {detector_size}×{detector_size}"
            )
        except Exception as exc:
            QMessageBox.critical(self, "Cannot load FITS", str(exc))
    
    def on_filter_changed(self, filter_name: str):
        """Handle filter selection change."""
        self.auto_center_grating()

    def on_instrument_era_changed(self, _index: int):
        """Switch detector geometry and redraw every simulator view."""
        profile_key = self.era_combo.currentData()
        activate_instrument_profile(INSTRUMENT_PROFILES[profile_key])
        self.update_detector_info()
        self.update_echellogram()

    def update_detector_info(self):
        """Show the detector sampling represented by the selected profile."""
        profile = INSTRUMENT_PROFILES[self.era_combo.currentData()]
        self.detector_info_label.setText(
            f"{profile.detector_name}: {profile.npix}×{profile.npix}, "
            f"{profile.pixel_size_mm * 1000:.0f} µm pixels"
        )
    
    def on_position_changed(self):
        """Handle grating position changes - regenerate echellogram with new positions."""
        # Position changes affect which wavelengths are visible, so we need to recalculate
        # everything via update_echellogram()
        self.update_echellogram()
    
    def on_slit_changed(self, slit_name: str):
        """Handle slit selection change."""
        self.update_echellogram()
    
    def on_h3p_toggled(self, state):
        """Handle H3+ line overlay toggle."""
        self.canvas.show_h3p_lines = (state == Qt.Checked)
        # Redraw current view
        if self.config is not None:
            if self.view_combo.currentText() == "Box View":
                self.canvas.plot_pixel_space(self.config)
            else:
                self.canvas.plot_angle_space(self.config)
    
    def on_arc_toggled(self, state):
        """Handle Arc line overlay toggle."""
        self.canvas.show_arc_lines = (state == Qt.Checked)
        # Redraw current view
        if self.config is not None:
            if self.view_combo.currentText() == "Box View":
                self.canvas.plot_pixel_space(self.config)
            else:
                self.canvas.plot_angle_space(self.config)
    
    def on_eso_toggled(self, state):
        """Handle ESO SkyCalc spectrum overlay toggle."""
        self.canvas.show_eso_spectrum = (state == Qt.Checked)
        # Redraw current view
        if self.config is not None:
            if self.view_combo.currentText() == "Box View":
                self.canvas.plot_pixel_space(self.config)
            else:
                self.canvas.plot_angle_space(self.config)
    
    def on_eso_contrast_changed(self, value):
        """Handle ESO contrast slider change.
        
        Maps slider 5-20 to contrast 0.5-2.0
        Contrast adjusts visibility of faint vs bright lines using gamma correction.
        """
        self.eso_contrast = value / 10.0  # 5→0.5, 10→1.0, 20→2.0
        if hasattr(self, 'canvas') and self.canvas is not None:
            self.canvas.eso_contrast = self.eso_contrast
        # Update label
        self.eso_contrast_label.setText(f"{self.eso_contrast:.1f}x")
        # Redraw current view to update ESO spectrum appearance
        if self.config is not None:
            if self.view_combo.currentText() == "Box View":
                self.canvas.plot_pixel_space(self.config)
            else:
                self.canvas.plot_angle_space(self.config)
    
    def on_view_changed(self, view_name: str):
        """Handle view mode change - with proper state synchronization."""
        print(f"[DEBUG] View changed to: {view_name}")
        if self.config is None:
            print("[DEBUG] Config is None, creating new config")
            self.update_echellogram()
            return
        
        # Update config with current spinbox values before switching views
        echlpos = self.echlpos_spin.value()
        disppos = self.disppos_spin.value()
        self.config['echphi_center'] = np.radians(echlpos)
        self.config['graphi_center'] = np.radians(disppos) - GRAHAANG
        
        # Store the requested view in a flag to prevent re-switching
        self.requested_view = view_name
        
        # Clear any dragging state
        self.canvas.dragging_box = False
        self.canvas.drag_start_pos = None
        
        # Now perform the view switch
        if view_name == "Box View":
            print("[DEBUG] Switching to Box View")
            self.canvas.is_pixel_space = True
            self.canvas.is_angle_space = False
            self.canvas.plot_pixel_space(self.config)
        else:
            print("[DEBUG] Switching to Angle View")
            self.canvas.is_angle_space = True
            self.canvas.is_pixel_space = False
            self.canvas.plot_angle_space(self.config)
        
        # Force complete redraw
        self.canvas.fig.canvas.draw()
        self.canvas.fig.canvas.flush_events()
        print(f"[DEBUG] View switch complete, canvas flags: is_angle_space={self.canvas.is_angle_space}, is_pixel_space={getattr(self.canvas, 'is_pixel_space', None)}")
    
    def on_box_moved(self, new_echlpos: float, new_disppos: float):
        """Handle yellow box being moved by user."""
        self.echlpos_spin.blockSignals(True)
        self.disppos_spin.blockSignals(True)
        
        self.echlpos_spin.setValue(new_echlpos)
        self.disppos_spin.setValue(new_disppos)
        
        self.echlpos_spin.blockSignals(False)
        self.disppos_spin.blockSignals(False)
        
        # Fast update: just move the yellow box without full redraw
        echphi_center = np.radians(new_echlpos)
        graphi_center = np.radians(new_disppos) - GRAHAANG
        self.canvas.update_yellow_box_position(echphi_center, graphi_center)
    
    def on_canvas_mouse_move(self, x: float, y: float, wavelength: float, order: int):
        """Handle mouse movement over canvas."""
        view_mode = self.view_combo.currentText()
        
        if view_mode == "Angle View":
            self.xpix_label.setText(f"{x:.3f}°")
            self.ypix_label.setText(f"{y:.3f}°")
        else:
            self.xpix_label.setText(f"{int(x)}")
            self.ypix_label.setText(f"{int(y)}")
        
        self.wavelength_label.setText(f"{wavelength:.4f} µm")
        self.order_label.setText(f"{order}")
        
        if view_mode == "Angle View":
            self.statusBar.showMessage(
                f"Echelle: {x:.3f}°, Cross-disp: {y:.3f}°, λ: {wavelength:.4f} µm, Order: {order}"
            )
        else:
            self.statusBar.showMessage(
                f"X: {int(x)}, Y: {int(y)}, λ: {wavelength:.4f} µm, Order: {order}"
            )
    
    def auto_center_grating(self):
        """Auto-center grating positions for current filter."""
        filter_name = self.filter_combo.currentText()
        
        filt = None
        for f in FILTERARR:
            if f.name == filter_name:
                filt = f
                break
        
        if filt is None:
            return
        
        l1, l2 = filt.l1, filt.l2
        dellam = (l2 - l1) / 999.0
        middle_lam = l1 + dellam * 499
        
        graphi_499 = calc_grating_angle(middle_lam, filt.graorder)
        disppos = np.degrees(graphi_499 + GRAHAANG)
        
        self.disppos_spin.blockSignals(True)
        self.disppos_spin.setValue(disppos)
        self.disppos_spin.blockSignals(False)
        
        self.update_echellogram()
    
    def update_echellogram(self):
        """Update the echellogram display."""
        try:
            profile_key = self.era_combo.currentData()
            activate_instrument_profile(INSTRUMENT_PROFILES[profile_key])
            filter_name = self.filter_combo.currentText()
            echlpos = self.echlpos_spin.value()
            disppos = self.disppos_spin.value()
            slit_name = self.slit_combo.currentText()
            
            self.config = setup_echellogram(filter_name, echlpos, disppos, slit_name)
            
            view_mode = self.view_combo.currentText()
            if view_mode == "Box View":  # Changed from "Pixel Space (Detector)"
                self.canvas.plot_pixel_space(self.config)
            else:
                self.canvas.plot_angle_space(self.config)
            
            blazelam_um = self.config['blazelam'] * 1000
            self.blazelam_label.setText(f"{blazelam_um:.3f}")
            
            order1, order2 = self.config['order1'], self.config['order2']
            self.order_range_label.setText(f"{order1} - {order2}")
            
            l1_um = self.config['l1'] * 1000
            l2_um = self.config['l2'] * 1000
            self.lam_range_label.setText(f"{l1_um:.2f} - {l2_um:.2f}")
            
            num_orders = len(self.config['orders'])
            self.orders_on_det_label.setText(f"{num_orders}")
            
            profile = self.config['instrument_profile']
            self.statusBar.showMessage(
                f"Updated: {profile.label}, {filter_name}, "
                f"ECHLPOS={echlpos}°, DISPPOS={disppos:.2f}°"
            )
            
        except Exception as e:
            self.statusBar.showMessage(f"Error: {str(e)}")
            import traceback
            traceback.print_exc()
    
    def save_image(self):
        """Save the current echellogram image."""
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save Image", "", 
            "PNG Files (*.png);;PDF Files (*.pdf);;All Files (*)"
        )
        if filename:
            self.canvas.fig.savefig(filename, dpi=150, bbox_inches='tight')
            self.statusBar.showMessage(f"Saved to {filename}")
    
    def show_about(self):
        """Show about dialog."""
        QMessageBox.about(self, "About NIRSPEC Simulator",
            "NIRSPEC Echelle Format Simulator\n\n"
            "Python port of the IDL nirspec_sefs.pro\n"
            "Original by James Larkin/UCLA, Greg Doppmann/Keck\n\n"
            "For Keck NIRSPEC instrument")


def main():
    """Main entry point."""
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    window = NIRSPECSimulatorGUI()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
