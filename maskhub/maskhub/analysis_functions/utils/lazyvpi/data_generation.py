import numpy as np


def good_timestep(
    vpp_over_vpi: float,
    rf_freq_Hz: float,
    samples_per_fringe: float,
) -> float:
    """
    Calculate a timestep for synthetic data, providing a minimum sample rate per complete
    optical fringe of the MZI.

    Why: a lot of the time we want to generate some fake data, like

        t = np.linspace(0, T, num_points)
        v = (np.pi*vpp / 2*vpi) * np.cos(2*np.pi*rf_freq_Hz*t + phi)

    which resembles an experiment we might actually care about. So, what T and num_points do we
    choose? This depends on driving conditions.

     - Underdriven (vpp < vpi): we don't traverse a full MZI fringe, but still want to resolve
       each MZI oscillation by a certain number of points
     - vpp comparable to vpi: we see about one MZI fringe per RF cycle
     - Overdriven (vpp > vpi): we see several MZI fringes, and the briefest fringes (skinniest)
       correspond to the fastest-changing voltage

    In the cases where vpp <= vpi, the sample rate can be determined by the RF frequency alone.
    But in cases where vpp > vpi, the sample rate depends on the varying widths of optical fringes.
    This function takes care of that.

    Note: at vpp_over_vpi = 1.0, you will get roughly twice as many samples per fringe

    Args:
        vpp_over_vpi: peak-to-peak driving voltage amplitude normalized to vpi
        rf_freq_Hz: frequency of RF signal
        samples_per_fringe: number of output points in the briefest optical fringe (where V is changing
            most rapidly)
        num_rf_periods: number of full RF cycles in generated data; can be fractional
        v_bias_over_vpi: bias voltage added to oscillating voltage
        phase_rad: phase shift for applied voltage
    Returns:
        timestep (s)

    Example:

        Underdriven:

        >>> good_timestep(vpp_over_vpi=0.1, rf_freq_Hz=1.0, samples_per_fringe=10)
        0.1

        Overdriven: vpp is large, and the fastest effective optical fringe frequency
        is 0.5 * (vpp/vpi) * pi * f.

        >>> rf_freq_Hz = 1.0
        >>> vpp_over_vpi = 10
        >>> samples_per_fringe = 10
        >>> dt = good_timestep(vpp_over_vpi, rf_freq_Hz, samples_per_fringe)
        >>> max_fringe_Hz = 0.5*vpp_over_vpi*np.pi*rf_freq_Hz
        >>> min_fringe_period = 1.0 / max_fringe_Hz
        >>> np.testing.assert_allclose(10*dt, min_fringe_period)
    """
    dt_s_overdriven = 2 / (np.pi * vpp_over_vpi * rf_freq_Hz * samples_per_fringe)
    dt_s_underdriven = 1.0 / (rf_freq_Hz * samples_per_fringe)

    dt_s = min(dt_s_underdriven, dt_s_overdriven)

    return dt_s


# def generate_v_applied(
#     vpp_over_vpi: float,
#     rf_freq_Hz: float,
#     samples_per_fringe: float,
#     num_rf_periods: float = 1.0,
#     v_bias_over_vpi: float = 0.0,
#     phase_rad: float = 0.0,
# ) -> tuple[np.ndarray, np.ndarray]:
#     """
#     Convenience function to generate an applied voltage vs. time respecting a minimum sample rate
#     for optical fringes of the MZI.

#     Why: a lot of the time we want to generate some fake data, like

#         t = np.linspace(0, T, num_points)
#         v = (np.pi*vpp / 2*vpi) * np.cos(2*np.pi*rf_freq_Hz*t + phi)

#     which resembles an experiment we might actually care about. So, what T and num_points do we
#     choose? This depends on driving conditions.

#      - Underdriven (vpp < vpi): we don't traverse a full MZI fringe, but still want to resolve
#        each MZI oscillation by a certain number of points
#      - vpp comparable to vpi: we see about one MZI fringe per RF cycle
#      - Overdriven (vpp > vpi): we see several MZI fringes, and the briefest fringes (skinniest)
#        correspond to the fastest-changing voltage

#     In the cases where vpp <= vpi, the sample rate can be determined by the RF frequency alone.
#     But in cases where vpp > vpi, the sample rate depends on the varying widths of optical fringes.
#     This function takes care of that.

#     Note: at vpp_over_vpi = 1.0, you will get roughly twice as many samples per fringe

#     Args:
#         vpp_over_vpi: peak-to-peak driving voltage amplitude normalized to vpi
#         rf_freq_Hz: frequency of RF signal
#         samples_per_fringe: number of output points in the briefest optical fringe (where V is changing
#             most rapidly)
#         num_rf_periods: number of full RF cycles in generated data; can be fractional
#         v_bias_over_vpi: bias voltage added to oscillating voltage
#         phase_rad: phase shift for applied voltage
#     Returns:
#         applied voltage, normalized to vpi. (Multiply this by Vpi to get applied voltage in volts.)
#         time abscissae

#     Examples:

#         Underdriven: vpp is small and optical response is sinusoidal.

#         >>> vv, tt = generate_v_applied(0.1, 1.0, 10)
#         >>> len(vv)
#         10

#         Overdriven: vpp is large, and the fastest effective optical fringe frequency
#         is 0.5 * (vpp/vpi) * pi * f.

#         >>> rf_freq_Hz = 1.0
#         >>> vpp_over_vpi = 10
#         >>> samples_per_fringe = 10
#         >>> max_fringe_Hz = 0.5*vpp_over_vpi*np.pi*rf_freq_Hz
#         >>> vv, tt = generate_v_applied(vpp_over_vpi, rf_freq_Hz, samples_per_fringe)
#         >>> round( 1.0/( (tt[1]-tt[0]) * max_fringe_Hz) )
#         10

#         In between: when vpp/vpi = 1, depending on the bias, you might see one complete
#         MZI fringe, significantly flattened at the top and the bottom; or two incomplete
#         fringes.

#         >>> vv, tt = generate_v_applied(1.0, 1.0, 10)
#         >>> len(vv)
#         16
#     """

#     dt_s = good_timestep(vpp_over_vpi, rf_freq_Hz, samples_per_fringe)

#     t_max = num_rf_periods / rf_freq_Hz

#     t_s = np.linspace(0, t_max, int(np.ceil(t_max / dt_s)) + 1)[:-1]

#     v_applied_over_vpi = (
#         0.5 * vpp_over_vpi * np.cos(2 * np.pi * rf_freq_Hz * t_s + phase_rad) + v_bias_over_vpi
#     )

#     return v_applied_over_vpi, t_s
