"""
Load ESO SkyCalc emission line catalog from downloaded data.

This module provides access to the high-resolution (R=100,000) ESO SkyCalc
atmospheric emission spectrum covering 0.95-5.0 microns with airmass=1.4.
Multiple files cover different wavelength ranges and are stitched together.
"""

import numpy as np
from pathlib import Path
from scipy.signal import find_peaks
from scipy.ndimage import gaussian_filter1d

# Path to the emission data
SKYCALC_DIR = Path(__file__).parent / "skycalc_output"

# Multiple files covering different wavelength ranges
EMISSION_FILES = {
    "Y_band": SKYCALC_DIR / "skycalc_0.95-1.15um_R100k_AM1.4_emission.txt",
    "J_band_short": SKYCALC_DIR / "skycalc_1.05-1.40um_R100k_AM1.4_emission.txt",
    "H_band": SKYCALC_DIR / "skycalc_1.35-1.85um_R100k_AM1.4_emission.txt",
    "K_band_short": SKYCALC_DIR / "skycalc_1.80-2.70um_R100k_AM1.4_emission.txt",
    "K_L_band": SKYCALC_DIR / "skycalc_2.0-5.0um_R100k_AM1.4_emission.txt",
}


def load_skycalc_spectrum(wl_min=0.95, wl_max=5.5):
    """
    Load the FULL continuous spectrum from SkyCalc data for smooth plotting.
    
    This returns all wavelength/flux points as arrays (not just detected peaks),
    enabling smooth connected-line plotting. Stitches together multiple files
    covering different wavelength ranges.
    
    Parameters
    ----------
    wl_min : float
        Minimum wavelength to load in microns (default: 0.95)
    wl_max : float
        Maximum wavelength to load in microns (default: 5.5)
    
    Returns
    -------
    wavelength : np.ndarray
        Wavelength array in microns
    flux : np.ndarray
        Flux/emission array (arbitrary units)
    """
    all_wavelength = []
    all_emission = []
    
    # Load each file that overlaps the requested range
    for band_name, file_path in EMISSION_FILES.items():
        if not file_path.exists():
            continue
            
        # Parse wavelength range from filename
        filename = file_path.stem  # e.g., "skycalc_0.95-1.15um_R100k_AM1.4_emission"
        parts = filename.split('_')
        if len(parts) > 1:
            wl_range = parts[1].replace('um', '')
            try:
                file_wl_min, file_wl_max = map(float, wl_range.split('-'))
                # Check if this file overlaps our requested range
                if file_wl_max < wl_min or file_wl_min > wl_max:
                    continue  # No overlap
            except:
                pass  # Can't parse range, load anyway
        
        # Load emission data
        data = np.loadtxt(file_path)
        wavelength = data[:, 0]  # microns
        emission = data[:, 1]    # photons/s/m^2/um/arcsec^2
        
        # Filter to requested range
        mask = (wavelength >= wl_min) & (wavelength <= wl_max)
        wavelength = wavelength[mask]
        emission = emission[mask]
        
        if len(wavelength) > 0:
            all_wavelength.append(wavelength)
            all_emission.append(emission)
    
    if not all_wavelength:
        print(f"WARNING: No ESO SkyCalc emission files found in range {wl_min:.2f}-{wl_max:.2f} µm")
        return np.array([]), np.array([])
    
    # Concatenate and sort by wavelength
    combined_wavelength = np.concatenate(all_wavelength)
    combined_emission = np.concatenate(all_emission)
    
    sort_idx = np.argsort(combined_wavelength)
    combined_wavelength = combined_wavelength[sort_idx]
    combined_emission = combined_emission[sort_idx]
    
    # Remove duplicates (keep average in overlap regions)
    unique_wl = []
    unique_em = []
    current_wl = None
    wl_group = []
    em_group = []
    
    for wl, em in zip(combined_wavelength, combined_emission):
        if current_wl is None or abs(wl - current_wl) < 1e-6:
            current_wl = wl
            wl_group.append(wl)
            em_group.append(em)
        else:
            # Save average of group
            unique_wl.append(np.mean(wl_group))
            unique_em.append(np.mean(em_group))
            # Start new group
            current_wl = wl
            wl_group = [wl]
            em_group = [em]
    
    # Don't forget last group
    if wl_group:
        unique_wl.append(np.mean(wl_group))
        unique_em.append(np.mean(em_group))
    
    final_wavelength = np.array(unique_wl)
    final_emission = np.array(unique_em)
    
    print(f"ESO Spectrum loaded: {len(final_wavelength)} points, {final_wavelength.min():.3f}-{final_wavelength.max():.3f} µm")
    
    return final_wavelength, final_emission


def load_skycalc_lines(min_percentile=50, distance=3, target_resolution=None):
    """
    Load emission lines from ESO SkyCalc data across all wavelength ranges.
    
    Parameters
    ----------
    min_percentile : float
        Percentile threshold for line detection (50 = top 50% brightest)
    distance : int
        Minimum distance between peaks in pixels (3 = ~0.006 nm spacing)
    target_resolution : float, optional
        Target spectral resolution R (lambda/delta_lambda).
        If provided, smooths the R=100k catalog to match your data.
        Example: R=25000 for NIRSPEC, R=5000 for lower-res data.
        
    Returns
    -------
    lines : list of tuples
        List of (wavelength_um, relative_intensity) tuples
        Intensities are normalized to 0-100 scale
    """
    # Load full spectrum
    wavelength, emission = load_skycalc_spectrum()
    
    if len(wavelength) == 0:
        print("WARNING: Could not load ESO SkyCalc emission data")
        return []
    
    # Smooth to target resolution if specified
    if target_resolution is not None and target_resolution > 0:
        catalog_resolution = 100000
        if target_resolution < catalog_resolution:
            mean_wavelength = np.mean(wavelength)
            delta_lambda_per_pixel = np.median(np.diff(wavelength))
            fwhm_target = mean_wavelength / target_resolution
            fwhm_catalog = mean_wavelength / catalog_resolution
            fwhm_smooth = np.sqrt(max(0, fwhm_target**2 - fwhm_catalog**2))
            sigma_pixels = fwhm_smooth / (2.355 * delta_lambda_per_pixel)
            
            emission = gaussian_filter1d(emission, sigma=sigma_pixels)
            print(f"  Smoothed from R={catalog_resolution} to R={target_resolution} (sigma={sigma_pixels:.1f} pixels)")
    
    # Detect emission lines (peaks in the spectrum)
    threshold = np.percentile(emission, min_percentile)
    peaks, properties = find_peaks(emission, height=threshold, distance=distance)
    
    # Extract peak wavelengths and intensities
    peak_wavelengths = wavelength[peaks]
    peak_intensities = emission[peaks]
    
    # Normalize intensities to 0-100 scale
    max_intensity = np.max(peak_intensities)
    peak_intensities_norm = (peak_intensities / max_intensity) * 100.0
    
    # Create list of (wavelength, intensity) tuples
    lines = list(zip(peak_wavelengths, peak_intensities_norm))
    
    print(f"Loaded {len(lines)} emission lines from ESO SkyCalc data")
    print(f"  Wavelength range: {wavelength.min():.4f} - {wavelength.max():.4f} µm")
    print(f"  Threshold: >{min_percentile}th percentile")
    
    return lines


def get_lines_in_range(wl_min, wl_max, lines=None):
    """
    Get emission lines within a wavelength range.
    
    Parameters
    ----------
    wl_min : float
        Minimum wavelength in microns
    wl_max : float
        Maximum wavelength in microns
    lines : list, optional
        Pre-loaded line list. If None, will load from file.
        
    Returns
    -------
    filtered_lines : list of tuples
        Lines within the specified range
    """
    if lines is None:
        lines = load_skycalc_lines()
    
    filtered = [(wl, intensity) for wl, intensity in lines 
                if wl_min <= wl <= wl_max]
    
    return filtered


# Load lines on module import for convenience (no smoothing by default)
try:
    SKYCALC_LINES = load_skycalc_lines(min_percentile=50, distance=3, target_resolution=None)
except Exception as e:
    print(f"Failed to load ESO SkyCalc lines: {e}")
    SKYCALC_LINES = []
