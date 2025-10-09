from typing import List, Union

import holoviews as hv
import hvplot.pandas  # noqa
import hvplot.xarray  # noqa
import matplotlib as mpl
import numpy as np
import xarray as xr
from holoviews import opts
from scipy.ndimage import gaussian_filter
from scipy.optimize import least_squares
from scipy.signal import find_peaks, peak_widths
from scipy.special import comb, digamma
from scipy.stats import norm
from sklearn.mixture import GaussianMixture
from tqdm import tqdm

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import extract_common_metadata, measurement_to_dataframe
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png

hv.extension("matplotlib", "bokeh")
# hv.Store.current_backend = "matplotlib"


def in_notebook() -> bool:
    try:
        from IPython import display, get_ipython  # noqa

        ip = get_ipython()
        if ip is None:
            return False  # plain Python
        else:
            return True
    except Exception:
        return False


class WeightedGaussianMixture(GaussianMixture):
    """
    Minimal subclass that adds per-sample weights for covariance_type='diag' by overriding:
      - fit (accepts/stashes sample_weight),
      - _e_step (to return a *weighted* lower bound),
      - _m_step (to apply weights in parameter updates).
      - aic, bic

    This class was written by ChatGPT.
    """

    # no __init__ override — we inherit the parent's initializer

    def fit(self, X, y=None, sample_weight=None):
        X = np.asarray(X, dtype=float)
        if X.ndim != 2:
            raise ValueError("X must be 2D with shape (n_samples, n_features).")
        self._sample_weight = None if sample_weight is None else np.asarray(sample_weight, dtype=float).reshape(-1)
        if self._sample_weight is not None and self._sample_weight.shape[0] != X.shape[0]:
            raise ValueError("sample_weight must have length n_samples.")
        if self._sample_weight is not None and self.covariance_type != "diag":
            raise NotImplementedError("Weighted fit currently supports covariance_type='diag' only.")
        return super().fit(X, y=y)

    def _e_step(self, X):
        """Return (weighted lower bound, log_resp) when sample weights are provided."""
        if getattr(self, "_sample_weight", None) is None:
            # Unweighted: use the parent implementation
            return super()._e_step(X)

        # Parent helper returns per-sample log normalizers and responsibilities.
        log_prob_norm, log_resp = self._estimate_log_prob_resp(X)  # log_prob_norm: (n_samples,)
        sw = self._sample_weight
        lower_bound = float(np.dot(sw, log_prob_norm) / sw.sum())
        return lower_bound, log_resp

    def _m_step(self, X, log_resp):
        """Apply sample weights during the M-step for diag covariances."""
        if getattr(self, "_sample_weight", None) is None:
            return super()._m_step(X, log_resp)

        if self.covariance_type != "diag":
            raise NotImplementedError("Weighted _m_step supports covariance_type='diag' only.")

        # Responsibilities (n_samples, n_components)
        resp = np.exp(log_resp)
        sw = self._sample_weight[:, None]  # (n_samples, 1)
        resp_w = resp * sw

        tiny = np.finfo(float).tiny
        nk = resp_w.sum(axis=0) + tiny  # (k,)
        self.weights_ = nk / nk.sum()  # (k,)

        # Means: (k, d)
        self.means_ = (resp_w.T @ X) / nk[:, None]

        # Diagonal covariances: (k, d)
        diff = X[:, None, :] - self.means_[None, :, :]
        covariances = (resp_w[:, :, None] * (diff**2)).sum(axis=0) / nk[:, None]
        covariances += self.reg_covar
        self.covariances_ = covariances

        # Precisions for diag case
        self.precisions_ = 1.0 / self.covariances_
        self.precisions_cholesky_ = 1.0 / np.sqrt(self.covariances_)

    def aic(self, X, sample_weight=None):
        """
        Weighted AIC if sample_weight is provided; otherwise fall back to unweighted AIC.
        AIC = 2*k - 2*loglike, where loglike = sum_i w_i * log p(x_i).
        """
        X = np.asarray(X, dtype=float)
        if sample_weight is None:
            # vanilla sklearn behavior
            return super().aic(X)

        w = np.asarray(sample_weight, dtype=float).reshape(-1)
        if w.shape[0] != X.shape[0]:
            raise ValueError("sample_weight must have length n_samples.")
        log_prob = self.score_samples(X)  # per-sample log p(x)
        loglike = float(np.dot(w, log_prob))  # weighted log-likelihood
        n_params = super()._n_parameters()  # number of free params
        return 2 * n_params - 2 * loglike

    def bic(self, X, sample_weight=None, n_eff="sum"):
        """
        Weighted BIC if sample_weight is provided; otherwise fall back to unweighted BIC.
        BIC = k*log(N_eff) - 2*loglike, with:
          - N_eff='sum'  -> sum(weights)  (perfect for histogram counts)
          - N_eff='kish' -> (sum w)^2 / sum(w^2)  (common for survey weights)
        """
        X = np.asarray(X, dtype=float)
        if sample_weight is None:
            return super().bic(X)

        w = np.asarray(sample_weight, dtype=float).reshape(-1)
        if w.shape[0] != X.shape[0]:
            raise ValueError("sample_weight must have length n_samples.")
        log_prob = self.score_samples(X)
        loglike = float(np.dot(w, log_prob))

        if n_eff == "sum":
            N_eff = float(w.sum())
        elif n_eff == "kish":
            sw = w.sum()
            N_eff = float((sw * sw) / (np.dot(w, w) + 1e-12))
        else:
            raise ValueError("n_eff must be 'sum' or 'kish'.")

        n_params = super()._n_parameters()
        return n_params * np.log(N_eff) - 2 * loglike


def df_to_xarray_v0(df):
    """Convert dataframe in original format (2d, info in columns) into xarray."""
    df_ = df.droplevel("current_measure_A", axis=1)
    df_ = df_.stack(list(df_.columns.names))
    df_ = df_.reset_index().astype(float).set_index(df_.index.names)[0]
    ds = df_.to_xarray().rename("counts").to_dataset()
    ds = ds.rename({"Amplitude_V": "amplitude_V", "bias_voltage": "voltage_source_V"})
    # trim zeros
    mask = (ds.counts != 0).any(dim=[d for d in ds.dims if d != "amplitude_V"]).to_numpy()
    idxs = np.nonzero(mask)[0]
    ds = ds.isel(amplitude_V=slice(idxs[0], idxs[-1]))
    return ds


def df_to_xarray_v1(df, groupby):
    """Convert dataframe in revised format (1d, all zeros removed) into xarray."""
    ds = df.set_index(["time_s", "bin_center_V"] + groupby).to_xarray()
    ds["counts"] = ds.counts.fillna(0)
    step = np.diff(ds.bin_center_V.values).min()
    ds = (
        ds.reindex(
            bin_center_V=np.arange(
                ds.bin_center_V.min().item(),
                ds.bin_center_V.max().item() + step / 2,
                step,
            ),
            fill_value=0,
        )
        .rename({"bin_center_V": "amplitude_V", "time_s": "time_ns"})
        .assign_coords(time_ns=ds.time_s.values * 1e9)
    )
    return ds


def find_trigger_time(da_counts, groupby=["optical_attenuation_dB", "voltage_source_V"]):
    """
    The trigger time is found by multiplying the bin weight by the voltage, and finding the slice in time where
    the traces were weighted highest.
    """
    sum_groupby = 1 + da_counts.sum(dim=groupby).rename("sum_groupby")
    weighted_sum = (sum_groupby * sum_groupby.amplitude_V).sum(dim="amplitude_V").rename("mean_amplitude_V")
    weighted_sum /= sum_groupby.sum(dim="amplitude_V")

    time, hist = weighted_sum.time_ns.values, weighted_sum.values
    peak_args, _ = find_peaks(hist, distance=5, height=0.8 * np.max(hist))
    if len(peak_args) == 0:
        peak_args = [np.argmax(hist)]
    time_sel = time[peak_args][np.argmin(np.abs(len(time) / 2 - peak_args))]

    dashed_line = opts.VLine(color="red", linestyle="dashed", linewidth=1, backend="matplotlib")
    solid_line = opts.VLine(color="red", linestyle="solid", linewidth=2, backend="matplotlib")

    time_lines = hv.Overlay([hv.VLine(time[x]).opts(dashed_line) for x in peak_args])
    time_line = hv.VLine(time_sel).opts(solid_line)

    fig = (
        hv.Layout(
            [
                # colorplot of summed counts
                sum_groupby.hvplot.image(x="time_ns", y="amplitude_V", cnorm="log", cmap="viridis").opts(xaxis=None)
                * time_lines
                * time_line,
                # weighted sum
                weighted_sum.hvplot.line()  # , xformatter=NumeralTickFormatter(format="0.00 a"))
                * time_lines
                * time_line,
            ]
        )
        .cols(1)
        .opts(opts.Layout(fig_inches=(6.4, 4.8), fig_size=100, vspace=0.1, sublabel_format="", backend="matplotlib"))
    )

    # fig = pn.GridBox(*[pn.panel(p, sizing_mode="stretch_both") for p in plots], width=640, height=480)

    return float(time_sel), fig


def explode_along_new_dim(da, dim_names="peak_idx", fill_value=np.nan):
    """Take xarray in which values are lists and explode lists along dimensions, filling on the end to keep lengths equal."""
    if type(dim_names) is str:
        dim_names = [dim_names]
    max_dims = np.array([np.asarray(a).shape for a in da.values.ravel() if len(a) > 0]).max(axis=0)

    def pad(a):
        # a = np.asarray(a)
        out = np.full(max_dims, fill_value)
        if len(a) > 0:
            out[np.s_[tuple(slice(s) for s in np.shape(a))]] = a
        return out

    return xr.apply_ufunc(
        pad,
        da,
        input_core_dims=[[]],
        output_core_dims=[dim_names],
        output_dtypes=[float],
        vectorize=True,
    )


def _guess_peaks(bin_centers, hist):
    idxs, _ = find_peaks(hist, prominence=5)
    fwhms = peak_widths(hist, idxs)[0] * np.diff(bin_centers[:2])
    sigmas = fwhms / (2 * np.sqrt(2 * np.log(2)))
    return bin_centers[idxs], sigmas, hist[idxs]


def _fit_with_gauss(bins, hist, peak_means, peak_sigmas, pbar=None):
    peak_means_ = peak_means[np.isfinite(peak_means)]
    peak_sigmas_ = peak_sigmas[np.isfinite(peak_means)]

    gmm = WeightedGaussianMixture(
        covariance_type="diag",
        n_components=len(peak_means_),
        means_init=peak_means_.reshape(-1, 1),
        precisions_init=(1 / peak_sigmas_**2).reshape(-1, 1),
        random_state=0,
    )
    gmm.fit(bins.reshape(-1, 1), sample_weight=hist)

    res = [gmm.means_.ravel(), np.sqrt(gmm.covariances_.ravel()), gmm.weights_.ravel()]

    if pbar is not None:
        pbar.update(1)

    return tuple([np.pad(x, (0, len(peak_means) - len(x)), constant_values=np.nan) for x in res])


def _thresh_for_budget(ds, budget=2e-5, laser_rep_rate=1e8):
    """Find the signal height at which the FCR hits the budget."""
    # fcr = laser_rep_rate * (1 - ds_gauss_fits.cdf) + DCR
    # cdf = 1 - budget / laser_rep_rate
    threshs = ds.peak_fits_means.copy(
        data=norm.ppf(1 - budget / laser_rep_rate, loc=ds.peak_fits_means.values, scale=ds.peak_fits_sigmas.values)
    ).rename("thresh")
    prepend = xr.full_like(threshs.isel(peak_idx=0), -np.inf).expand_dims(peak_idx=[-1])
    threshs = xr.concat([prepend, threshs], dim="peak_idx")
    return threshs


def _labeled_matrix(matrix, x="peak_idx", y="measured_idx"):
    img = matrix.hvplot.image(x=x, y=y, cmap="Blues")  # , cnorm="log")
    df_labels = (
        matrix.copy(
            data=np.where(
                np.abs(matrix.values) < 1e-3,
                np.char.mod("%.1e%%", 100 * matrix.values),  # small → exponential
                np.char.mod("%.3f%%", 100 * matrix.values),  # otherwise → fixed 3 decimals
            )
        )
        .rename("label")
        .to_dataframe()
        .reset_index()
    )
    cmap_ = mpl.cm.get_cmap("Blues")
    cnorm_ = mpl.colors.Normalize(vmin=float(np.nanmin(matrix)), vmax=float(np.nanmax(matrix)))

    def label_color(v):
        r, g, b, _ = cmap_(cnorm_(v))
        lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
        return "black" if lum > 0.5 else "white"

    df_labels["text_color"] = matrix.to_dataframe().map(lambda v: "white" if np.isnan(v) else label_color(v)).values.ravel()

    labels = (
        hv.Dataset(df_labels, kdims=[dim for dim in matrix.dims], vdims=["label", "text_color"])
        .to(hv.Labels, kdims=[x, y], vdims=["label", "text_color"])
        .opts(color="text_color", size=8)
    )

    return (img * labels).opts(aspect="equal", invert_yaxis=True, xaxis="top")


def _ineff_matrix(ds, threshs):
    """
    p_i|j = cdf_j(thresh{i+1}) - cdf_j(thresh_i)
    """
    mu, sigma, th = xr.broadcast(ds.peak_fits_means, ds.peak_fits_sigmas, threshs.rename({"peak_idx": "measured_idx"}))
    matrix = xr.DataArray(
        norm.cdf(th, loc=mu, scale=sigma),
        dims=mu.dims,
        coords=mu.coords,
        name="P(i|j)",
    ).diff(dim="measured_idx")

    return _labeled_matrix(matrix)


def eff_curve(
    ds,
    laser_rep_rate=1e8,
    budgets={
        1: dict(eff=0.99, dcr=2e-5 / 2e-9),
        2: dict(eff=0.96, dcr=2e-5 / 2e-9),
        3: dict(eff=0.91, dcr=2e-5 / 2e-9),
        # 4: dict(eff=0.85, dcr=2e-5/2e-9),
    },
):
    """
    Args:
    - foms: xr.Dataset including data for the false count rate (fcr), inefficiency (ineff), and inefficiency not
        including the IDE (ineff_).
    """
    # Calculate global range of signal height
    signal_min = (ds.peak_fits_means - ds.peak_fits_sigmas).min().values
    signal_max = (ds.peak_fits_means + ds.peak_fits_sigmas).max().values
    signal_height = np.linspace(signal_min, signal_max, 200)

    mu, sigma, sig_height = xr.broadcast(
        ds.peak_fits_means,
        ds.peak_fits_sigmas,
        xr.DataArray(signal_height, dims="signal_height"),
    )
    cdf = xr.DataArray(
        norm.cdf(sig_height, loc=mu, scale=sigma), dims=mu.dims, coords={**mu.coords, "signal_height": signal_height}, name="cdf"
    )

    ds = xr.Dataset(
        {
            "fcr": laser_rep_rate * (1 - cdf),  # + ds_eff.dcr.interp(voltage_source_V=ds_gauss_fits.voltage_source_V)
            "ineff": cdf,
        }
    )

    ds["fcr"] = ds["fcr"].shift(peak_idx=1)
    num_panels = min(len(budgets), ds.peak_idx.values.max())
    plots = [
        (
            ds.shift(peak_idx=1)
            .sel(peak_idx=i, drop=True)
            .reset_index("signal_height")
            .hvplot.line(
                x="fcr",
                y="ineff",
                by="optical_attenuation_dB",
            )
            .opts(show_legend=bool(i == num_panels))
            * hv.Rectangles([(0.01, 1e-5, budgets[i]["dcr"], 1 - budgets[i]["eff"])]).opts(color="green", alpha=0.3)
        ).opts(
            logx=True,
            logy=True,
            ylim=(5e-3, 1),
            xlim=(1, laser_rep_rate),
            ylabel="ineff" if i == 1 else "",
            yticks=None if i == 1 else ([], []),
        )
        for i in range(1, num_panels + 1)
    ]

    def row(*key):
        return hv.Layout([dm[key] for dm in plots]).cols(len(budgets)).opts(fig_inches=(6.4, 4.8), sublabel_format="", backend="matplotlib")

    plot = hv.DynamicMap(row, kdims=plots[0].kdims)

    if "voltage_source_V" in plot.kdims:
        bias_ddim = next(dim for dim in plot.kdims if dim.name == "voltage_source_V")
        bias_ddim.default = ds.voltage_source_V.values.max()
    # plot = plot.select(voltage_source_V=cdfs.voltage_source_V.values.max())
    return plot


def _dynamicmap_to_png(dm, name, layout_engine="tight", manual_subplot_adjust=False):
    dim_names = [x.name for x in dm.kdims]
    if len(dim_names) == 0:
        dm_mpl = hv.renderer("matplotlib").get_plot(dm)
        return {name: matplotlib_fig_to_png(dm_mpl.state, layout_engine=layout_engine)}
        # return {name: panel_to_png(pn.panel(dm.opts(toolbar=None), width=640, height=480, sizing_mode="fixed"))}
    meshgrid = [x.ravel() for x in np.meshgrid(*[dim.values for dim in dm.kdims])]
    figs = {}

    for vals, frame in dm:
        print(vals)

    for vals in tqdm(zip(*meshgrid), desc=name, total=meshgrid[0].size):
        select = {dim: val for dim, val in zip(dim_names, vals)}
        title = ", ".join(f"{key}={val:.3f}" for key, val in select.items())
        dm_ = dm.select(**select).opts(title=title)
        name_keys = "_".join(f"{key}_{val}" for key, val in select.items())
        dm_mpl = hv.renderer("matplotlib").get_plot(dm_)
        fig = dm_mpl.state
        # for multiple axes spread more nicely
        if manual_subplot_adjust:
            fig.subplots_adjust(left=0.12, right=0.98, bottom=0.1, top=0.85)
            st = getattr(fig, "_suptitle", None)
            if st is not None:
                st.set_y(0.98)
        figs[f"{name}_{name_keys}"] = matplotlib_fig_to_png(fig, layout_engine=layout_engine)
    return figs


def _analyze_slice(amplitudes, counts, gauss_filter_width=10, pbar=None, laser_rep_rate=1e8, dcr_budget=2e-5):
    counts_smoothed = gaussian_filter(counts, gauss_filter_width)
    guess_means, guess_sigmas, guess_amps = _guess_peaks(amplitudes, counts_smoothed)
    if len(guess_means) == 0:
        return tuple([counts_smoothed] + [[]] * 13)
    fit_means, fit_sigmas, fit_weights = _fit_with_gauss(amplitudes, counts, guess_means, guess_sigmas, pbar)

    # calculate thresholds for when fcr reaches budget
    # threshs = norm.ppf(1 - dcr_budget / laser_rep_rate, loc=fit_means, scale=fit_sigmas)[:-1]
    threshs = (fit_means[:-1] + fit_means[1:]) / 2

    # find counts in each bin (photon level)
    bin_totals = np.array([np.sum(split) for split in np.split(counts, np.searchsorted(amplitudes, threshs))])
    bin_totals_err = np.sqrt(bin_totals)
    bin_total = np.sum(bin_totals)
    bin_total_err = np.sqrt(np.sum(bin_totals_err**2))
    bin_prob = bin_totals / np.sum(bin_totals)
    bin_prob_err = bin_prob * np.hypot(bin_totals_err / bin_totals, bin_total_err / bin_total)

    # calculate confusion matrix and find the true counts in each bin (before affected by noise)
    threshs = np.concatenate([[-np.inf], threshs, [np.inf]])
    confusion_matrix = norm.cdf(threshs[1:, None], loc=fit_means, scale=fit_sigmas) - norm.cdf(
        threshs[:-1, None], loc=fit_means, scale=fit_sigmas
    )
    photon_totals = np.linalg.inv(confusion_matrix) @ bin_totals
    photon_totals_err = np.sqrt(np.linalg.inv(confusion_matrix) @ (bin_totals_err**2))
    total_photons = np.sum(photon_totals)
    total_photons_err = np.sqrt(np.sum(photon_totals_err**2))
    photon_prob = photon_totals / total_photons
    photon_prob_err = photon_prob * np.hypot(photon_totals_err / photon_totals, total_photons_err / total_photons)

    # calculate N_eff
    lambda_ = -np.log(photon_prob[0])
    lambda_err = photon_prob_err[0] / photon_prob[0]

    def Pk(uc_count, photon_level, lambda_):
        """P_k(m, λ) = exp(-λ) * (exp(λ/m)-1)^k * C(m,k)"""
        m, k = uc_count, photon_level
        em1 = np.expm1(lambda_ / m)  # exp(λ/m) - 1 (stable)
        return np.exp(-lambda_) * (em1**k) * comb(m, k, exact=False)

    def Pk_residual(uc_count, photon_level, lambda_, p_data):
        return Pk(uc_count, photon_level, lambda_) - p_data

    # ----- derivatives w.r.t. λ and m (for uncertainty propagation) -----
    def dPk_dlambda(uc_count, photon_level, lambda_):
        m, k = uc_count, photon_level
        f = Pk(m, k, lambda_)
        denom = -np.expm1(-lambda_ / m)  # 1 - exp(-λ/m)
        return f * (-1.0 + k / (m * denom))

    def dPk_dm(uc_count, photon_level, lambda_):
        m, k = uc_count, photon_level
        f = Pk(m, k, lambda_)
        denom = -np.expm1(-lambda_ / m)
        dlog_dm = -(k * lambda_) / (m**2 * denom) + digamma(m + 1) - digamma(m - k + 1)
        return f * dlog_dm

    def uc_count_err(uc_count, photon_level, lambda_, lambda_err, p_data_err):
        """
        Residual: R = Pk(m, k, λ) - p_k.
        With independent λ and p_k:
        σ_m ≈ sqrt( (∂R/∂λ * σ_λ)^2 + (∂R/∂p_k * σ_p)^2 ) / |∂R/∂m|
            = sqrt( (dPk/dλ * σ_λ)^2 + (1 * σ_p)^2 ) / |dPk/dm|
        """
        dR_dlam = dPk_dlambda(uc_count, photon_level, lambda_)
        dR_dm = dPk_dm(uc_count, photon_level, lambda_)
        num = np.hypot(dR_dlam * lambda_err, p_data_err)  # sqrt(a^2 + b^2)
        den = abs(dR_dm) + 1e-300  # guard against divide-by-zero
        return num / den

    uc_count_eff = [
        least_squares(
            Pk_residual,
            50,
            bounds=(1, 100),
            kwargs={"p_data": p, "photon_level": k, "lambda_": lambda_},
        ).x[0]
        for k, p in enumerate(photon_totals / np.sum(photon_totals))
    ]
    uc_count_eff_err = [
        uc_count_err(uc_count, photon_level, lambda_, lambda_err, p_data_err)
        for photon_level, (uc_count, p_data_err) in enumerate(zip(uc_count_eff, photon_prob_err))
    ]

    return (
        counts_smoothed,
        guess_means,
        guess_sigmas,
        guess_amps,
        fit_means,
        fit_sigmas,
        fit_weights,
        bin_prob,
        bin_prob_err,
        photon_prob,
        photon_prob_err,
        uc_count_eff,
        uc_count_eff_err,
        confusion_matrix,
    )


def _plot_hist(ds0, peak_marker_style, plot_save_opts):
    return (
        hv.Overlay(
            [
                ds0.counts.hvplot.line(x="amplitude_V"),
                ds0.counts_smoothed.hvplot.line(x="amplitude_V", alpha=0.3),
                ds0[["peak_guesses_means", "peak_guesses_amps", "peak_idx"]]
                .hvplot.scatter(
                    x="peak_guesses_means",
                    y="peak_guesses_amps",
                    by="peak_idx",
                )
                .opts(peak_marker_style),
                ds0.pdf.hvplot.line(x="amplitude_V", by="peak_idx").opts(show_legend=False),
                ds0.pdf.sum(dim="peak_idx").hvplot.line(x="amplitude_V", color="black"),
            ]
        )
        .collate()
        .opts(plot_save_opts)
        .opts(ylim=(1, None), show_legend=False, logy=True)
    )


def _plot_pcr2d(ds0, peak_marker_style, plot_save_opts):
    return (
        hv.Overlay(
            [
                (1 + ds0.counts).hvplot.image(x="voltage_source_V", y="amplitude_V", cnorm="log"),
                ds0[["voltage_source_V", "peak_fits_means", "peak_idx"]]
                .hvplot.scatter(
                    x="voltage_source_V",
                    y="peak_fits_means",
                    by="peak_idx",
                )
                .opts(peak_marker_style),
            ]
        )
        .collate()
        .opts(plot_save_opts)
        .opts(show_legend=False)
    )


def _plot_atten2d(ds0, peak_marker_style, plot_save_opts):
    ds0_ = ds0.assign_coords(idx_optical_attenuation_dB=("optical_attenuation_dB", np.arange(ds0.sizes["optical_attenuation_dB"])))
    return (
        hv.Overlay(
            [
                (1 + ds0_.counts)
                .swap_dims({"optical_attenuation_dB": "idx_optical_attenuation_dB"})
                .hvplot.image(
                    # (ds0_.counts.where(ds0_.counts > 0, drop=True)).hvplot.image(
                    x="idx_optical_attenuation_dB",
                    y="amplitude_V",
                    cnorm="log",
                ),
                ds0_[["idx_optical_attenuation_dB", "peak_fits_means", "peak_idx"]]
                .hvplot.scatter(
                    x="idx_optical_attenuation_dB",
                    y="peak_fits_means",
                    by="peak_idx",
                )
                .opts(peak_marker_style),
            ]
        )
        .opts(xticks=[(i, f"{v:g}") for i, v in enumerate(ds0_.optical_attenuation_dB.values)])
        .opts(plot_save_opts)
        .opts(show_legend=False)
    )


def _plot_atten1d(ds0, plot_save_opts):
    atten1d = (
        (
            ds0.peak_counts.sel(peak_idx=1).hvplot.line(x="optical_attenuation_dB", by="voltage_source_V")
            * ds0.counts_summed.hvplot.line(x="optical_attenuation_dB", by="voltage_source_V")
            * ds0.counts_summed.hvplot.scatter(x="optical_attenuation_dB", by="voltage_source_V")
        )
        .opts(plot_save_opts)
        .opts(logy=True)
    )

    counts_diff = (abs(ds0.counts_summed - ds0.peak_counts.sel(peak_idx=1)) / ds0.counts_summed).rename("counts_diff (%)")
    if (counts_diff > 0).any():
        atten1d_diff = (
            (
                counts_diff.hvplot.line(x="optical_attenuation_dB", by="voltage_source_V")
                * counts_diff.hvplot.scatter(x="optical_attenuation_dB", by="voltage_source_V")
            )
            .opts(plot_save_opts)
            .opts(logy=True)
        )
    else:
        atten1d_diff = None

    return atten1d, atten1d_diff


def _plot_pcr1d(ds0, plot_save_opts):
    return (
        (
            ds0.counts_summed.hvplot.line(x="voltage_source_V", by="optical_attenuation_dB")
            * ds0.counts_summed.hvplot.scatter(x="voltage_source_V", by="optical_attenuation_dB")
        )
        .opts(plot_save_opts)
        .opts(logy=True)
    )


def _plot_bin_prob(ds0, plot_save_opts):
    bin_prob_ds = xr.Dataset(
        {
            "bin_probability_correction": ds0.bin_prob - ds0.photon_prob,
            "bin_probability_correction_err": np.hypot(ds0.bin_prob_err, ds0.photon_prob_err),
        }
    ).drop_sel(peak_idx=0)
    plots = []
    for i in range(len(bin_prob_ds.optical_attenuation_dB)):
        _ds0_atten = bin_prob_ds.isel(optical_attenuation_dB=i).assign_coords(peak_idx=bin_prob_ds.peak_idx + i / 10)
        plots.append(_ds0_atten.bin_probability_correction.hvplot.scatter(x="peak_idx"))
        plots.append(
            _ds0_atten[["bin_probability_correction", "bin_probability_correction_err"]].hvplot.errorbars(
                x="peak_idx", y="bin_probability_correction", yerr1="bin_probability_correction_err"
            )
        )
    return (
        hv.Overlay(plots)
        .collate()
        .opts(plot_save_opts)
        .opts(ylim=(0.9 * np.nanmin(bin_prob_ds.bin_probability_correction), 1.1 * np.nanmax(bin_prob_ds.bin_probability_correction)))
    )
    # bars = bin_prob_ds.hvplot.scatter(x="peak_idx", y="bin_probability_correction")
    # errs = bin_prob_ds.hvplot.errorbars(x="peak_idx", y="bin_probability_correction", yerr1="bin_probability_correction_err")
    # return (bars * errs).opts(plot_save_opts)


def _plot_uc_count_eff(ds0, plot_save_opts):
    _ds0 = ds0.drop_sel(peak_idx=0)
    plots = []
    for i in range(len(_ds0.optical_attenuation_dB)):
        _ds0_atten = _ds0.isel(optical_attenuation_dB=i).assign_coords(peak_idx=_ds0.peak_idx + i / 10)
        plots.append(_ds0_atten.uc_count_eff.hvplot.scatter(x="peak_idx"))
        plots.append(
            _ds0_atten[["uc_count_eff", "uc_count_eff_err"]].hvplot.errorbars(x="peak_idx", y="uc_count_eff", yerr1="uc_count_eff_err")
        )
    return (
        hv.Overlay(plots).collate().opts(plot_save_opts).opts(ylim=(0.9 * np.nanmin(_ds0.uc_count_eff), 1.1 * np.nanmax(_ds0.uc_count_eff)))
    )
    # _ds0 = ds0.isel(peak_idx=slice(1, None), optical_attenuation_dB=0)
    # bars = _ds0.hvplot.scatter(x="peak_idx", y="uc_count_eff", by="optical_attenuation_dB")
    # errs = _ds0.hvplot.errorbars(x="peak_idx", y="uc_count_eff", yerr1="uc_count_eff_err", by="optical_attenuation_dB")
    # return (bars * errs).collate().opts(plot_save_opts).opts(
    #     ylim=(0.9 * np.nanmin(_ds0.uc_count_eff), 1.1 * np.nanmax(_ds0.uc_count_eff))
    # )


def _generate_figs(ds0, noise_matrix_plot, phase_space_plot, figs={}, save_fig_slices=True):
    peak_marker_style = opts.Scatter(marker="o", color="orange", show_legend=False)
    plot_save_opts = [
        opts.Overlay(fig_inches=(6.4, 4.8), fig_size=100, aspect="auto", backend="matplotlib"),
        opts.Layout(fig_inches=(6.4, 4.8), fig_size=100, hspace=0.1, sublabel_format="", backend="matplotlib"),
    ]

    plots_to_save = []
    plots_to_display = []

    # 1d histograms for each slice
    hist_plot = _plot_hist(ds0, peak_marker_style, plot_save_opts)
    plots_to_save.append(lambda: _dynamicmap_to_png(hist_plot, "hist"))
    plots_to_display.append(hist_plot)

    # pcr 2d plots
    if len(ds0.voltage_source_V) > 1:
        hist2d_bias = _plot_pcr2d(ds0, peak_marker_style, plot_save_opts)
        plots_to_save.append(lambda: _dynamicmap_to_png(hist2d_bias, "pcr2d", layout_engine=None))
        plots_to_display.append(hist2d_bias)

    # attenuation 2d plots
    if len(ds0.optical_attenuation_dB) > 1:
        hist2d_atten = _plot_atten2d(ds0, peak_marker_style, plot_save_opts)
        plots_to_save.append(lambda: _dynamicmap_to_png(hist2d_atten, "atten2d", layout_engine=None))
        plots_to_display.append(hist2d_atten)

    if ds0.optical_attenuation_dB.max() > ds0.optical_attenuation_dB[:-1].max() + 2 * np.diff(ds0.optical_attenuation_dB[:-1]).max():
        ds0_ = ds0.drop_sel(optical_attenuation_dB=ds0.optical_attenuation_dB.max())
    else:
        ds0_ = ds0

    if ds0_.peak_idx.max().item() > 0:
        # 1d attenuation sweep
        atten1d, atten1d_diff = _plot_atten1d(ds0_, plot_save_opts)
        plots_to_save.append(lambda: _dynamicmap_to_png(atten1d, "atten1d"))
        if atten1d_diff:
            plots_to_save.append(lambda: _dynamicmap_to_png(atten1d_diff, "atten1d_diff"))
        plots_to_display.append(atten1d)
        if atten1d_diff:
            plots_to_display.append(atten1d_diff)

    # 1d pcr
    pcr1d = _plot_pcr1d(ds0_, plot_save_opts)
    plots_to_save.append(lambda: _dynamicmap_to_png(pcr1d, "pcr1d"))
    plots_to_display.append(pcr1d)

    # confusion matrix, phase space
    if len(ds0.peak_idx) > 1:
        confusion_matrix_plot = _labeled_matrix(ds0.confusion_matrix, x="peak_idx", y="peak_idx2")
        plots_to_save.append(
            lambda: _dynamicmap_to_png(
                noise_matrix_plot.opts(plot_save_opts).opts(aspect="equal"), "noise_error_matrix", layout_engine=None
            )
        )
        plots_to_save.append(
            lambda: _dynamicmap_to_png(
                confusion_matrix_plot.opts(plot_save_opts).opts(aspect="equal"), "noise_error_matrix", layout_engine=None
            )
        )
        plots_to_save.append(
            lambda: _dynamicmap_to_png(phase_space_plot.opts(plot_save_opts), "phase_space", layout_engine=None, manual_subplot_adjust=True)
        )
        plots_to_display.append(noise_matrix_plot)
        plots_to_display.append(confusion_matrix_plot)
        plots_to_display.append(phase_space_plot)

    # bin probability correction
    bin_prob_plot = _plot_bin_prob(ds0, plot_save_opts)
    plots_to_save.append(lambda: _dynamicmap_to_png(bin_prob_plot, "bin_probability_correction"))
    plots_to_display.append(bin_prob_plot)

    # uc count eff
    uc_count_eff_plot = _plot_uc_count_eff(ds0, plot_save_opts)
    plots_to_save.append(lambda: _dynamicmap_to_png(uc_count_eff_plot, "uc_count_eff"))
    plots_to_display.append(uc_count_eff_plot)

    if save_fig_slices:
        for plot in plots_to_save:
            figs.update(plot())
    if in_notebook():
        for plot in plots_to_display:
            display(plot)  # noqa
        # display(pn.pane.HoloViews(hist_plot.opts(ylim=(1, None), show_legend=False, logy=True), backend="bokeh"))

    return figs


def detector_histograms(
    measurement_id: int,
    groupby: Union[List[str], None] = None,
    gauss_filter_width: float = 10,
    save_fig_slices=None,
):
    """
    Extract FOMs from time trace histograms on PNRDs.

    Args:
        measurement_id:
        groupby (List[str]): Traces will be split into groups and analyzed separately based on this parameter.
        gauss_filter_width (float): sigma for the gauss filter applied to smooth the histogram before guessing peaks
        save_fig_slices: When we sweep over multiple variables we often have hundreds or thousands of plots.  This
            determines if they are saved (True) or not (False).  If left as None, they will not be saved if run from
            within a jupyter notebook, but will be saved otherwise.

    Returns:
        The Analysis output given the measurement id, split into each combination of optical
        attenuation and bias.

        The :code:`output` fields is specified as follows:

        :code:`output`: ::

            {
                "groupby_params",
                "peak_fits_means": float,          # center of distribution of signal heights for each number split
                "peak_fits_sigmas": float,         # sigma of distribution of signal heights for each number split
                "peak_fits_weights": float,        # probability of being in each number split
                "peak_counts": float,              # number of counts in each number split
                "snr": float,                      # (µ_i - µ_{i-1}) / sqrt(𝜎_i^2 + 𝜎_{i-1}^2)
                "mean_photon_number",              # mean number of photons per groupby (0 * n0 + 1 * n1 + 2 * n2...)
                "cm_i",                            # matrix element for the confusion matrix at position i
            }
    """
    measurement = models.db.session.get(models.Measurement, measurement_id)
    df = measurement_to_dataframe(measurement)
    metadata = extract_common_metadata(measurement)

    groupby_defaults = [
        "attenuation_dB",
        "optical_attenuation_dB",
        "voltage_source_V",
        "trigger_level",
    ]

    if save_fig_slices is None:
        if in_notebook():
            save_fig_slices = False
        else:
            save_fig_slices = True

    if measurement_id <= 17216638:
        ds = df_to_xarray_v0(df)
        if groupby is None:
            groupby = [col for col in groupby_defaults if col in ds.dims]
    else:
        if groupby is None:
            groupby = [col for col in groupby_defaults if col in df.columns]
        ds = df_to_xarray_v1(df, groupby)

    time_sel, fig_trigger = find_trigger_time(ds.counts, groupby)
    ds0 = ds.sel(time_ns=time_sel, drop=True)

    if "voltage_source_V" not in ds.coords:
        ds0 = ds0.expand_dims(voltage_source_V=[measurement.test_meta["test_conditions"]["TestMethod"]["bias_voltage"]])

    pbar = tqdm(total=np.prod(ds0.counts.shape) / ds0.amplitude_V.size)
    (
        ds0["counts_smoothed"],
        guess_means,
        guess_sigmas,
        guess_amps,
        fit_means,
        fit_sigmas,
        fit_weights,
        bin_prob,
        bin_prob_err,
        photon_prob,
        photon_prob_err,
        uc_count_eff,
        uc_count_eff_err,
        confusion_matrix,
    ) = xr.apply_ufunc(
        _analyze_slice,
        ds0.amplitude_V,
        ds0.counts,
        input_core_dims=[["amplitude_V"], ["amplitude_V"]],
        output_core_dims=[["amplitude_V"], [], [], [], [], [], [], [], [], [], [], [], [], []],
        output_dtypes=[float, list, list, list, list, list, list, list, list, list, list, list, list, np.ndarray],
        vectorize=True,
        kwargs={"gauss_filter_width": gauss_filter_width, "pbar": pbar},
    )
    pbar.close()
    (
        ds0["peak_guesses_means"],
        ds0["peak_guesses_sigmas"],
        ds0["peak_guesses_amps"],
        ds0["peak_fits_means"],
        ds0["peak_fits_sigmas"],
        ds0["peak_fits_weights"],
        ds0["bin_prob"],
        ds0["bin_prob_err"],
        ds0["photon_prob"],
        ds0["photon_prob_err"],
        ds0["uc_count_eff"],
        ds0["uc_count_eff_err"],
    ) = (
        explode_along_new_dim(guess_means),
        explode_along_new_dim(guess_sigmas),
        explode_along_new_dim(guess_amps),
        explode_along_new_dim(fit_means),
        explode_along_new_dim(fit_sigmas),
        explode_along_new_dim(fit_weights),
        explode_along_new_dim(bin_prob),
        explode_along_new_dim(bin_prob_err),
        explode_along_new_dim(photon_prob),
        explode_along_new_dim(photon_prob_err),
        explode_along_new_dim(uc_count_eff),
        explode_along_new_dim(uc_count_eff_err),
    )
    ds0 = ds0.assign_coords(peak_idx=np.arange(ds0.sizes["peak_idx"]))
    ds0["confusion_matrix"] = explode_along_new_dim(confusion_matrix, ["peak_idx", "peak_idx2"]).assign_coords(
        peak_idx=np.arange(ds0.sizes["peak_idx"]),
        peak_idx2=np.arange(ds0.sizes["peak_idx"]),
    )

    N = ds0.counts.sum(dim="amplitude_V")
    ds0["peak_counts"] = N * ds0.peak_fits_weights
    ds0["counts_summed"] = (ds0.peak_counts * ds0.peak_idx).sum(dim="peak_idx")
    ds0["mean_photon_number"] = (ds0.peak_counts * ds0.peak_idx).mean(dim="peak_idx")
    ds0["snr"] = ds0.peak_fits_means.diff(dim="peak_idx") / xr.apply_ufunc(
        np.hypot, ds0.peak_fits_sigmas, ds0.peak_fits_sigmas.shift(peak_idx=1)
    ).isel(peak_idx=slice(1, None))

    threshs = _thresh_for_budget(ds0)
    noise_matrix_plot = _ineff_matrix(ds0, threshs)
    phase_space_plot = eff_curve(ds0)

    # calculate pdfs for plots
    dx = np.diff(ds.amplitude_V.values[:2])
    ds0["pdf"] = (
        [dim for dim in ds0.dims if dim not in ["amplitude_V", "peak_idx2"]] + ["amplitude_V"],
        (N * dx * ds0["peak_fits_weights"]).values.reshape(*ds0["peak_fits_weights"].shape, -1)
        * norm.pdf(
            ds0.amplitude_V.values,
            loc=ds0["peak_fits_means"].data.reshape(*ds0["peak_fits_means"].shape, -1),
            scale=ds0["peak_fits_sigmas"].data.reshape(*ds0["peak_fits_sigmas"].shape, -1),
        ),
    )

    trig_fig = matplotlib_fig_to_png(hv.renderer("matplotlib").get_plot(fig_trigger).state, layout_engine=None)
    figs = {"trigger": trig_fig}

    figs = _generate_figs(ds0, noise_matrix_plot, phase_space_plot, figs, save_fig_slices)

    cm_ds = ds0.confusion_matrix.rename("cm").to_dataset(dim="peak_idx2")
    cm_ds = cm_ds.rename({var: f"cm_{var}" for var in cm_ds.data_vars})

    df_out = (
        ds0[groupby + ["peak_fits_means", "peak_fits_sigmas", "peak_fits_weights", "peak_counts", "snr", "mean_photon_number"]]
        .to_dataframe()
        .dropna(how="all", subset="peak_fits_means")
    )
    df_out = df_out.join(cm_ds.to_dataframe(), how="left").reset_index()

    return AnalysisFunctionOutput(
        output={
            "groupby": groupby,
            "df": df_out.to_dict("list"),
        },
        summary_plot=trig_fig,
        measurement_id=measurement_id,
        supplementary_plots=figs,
        meta=metadata,
    )
