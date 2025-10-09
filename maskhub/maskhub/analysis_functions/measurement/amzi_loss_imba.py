# The following code is the analysis function
from maskhub import models
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
)
from maskhub.analysis_functions.utils.resonances import peak_detect
from typing import Optional
from scipy.optimize import least_squares
from scipy.ndimage import gaussian_filter1d
from scipy.ndimage import maximum_filter1d
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from functools import partial


# the main function
def amzi_loss_imba(
    measurement_id: int,
    port_map: dict = {'t1': (1, 3), 'x1': (1, 4), 't2': (2, 4), 'x2': (2, 3)},
    wavelength_range_m: list = [1500e-9, 1600e-9],
    std_factor: float = 0.2,
    window_size_m: float = 1e-9,
    noise_floor_dBm: float = -70,
    pre_knowledge: list = [None, None],
    initial_guess=[0.0, -0.1],  # Initial guess for loss and imbalance
    smooth_window_m: Optional[float] = None,
    *args,
    **kwargs,
):
    """
    Analysis function to calculate the loss imbalance in the AMZI.

    Args:
        measurement_id: The id of the measurement to analyze.
        port_map: The port map for the measurement, defining the through and cross ports.
        wavelength_range_m: The range of spectrum to analyze in meters, default is 1500-1600 nm.
        std_factor: To be considered a peak, the difference with respect to the window mean \
        must be larger than std_factor * [standard deviation] in the window.
        window_size_m: The window size for the peak detection in meters.
        noise_floor_dBm: The noise floor in dBm, default is -70 dBm.
        pre_knowledge: [loss, imbalance] that are known beforehand, estimated from the previous data
                        it can be [None, None] but can't be two known values.
        initial_guess: Initial guess for loss and imbalance, default is [0.0, -0.1].
        smooth_window_m: Optional[float] = None, The window size for the smoothing in meters.

    Returns:
        the wavelength dependent extinction ratio of different ports combinations,
        the wavelength dependent loss the AMZI arm and imbalance of the AMZI splitter
        and the corresponding standard deviation
        two plots of the above results

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`output`: ::

            {
                'wavelength_m: wavelength of AMZI valleys in meters,
                'ER_t1': Extinction ratio of the though port 1,
                'ER_x1': Extinction ratio of the cross port 1,
                'ER_t2': Extinction ratio of the though port 2,
                'ER_x2': Extinction ratio of the cross port 2,
                'loss': Loss difference between the two arms of the AMZI,
                'imbalance': Power imbalance of the AMZI splitter through port, compare to 50%
                'loss_std': Standard deviation of the loss difference,
                'imbalance_std': Standard deviation of the splitter imbalance
                'signal_loss': The average loss near 1560 nm, will be nan if nothing near 1560 nm
                'signal_imba': The average imbalance near 1560 nm, will be nan if nothing near 1560 nm\
                the imbalance is interm of cross_port power ratio - 50%
                'avg_loss': The average loss over the whole spectrum
                'avg_imba': The average imbalance over the whole spectrum
            }

    Owner:
        Jingwei Ling (jling@psiquantum.com)
    """
    plt.rcParams.update({'font.size': 14})
    bool_loss = pre_knowledge[0] is None
    bool_imba = pre_knowledge[1] is None
    ER = pd.DataFrame()
    # Load spectrum data, filter by wavelength range,
    # add a new column to the spectrum data frame, which is the envelope, zero array for now
    measurement = models.Measurement.query.get(measurement_id)
    spectrum = measurement_to_dataframe(measurement)
    # print data shape
    print(f"Measurement data length: {len(spectrum.wavelength_m)}")
    spectrum = spectrum.loc[(spectrum.wavelength_m > wavelength_range_m[0]) &
                            (spectrum.wavelength_m < wavelength_range_m[1])]
    if smooth_window_m is not None:
        spectrum = _smoothen_spectrum(spectrum, smooth_window_m)
    spectrum['envelope'] = np.zeros(len(spectrum))
    spectrum_group = spectrum.groupby(["optical_in", "optical_out"])
    # check if the port map is valid, the spectrum_group should have matched keys
    # if set(port_map.values())!=set(spectrum_group.groups.keys()):
    #     return AnalysisFunctionOutput()
    port_map = pd.DataFrame(port_map)     # convert the port_map to a dataframe for easy access
    for i, (o_in, o_out) in enumerate(
        spectrum_group.groups.keys()
    ):
        io_spectrum = spectrum_group.get_group((o_in, o_out))
        wl_m = io_spectrum["wavelength_m"].to_numpy()
        power_dB = io_spectrum["optical_power_dBm"].to_numpy()
        # Find peak indices
        lookahead_pts = _verify_lookahead(wl_m, window_size_m)
        idx_p = peak_detect(power_dB, "min", lookahead_pts, std_factor)
        # Find trough indices
        idx_t = ((idx_p[:-1] + idx_p[1:]) / 2).astype(int)
        envelope = _envelope_from_maxfilter(idx_t, wl_m, power_dB)
        # add evnelope to the "spectrum_group" as a new column
        # spectrum_group.get_group((o_in, o_out))["envelope"]=envelope
        spectrum.loc[(spectrum.optical_in == o_in) & (spectrum.optical_out == o_out), 'envelope'] = envelope
        # Calculate the ER
        ER_tmp = envelope[idx_p] - power_dB[idx_p]
        ER = pd.concat([ER, pd.DataFrame({
            "optical_in": [o_in] * len(ER_tmp),
            "optical_out": [o_out] * len(ER_tmp),
            "ER_dB": ER_tmp,
            "wavelength_m": wl_m[idx_p],
        })], ignore_index=True)

    # re-arrange the ER data based on the port map, caculate the loss and imbalance
    ER_rag = _RearrangeER(ER, port_map, pre_knowledge=pre_knowledge, initial_guess=initial_guess)
    output = ER_rag.ER
    ER_max = np.max(power_dB) - noise_floor_dBm
    output = output[(output.ER_t1 < ER_max) & (output.ER_t2 < ER_max) & (output.ER_x1 < ER_max) &
                    (output.ER_x2 < ER_max)]
    # calculate the average loss and imbalance near 1560 nm
    mask = (output.wavelength_m > 1555e-9) & (output.wavelength_m < 1565e-9)
    signal_loss = np.mean(output[mask].loss).tolist()
    signal_imba = np.mean(output[mask].imba).tolist()
    average_loss = np.mean(output.loss).tolist()
    average_imba = np.mean(output.imba).tolist()

    # plot the summary plot
    summary_fig = _plot_summary_plot(
        port_map, spectrum_group, output,
        lookahead_pts=lookahead_pts, std_factor=std_factor, bool_loss=bool_loss,
        bool_imba=bool_imba, fig_size=(10, 10)
    )
    summary_plot = matplotlib_fig_to_png(summary_fig)
    # output
    return AnalysisFunctionOutput(
        output={
            'wavelength_m': output.wavelength_m.tolist(),
            'ER_t1': output.ER_t1.tolist(),
            'ER_x1': output.ER_x1.tolist(),
            'ER_t2': output.ER_t2.tolist(),
            'ER_x2': output.ER_x2.tolist(),
            'loss': output.loss.tolist(),
            'imbalance': output.imba.tolist(),
            'loss_std': output.loss_std.tolist(),
            'imbalance_std': output.imba_std.tolist(),
            'signal_loss': signal_loss,
            'signal_imba': signal_imba,
            'avg_loss': average_loss,
            'avg_imba': average_imba,
        },
        meta={
        },
        summary_plot=summary_plot,
        # supplementary_plots=supplementary_plots,
        measurement_id=measurement_id
    )


# The complimentary functions

def _smoothen_spectrum(spectrum, smooth_window_m):
    """
    Smoothen the spectrum by applying gaussian filter to the power_dB column
    Args:
        spectrum (pd.DataFrame): The spectrum data frame.
        smooth_window_m (float): The window size for the smoothing in meters.
    """
    # find the smooth window in points
    smooth_window_p = int(smooth_window_m /
                          (spectrum.wavelength_m.iloc[-1] - spectrum.wavelength_m.iloc[0]) * len(spectrum))
    smooth_window_p = 1 if smooth_window_p == 0 else smooth_window_p
    spectrum["optical_power_dBm"] = gaussian_filter1d(spectrum["optical_power_dBm"], sigma=smooth_window_p)
    return spectrum


def _verify_lookahead(x, lookahead_x):
    """
    Utility function to obtain the number of points in an interval by allowing the user to
        specify the length of the interval (lookahead_x) in units of the initial array (x)
    Args:
        x (array): array for which lookahead interval must be determined
        lookahead_x (float): length of interval in units of x

    Returns:
        lookahead_pts (int)
    """
    lookahead_pts = int(float(lookahead_x) / (abs(x[-1] - x[0]) / (len(x))))
    assert lookahead_pts != 0

    return lookahead_pts


# obsolete function, extract the envelope from the troughs/maxima of the spectrum,
# swithched to maximum filter
def _envelope_from_throughs(idx_t, wavelength_m, power_s):

    """
    get the envelope from the troughs/maxima of the spectrum
    """
    fit = np.polyfit(wavelength_m[idx_t], power_s[idx_t], 4)
    envelope = np.polyval(fit, wavelength_m)

    return envelope


def _envelope_from_maxfilter(idx_t, wavelength_m, power_s):

    """
    get the envelope from the maximum filter of the spectrum
    """
    default_window_size = 1e-9  # m
    default_window_size = int(default_window_size / (wavelength_m[-1] - wavelength_m[0])
                              * len(wavelength_m))
    window_size = max(default_window_size, int(len(power_s)/len(idx_t)))
    # Apply a maximum filter to find the local maxima
    envelope = maximum_filter1d(power_s, size=window_size)
    envelope = gaussian_filter1d(envelope, sigma=window_size/2)

    return envelope


def _estimate_loss_and_coupler_error(ER_t1, ER_x1, ER_t2, ER_x2,
                                     pre_knowledge=[0.0, 0.0], initial_guess=[0.0, -0.2]):

    """
    Function to extract loss imbalance and coupler error based on expressions for exctinction ratio,
    assuming the same imbalance for the input and output couplers.
    pre_knowledge = [loss, imbalance] that are known beforehand, estimated from the previous data
    """
    bool_loss = pre_knowledge[0] is None
    bool_imba = pre_knowledge[1] is None

    # normalized imbalance to delta
    # imbalance = (1 + delta)^2 / ((1 + delta)^2 + 1) - 0.5
    # delta =np.sqrt((0.5+imba)/(0.5-imba))-1

    def _get_ER_t1_dB(loss_dB, imba):
        delta = np.sqrt((0.5+imba)/(0.5-imba))-1
        return 10 * np.log10(((10**(-loss_dB / 20)+(1 + delta) ** 2) /
                              (np.abs(10**(-loss_dB/20)-(1+delta)**2)+1e-14))**2)

    def _get_ER_x1_dB(loss_dB, imba):
        return 10 * np.log10(((1+10**(-loss_dB/20)) /
                              (1+1e-14-10**(-loss_dB/20)))**2) if bool_loss else 1000

    def _get_ER_t2_dB(loss_dB, imba):
        delta = np.sqrt((0.5+imba)/(0.5-imba))-1
        return 10 * np.log10((((1+delta)**2*10**(-loss_dB/20)+1) /
                              ((1+delta)**2*10**(-loss_dB/20)-1)+1e-14)**2)

    def _get_ER_x2_dB(loss_dB, imba):
        return 10 * np.log10(((1+10**(-loss_dB/20)) /
                              (np.abs(1-10**(-loss_dB/20))+1e-14))**2) if bool_loss else 1000

    if np.isnan(ER_x1) and np.isnan(ER_x2) and (np.isnan(ER_t1) or np.isnan(ER_t2)):
        return np.nan, np.nan, np.nan, np.nan

    # Step 1: Estimate loss from cross ports
    def _objective_loss(params):
        loss_dB = params[0]
        residuals = []
        if not np.isnan(ER_x1):
            residuals.append(_get_ER_x1_dB(loss_dB, 0) - ER_x1)  # imbalance doesn't affect cross port ER
        if not np.isnan(ER_x2):
            residuals.append(_get_ER_x2_dB(loss_dB, 0) - ER_x2)  # imbalance doesn't affect cross port ER
        return residuals

    if bool_loss and (not np.isnan(ER_x1) or not np.isnan(ER_x2)):
        # Only optimize loss if we need to estimate it and have cross port data
        result_loss = least_squares(_objective_loss, [initial_guess[0]])
        loss_dB_est = result_loss.x[0]

        # Calculate std dev for loss estimate
        residual_variance_loss = 2 * result_loss.cost / (2 - 1)  # n=2 (max possible cross ports), p=1
        jacobian_loss = result_loss.jac
        try:
            cov_matrix_loss = np.linalg.inv(jacobian_loss.T @ jacobian_loss) * residual_variance_loss
            loss_dB_stddev = np.sqrt(cov_matrix_loss[0, 0])
        except np.linalg.LinAlgError:
            loss_dB_stddev = np.nan
    else:
        loss_dB_est = pre_knowledge[0]
        loss_dB_stddev = np.nan  # No uncertainty estimate if using pre-knowledge

    # Step 2: Estimate imbalance using through ports and the estimated loss
    def _objective_imba(params, loss_dB_est=loss_dB_est):
        imba = params[0]
        residuals = []
        if not np.isnan(ER_t1):
            residuals.append(_get_ER_t1_dB(loss_dB_est, imba) - ER_t1)
        if not np.isnan(ER_t2):
            residuals.append(_get_ER_t2_dB(loss_dB_est, imba) - ER_t2)
        return residuals

    if bool_imba and (not np.isnan(ER_t1) or not np.isnan(ER_t2)):
        # Only optimize imbalance if we need to estimate it and have through port data
        result_imba = least_squares(partial(_objective_imba, loss_dB_est=loss_dB_est), [initial_guess[1]])
        coupler_imbalance_est = result_imba.x[0]
        # Calculate std dev for imbalance estimate
        residual_variance_imba = 2 * result_imba.cost / (2 - 1)  # n=2 (max possible through ports), p=1
        jacobian_imba = result_imba.jac
        try:
            cov_matrix_imba = np.linalg.inv(jacobian_imba.T @ jacobian_imba) * residual_variance_imba
            imba_fit_stddev = np.sqrt(cov_matrix_imba[0, 0])
        except np.linalg.LinAlgError:
            imba_fit_stddev = np.nan

        # Calculate sensitivity of imbalance to loss (d_imba/d_loss) using finite differences
        if loss_dB_stddev is not None and not np.isnan(loss_dB_stddev):
            delta_loss = max(1e-3, abs(loss_dB_est)*1e-4)

            # Get imbalance at loss + delta
            result_imba_plus = least_squares(partial(_objective_imba, loss_dB_est=loss_dB_est+delta_loss),
                                             [coupler_imbalance_est])
            imba_plus = result_imba_plus.x[0]

            # Get imbalance at loss - delta
            result_imba_minus = least_squares(partial(_objective_imba, loss_dB_est=loss_dB_est-delta_loss),
                                              [coupler_imbalance_est])
            imba_minus = result_imba_minus.x[0]

            d_imba_d_loss = (imba_plus - imba_minus) / (2 * delta_loss)

            # Total variance = fitting variance + (sensitivity)^2 * (loss variance)
            total_imba_variance = imba_fit_stddev**2 + (d_imba_d_loss * loss_dB_stddev)**2
            coupler_imbalance_stddev = np.sqrt(total_imba_variance)
        else:
            coupler_imbalance_stddev = imba_fit_stddev
    else:
        coupler_imbalance_est = pre_knowledge[1]
        coupler_imbalance_stddev = np.nan  # No uncertainty estimate if using pre-knowledge

    if (np.isnan(ER_t1) or np.isnan(ER_t2)):
        return loss_dB_est, np.nan, loss_dB_stddev, np.nan
    print(coupler_imbalance_est)
    print(_get_ER_t1_dB(loss_dB_est, coupler_imbalance_est))
    return loss_dB_est, coupler_imbalance_est, loss_dB_stddev, coupler_imbalance_stddev


class _RearrangeER:

    """
    Rearrenvelope ER data based on the port map.

    Args:
        ER (pd.DataFrame): The ER data, with wavelength_m, optical_in, optical_out, and ER_dB columns.
        port_map (object): An object with attributes t1, x1, t2, x2 representing the port map.

    Attributes:
        t for thought port, x for cross port
        ER (pd.DataFrame): The rearranged ER data with extracted loss and imbalance.

    """
    def __init__(self, ER, port_map, pre_knowledge=[0.0, 0.0], initial_guess=[0, 0]):
        # Group ER data by a key (assumes ER is grouped externally)
        ER_group = ER.groupby(["optical_in", "optical_out"])
        # Replace 'port' with the actual column name used for grouping

        # Extract the relevant groups based on the port_map
        self.t1 = ER_group.get_group(tuple(port_map.t1)).reset_index(drop=True)
        self.x1 = ER_group.get_group(tuple(port_map.x1)).reset_index(drop=True)
        self.t2 = ER_group.get_group(tuple(port_map.t2)).reset_index(drop=True)
        self.x2 = ER_group.get_group(tuple(port_map.x2)).reset_index(drop=True)

        # Rearrange the ER data based on the port map based on t1, find closest wavelength in the other ports
        ER_rearranged = pd.DataFrame()
        for num in range(len(self.t1)):
            wl_tmp = self.t1.wavelength_m[num]
            # find the closest wavelength in the other ports
            idx_x1 = np.argmin(np.abs(self.x1.wavelength_m - wl_tmp))
            idx_t2 = np.argmin(np.abs(self.t2.wavelength_m - wl_tmp))
            idx_x2 = np.argmin(np.abs(self.x2.wavelength_m - wl_tmp))
            ER_t1, ER_x1 = self.t1.ER_dB[num], self.x1.ER_dB[idx_x1],
            ER_t2, ER_x2 = self.t2.ER_dB[idx_t2], self.x2.ER_dB[idx_x2]
            # estimate the loss and coupler imbalance
            loss, imba, loss_std, imba_std = _estimate_loss_and_coupler_error(
                ER_t1, ER_x1, ER_t2, ER_x2, pre_knowledge=pre_knowledge, initial_guess=initial_guess)
            # update the initial guess
            initial_guess = [loss, imba]
            # rearrange the ER data
            ER_rearranged = pd.concat([ER_rearranged, pd.DataFrame({
                'wavelength_m': wl_tmp,
                'ER_t1': ER_t1,
                'ER_x1': ER_x1,
                'ER_t2': ER_t2,
                'ER_x2': ER_x2,
                'loss': loss,
                'imba': imba,
                'loss_std': loss_std,
                'imba_std': imba_std,
            }, index=[0])], ignore_index=True)
        self.ER = ER_rearranged


def _plot_summary_plot(port_map, spectrum_group, output, lookahead_pts, std_factor,
                       bool_loss=True, bool_imba=True, fig_size=(6.4, 4.8)):

    # want to have 2 subplots, one for the specturm and ER, one for the imbalance and loss
    fig, axs = plt.subplots(2, 1)
    fig.set_size_inches(*fig_size)
    fig.subplots_adjust(hspace=0.2)
    # Plot spectrum and envelope
    for key in port_map.keys():
        o_in, o_out = port_map[key]
        io_spectrum = spectrum_group.get_group((o_in, o_out))
        wl_m = io_spectrum["wavelength_m"].to_numpy()
        power_dB = io_spectrum["optical_power_dBm"].to_numpy()
        envelope = io_spectrum["envelope"].to_numpy()
        idx_p = peak_detect(power_dB, "min", lookahead_pts, std_factor)

        # Plot spectrum by key
        color_map = {'t1': 'blue', 'x1': 'orange', 't2': 'green', 'x2': 'purple'}
        axs[0].plot(wl_m, power_dB, color=color_map[key], label=key + f": I{o_in}, O{o_out}")
        axs[0].plot(wl_m, envelope, color=color_map[key], linestyle=':')
        axs[0].scatter(wl_m[idx_p], power_dB[idx_p], color=color_map[key], marker='.')

    # Configure legend for spectrum
    axs[0].legend(loc='lower left')

    # Plot loss and imbalance
    ax2 = axs[1].twinx()
    axs[1].plot(output['wavelength_m'], output['loss'], color='tab:green', marker='.', label='Loss (dB)')
    if bool_loss and bool_imba:
        axs[1].fill_between(
                        output['wavelength_m'],
                        output['loss'] - 0.5 * output['loss_std'],
                        output['loss'] + 0.5 * output['loss_std'],
                        color='lightgreen', alpha=0.5)
    ax2.plot(output['wavelength_m'], (output['imba']*100), color='tab:orange', marker='.', label='Imbalance (%)')
    if bool_imba and bool_loss:
        ax2.fill_between(
                        output['wavelength_m'],
                        100*(output['imba'] - 0.5 * output['imba_std']),
                        100*(output['imba'] + 0.5 * output['imba_std']),
                        color=(1.0, 0.627, 0.478), alpha=0.5)
    # Set labels
    axs[1].set_xlabel('Wavelength (m)')
    axs[1].set_ylabel('Loss (dB)', color='tab:green')
    ax2.set_ylabel('Imbalance (%)', color='tab:orange')
    # Add legends for loss and imbalance
    lines, labels = axs[1].get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    axs[1].legend(lines + lines2, labels + labels2, loc='upper right', bbox_to_anchor=(1, 1))
    # Sync x-axis limits for the plots
    axs[0].set_xlim(axs[1].get_xlim())
    plt.close()
    return fig
# End of the code
