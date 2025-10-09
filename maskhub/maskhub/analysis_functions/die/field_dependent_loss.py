import matplotlib.pyplot as plt
import pandas as pd
import warnings
from typing import (
    Dict,
    List,
    Sequence,
    Tuple,
    Union,
)
from maskhub import models
from maskhub.analysis_functions.format import (
    AnalysisFunctionOutput,
)
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataframe,
)
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
)
from maskhub.analysis_functions.utils.length import (
    get_device_length_in_cm,
)
from typing import Optional
import numpy as np
from scipy import signal
import io
import itertools
from scipy.stats import distributions
from maskhub.analysis_functions.utils.constants import (
    SIGNAL_WAVELENGTH_NM,
    HERALD_WAVELENGTH_NM,
)

SIGNAL_WAVELENGTH_M = SIGNAL_WAVELENGTH_NM * 1e-9
HERALD_WAVELENGTH_M = HERALD_WAVELENGTH_NM * 1e-9


def field_dependent_loss_cutback(
    die_id: int,
    device_group_id: str = "PS_CB_SD00",
    run_id: Optional[int] = None,
    setpoints_of_interest: Union[Optional[List], int] = None,
    wvls_m: Optional[List[float]] = None,
    smooth_window_length: int = 201,
    smooth_polyorder: int = 4,
    r2_threshold: float = 0.9,
    confidence_interval_percentage: float = 90,
    device_ids: Optional[List[str]] = None,
    noise_floor_dBm: float = -80,
):
    """
    The main routine for extracting field dependent loss (FDL) from FDL cutback device group(s).
    Takes spectrumIV data from each cutback FDL devices from the device group(s), performs linear fit at each wavelength
    and voltage setpoint to extract the FDL.
    This function is associated with an analysis view (analysis_field_dependent_loss_cutback).

    Args:
        die_id (int): Die ID to run this function.
        device_group_id (str): Default: :code:`PS_CB_SD00`.
            The device group in string to be used for this analysis.
        run_id (int): [OPTIONAL] This is a recommended parameter to specify if you are triggering the analysis manually.
            If none, the query will find all the measurements associated with a particular Die ID which can span many
            test runs, some of which are likely to be bad test runs. The automated triggering will automatically take
            the latest run ID and apply it to this analysis.
        setpoints_of_interest (list): [OPTIONAL] Default: all setpoints.
            Voltage setpoint numbers at which the data will be plotted and saved in the output dictionary. These are
            selected from the setpoint_num column of the raw data.
        wvls_m (list): [OPTIONAL] Default: :code:`[HERALD, SIGNAL]`.
            Wavelengths in meter at which the data will be plotted and saved in the output dictionary.
        smooth_window_length: [OPTIONAL] Default: 201
            Number of points to use for smoothing spectra. See Scipy signal.savgol_filter for more details.
        smooth_polyorder: [OPTIONAL] Default: 4
            Polynomial order to use for smoothing the spectra. See Scipy signal.savgol_filter for more details.
        r2_threshold: [OPTIONAL] Default: 0.9
            R^2 threshold. Data point(s) with R^2 value less than this won't be shown in the output plots.
        confidence_interval_percentage: [OPTIONAL] Default: 90.
            Confidence interval percentage to use to indicate error in the FDL vs wavelength plot(s).
        device_ids: [OPTIONAL] Default: :code:`None`
            Specify the names of the cutback devices to use for the linear fit to extract FDL. This is suitable if one
            or more devices from a specific device group should be omitted due to detected power hitting noise floor.
        noise_floor_dBm: [OPTIONAL] Default: -80
            Specify the lowest optical power to be consider valid data. Spectra with optical power below this value,
            after smoothing, will be filtered out before the linear fit.

    Returns:
        The Analysis output given the die id and device group id(s).

        The first part of the analysis output, where the values are in the form of a list, was converted to a dictionary
        from a pandas dataframe, which can be converted back to pandas dataframe easily for further manipulation. Saving
        the entire dataframe is useful for Actives team users to further manipulate and replot all the FDL data, which
        is often necessary.

        The second part of the output, where the values are in single numeric format, are added to enable easy SQL
        filtering when large set data are queried.

        The :code:`output` fields is specified as follows:

        :code:`meta`: ::

            {
                'measurement_ids': list[int],          # Measurement IDs for the field dependent loss cutback fit
                'poling_voltage_V': float # Set poling voltage in Volt from the last measurement used for the linear fit
                'temperature_K': float,   # Set temperature in Kelvin from the last measurements used for the linear fit
            }

        :code:`output`: ::

            {
                'wavelength_m': list,        # Wavelengths in meters at which the FDL correspond to
                'fdl_dB_cm': list,           # Field dependent loss (dB/cm) on cutbacks at wavelengths and v. setpoints
                'fdl_intercept': list,       # Intercepts returned from the linear fit of the cutback devices
                'fdl_r2': list,              # R^2 values returned from linear fit as indicator of fit quality
                'fdl_rmse': list,            # RMSE values returned from the linear fit as indicator fit quality
                'fdl_sigma': list,           # 1 sigma uncertainty of the field dependent loss extracted
                'fdl_conf_int': list,        # Confidence interval of the field dependent loss extracted
                'setpoint_num': list,        # Setpoint numbers at which the FDL correspond to
                'voltage_V_source': list,    # Voltage sourced by the SMU when the FDL data was collected
                'voltage_V_4wire': list,     # Voltage sensed by the SMU when the FDL data was collected
                'current_A_2wire': list,     # Current sensed by the SMU when the FDL data was collected
                'fdl_5V_signal_value': float,   # Field dependent loss at signal wavelength and 5V DC bias
                'fdl_5V_signal_r2': float,      # R^2 from linear fit to extract FDL at signal wavelength and 5V DC bias
                'fdl_10V_signal_value': float,  # Field dependent loss at signal wavelength and 10V DC bias
                'fdl_10V_signal_r2': float,    # R^2 from linear fit to extract FDL at signal wavelength and 10V DC bias
                'fdl_10V_signal_value_per_volt': float, # FDL/V averaged between next and previous voltages around 10V
                'fdl_15V_signal_value': float,  # Field dependent loss at signal wavelength and 15V DC bias
                'fdl_15V_signal_r2': float,    # R^2 from linear fit to extract FDL at signal wavelength and 15V DC bias
                'fdl_15V_signal_value_per_volt': float, # FDL/V averaged between next and previous voltages around 15V
                'fdl_20V_signal_value': float,  # Field dependent loss at signal wavelenght and 20V DC bias
                'fdl_20V_signal_r2': float,    # R^2 from linear fit to extract FDL at signal wavelength and 20V DC bias
                'fdl_25V_signal_value': float,  # Field dependent loss at signal wavelenght and 25V DC bias
                'fdl_25V_signal_r2': float,    # R^2 from linear fit to extract FDL at signal wavelength and 25V DC bias
                'fdl_30V_signal_value': float,  # Field dependent loss at signal wavelenght and 30V DC bias
                'fdl_30V_signal_r2': float,    # R^2 from linear fit to extract FDL at signal wavelength and 30V DC bias
            }

    Owner:
        Peter Weigel (pweigel@psiquantum.com)
    """

    # =======
    # Clean up inputs (handle default values etc.)

    if setpoints_of_interest is None:
        setpoints_of_interest = []
    elif not isinstance(setpoints_of_interest, list):
        setpoints_of_interest = [setpoints_of_interest]

    if wvls_m is None:
        wvls_m = [SIGNAL_WAVELENGTH_M]
    elif not isinstance(wvls_m, list):
        wvls_m = [wvls_m]

    (measurements_df, lot, wafer_id, die_coords, measurement_ids_list, poling_voltage, temperature_k,) = _get_fdl_data(
        die_id,
        device_group_id,
        run_id,
        device_ids,
    )
    (df_fdl, lengths_4_fit,) = _get_fdl_loss(
        measurements_df,
        confidence_interval_percentage,
        smooth_window_length,
        smooth_polyorder,
        noise_floor_dBm,
    )

    wvl_of_interest = [_get_closest_wvls(measurements_df, wvl) for wvl in wvls_m]
    signal_wvl = _get_closest_wvls(
        measurements_df,
        SIGNAL_WAVELENGTH_M,
    )

    # If setpoint of interest isn't specified, save data at all setpoints.

    if setpoints_of_interest:
        df_fdl_of_interest = df_fdl[df_fdl["setpoint_num"].isin(setpoints_of_interest)]
    else:
        df_fdl_of_interest = df_fdl

    # ========
    # Choose some voltages we care about

    plot_voltages = [0, 10, 15, 20, 30, 40]
    output_voltages = [5, 10, 15, 20, 25, 30]
    voltages_with_saved_slope = [10, 15]

    # ================
    # Make plots

    plt.rc("font", size=12)
    good_fdl = df_fdl[df_fdl["fdl_r2"] >= r2_threshold]
    summary_plot = _plot_absolute_fdl(
        good_fdl,
        wvl_of_interest,
        lot,
        wafer_id,
        die_coords,
        device_group_id,
        run_id,
        die_id,
    )
    supplementary_plots = _get_supplementary_plots(
        measurements_df[measurements_df["length_cm"].isin(lengths_4_fit)],
        df_fdl_of_interest,
        wvl_of_interest,
        plot_voltages,
        confidence_interval_percentage,
    )

    # ================
    # Make output dict

    # loss filtered
    fdl_output = df_fdl_of_interest[(df_fdl_of_interest["wavelength_m"].isin(wvl_of_interest))]

    output_dict = _make_output_dict(
        fdl_output,
        signal_wvl,
        output_voltages,
        voltages_with_saved_slope,
    )

    return AnalysisFunctionOutput(
        output=output_dict,
        die_id=die_id,
        summary_plot=summary_plot,
        supplementary_plots=supplementary_plots,
        meta={
            "measurement_ids": measurement_ids_list,
            "poling_voltage_V": poling_voltage,
            "temperature_K": temperature_k,
        },
    )


def _make_output_dict(
    fdl_output,
    signal_wvl,
    voltages_of_interest,
    voltages_with_saved_slope,
) -> Dict:

    output_dict = fdl_output.to_dict("list")

    # save single output field for sys. arch. team.

    for v in voltages_of_interest:
        fdl_signal = fdl_output[fdl_output["wavelength_m"] == signal_wvl]
        output_value = fdl_signal[fdl_signal["voltage_V_source"].round() == v]

        if output_value.empty:
            output_dict[f"fdl_{v}V_signal_value"] = None
            output_dict[f"fdl_{v}V_signal_r2"] = None
            warnings.warn(f"No data at the signal wavelength at {v}V. Check raw data or setpoints_of_interest.")
        else:
            output_dict[f"fdl_{v}V_signal_value"] = output_value["fdl_dB_cm"].values[0]
            output_dict[f"fdl_{v}V_signal_r2"] = output_value["fdl_r2"].values[0]

            # for 10 and 15V, save the slope also
            if v in voltages_with_saved_slope:
                output_dict[f"fdl_{v}V_signal_value_per_volt"] = _get_fdl_per_volt(fdl_signal, v)

    return output_dict


def _get_fdl_per_volt(
    df_signal: pd.DataFrame,
    current_voltage: float,
):

    curr_data_point = df_signal[df_signal["voltage_V_source"].round() == current_voltage]
    curr_fdl = curr_data_point["fdl_dB_cm"].values[0]
    curr_setpoint = curr_data_point["setpoint_num"].values[0]

    next_data_point = df_signal[df_signal["setpoint_num"] == curr_setpoint - 1]
    if next_data_point.empty:
        up_slope = None
    else:
        next_fdl = next_data_point["fdl_dB_cm"].values[0]
        next_voltage = next_data_point["voltage_V_source"].values[0]
        up_slope = (next_fdl - curr_fdl) / (next_voltage - current_voltage)

    prev_data_point = df_signal[df_signal["setpoint_num"] == curr_setpoint + 1]
    if prev_data_point.empty:
        down_slope = None
    else:
        prev_fdl = prev_data_point["fdl_dB_cm"].values[0]
        prev_votlage = prev_data_point["voltage_V_source"].values[0]
        down_slope = (curr_fdl - prev_fdl) / (current_voltage - prev_votlage)

    if up_slope and down_slope:
        fdl_per_volt = np.mean([up_slope, down_slope])
    elif up_slope and not down_slope:
        fdl_per_volt = up_slope
    elif down_slope and not up_slope:
        fdl_per_volt = down_slope
    else:
        fdl_per_volt = None

    return fdl_per_volt


def _get_fdl_query(
    die_id: int,
    device_group_id: str = "PS_CB",
    run_id: Optional[int] = 0,
    device_ids: Optional[list[str]] = None,
) -> List[Tuple]:
    """
    Return a list of tuples of

        (measurement ID, cell name, lot name, wafer name, die x, die y, V_poling, temperature_k)
    """

    if device_ids is None:
        device_ids = []

    fdl_data_query = (
        models.Measurement.query.join(
            models.Die,
            models.Die.id == models.Measurement.die_id,
        )
        .join(
            models.Device,
            models.Device.id == models.Measurement.device_id,
        )
        .join(
            models.device_device_group_association,
            models.device_device_group_association.c.device_id == models.Device.id,
        )
        .join(
            models.DeviceGroup,
            models.DeviceGroup.id == models.device_device_group_association.c.device_group_id,
        )
        .join(
            models.Cell,
            models.Cell.id == models.Device.cell_id,
        )
        .join(
            models.Wafer,
            models.Wafer.id == models.Die.wafer_id,
        )
        .join(
            models.Lot,
            models.Lot.id == models.Wafer.lot_id,
        )
        .filter(models.Die.id == die_id)
        .filter(models.DeviceGroup.name == device_group_id)
        .filter(models.Measurement.is_bad == False)
    )

    if run_id:
        fdl_data_query = fdl_data_query.join(
            models.Run,
            models.Run.id == models.Measurement.run_id,
        ).filter(models.Run.id == run_id)

    if device_ids:
        fdl_data_query = fdl_data_query.filter(models.Cell.name.in_(device_ids))

    fdl_data_query = fdl_data_query.with_entities(
        models.Measurement.id,
        models.Cell.name,
        models.Lot.name,
        models.Wafer.name,
        models.Die.x,
        models.Die.y,
        models.Measurement.test_meta["test_conditions"]["KeysightB1500"]["V_poling"][0],
        models.Measurement.test_meta["test_run"]["temperature_k"],
    ).all()

    return fdl_data_query


class _MeasurementTypeError(Exception):
    pass


def _validate_measurement_type(
    measurement_id: int,
) -> str:
    measurement_type = models.Measurement.query.get(measurement_id).type
    if measurement_type not in [
        "Spectrum IV",
        "Spectrum",
    ]:
        raise _MeasurementTypeError(
            f"The measurement type should be either Spectrum IV or Spectrum. Instead, {measurement_type} was found."
        )

    return measurement_type


def _get_fdl_data(
    die_id: int,
    device_group_id: str = "PS_CB",
    run_id: Optional[int] = 0,
    device_ids: Optional[list[str]] = None,
) -> pd.DataFrame:
    fdl_data_query = _get_fdl_query(
        die_id,
        device_group_id,
        run_id,
        device_ids,
    )

    measurements_df = pd.DataFrame()
    zero_length_df = pd.DataFrame()
    meas_ids_list = []

    for (meas_id, dev_id, lot, wf, dx, dy, poling_voltage, temperature_k) in fdl_data_query:
        measurement_type = _validate_measurement_type(meas_id)
        meas_ids_list.append(meas_id)
        meas_df = measurement_to_dataframe(models.Measurement.query.get(meas_id))
        meas_df["device_id"] = dev_id
        meas_df["length_cm"] = get_device_length_in_cm(meas_id)
        if measurement_type == "Spectrum IV":
            meas_df = meas_df[
                [
                    "device_id",
                    "length_cm",
                    "setpoint_num",
                    "voltage_V_source",
                    "current_A_2wire",
                    "voltage_V_4wire",
                    "wavelength_m",
                    "optical_power_dBm",
                ]
            ]
            measurements_df = pd.concat(
                [
                    measurements_df,
                    meas_df,
                ],
                ignore_index=True,
            )
        else:
            meas_df = meas_df[
                [
                    "device_id",
                    "length_cm",
                    "wavelength_m",
                    "optical_power_dBm",
                ]
            ]
            zero_length_df = pd.concat(
                [
                    zero_length_df,
                    meas_df,
                ],
                ignore_index=True,
            )

    lot_id = lot
    wf_id = wf
    die_coords_str = f"({dx}, {dy})"

    if not zero_length_df.empty:
        setpoints = measurements_df["setpoint_num"].unique()
        nsetpoints = len(setpoints)
        nwvls = measurements_df["wavelength_m"].nunique()
        setvoltages = measurements_df.groupby("setpoint_num")["voltage_V_source"].mean().round(2).values
        testvoltages = measurements_df.groupby("setpoint_num")["voltage_V_4wire"].mean().round(2).values
        testcurrent = measurements_df.groupby("setpoint_num")["current_A_2wire"].mean().round(2).values

        nduts = zero_length_df.device_id.nunique()
        zero_length_df = pd.concat(
            [zero_length_df] * nsetpoints,
            ignore_index=True,
        )
        zero_length_df["setpoint_num"] = np.repeat(setpoints, nwvls * nduts)
        zero_length_df["voltage_V_source"] = np.repeat(setvoltages, nwvls * nduts)
        zero_length_df["voltage_V_4wire"] = np.repeat(testvoltages, nwvls * nduts)
        zero_length_df["current_A_2wire"] = np.repeat(testcurrent, nwvls * nduts)

        measurements_df = pd.concat(
            [
                zero_length_df,
                measurements_df,
            ],
            ignore_index=True,
        )

    return (
        measurements_df,
        lot_id,
        wf_id,
        die_coords_str,
        meas_ids_list,
        poling_voltage,
        temperature_k,
    )


def _linear_fit_cutback(x, y, conf_int_percentage):
    if x.size > 2:
        coeffs, cov = np.polyfit(x, y, deg=1, cov=True)
        sigma = np.sqrt(cov[0][0])
    else:
        coeffs = np.polyfit(x, y, deg=1)
        sigma = 0

    x_matrix = np.column_stack((x, np.ones_like(x)))
    yfit = x_matrix @ coeffs

    residuals = y - yfit
    rss = np.sum(residuals ** 2, axis=0)
    tss = np.sum(
        (y - np.mean(y, axis=0)) ** 2,
        axis=0,
    )

    r_squared = 1 - (rss / tss)

    rmse = np.sqrt(rss / len(y))

    degree_of_freedom = max(x.size - 1 - 1, 0)
    tval = distributions.t.ppf(
        1.0 - (1 - conf_int_percentage / 100) / 2.0,
        degree_of_freedom,
    )

    conf_int = sigma * tval

    return (
        coeffs,
        r_squared,
        rmse,
        sigma,
        conf_int,
    )


def _get_closest_wvl(
    wvls_m: pd.Series,
    wvl_of_interest_m: float,
) -> float:
    """
    Return the wavelength from wvls_m which has minimal difference from wvl_of_interest_m.

    Args:
        wvls_m: wavelengths to choose the return value from
        wvl_of_interest_m: the wavelength we want to be similar to
    Returns:
        a value from wvls_m which is as close as possible to wvl_of_interest_m
    """
    return wvls_m[abs(wvls_m - wvl_of_interest_m).idxmin()]


def _get_closest_wvls(
    df_loss: pd.DataFrame,
    wvl_of_interest_m: float,
):
    """ """
    wvl_closest = (
        df_loss.groupby("setpoint_num")["wavelength_m"]
        .agg(
            _get_closest_wvl,
            wvl_of_interest_m=wvl_of_interest_m,
        )
        .reset_index()["wavelength_m"]
        .unique()
    )

    if len(wvl_closest) > 1:
        raise Exception("There is more than one closest wavelength! Check the data.")
    else:
        return wvl_closest[0]


def _get_fdl_loss(
    measurements_df: pd.DataFrame,
    confidence_interval_percentage: float = 90,
    smooth_window_length: int = 201,
    smooth_polyorder: int = 4,
    noise_floor_dBm: float = -80,
) -> Tuple[pd.DataFrame, List[float]]:
    """
    Calculate field-dependent loss.

    Returns:
        dataframe with wavelength_m, fdl_dB_cm, goodness of fit measures, and voltage and current information
        list of lengths from the curve fit (this is a badly-defined output)
    """
    num_wvl = measurements_df.wavelength_m.nunique()
    df_loss_list = []

    for (
        sp_num,
        group_v,
    ) in measurements_df.groupby("setpoint_num"):
        length_cm = group_v.length_cm.to_numpy().reshape(-1, num_wvl)
        optical_power_dBm = group_v.optical_power_dBm.to_numpy().reshape(-1, num_wvl)
        optical_power_dBm = signal.savgol_filter(
            optical_power_dBm,
            smooth_window_length,
            smooth_polyorder,
        )
        wavelength_m = group_v.wavelength_m.to_numpy().reshape(-1, num_wvl)

        # filter out spectra below noise floor
        good_snr_mask = np.all(
            optical_power_dBm >= noise_floor_dBm,
            axis=1,
        )
        optical_power_dBm = optical_power_dBm[good_snr_mask, :]
        length_cm = length_cm[good_snr_mask, :]
        wavelength_m = wavelength_m[good_snr_mask, :]

        # fit cutback and return loss + goodness of fit
        lengths_4_fit = length_cm[:, 0]
        (coeffs, r_squared, rmse, sigma, confidence_interval,) = _linear_fit_cutback(
            lengths_4_fit,
            optical_power_dBm,
            confidence_interval_percentage,
        )

        df_group_loss = pd.DataFrame(
            {
                "wavelength_m": wavelength_m[0, :],
                "fdl_dB_cm": -coeffs[0],
                "fdl_intercept": coeffs[1],
                "fdl_r2": r_squared,
                "fdl_rmse": rmse,
                "fdl_sigma": sigma,
                "fdl_conf_int": confidence_interval,
            }
        )
        df_group_loss["setpoint_num"] = sp_num
        df_group_loss["voltage_V_source"] = group_v["voltage_V_source"].mean().round(2)
        df_group_loss["voltage_V_source"] = group_v["voltage_V_source"].mean().round(2)
        df_group_loss["voltage_V_4wire"] = group_v["voltage_V_4wire"].mean().round(2)
        df_group_loss["current_A_2wire"] = group_v["current_A_2wire"].mean().round(2)

        df_loss_list.append(df_group_loss)

    df_loss = pd.concat(df_loss_list, ignore_index=True)

    return (
        df_loss,
        lengths_4_fit.tolist(),
    )


def _plot_absolute_fdl(
    df_loss: pd.DataFrame,
    wvls: Sequence[float],
    lot_name: str,
    wafer_id: str,
    die_coords: str,
    dev_grp_id: str,
    run_id: Optional[int] = None,
    die_id: Optional[int] = None,
) -> io.BytesIO:
    nwvls = len(wvls)

    fig = plt.figure(figsize=(6, 4.5 * nwvls))
    for i, wvl in enumerate(wvls):
        grp_loss = df_loss[df_loss["wavelength_m"] == wvl]

        plt.subplot(nwvls, 1, i + 1)
        plt.plot(
            grp_loss["voltage_V_source"],
            grp_loss["fdl_dB_cm"],
            "-ob",
        )
        plt.grid()
        plt.xlabel("Voltage (V)")
        plt.ylabel("FDL (dB/cm)")
        plt.title(f"$\\lambda$ = {round(wvl * 1e12) / 1e6}um")
    plt.suptitle(
        f"Lot: {lot_name}\nWafer: {wafer_id}\nDie: {die_coords}     Die ID: {die_id}\nDeviceGroup: {dev_grp_id}\nRun: {run_id}",  # noqa
        x=0,
        ha="left",
        fontsize=11,
    )
    plt.tight_layout()
    plt.close()

    return matplotlib_fig_to_png(fig)


def _plot_r2_iv(
    df_measurements: pd.DataFrame,
    df_loss: pd.DataFrame,
    wvls: Optional[List[float]] = None,
) -> io.BytesIO:

    if wvls is None:
        wvls = [1550e-9, 1560e-9]

    nwvls = len(wvls)

    fig = plt.figure(figsize=(12, 4 * nwvls))
    for i, wvl in enumerate(wvls):
        grp_meas = df_measurements.query("wavelength_m == @wvl")
        grp_loss = df_loss.query("wavelength_m == @wvl")

        plt.subplot(nwvls, 2, i * 2 + 1)
        plt.plot(
            grp_loss["voltage_V_source"],
            grp_loss["fdl_r2"],
            "-ob",
        )
        plt.grid()
        plt.xlabel("Voltage (V)")
        plt.ylabel("R$^{2}$")
        plt.title(f"$\\lambda$ = {round(wvl * 1e12) / 1e6}um")

        plt.subplot(nwvls, 2, i * 2 + 2)
        for (
            dev_id,
            group_dev,
        ) in grp_meas.groupby("device_id"):
            plt.plot(
                group_dev["voltage_V_4wire"],
                group_dev["current_A_2wire"],
                "-o",
                label=f"{dev_id}",
            )
        plt.grid()
        plt.xlabel("Sense Voltage (V)")
        plt.ylabel("Current (A)")
        plt.title(f"$\\lambda$ = {round(wvl * 1e12) / 1e6}um")
        plt.legend(loc="best")

    plt.tight_layout()
    plt.close()

    return matplotlib_fig_to_png(fig)


def _sample_from_range(start: int, stop: int, num: int) -> List[int]:
    """
    Select num indices in range(start, stop),
    where num <= stop - start.

    Args:
        start: start of range, inclusive, like range()
        stop: end of range, exclusive, like range()
        num: number of indices to choose in range

    Examples:

    >>> sample_from_range(0, 5, 5) # Same as range(0,5)
    [0, 1, 2, 3, 4]

    >>> sample_from_range(0, 5, 3) # Same as range(0, 5, 2)
    [0, 2, 4]

    >>> sample_from_range(10, 15, 5) # Same as range(10, 15)
    [10, 11, 12, 13, 14]

    >>> sample_from_range(0, 100, 7) # Something nonuniform
    [0, 16, 33, 50, 66, 82, 99]
    """

    if num > stop - start:
        raise ValueError(f"num ({num}) is greater than stop - start ({stop} - {start} = {stop - start})")

    fractional_indices = np.linspace(start, stop - 1, num)
    chosen_indices = np.round(fractional_indices).astype(int)
    return chosen_indices.tolist()


def _plot_opt_pow_loss_r2_vs_wvls(
    df_meas: pd.DataFrame,
    df_loss: pd.DataFrame,
    conf_int_percentage: float = 90,
    voltages_of_interest: Optional[Sequence[float]] = None
) -> io.BytesIO:
    """
    Make a three-column plot with one row for each setpoint or voltage of interest.
        Left column: optical power vs. wavelength
        Center column: loss (dB/cm) vs. wavelength
        Right column: R^2 vs. wavelength

    Args:
        df_meas: dataframe with wavelength_m, length_cm, optical_power_dBm
        df_loss: dataframe with wavelength_m, fdl_dB_cm, fdl_conf_int, fdl_r2
    Returns:
        figure as bytes
    """

    # =======
    # Choose setpoints

    max_num_setpoints = 10
    setpoints = df_loss["setpoint_num"].unique()

    if voltages_of_interest is not None:

        # Find the largest setpoint corresponding to a voltage of interest.
        # This is because the FDL test protocol might pass through each voltage several times.

        indices = []
        for v in voltages_of_interest:
            # beware the hardcoded epsilon...
            nearby_setpoints = np.where(np.abs(v - df_meas.voltage_V_source) < 0.01)[0]
            if len(nearby_setpoints) > 0:
                indices.append(nearby_setpoints.max())
        setpoints = df_meas.setpoint_num.iloc[indices]
    else:
        if len(setpoints) > max_num_setpoints:
            chosen_indices = _sample_from_range(
                0,
                len(setpoints),
                max_num_setpoints,
            )
            setpoints = setpoints[chosen_indices]

    nsps = len(setpoints)
    fig, ax = plt.subplots(
        figsize=(18, 5 * nsps),
        nrows=nsps,
        ncols=3,
        squeeze=False,
    )
    for i, sp in enumerate(setpoints):

        grp_meas = df_meas[df_meas["setpoint_num"] == sp]
        grp_loss = df_loss[df_loss["setpoint_num"] == sp]

        title_volts = grp_meas["voltage_V_source"].mean().round(2)

        for (
            length,
            group,
        ) in grp_meas.groupby("length_cm"):
            ax[i][0].plot(
                group["wavelength_m"] * 1e6,
                group["optical_power_dBm"],
                ".",
                markersize=0.5,
                label=f"{np.round(length, 2)}cm",
            )

        ax[i][0].set_xlabel("Wavelength (µm)")
        ax[i][0].set_ylabel("Optical Power (dBm)")
        ax[i][0].legend(loc="best")
        ax[i][0].grid()
        ax[i][0].set_title(f"Setpoint {sp}, Voltage = {title_volts}V")

        ax[i][1].plot(
            grp_loss["wavelength_m"] * 1e6,
            grp_loss["fdl_dB_cm"],
            ls="-",
            color="gray",
            label="loss",
        )
        ax[i][1].fill_between(
            grp_loss["wavelength_m"] * 1e6,
            grp_loss["fdl_dB_cm"],
            grp_loss["fdl_dB_cm"] + grp_loss["fdl_conf_int"],
            alpha=0.5,
            color="cornflowerblue",
            ls="--",
            edgecolor="b",
            label=f"+CI({conf_int_percentage}%)",
        )
        ax[i][1].fill_between(
            grp_loss["wavelength_m"] * 1e6,
            grp_loss["fdl_dB_cm"],
            grp_loss["fdl_dB_cm"] - grp_loss["fdl_conf_int"],
            alpha=0.5,
            color="lightsalmon",
            ls="--",
            edgecolor="r",
            label=f"-CI({conf_int_percentage}%)",
        )
        ax[i][1].legend(loc="best")
        ax[i][1].set_xlabel("Wavelength (µm)")
        ax[i][1].grid()
        ax[i][1].set_ylabel("FDL (dB/cm)")

        ax[i][2].plot(
            grp_loss["wavelength_m"] * 1e6,
            grp_loss["fdl_r2"],
        )
        ax[i][2].set_xlabel("Wavelength (µm)")
        ax[i][2].grid()
        ax[i][2].set_ylabel("R$^{2}$")

    plt.tight_layout()
    plt.close()

    return matplotlib_fig_to_png(fig)


def _plot_fit_at_setpoints_n_wvls(
    df_measurements: pd.DataFrame,
    df_loss: pd.DataFrame,
    wvls: Optional[List[float]] = None,
) -> io.BytesIO:

    if wvls is None:
        wvls = [1550e-9, 1560e-9]

    max_num_setpoints = 10

    supp_sps = df_loss["setpoint_num"].unique()

    if len(supp_sps) > max_num_setpoints:
        chosen_indices = _sample_from_range(
            0,
            len(supp_sps),
            max_num_setpoints,
        )
        supp_sps = supp_sps[chosen_indices]

    nspswvls = len(supp_sps) * len(wvls)
    fig = plt.figure(figsize=(6, 5 * nspswvls))
    for i, (sp, wvl) in enumerate(itertools.product(supp_sps, wvls)):

        grp_meas = df_measurements.query("setpoint_num == @sp and wavelength_m == @wvl")
        grp_loss = df_loss.query("setpoint_num == @sp and wavelength_m == @wvl")

        plt.subplot(nspswvls, 1, i + 1)

        plt.plot(
            grp_meas["length_cm"],
            grp_meas["optical_power_dBm"],
            "ob",
        )

        plt.plot(
            grp_meas["length_cm"],
            -grp_meas["length_cm"] * grp_loss["fdl_dB_cm"].values + grp_loss["fdl_intercept"].values,
            "-r",
        )
        plt.grid()
        plt.xlabel("Length (cm)")
        plt.ylabel("Optical Power (dBm)")

        title_volts = grp_loss["voltage_V_source"].mean().round(2)
        plt.title(f"$\\lambda$ = {round(wvl * 1e12) / 1e6}um\nVoltage = {title_volts}V\nSetpoint {sp}")  # noqa

    plt.tight_layout()
    plt.close()

    return matplotlib_fig_to_png(fig)


def _get_supplementary_plots(
    df_meas: pd.DataFrame,
    df_loss: pd.DataFrame,
    wvls: Optional[List[float]] = None,
    voltages_of_interest: Optional[List[float]] = None,
    conf_int_percentage: float = 90,
) -> dict:

    if wvls is None:
        wvls = [1550e-9, 1560e-9]

    supp_plots_dict = dict()

    # plot r2 + IV curve
    supp_plots_dict["r2_and_iv"] = _plot_r2_iv(df_meas, df_loss, wvls)  # wants wavelength filtering, not setpoints

    # plot optical power, loss and R2 VS wvls for each setpoint
    # does NOT want wavelength filtering, but wants setpoint filtering
    supp_plots_dict["opt_power_loss_r2_vs_wvls"] = _plot_opt_pow_loss_r2_vs_wvls(
        df_meas,
        df_loss,
        conf_int_percentage,
        voltages_of_interest
    )

    # Visualize the fit at each setpoint and wavelenght of interest
    # wants wavelength AND setpoint filtering
    supp_plots_dict["fit_at_setpoints_wvls"] = _plot_fit_at_setpoints_n_wvls(df_meas, df_loss, wvls)

    return supp_plots_dict
