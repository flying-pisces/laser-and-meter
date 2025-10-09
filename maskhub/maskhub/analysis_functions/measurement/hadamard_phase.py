import numpy as np
import pandas as pd
from scipy.signal import find_peaks, correlate, hilbert
from scipy.stats import circmean, circstd
from itertools import combinations_with_replacement, combinations
import matplotlib.pyplot as plt

from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png, matplotlib_fig_dict_to_png_dict
from maskhub import models
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe, get_dataframe_from_measurement


def interference_phase_offset(measurement_id: int, keep: list[float] = None) -> AnalysisFunctionOutput:
    """
    Function to calculate the phase offsets :math:`\delta\phi_{ii, jj}` between the time-domain traces of N interference fringes.

    Args:
        measurement_id (int): Measurement id
        keep (list): [OPTIONAL] Percentage in the portion to keep in the time-domain data trace

    Returns:
        Phase offsets :math:`\delta\phi_{ii, jj}` with their uncertainties :math:`\sigma_{\delta\phi}`
        between all pairs (ii, jj) of the N interference fringes

        The :code:`output` and :code:`meta` fields are specified as follows:

        :code:`output`: ::

            {
                "ii": list[int],            # ii_th output
                "jj": list[int],            # jj_th output
                "output_io_0": list[int],   # input port number 0
                "output_io_1": list[int],   # input port number 1
                "dphi": list[float],        # phase offset between the ii_th and jj_th outputs
                "sig": list[float],         # uncertainty of the phase offset estimation
                "input_io_0": int,          # input port number 0
                "input_io_1": int,          # input port number 1
                "avg_pwr_per_output": list[float], # average optical power at each output
            }

        :code:`meta`: ::

            {
                "execution_flags": list[str], # a list of flags
            }

    Owner:
        Kaikai Liu (kliu@psiquantum.com)
    """

    df, meas_meta = get_dataframe_from_measurement(measurement_id)
    flags = []

    # get input port numbers
    if ("optical_in_1" in df.columns) & ("optical_in_2" in df.columns):
        input_io_0 = int(df["optical_in_1"].unique()[0])
        input_io_1 = int(df["optical_in_2"].unique()[0])
    else:
        try:
            input_io_0 = meas_meta["test_conditions"]["DiConMXR"]["opt_io"][0][0][0]
            input_io_1 = meas_meta["test_conditions"]["KeysightLMS"]["second_input"]
        except Exception as e:
            print(f"Cannot retrieve optical io ports: {e}.")
            input_io_0 = None
            input_io_1 = None
            flags.append("NO_INPUT_PORT_INFO")  # Raise flag

    # Get output port numbers
    output_io = np.sort(df["optical_out"].unique()).tolist()
    N = len(output_io)  # N outputs

    # Save the time-domain optical power traces in a 2D array
    t0 = df[df["optical_out"] == output_io[0]]["time_s"].to_numpy()
    ys = np.zeros((N, len(t0)))
    for ii in range(N):
        y = df[df["optical_out"] == output_io[ii]]["optical_power_W"].to_numpy()
        ys[ii, :] = y

    # Synchronize the channels
    ys = _sync_channels(t0, ys)

    # Plot all the time-domain traces
    fig, axs = plt.subplots(N, 1, figsize=(8, N * 1.2))
    plt.subplots_adjust(hspace=0)
    for ii in range(N):
        axs[ii].plot(t0 * 1e3, ys[ii, :])
        axs[ii].set_xlabel("Time (ms)") if ii == N - 1 else ""
        axs[ii].set_ylabel(f"Out_{output_io[ii]} (W)")
    plt.close(fig)

    # Get the cropping masks
    if keep is None:
        keep = [0.8, 0.6]
    mask1, mask2 = _one_direction_chop(t0, ys, keep)
    df_results = []
    fig_dict = {}
    for ii, jj in combinations(np.arange(len(output_io)), 2):
        # Retrieve the fringe signals for the two outputs [ii, jj]
        y1 = ys[ii, :]
        y2 = ys[jj, :]
        try:
            # 1st mask for keeping the high-integraty data
            t = t0[mask1]
            y1 = y1[mask1]
            y2 = y2[mask1]
            _, _, dtheta, _, _ = hilbert_phase_estimator(y1, y2)
            # 2nd mask for removing phase jumps (Gibbs phenomenon)
            Δφ = circmean(dtheta[mask2])
            N_pts = len(dtheta[mask2])
            std = circstd(dtheta[mask2])
            sig_Δφ = std / np.sqrt(N_pts)
        except Exception as e:
            print(f"Error in phase estimation: {e}")
        result = {
            "ii": ii,
            "jj": jj,
            "output_io_0": output_io[ii],
            "output_io_1": output_io[jj],
            "dphi": Δφ,
            "sig": sig_Δφ,
        }
        df_results.append(result)

        # plot the pair of fringes and extracted phase in time-domain
        fig_ii_jj, axs = plt.subplots(1, 2, figsize=(6, 3))
        plt.subplots_adjust(wspace=0.4)
        axs[0].plot(t * 1e3, y1 * 1e3, ".", markersize=1, label=f"out {output_io[ii]}")
        axs[0].plot(t * 1e3, y2 * 1e3, ".", markersize=1, label=f"out {output_io[jj]}")
        axs[0].set_xlabel("Time (ms)")
        axs[0].set_ylabel("Output (mW)")
        axs[0].set_title(f"input_io [{input_io_0}, {input_io_1}], output_io [{output_io[ii]}, {output_io[jj]}]")

        ddtheta = np.angle(np.exp(1j * dtheta[mask2]) / np.exp(1j * circmean(dtheta[mask2])))
        axs[1].plot(t[mask2] * 1e3, ddtheta * 1e3, ".", markersize=1)
        axs[1].set_xlabel("Time (ms)")
        axs[1].set_ylabel(r"$\delta\phi$ - mean (mrad)")
        axs[1].set_title(f"mean {Δφ:.3f} rad \n std {std * 1e3:.1f} mrad, " + r"std$/\sqrt{N}$ " + f"{sig_Δφ * 1e3:.1f} mrad")
        plt.tight_layout()
        plt.close(fig_ii_jj)
        fig_dict[f"{output_io[ii]}_{output_io[jj]}"] = fig_ii_jj

    df_results = pd.DataFrame(df_results)

    # flagging
    avg_pwr_per_output = np.mean(ys, axis=1).tolist()
    if (np.max(avg_pwr_per_output) > 1) & df_results["dphi"].isna().any():
        flags.append("BAD_DATATRACE")

    # AnalysisFunctionOutput
    output_dict = df_results.to_dict(orient="list")
    output_dict["input_io_0"] = input_io_0
    output_dict["input_io_1"] = input_io_1
    output_dict["avg_pwr_per_output"] = avg_pwr_per_output
    meta_dict = {}
    meta_dict["execution_flags"] = flags
    summary_plot = matplotlib_fig_to_png(fig)
    supplementary_plots = matplotlib_fig_dict_to_png_dict(fig_dict)

    return AnalysisFunctionOutput(
        output=output_dict,
        meta=meta_dict,
        summary_plot=summary_plot,
        supplementary_plots=supplementary_plots,
        measurement_id=measurement_id,
    )


def _sync_channels(t, ys):
    """
    This function synchronizes the time-domain traces
    from different channels based on cross correlation.
    """
    # Find peaks in the derivative of the signal
    N, pts = ys.shape
    dydt2 = np.gradient(ys, t, axis=1) ** 2
    x_ref = dydt2[0, :]
    ys_syched = np.zeros((ys.shape))
    for ii in range(N):
        xcorr = correlate(dydt2[ii, :], x_ref, mode="full")
        lag = int(np.argmax(xcorr) - (pts - 1))
        ys_syched[ii, :] = np.roll(ys[ii, :], -lag)
    return ys_syched


def _one_direction_chop(t, ys, keep):
    """
    Since the phase modulation waveform is sawtooth, this function generate the masks to keep the part
    in the time-domain interference trace that corresponds to the linear and gradual phase increase part
    while removing the sharp phase decreasing part.
    """
    keep1 = keep[0]
    keep2 = keep[1]
    idx_max = np.argmax(np.max(ys, axis=1))
    y = ys[idx_max, :]

    # Find peaks in the derivative of the signal
    dydt = np.gradient(y, t) ** 2
    y_max = np.max(dydt)
    peaks, _ = find_peaks(dydt, height=0.2 * y_max, distance=len(t) // 5)

    spike_times = t[peaks]
    T = np.mean(np.diff(spike_times))  # average time between peaks

    # Remove data in a small window around each spike
    mask1 = np.ones_like(t, dtype=bool)
    for st in spike_times:
        dT = (1 - keep1) * T / 2
        mask1 &= ~((t > st - dT) & (t < st + dT))
    t = t[mask1]
    mask2 = np.ones_like(t, dtype=bool)
    for st in spike_times:
        dT = (1 - keep2) * T / 2
        mask2 &= ~((t > st - dT) & (t < st + dT))

    return mask1, mask2


def hilbert_phase_estimator(y1, y2):
    """
    This function uses hilbert transform to estimate the phases of two interference traces,
    y1 and y2, and the phase offset :math:`\delta\phi` between the two.
    """
    # remove dc & normalise
    y1c = y1 - y1.mean()
    y2c = y2 - y2.mean()
    y1c /= np.sqrt(np.mean(y1c**2))
    y2c /= np.sqrt(np.mean(y2c**2))

    # complex analytic signals
    z1 = hilbert(y1c)
    z2 = hilbert(y2c)

    # instantaneous phase difference
    dtheta = np.angle(z1 * np.conj(z2))  # in (-π,π]
    theta1 = np.angle(z1)  # in (-π,π]
    theta2 = np.angle(z2)  # in (-π,π]

    # circular mean (EXTREMELY IMPORTANT TO USE CIRCULAR MEAN))
    delta_hat = circmean(dtheta)  # circular mean of phase difference, same as np.angle(np.mean(np.exp(1j*dtheta)))
    sigma = circstd(dtheta)  # circular std of phase difference, same as np.sqrt(-2*np.log(np.abs(np.mean(np.exp(1j*dtheta)))))

    return delta_hat, sigma, dtheta, theta1, theta2


def interference_ellipse(measurement_id: int) -> AnalysisFunctionOutput:
    """
    Plot the optical powers for each pair :math:`(ii, jj)` of the time-domain interference fringes
    from the N outputs of a linear optical network circuit such as hadamard and GMZI.
    Fit the ellipse quadratic representation to the data, evaluate the fitting, and the elliptical phases.

    Note:
        *Given*:

        - :math:`(y_{ii}, y_{jj})`: pairs of the detected output power.

        *Protocol*:

        1. Plot all the pairs of outputs :math:`(ii, jj)`: and visualize the ellipses.
        2. Fit each ellipse using the quadratic representation :math:`Ax^2 + Bxy + Cy^2 + Dx + Ey + F = 0`.

    Args:
        measurement_id: The id of the measurement to analyze.

    Returns:
        The analysis plots the ellipses for each output pair :math:`(ii, jj)` and the fitted elliptic curves,
        and returns the fitting parameters and :math:`R^2` values in a dictionary.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`output`: ::

            {
                "phi": list[float],     # rotation angle of the semi-major axis from ellipse fit
                "R2": list[float],      # R^2 value of the ellipse fit
            }

        :code:`meta`: ::

            {
                "ii": list[int],        # ii_th output
                "jj": list[int],        # jj_th output
                "x0": list[float],      # x0 coordinate of the ellipse center from ellipse fit
                "y0": list[float],      # y0 coordinate of the ellipse center from ellipse fit
                "ap": list[float],      # semi-major axis length from ellipse fit
                "bp": list[float],      # semi-minor axis length from ellipse fit
                "e": list[float],       # eccentricity from ellipse fit
                "phi": list[float],     # rotation angle of the semi-major axis from ellipse fit
                "R2": list[float],      # R^2 value of the ellipse fit
            }

    Owner:
        Kaikai Liu (kliu@psiquantum.com)
    """

    measurement = models.Measurement.query.get(measurement_id)
    df = measurement_to_dataframe(measurement)
    n_list = np.sort(df["optical_out"].unique())
    N = len(n_list)  # N outputs

    fig, axs = plt.subplots(N, N, figsize=(20, 20))
    plt.subplots_adjust(wspace=0.5)  # try 0.3, 0.5, 1.0 as needed
    plt.subplots_adjust(hspace=0.5)  # try 0.3, 0.5, 1.0 as needed
    results = []
    for ii, jj in combinations_with_replacement(np.arange(N), 2):
        n1 = n_list[ii]
        n2 = n_list[jj]
        df1 = df[df["optical_out"] == n1]
        df2 = df[df["optical_out"] == n2]

        y1 = df1["optical_power_W"].values
        y2 = df2["optical_power_W"].values

        axs[ii, jj].scatter(y1, y2)
        axs[jj, ii].scatter(y2, y1) if ii != jj else None

        if ii != jj:
            try:
                coeffs, params, R2 = _lsq_fit_ellipse(y1, y2)
                x_fit, y_fit = _get_ellipse_pts(params)
                axs[ii, jj].plot(x_fit, y_fit, color="tab:orange")
                axs[ii, jj].set_title(r"R$^{2}$" + f"={R2:.2f}")
                axs[jj, ii].plot(y_fit, x_fit, color="tab:orange")
                axs[jj, ii].set_title(r"R$^{2}$" + f"={R2:.2f}")
                result = [ii, jj] + list(params) + [R2]
                results.append(result)
            except Exception as e:
                print(f"Fit failed for outputs {n1} and {n2}: {e}")
                axs[ii, jj].set_title("Fit failed")
                axs[jj, ii].set_title("Fit failed")
                result = [ii, jj] + [np.nan] * 7  # 6 params + R2
                results.append(result)

        # set x and y axis the same scale and range
        # (ii, jj)
        axs[ii, jj].set_xlabel(f"Out {n1} (W)")
        axs[ii, jj].set_ylabel(f"Out {n2} (W)")
        axs[ii, jj].set_aspect("equal")
        y1_range = np.max(y1) - np.min(y1)
        y2_range = np.max(y2) - np.min(y2)
        if y1_range < y2_range:
            axs[ii, jj].set_xlim((np.min(y1) + np.max(y1)) / 2 - y2_range / 2, (np.min(y1) + np.max(y1)) / 2 + y2_range / 2)
        else:
            axs[ii, jj].set_ylim((np.min(y2) + np.max(y2)) / 2 - y1_range / 2, (np.min(y2) + np.max(y2)) / 2 + y1_range / 2)
        # (jj, ii)
        axs[jj, ii].set_xlabel(f"Out {n1} (W)")
        axs[jj, ii].set_ylabel(f"Out {n2} (W)")
        axs[jj, ii].set_aspect("equal")
        y1_range = np.max(y1) - np.min(y1)
        y2_range = np.max(y2) - np.min(y2)
        if y1_range > y2_range:
            axs[jj, ii].set_xlim((np.min(y2) + np.max(y2)) / 2 - y1_range / 2, (np.min(y2) + np.max(y2)) / 2 + y1_range / 2)
        else:
            axs[jj, ii].set_ylim((np.min(y1) + np.max(y1)) / 2 - y2_range / 2, (np.min(y1) + np.max(y1)) / 2 + y2_range / 2)

    plt.close()

    # AnalysisFunctionOutput
    boxplot_png = matplotlib_fig_to_png(fig)
    df_results = pd.DataFrame(results, columns=["ii", "jj", "x0", "y0", "ap", "bp", "e", "phi", "R2"])
    df_output = df_results[["phi", "R2"]].copy()
    output_dict = df_output.to_dict(orient="list")
    meta_dict = df_results.to_dict(orient="list")

    return AnalysisFunctionOutput(
        output=output_dict,
        meta=meta_dict,
        summary_plot=boxplot_png,
        measurement_id=measurement_id,
    )


def _lsq_fit_ellipse(x, y):
    """
    Fit an ellipse to a set of points using least squares method.

    Fit the coefficients a,b,c,d,e,f, representing an ellipse described by
    the formula F(x,y) = ax^2 + bxy + cy^2 + dx + ey + f = 0 to the provided
    arrays of data points x=[x1, x2, ..., xn] and y=[y1, y2, ..., yn].

    Based on the algorithm of Halir and Flusser, "Numerically stable direct
    least squares fitting of ellipses'.

    Parameters
    ----------
    x : array_like
        x-coordinates of the points.
    y : array_like
        y-coordinates of the points.

    Returns
    -------
    tuple
        A tuple containing the parameters of the fitted ellipse (a, b, c, d, e, f, R2),
        where R2 is the residual-based goodness-of-fit measure, R2 = 1 - (SSE / SST).
    """
    x = np.asarray(x)
    y = np.asarray(y)

    D1 = np.vstack([x**2, x * y, y**2]).T
    D2 = np.vstack([x, y, np.ones(len(x))]).T
    S1 = D1.T @ D1
    S2 = D1.T @ D2
    S3 = D2.T @ D2
    T = -np.linalg.inv(S3) @ S2.T
    M = S1 + S2 @ T
    C = np.array(((0, 0, 2), (0, -1, 0), (2, 0, 0)), dtype=float)
    M = np.linalg.inv(C) @ M
    _, eigvec = np.linalg.eig(M)

    # Strip small imaginary parts due to numerical errors
    eigvec = np.real_if_close(eigvec, tol=1000)

    con = 4 * eigvec[0] * eigvec[2] - eigvec[1] ** 2
    valid = np.nonzero(con > 0)[0]
    if len(valid) != 1:
        raise ValueError("Ambiguous or no valid ellipse solution found")

    ak = eigvec[:, np.nonzero(con > 0)[0]]

    coeffs = np.concatenate((ak, T @ ak)).ravel()

    # Calculate R2
    params = _cart_to_pol(coeffs)
    x_fit, y_fit = _get_ellipse_pts(params)
    data_points = np.stack((x, y), axis=1)  # shape: (N_data, 2)
    fit_points = np.stack((x_fit, y_fit), axis=1)  # shape: (N_fit, 2)

    d_list = []
    for p in data_points:
        dists = np.linalg.norm(fit_points - p, axis=1)  # all distances to this point
        d_list.append(np.min(dists))  # smallest distance to fitted curve
    d_list = np.array(d_list)
    SS_res = np.sum(d_list)  # sum of residuals
    SS_tot = np.sum(np.sqrt(np.sum((data_points - np.mean(data_points, axis=0)) ** 2, axis=1)))  # total sum of |p_i - p|

    R2 = 1 - (SS_res / SS_tot)  # R^2 value

    return coeffs, params, R2


def _cart_to_pol(coeffs):
    """
    Convert the cartesian conic coefficients, (a, b, c, d, e, f), to the
    ellipse parameters, where F(x, y) = ax^2 + bxy + cy^2 + dx + ey + f = 0.
    The returned parameters are x0, y0, ap, bp, e, phi, where (x0, y0) is the
    ellipse centre; (ap, bp) are the semi-major and semi-minor axes,
    respectively; e is the eccentricity; and phi is the rotation of the semi-
    major axis from the x-axis.

    """

    # We use the formulas from https://mathworld.wolfram.com/Ellipse.html
    # which assumes a cartesian form ax^2 + 2bxy + cy^2 + 2dx + 2fy + g = 0.
    # Therefore, rename and scale b, d and f appropriately.
    a = coeffs[0]
    b = coeffs[1] / 2
    c = coeffs[2]
    d = coeffs[3] / 2
    f = coeffs[4] / 2
    g = coeffs[5]

    den = b**2 - a * c
    if den > 0:
        raise ValueError("coeffs do not represent an ellipse: b^2 - 4ac must be negative!")

    # The location of the ellipse centre.
    x0, y0 = (c * d - b * f) / den, (a * f - b * d) / den

    num = 2 * (a * f**2 + c * d**2 + g * b**2 - 2 * b * d * f - a * c * g)
    fac = np.sqrt((a - c) ** 2 + 4 * b**2)
    # The semi-major and semi-minor axis lengths (these are not sorted).
    ap = np.sqrt(num / den / (fac - a - c))
    bp = np.sqrt(num / den / (-fac - a - c))

    # Sort the semi-major and semi-minor axis lengths but keep track of
    # the original relative magnitudes of width and height.
    width_gt_height = True
    if ap < bp:
        width_gt_height = False
        ap, bp = bp, ap

    # The eccentricity.
    r = (bp / ap) ** 2
    if r > 1:
        r = 1 / r
    e = np.sqrt(1 - r)

    # The angle of anticlockwise rotation of the major-axis from x-axis.
    if b == 0:
        phi = 0 if a < c else np.pi / 2
    else:
        ratio = (2.0 * b) / (a - c)
        if np.iscomplexobj(ratio):
            # If the ratio is complex, we take the real part.
            ratio = np.real(ratio)
            print("Ratio is complex, taking real part:", ratio)
        phi = np.arctan(ratio) / 2
        if a > c:
            phi += np.pi / 2
    if not width_gt_height:
        # Ensure that phi is the angle to rotate to the semi-major axis.
        phi += np.pi / 2
    phi = phi % np.pi

    return x0, y0, ap, bp, e, phi


def _get_ellipse_pts(params, npts=200, tmin=0, tmax=2 * np.pi):
    """
    Calculate the (x, y) points on the ellipse parametrized by (x0, y0, ap, bp, e, phi)
    for values of the parametric variable t between tmin and tmax.

    """

    x0, y0, ap, bp, e, phi = params
    # A grid of the parametric variable, t.
    t = np.linspace(tmin, tmax, npts)
    x = x0 + ap * np.cos(t) * np.cos(phi) - bp * np.sin(t) * np.sin(phi)
    y = y0 + ap * np.cos(t) * np.sin(phi) + bp * np.sin(t) * np.cos(phi)
    return x, y
