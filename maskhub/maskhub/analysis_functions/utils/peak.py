import numpy as np
from scipy.signal import find_peaks


def wl_to_freq(wl):
    """
    Convert wavelength (m) to frequency (Hz)
    """
    c = 299792458
    freq = c/wl
    return freq


def dBm_to_mW(dBm):
    """
    Convert dBm to mW
    """
    mW = 10 ** (dBm/10)
    return mW


def remove_gc_envelope_dB(y, poly_order=3):
    """
    remove GC envelope dB scale
    """
    x = np.arange(len(y))
    p = np.polyfit(x, y, poly_order)
    y_f = y - np.polyval(p, x)
    return y_f


def remove_gc_envelope(y, poly_order=11):
    """
    remove GC envelope linear scale
    """
    x = np.arange(len(y))
    p = np.polyfit(x, y, poly_order)
    y_f = y/np.polyval(p, x)
    return y_f


def filter_threshold(y, threshold=-4):
    """
    remove gc envelope signal under threshold
    """
    x_fit = np.arange(len(y))
    p = np.polyfit(x_fit, y, 11)
    y_fit = np.polyval(p, x_fit)
    y_filtered = y[y_fit > max(y_fit) + threshold]
    return y_filtered


def find_resonances(y, er_threshold=0.01, fsr_min_point=1):
    """
    peak finding function, Here, we run scipy peak finding function twice.
    The first one is to estimate FSR and the second one is to find all peaks.
    """
    y_fil = filter_threshold(y, threshold=-3)
    y_fil = remove_gc_envelope_dB(y_fil, 10)
    peak_guess, properties = find_peaks(-y_fil, height=er_threshold, width=1, distance=fsr_min_point)
    peak_guess = peak_guess[~np.isnan(peak_guess)]
    fsr_estimate = np.diff(peak_guess)
    fsr_guess = np.median(fsr_estimate)

    y = remove_gc_envelope_dB(y, 10)
    peak, properties2 = find_peaks(-y, height=er_threshold/5, distance=fsr_guess*0.8)
    return peak, properties
