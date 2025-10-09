import matplotlib.pyplot as plt
import pandas as pd
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.analysis_functions.utils.length import get_device_length_in_cm
from typing import Optional
import numpy as np
from scipy import signal
import io


def get_relative_fdl(
    measurement_id: int,
    device_group_id: str = "PS_CB_SD00",
    zero_sp_num: int = 0,
    wvls: Optional[list] = [],
    summary_wvl: float = 1560e-9,
    smooth_window_length: int = 201,
    smooth_polyorder: int = 4,
):
    """
    Main function to calculate the relative field dependent loss for one BTO phase shifter cutback DUT as a function of
    applied voltage.

    Args:
        measurement_id (int): Measurement ID for the device to be analyzed.
        device_group_id (str): The device group this device belongs to
        zero_sp_num (int): Zero setpoint number, which the baseline setpoint for the relative field dependent loss.
                           i.e. the first zero voltage setpoint number.
        wvls (list): The wavelengths of interest where the FDL will be saved and plotted.
        summary_wvl (float): The wavelength at which the FDL will be shown in the summary plot.
        smooth_window_length (int): The number of point to use for smoothing the spectra. See Scipy signal.savgol_filter
                                    function for more details.
        smooth_polyorder (int): The polynomial order to use for smoothing the spectra. See Scipy signal.savgol_filter
                                function for more details.

    Returns:
        The Analysis output was converted to a dictionary from a pandas dataframe and can be converted back to pandas
        dataframe easily for further manipulation.

        The :code:`output` fields is specified as follows:

        :code:`output`: ::

            {
                'setpoint_num': list,               # Voltage setpoint number tested and at which the FDL corresponds to
                'voltage_V_source': list,           # Applied voltages at which the FDL corresponds to
                'wavelength_m': list,               # Wavelengths in meter at which the FDL corresponds to
                'relative_fdl_dB_cm': list,         # Relative field dependent loss for voltages and wavelengths (dB/cm)
            }
    """

    _validate_measurement(measurement_id, device_group_id)

    measurement = models.Measurement.query.get(measurement_id)
    measurement_df = measurement_to_dataframe(measurement)
    measurement_df["optical_power_dBm"] = _smooth_spectra(
        spectra=measurement_df["optical_power_dBm"],
        num_wvl=measurement_df["wavelength_m"].nunique(),
        window_length=smooth_window_length,
        polyorder=smooth_polyorder,
    )
    zero_df = measurement_df[measurement_df["setpoint_num"] == zero_sp_num]
    total_sp_num = measurement_df.setpoint_num.nunique()
    zero_df = pd.concat([zero_df] * total_sp_num, ignore_index=True)

    length_cm = get_device_length_in_cm(measurement_id)

    measurement_df["relative_fdl_dB_cm"] = (
        zero_df["optical_power_dBm"] - measurement_df["optical_power_dBm"]
    ) / length_cm

    if wvls:
        woi = [_get_wvl(measurement_df["wavelength_m"].unique(), wvl) for wvl in wvls]
        measurement_df = measurement_df[measurement_df["wavelength_m"].isin(woi)]

    fom_df = measurement_df[
        ["setpoint_num", "voltage_V_source", "wavelength_m", "relative_fdl_dB_cm"]
    ]

    # Summary plot
    summary_wvl = _get_wvl(measurement_df["wavelength_m"].unique(), summary_wvl)
    summary_df = fom_df[fom_df["wavelength_m"] == summary_wvl]
    summary_plot = _plot_relative_fdl(summary_df)

    # supplementary plots
    if len(wvls) > 1:
        supp_df = fom_df[fom_df["wavelength_m"] != summary_wvl]
        supplementary_plots = _get_supplementary_plots(supp_df)
    else:
        supplementary_plots = {}

    return AnalysisFunctionOutput(
        output=fom_df.to_dict("list"),
        summary_plot=summary_plot,
        measurement_id=measurement_id,
        supplementary_plots=supplementary_plots,
    )


def _get_wvl(wvls_m: float, wvl_of_interest_m: float):
    wvl_closest = wvls_m[np.argmin(abs(wvls_m - wvl_of_interest_m))]
    return wvl_closest


def _plot_relative_fdl(df4plot: pd.DataFrame) -> io.BytesIO:
    plt.rc("font", size=15)
    fig = plt.figure(figsize=(10, 8))

    plt.plot(df4plot.voltage_V_source, df4plot.relative_fdl_dB_cm, "-ob")
    plt.xlabel("Voltage (V)", fontsize=15)
    plt.ylabel("Relative Field Dependent Loss (dB/cm)", fontsize=15)
    plt.title(
        f"Wavelength = {round(df4plot.wavelength_m.unique()[0] * 1e12) / 1e3}nm",
        fontsize=15,
    )
    plt.close()

    return matplotlib_fig_to_png(fig)


def _get_supplementary_plots(df: pd.DataFrame) -> io.BytesIO:
    supp_plot_dict = dict()
    for wvl in df.wavelength_m.unique():
        plot_df = df[df["wavelength_m"] == wvl]
        supp_plot_dict[f"{round(wvl * 1e12) / 1e3}nm"] = _plot_relative_fdl(plot_df)

    return supp_plot_dict


class _DeviceGroupIDError(Exception):
    pass


class _MeasurementTypeError(Exception):
    pass


class _AnalysisKeyUnitParsingError(Exception):
    pass


def _get_device_group_id(meas_id):
    dev_group_id = (
        models.Measurement.query.join(
            models.Device, models.Device.id == models.Measurement.device_id
        )
        .join(
            models.device_device_group_association,
            models.device_device_group_association.c.device_id == models.Device.id,
        )
        .join(
            models.DeviceGroup,
            models.DeviceGroup.id
            == models.device_device_group_association.c.device_group_id,
        )
        .filter(models.Measurement.id == meas_id)
        .with_entities(models.DeviceGroup.name)
        .one()
    )

    return dev_group_id[0]


def _validate_measurement(meas_id: int, device_group_id: str):
    measurement_type = models.Measurement.query.get(meas_id).type
    if measurement_type != "Spectrum IV":
        raise _MeasurementTypeError("This is NOT a spectrum IV measurement!")

    dev_group_id = _get_device_group_id(meas_id)
    if dev_group_id != device_group_id:
        raise _DeviceGroupIDError(
            "This device does NOT have the appropriate device group ID."
        )


def _smooth_spectra(
    spectra: pd.Series, num_wvl: int, window_length: int, polyorder: int
) -> pd.Series:
    optical_power_dBm = spectra.to_numpy().reshape(-1, num_wvl)
    optical_power_dBm_smooth = signal.savgol_filter(
        optical_power_dBm, window_length, polyorder
    )
    optical_power_dBm_smooth = pd.Series(optical_power_dBm_smooth.reshape(-1))

    return optical_power_dBm_smooth
