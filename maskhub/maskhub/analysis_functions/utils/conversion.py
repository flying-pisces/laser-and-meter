import numpy as np
import re

from .constants import C_MPS, SIGNAL_WAVELENGTH_NM


def make_key_safe(s):
    return re.sub(r'[^a-zA-Z0-9]', '_', s)


def wavelength_m_to_frequency_THz(wavelength_m):
    return C_MPS / wavelength_m / 1e12


def frequency_THz_to_wavelength_m(frequency_THz):
    return C_MPS / frequency_THz / 1e12


def _mW_to_dBm(power_mW):
    return 10 * np.log10(power_mW)


def _dBm_to_mW(power_dBm):
    return 10 ** (power_dBm / 10)


def dnm_to_dTHz(dx, x_center=SIGNAL_WAVELENGTH_NM):
    return C_MPS * dx / x_center ** 2 * 1e-3


def dTHz_to_dnm(df, f_center=C_MPS / SIGNAL_WAVELENGTH_NM * 1e-3):
    return C_MPS * df / f_center ** 2 * 1e-3
