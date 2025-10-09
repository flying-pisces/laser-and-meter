import numpy as np
import numpy.typing as npt


def mzi(t: npt.NDArray[np.float64], mu: float, nu: float, phi: float) -> npt.NDArray[np.float64]:
    """
    Evaluate the ideal, lossless sinusoidally modulated MZI model.

    V(t) = V_drive * cos(omega*t + phi) + V_bias
         = (nu * Vpi) * cos(omega*t + phi) + (mu * Vpi)

    Args:
        t (array): omega*t, radians, e.g. linspace(0,2*pi)
        mu (float): DC bias point, delta V / Vpi
        nu (float): AC drive amplitude, V / Vpi
        phi (float): phase
    Returns:
        array: optical power between 0 and 1
    """
    y = np.cos(0.5 * np.pi * (nu * np.cos(t + phi) + mu)) ** 2
    return y


def mzi_model(
    t: npt.NDArray[np.float64],
    mu: float,
    nu: float,
    phi: float,
    ampl: float,
    bias: float,
    std: float | None = None,
) -> npt.NDArray[np.float64]:
    """
    Evaluate "realistic" MZI model with variable amplitude, bias,
    and optional noise.

    If std is not None, white noise will be added to the output.

    Args:
        t (array): omega*t, radians, e.g. linspace(0,2*pi)
        mu (float): DC bias point, delta V / Vpi
        nu (float): AC drive amplitude, V / Vpi
        phi (float): phase
        ampl (float): scale factor multiplying ideal MZI model
        bias (float): offset added to ideal MZI model after scaling
        std (float|None): standard deviation of noise
    Returns:
        array: optical power
    """
    y0 = ampl * mzi(t, mu, nu, phi) + bias

    if std is not None:
        noise = std * np.random.randn(len(t))
        y0 += noise

    return y0


def v_over_vpi(mzi_intensity: np.floating) -> float:
    """
    Find nu where cos(0.5*pi*nu)**2 == mzi_intensity. This inverts the MZI
    power transmission function.

    nu is interpreted as V/Vpi.

    Args:
        mzi_intensity (float): value in [0, 1]
    Returns:
        V/V_pi, between 0 and 1

    Example:
        >>> v_over_vpi(0.0)
        1.0

        >>> v_over_vpi(0.5)
        0.5

        >>> v_over_vpi(1.0)
        0.0

    """
    assert mzi_intensity > -1e-4 and mzi_intensity < 1 + 1e-4

    intensity_clipped = np.clip(2 * mzi_intensity - 1, -1, 1)
    v_normalized = np.arccos(intensity_clipped) / np.pi

    return float(v_normalized)


# def applied_voltage(
#     t: float | np.ndarray,
#     mu: float,
#     nu: float,
#     phi: float,
#     nu2: float = 0,
#     phi2: float = 0,
# ):
#     """
#     Calculate the applied voltage in units of Vpi:

#         v_drive = nu * np.cos(t + phi) + mu

#     Args:
#         t (array): omega*t, radians, e.g. linspace(0,2*pi)
#         mu (float): DC bias point, delta V / Vpi
#         nu (float): AC drive amplitude, V / Vpi
#         phi (float): phase
#     Returns:
#         Vdrive / Vpi
#     """
#     v_drive = nu * np.cos(t + phi) + mu + nu2 * np.cos(2 * t + phi2)
#     return v_drive


# def mzi_optical(v_applied: np.ndarray, ampl: float, bias: float, std=None) -> np.ndarray:
#     """
#     Calculate optical power from MZI:

#         P = ampl * cos(v_applied)**2 + bias + noise

#     Args:
#         v_applied: voltage in units of V-pi
#         ampl: leading factor for output
#         bias: additive offset to output
#         std: standard deviation of additive noise
#     Returns:
#         optical signal
#     """

#     p = ampl * np.cos(v_applied) ** 2 + bias
#     if std is not None:
#         p += std * np.random.randn(len(p))
#     return p
