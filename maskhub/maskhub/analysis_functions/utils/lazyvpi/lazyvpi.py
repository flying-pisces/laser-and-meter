from __future__ import annotations

import itertools
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, NamedTuple, cast

import numpy as np
import numpy.typing as npt
import scipy.signal

from .exceptions import FitterException
from .localfunctions import find_even_symmetry_point, folded_average, next_odd
from .mse_hessian import ellipsoid_half_widths, mse_hessian_approximation
from .mzi_model import mzi, mzi_model, v_over_vpi
from .noiseest import adaptive_noise_est

__all__ = [
    "fit_ac_vpi",
    "mzi_model",
    "FitParams",
    "FitConfig",
    "FitterException",
    "Error",
    "FailedFit",
    "SuccessfulFit",
    "guess_parameters",
    "mzi",
    "folded_average",
    "v_over_vpi",
    "fit_ac_vpi_multi",
]


class FitParams(NamedTuple):
    mu: float
    nu: float
    phi: float
    ampl: float
    bias: float

    def to_numpy(self) -> np.ndarray:
        return np.array(self)

    @classmethod
    def from_numpy(cls, arr: np.ndarray) -> FitParams:
        return cls(*arr.tolist())

    def to_dict(self, suffix: str = "") -> dict[str, float]:
        return {f"{k}{suffix}": v for k, v in self._asdict().items()}


def wrap_mu_and_phi(params: npt.NDArray) -> np.ndarray:
    """
    Wrap mu so it lies in [0,2]. Then, if mu > 1, reflect it to
    2 - mu and add pi to the phase. Lastly wrap the phase to
    lie in [0, 2*pi].
    """
    params = np.array(params)
    params[0] = params[0] % 2
    if params[0] > 1:
        params[0] = 2 - params[0]
        params[2] += np.pi
    params[2] = params[2] % (2 * np.pi)
    return params


@dataclass
class ResultBase(ABC):
    message: str

    @property
    @abstractmethod
    def success(self) -> bool: ...


@dataclass
class Error(ResultBase):
    @property
    def success(self) -> bool:
        return False


@dataclass
class FitResultBase(ResultBase):
    y_folded: np.ndarray
    t_folded_rad: np.ndarray
    rms_noise: float


@dataclass
class FailedFit(FitResultBase):
    @property
    def success(self) -> bool:
        return False


@dataclass
class SuccessfulFit(FitResultBase):
    p_opt: FitParams
    p_guess: FitParams
    mse_hessian: np.ndarray | None
    p_error: FitParams | None
    p_min: FitParams
    p_max: FitParams
    y_residual: np.ndarray
    r_squared: float
    rel_err: float
    rms_err: float

    @property
    def success(self) -> bool:
        return True

    @property
    def has_error_bar(self) -> bool:
        return self.p_error is not None

    def vpi_V(self, vpp_V: float) -> float:
        return 0.5 * vpp_V / self.p_opt[1]

    def vpi_error_V(self, vpp_V: float) -> float:
        return self.vpi_V(vpp_V) * self.vpi_rel_error()

    def vpil_Vcm(self, vpp_V: float, ps_length_cm: float) -> float:
        return self.vpi_V(vpp_V) * ps_length_cm

    def vpil_error_Vcm(self, vpp_V: float, ps_length_cm: float) -> float:
        return self.vpi_error_V(vpp_V) * ps_length_cm

    def vpi_rel_error(self) -> float:
        if not self.has_error_bar:
            raise ValueError(f"Fit has no error bar (message = '{self.message}')")
        assert self.p_error is not None
        return self.p_error[1] / self.p_opt[1]

    def is_active_min(self) -> np.ndarray:
        p_range = np.abs(np.subtract(self.p_max, self.p_min))
        eps = 1e-6
        return np.abs(np.subtract(self.p_opt, self.p_min)) < eps * p_range

    def is_active_max(self) -> np.ndarray:
        p_range = np.abs(np.subtract(self.p_max, self.p_min))
        eps = 1e-6
        return np.abs(np.subtract(self.p_opt, self.p_max)) < eps * p_range


def guess_parameters(
    yy: npt.NDArray[np.float64],
    t_rad: npt.NDArray[np.float64],
    return_all_guesses: bool = False,
    rel_err_acceptance_threshold: float = 0.01,
    ampl_guess: float | None = None,
    bias_guess: float | None = None,
) -> tuple[npt.NDArray, float | list[float]]:
    """
    Estimate mu, nu, phi, amplitude and bias for AC Vpi fit.

    Args:
        yy (array): one period of data to fit
        t_rad (array): abscissae, from 0 through 2*pi (radians)
        return_all_guesses (bool): if True, will return a list of guesses
        rel_err_acceptance_threshold (float): short-circuit relative error
        ampl_guess: fixed value for amplitude. This choice affects mu and nu.
        bias_guess: fixed value for bias. This choice affects mu and nu.
    Returns:
        list: guess parameters, from best to worst
        float: relative error corresponding to the guess parameters
    """

    # Phase shift the data.  This will help for estimating other parameters.
    best_phi_guess = -t_rad[round(find_even_symmetry_point(yy))]
    best_phi_guess = cast(float, best_phi_guess)

    if ampl_guess is None:
        ampl_guess = float(np.max(yy) - np.min(yy))
    if bias_guess is None:
        bias_guess = float(np.min(yy))
    ampl_guess = cast(float, ampl_guess)
    bias_guess = cast(float, bias_guess)

    if ampl_guess <= 0:
        # This actually happens sometimes.
        raise FitterException("Failed to find a guess: amplitude is not positive")

    # Usually there is one obvious good guess for phase,
    # to which, equivalently, multiples of pi can be added.
    #
    # In the case of a rare degeneracy, the curve is also symmetric
    # around best_phi_guess + np.pi/2.  Degeneracy is a one-in-a-million
    # case, but Dylan did have a single data set (after months of use)
    # that failed due to degeneracy.  So, now we test phi_guess and
    # also phi_guess + pi/2 (see below).

    # ==== Prepare to find the best guess

    relerr_and_guesses = []
    least_error = np.inf
    best_mu = None
    best_nu = None
    best_phi = None

    if return_all_guesses:
        rel_err_acceptance_threshold = -1

    short_circuit = False  # to "break" out of a nested loop

    # guess + pi/2 is for degeneracy, which was observed one single time
    # in months of curve fitting.  :-O
    for phi_guess in [best_phi_guess, best_phi_guess + np.pi / 2]:
        y_shifted = np.interp(t_rad - phi_guess, t_rad, yy, period=2 * np.pi)

        # At t=0, V = mu + nu.
        # At t = pi, V = mu - nu.
        #
        # Get the voltages at t=0 and t=pi.

        y_mu_plus_nu = cast(np.float64, y_shifted[0])
        y_mu_minus_nu = cast(np.float64, np.interp(np.pi, t_rad, y_shifted, period=2 * np.pi))

        # Estimates of mu + nu and mu - nu.
        mu_plus_nu = v_over_vpi((y_mu_plus_nu - bias_guess) / ampl_guess)
        mu_minus_nu = v_over_vpi((y_mu_minus_nu - bias_guess) / ampl_guess)

        itr = itertools.product(range(0, 8), (mu_plus_nu, -mu_plus_nu), (mu_minus_nu, -mu_minus_nu))

        for num_peaks, v0, v1 in itr:
            # Choose the mu_plus_nu I want to start from.
            # Remember, when mu + nu = 0, T = 1
            # when mu + nu = 1, T = 0
            # so the period is TWO.

            # v0: voltage at time 0, units of Vpi
            # v1: voltage at time pi, units of Vpi
            #
            # Move v0 to be just to the right of v1.
            v0 = v1 + np.mod(v0 - v1, 2)

            mu_guess = 0.5 * (v0 + 2 * num_peaks + v1)
            nu_guess = 0.5 * (v0 + 2 * num_peaks - v1)

            # todo: this could be done without shifting my data.
            # in that case, mzi_guess would be given phi_guess instead of 0.
            mzi_guess = bias_guess + ampl_guess * mzi(t_rad, mu_guess, nu_guess, 0)

            # rel_error = np.linalg.norm(mzi_guess - y_shifted) / norm_y
            rel_error = np.std(mzi_guess - y_shifted) / np.std(y_shifted)

            relerr_and_guesses.append([rel_error, mu_guess, nu_guess, phi_guess, ampl_guess, bias_guess])

            if rel_error < least_error:
                least_error = rel_error
                best_mu = mu_guess
                best_nu = nu_guess
                best_phi = phi_guess

                if rel_error < rel_err_acceptance_threshold:
                    short_circuit = True
                    break

        # end for each (num_peaks, v0, v1)

        #
        if short_circuit:
            break

    # end for each phi_guess

    # ==== Package up the answer and return

    if np.isinf(least_error):
        raise FitterException("Failed to find a guess")

    if return_all_guesses:
        relerr_and_guesses.sort(key=lambda row: row[0])

        rel_errs = [row[0] for row in relerr_and_guesses]
        guesses = np.array([row[1:] for row in relerr_and_guesses])
        return guesses, rel_errs

    else:
        p_guess = np.array([best_mu, best_nu, best_phi, ampl_guess, bias_guess])
        return p_guess, float(least_error)


@dataclass
class FitConfig:
    downsample_points: int = 100
    smooth: bool = True
    polyorder: int = 4
    window_radians: float = np.pi / 8
    gtol: float | None = None
    use_all_guesses: bool = False
    num_random_retries: int = 0
    fit_opts: dict[str, Any] = field(default_factory=dict)


def fit_ac_vpi(
    yy: np.ndarray,
    tt: np.ndarray,
    freq_Hz: float,
    config: FitConfig | None = None,
    p_guess: np.ndarray | None = None,
    **fit_opts,
) -> SuccessfulFit | FailedFit | Error:
    try:
        result = fit_ac_vpi_impl(yy, tt, freq_Hz, config, p_guess, **fit_opts)
    except FitterException as exc:
        message = f"Fit failed: {str(exc)}"
        result = Error(message)
    except Exception as exc:
        message = f"Fitter encountered an unexpected error: {str(exc)}"
        result = Error(message)

    return result


def fold_and_average(yy: np.ndarray, tt: np.ndarray, period: float) -> tuple[np.ndarray, np.ndarray]:
    """
    Fold a time-domain signal over a specified period and average it to obtain a single representative cycle.

    This is useful for analyzing periodic signals by combining multiple periods into one to reduce noise
    and extract a cleaner waveform.

    Args:
        yy: Array of signal values.
        tt: Array of time values corresponding to the signal (user's time units)
        period: Period of the signal to fold over (user's time units)

    Returns:
        y_folded: Averaged signal over one period.
        t_folded_rad: Corresponding time axis from 0 to 2π for one period (radians)
    """
    assert isinstance(yy, np.ndarray)
    assert isinstance(tt, np.ndarray)
    dt = tt[1] - tt[0]
    total_duration = len(tt) * dt
    if total_duration < 0.9999 * period:
        raise FitterException(f"Total duration of sampled data ({total_duration}) is less than one period ({period})")

    # Fold multiple periods of data back into a single period for fitting.
    period_samples = round(period / dt)
    y_folded = folded_average(yy, period_samples)
    t_folded_rad = np.linspace(0, 2 * np.pi, len(y_folded), endpoint=False)

    return y_folded, t_folded_rad


def fit_ac_vpi_impl(
    yy: np.ndarray,
    tt: np.ndarray,
    freq_Hz: float,
    config: FitConfig | None = None,
    p_guess: np.ndarray | None = None,
    **fit_opts,
) -> FailedFit | SuccessfulFit:
    """
    Find all AC Vpi parameters by curve fitting.  Fits the model

        y(t) = ampl * cos^2 [ 0.5 * pi * ( nu*cos(t+phi) + mu )] + bias.

    Calculates (mu, nu, phi, ampl, bias).  The input data should lie between 0 and 1, but
    to accommodate some noise the fitter will still accept data lying between -0.5 and 1.5.

    Example:
        p_opt, p_std, p_guess, y_folded, t_folded_rad = fit_ac_vpi(df.V_ch2, df.t_ch2, 1.0 / freq_Hz)
        y_opt = mzi_model(t_folded_rad, *p_opt)
        plt.plot(t_folded_rad, y_folded, '.', label='Raw data')
        plt.plot(t_folded_rad, y_opt, label='Fit')

    Args:
        yy (array): data to fit; should be positive and roughly between 0 and 1 (-0.5 to 1.5 are accepted).
        tt (array): abscissae; should be uniformly spaced
        period (float): length of a single period, same units as tt
        gtol (float): override for least_squares gtol parameter
        use_all_guesses: if True, will successively try guess parameters until the fit works
        random_retries: if not zero, will retry the fit this many times with some noise in the initial guess
        p_guess: force the initial guess parameters for the fit
        downsample_points: data will be resampled to this length before fitting
        smooth: if True, will smooth and downsample the data. If False, will do neither.
        polyorder: Savitsky-Golay smoothing parameter
        window_radians: window size for Savitsky-Golay smoothing, in radians
        **fit_opts: additional options for scipy.optimize.curve_fit such as maxfev, ftol, xtol
    Returns:
        list: optimal (mu, nu, phi, ampl, bias)
        list: std of (mu, nu, phi, ampl, bias)
        list: original guess (mu, nu, phi, ampl, bias)
        array: folded input data
        array: fit absicssae (scaled to [0, 2*pi])
    """
    period = 1.0 / freq_Hz

    if config is None:
        config = FitConfig()

    # ======
    # Data cleaning and validation
    y_folded, t_folded_rad = fold_and_average(yy, tt, period)

    # ======
    # Smoothing and downsampling
    #
    # If smoothing is on, we can get a noise estimate to feed into the error bars.
    # At the moment, if there's no smoothing, I don't have a way to get an error bar.

    window_samples = next_odd(max(config.polyorder + 1, config.window_radians * len(y_folded) / (2 * np.pi)))
    if config.smooth:
        # polyorder must be less than window length. => we'll force the window length to be larger than polyorder.
        # window size must be odd as well (symmetric window centered on each sample)

        y_smoothed = scipy.signal.savgol_filter(y_folded, window_samples, config.polyorder, mode="wrap")

        t_coarse_rad = np.linspace(0, 2 * np.pi, config.downsample_points + 1)[:-1]
        y_coarse = np.interp(t_coarse_rad, t_folded_rad, y_smoothed)

    else:
        t_coarse_rad = t_folded_rad
        y_coarse = y_folded

    rms_noise = adaptive_noise_est(y_folded, min_window=window_samples).std

    # ======
    # Initial guesses for the fit

    try:
        if p_guess is not None:
            p_guess_list = [p_guess]
        elif config.use_all_guesses:
            p_guess_list, _rel_errs = guess_parameters(y_coarse, t_coarse_rad, return_all_guesses=True)
        else:
            _p_guess, _rel_err = guess_parameters(y_coarse, t_coarse_rad)
            p_guess_list = np.atleast_2d(_p_guess)
    except FitterException as exc:
        message = f"Could not find an initial guess ({exc})"
        return FailedFit(message, y_folded, t_folded_rad, rms_noise)

    # ======
    # Try curve fits for various guesses and tolerances

    def fit_coarse_mzi_model(p0: np.ndarray, gtol: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """
        Find AC Vpi model parameters (mu, nu, phi, ampl, bias).

        Fold mu so it lies in [0, 2).
        """
        p_min = (p0[0] - 2.5, 0, p0[2] - 4 * np.pi, 0.0, -20.5)
        p_max = (p0[0] + 2.5, 8, p0[2] + 4 * np.pi, 40.0, 30.5)

        p_opt, p_cov = scipy.optimize.curve_fit(
            mzi_model,
            t_coarse_rad,
            y_coarse,
            p0,
            bounds=(p_min, p_max),
            gtol=gtol,
            **fit_opts,
        )

        # mu degeneracy
        p_opt = wrap_mu_and_phi(p_opt)

        return (
            np.asarray(p_opt),
            np.asarray(p_cov),
            np.asarray(p_min),
            np.asarray(p_max),
        )

    if config.gtol is None:
        gtols = [1e-7, 1e-6, 1e-5, 1e-4, 1e-3]
    else:
        gtols = [config.gtol]

    exceptions = []
    fits_to_try = itertools.product(p_guess_list, gtols, range(config.num_random_retries + 1))
    for idx_attempt, (p_guess, gtol, idx_randomize) in enumerate(fits_to_try):
        if idx_randomize > 0:
            p_guess = p_guess + 0.01 * np.random.randn(*p_guess.shape)
        try:
            p_opt, p_cov, p_min, p_max = fit_coarse_mzi_model(p_guess, gtol)

            y_residual = y_folded - mzi_model(t_folded_rad, *p_opt)
            rms_err = float(np.std(y_residual))
            rel_err = float(np.linalg.norm(y_residual) / np.linalg.norm(y_folded))

            # R-squared
            # https://en.wikipedia.org/wiki/Coefficient_of_determination
            ss_residual = (y_residual**2).sum()
            ss_tot = ((y_folded - np.mean(y_folded)) ** 2).sum()
            r_squared = 1 - ss_residual / ss_tot

            # Estimate parameter errors
            #
            # This isn't worth doing if r-squared is awful. Awful is subjective; I'll set
            # a kind of arbitrary cutoff. The main issue is that the hessian matrix can
            # be singular when the fit is really bad. Let's just steer around that.
            if r_squared > 0.5:
                # Error estimate
                # (Revise when you don't suck at statistics)
                hess = mse_hessian_approximation(mzi_model, t_folded_rad, p_opt)
                p_error_bounds = FitParams(*ellipsoid_half_widths(hess, 2 * rms_noise**2))
                message = "Fit succeeded"
            else:
                hess = None
                # p_error_bounds = np.full_like(p_opt, np.nan)
                p_error_bounds = None
                message = "Fit succeeded but fit quality is poor, so no error bars are calculated"

            result = SuccessfulFit(
                message,
                y_folded,
                t_folded_rad,
                rms_noise,
                FitParams(*p_opt),
                FitParams(*p_guess),
                hess,
                p_error_bounds,
                FitParams(*p_min),
                FitParams(*p_max),
                y_residual,
                r_squared,
                rel_err,
                rms_err,
            )

            return result
        except Exception as exc:
            exceptions.append(exc)
            logging.info(exc)
            # retry
            pass
    else:
        idx_attempt = 0

    exc_str = "\n".join([str(e) for e in exceptions])
    message = f"Fit failed after {idx_attempt + 1} initial guesses and tolerances.\n{exc_str}"
    return FailedFit(message, y_folded, t_folded_rad, rms_noise)


def guess_parameters_multi(y_list: list[npt.NDArray], t_rad_list: list[npt.NDArray], use_common_ampl: bool = True) -> list[npt.NDArray]:
    """Estimates model parameters for multiple input traces.

    This function uses guess_parameters() to estimate parameters
    for each (y, t_rad) pair provided. If `use_common_ampl` is True, a
    shared amplitude and bias guess is used for all inputs, based on the
    global extrema across all traces.

    Args:
        y_list: A list of measured signal arrays.
        t_rad_list: A list of corresponding normalized time arrays ranging from 0 to 2*pi
        use_common_ampl: Whether to use a shared amplitude and bias guess
            for all signals.

    Returns:
        A list of parameter arrays, one per input trace.
    """

    y_max = max([yc.max() for yc in y_list])
    y_min = min([yc.min() for yc in y_list])
    ampl_guess = y_max - y_min
    bias_guess = y_min

    p_guess_list = []
    rms_err_list = []

    for idx, (yy, tt_rad) in enumerate(zip(y_list, t_rad_list)):
        if use_common_ampl:
            p0, rel_err = guess_parameters(yy, tt_rad, ampl_guess=ampl_guess, bias_guess=bias_guess)
        else:
            p0, rel_err = guess_parameters(yy, tt_rad)

        p_guess_list.append(p0)

        y_guess = mzi_model(tt_rad, *p0)
        rms_err = np.std(y_guess - yy)
        rms_err_list.append(rms_err)

    return p_guess_list


def pack_params_shared_ampl(p_list: list[npt.NDArray] | npt.NDArray) -> npt.NDArray:
    """
    Convert a list of params to a single array in shared-ampl form.
    This will map

        [
            [mu0, nu0, phi0, ampl0, bias0],
            [mu1, nu1, phi1, ampl1, bias1]
        ]

    to

        [ampl0, bias0, mu0, nu0, phi0, mu1, nu1, phi1]

    Note that all ampl and bias terms are discarded except from the
    first row. It is assumed that ampl and bias are the same for each
    phase shifter.

    Args:
        p_list: list of 5-parameter arrays
    Returns:
        shared ampl, shared bias, and concatenation of other parameters
    """
    p = np.atleast_2d(p_list)

    p_out = np.concatenate(([p[0, 3], p[0, 4]], p[:, :3].ravel()))
    return p_out


def unpack_params_shared_ampl(p: npt.NDArray) -> npt.NDArray:
    """
    Reconstructs full parameter arrays from shared-ampl format.

    Given a flat array in shared-ampl format:
        [ampl, bias, mu0, nu0, phi0, mu1, nu1, phi1, ...]

    this function returns a 2D array where each row has the form:
        [mu, nu, phi, ampl, bias]

    The same ampl and bias values are applied to all rows.

    Args:
        p: Flat array in shared-ampl format.
    Returns:
        A 2D array of shape (N, 5), where each row is a full
        parameter set with the same ampl and bias.
    """
    ampl = p[0]
    bias = p[1]
    mu_nu_phi = p[2:].reshape((-1, 3))

    p_out = np.empty((len(mu_nu_phi), 5))
    p_out[:, :3] = mu_nu_phi
    p_out[:, 3] = ampl
    p_out[:, 4] = bias
    return p_out


def mzi_model_multi(t_list: list[npt.NDArray], params: npt.NDArray) -> list[npt.NDArray]:
    """
    Evaluate N mzi models with shared amplitude and bias parameters.

    Args:
        t_list: list of arrays of abscissae in [0, 2*pi]
        params: 1d array of parameters, beginning with shared ampl and bias
    Returns:
        list of arrays of voltages, corresponding to abscissae in t_list
    """
    p = unpack_params_shared_ampl(params)
    y_out_list = []
    for _p, t_rad in zip(p, t_list):
        y = mzi_model(t_rad, *_p)
        y_out_list.append(y)
    return y_out_list


def fit_ac_vpi_multi(
    v_out_V: list[npt.NDArray[np.float64]],
    t_out_s: list[npt.NDArray[np.float64]],
    freq_Hz: float,
    config: FitConfig | None = None,
) -> list[SuccessfulFit] | list[FailedFit] | Error:
    try:
        result = fit_ac_vpi_multi_impl(v_out_V, t_out_s, freq_Hz, config)
    except FitterException as exc:
        message = f"Fit failed: {str(exc)}"
        result = Error(message)
    except Exception as exc:
        message = f"Fitter encountered an unexpected error: {str(exc)}"
        result = Error(message)

    return result


def fit_ac_vpi_multi_impl(
    v_out_V: list[npt.NDArray[np.float64]],
    t_out_s: list[npt.NDArray[np.float64]],
    freq_Hz: float,
    config: FitConfig | None = None,
) -> list[SuccessfulFit] | list[FailedFit] | Error:
    if config is None:
        config = FitConfig()

    if len(v_out_V) != len(t_out_s):
        raise ValueError(f"The lengths of v_out_V ({len(v_out_V)}) and t_out_s ({len(t_out_s)}) need to be equal.")
    # --- segment

    y_segments = []
    t_segments_s = []
    for vv, tt in zip(v_out_V, t_out_s):
        dt = tt[1] - tt[0]
        period_samples = 1.0 / freq_Hz / dt
        _y_folded = folded_average(vv, round(period_samples))
        _t_folded_s = dt * np.arange(len(_y_folded))
        y_segments.append(_y_folded)
        t_segments_s.append(_t_folded_s)

    # --- smooth

    y_coarse_list = []
    t_coarse_rad_list = []
    t_fine_rad_list = []

    for y_seg, t_seg_s in zip(y_segments, t_segments_s):
        window = next_odd(max(config.polyorder + 1, config.window_radians * len(t_seg_s) / (2 * np.pi)))
        ys = scipy.signal.savgol_filter(y_seg, window, config.polyorder, mode="wrap")

        t_fine_rad = np.linspace(0, 2 * np.pi, len(t_seg_s), endpoint=False)
        t_coarse_rad = np.linspace(0, 2 * np.pi, config.downsample_points, endpoint=False)
        y_coarse = np.interp(t_coarse_rad, t_fine_rad, ys, period=2 * np.pi)

        y_coarse_list.append(y_coarse)
        t_coarse_rad_list.append(t_coarse_rad)
        t_fine_rad_list.append(t_fine_rad)

    # --- guess

    p_guess_list = guess_parameters_multi(y_coarse_list, t_coarse_rad_list)
    p_guess = np.array(p_guess_list)
    p_min = p_guess + np.array([-2.5, 0, -4 * np.pi, 0, -20.5])[None, :]
    p_max = p_guess + np.array([2.5, 8, 4 * np.pi, 40, 30.5])[None, :]

    p0 = pack_params_shared_ampl(p_guess_list)
    p_min_cat = pack_params_shared_ampl(p_min)
    p_max_cat = pack_params_shared_ampl(p_max)

    # --- fit

    y_true_cat = np.concatenate(y_coarse_list)

    def objfun(params: npt.NDArray):
        assert params.ndim == 1
        return y_true_cat - np.concatenate(mzi_model_multi(t_coarse_rad_list, params))

    result = scipy.optimize.least_squares(objfun, p0, bounds=(p_min_cat, p_max_cat))
    if not result.success:
        failed_fits = [
            FailedFit(f"Fit {idx} of {len(y_segments)} did not succeed: {result.message}", y_seg, t_seg_s, -1)
            for idx, (y_seg, t_seg_s) in enumerate(zip(y_segments, t_segments_s))
        ]
        return failed_fits

    # --- goodness of fit

    y_fit_list = mzi_model_multi(t_fine_rad_list, result.x)

    p_opt_list = unpack_params_shared_ampl(result.x)
    p_opt_list = [wrap_mu_and_phi(p) for p in p_opt_list]

    p_guess_list = unpack_params_shared_ampl(p0)
    p_guess_list = [wrap_mu_and_phi(p) for p in p_guess_list]

    successful_fits = []
    for idx, (y_seg, y_fit, _p_opt, _p_guess, _p_min, _p_max) in enumerate(
        zip(y_segments, y_fit_list, p_opt_list, p_guess_list, p_min, p_max)
    ):
        y_residual = y_seg - y_fit
        rms_err = float(np.std(y_residual))
        rel_err = float(np.linalg.norm(y_residual) / np.linalg.norm(y_seg))

        # R-squared
        # https://en.wikipedia.org/wiki/Coefficient_of_determination
        ss_residual = (y_residual**2).sum()
        ss_tot = ((y_true_cat - np.mean(y_seg)) ** 2).sum()
        r_squared = 1 - ss_residual / ss_tot

        result = SuccessfulFit(
            f"Fit {idx} of {len(y_segments)} succeeded",
            y_seg,
            np.linspace(0, 2 * np.pi, len(y_seg), endpoint=False),
            -1,
            FitParams(*_p_opt),
            FitParams(*_p_guess),
            np.array([]),
            None,
            FitParams(*_p_min),
            FitParams(*_p_max),
            y_residual,
            r_squared,
            rel_err,
            rms_err,
        )

        successful_fits.append(result)

    return successful_fits
