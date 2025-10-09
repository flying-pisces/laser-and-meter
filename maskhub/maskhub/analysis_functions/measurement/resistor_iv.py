"""
Maskhub Analysis
Resistor IV

October 2023 - Inital release

Dec 5, 2023 - Updated resistance = 1/slope, instead of resistance = slope
            - Updated plots to display select metadata (lot/wafer/die/device)

Dec 14, 2023 - Append to 'results' metadata to include differential resistance
                (ie pt-by-pt diff for measured values) as a figure of merit

Jan 9, 2024 - Remove raw data returned in the results output.
                This is to avoid intensive database load

Feb 2, 2024 - Handle the SNSPD corner case (plot 'measure_V' rather than 'applied_V')
            - Add RunID and temperature to the plot titles

Feb 16, 2024 - Changed plots to inherit from models instead of measurement meta

Feb 22, 2024 - added dR/dp nonlinearity

July 25, 2024 - Added a step 4.) filter out compliance hits from linear fitting.

Aug 6, 2024 - Extend re-analysis of compliance-hit data beyond linear fitting to:
                dr_dp and r_squared

Aug 22, 2024 - Fix bug in compliance-hit linear fit if sourcing current

Nov 19, 2024 - Fix bug with compliance tolerance limit not catching real data.
             - Added try-except to tighten tolerance limit if encountered.

Nov 26, 2024 - Another bug with compliance tolerance (pA-level).
             - Nested another try-except to REALLY tighten tolerance :)

April 21, 2025 - Make PsiQic-compatible

May 9, 2025 - Add calculation (1/R) * (dR_dP)

May 23, 2025 - Add standard error and confidence interval to resistance (Jagang Park)

July 15, 2025 - Add routing resistance information to output (Jagang Park)

July 23, 2025 - Total refactoring of the code (c.f. detectors_resistor_iv) (Jagang Park)
"""

__author__ = "Sam Hardy"
__maintainer__ = "Sam Hardy"
__date__ = "October, 2023"

import matplotlib.pyplot as plt
import numpy as np
from lmfit.models import LinearModel
from lmfit.model import ModelResult
import colorcet as cc

from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataframe,
    extract_common_metadata,
    metadata_header_str,
)
from maskhub.analysis_functions.utils.analysis_keys import get_analysis_keys
from maskhub import models
from maskhub.core import configs

SHEET_RESISTANCE = {
    "M1": 0.035,
    "heater": 0.47,
}

ANALYSIS_CONFIG = {
    "COMPLIANCE_TOLERANCE_RELATIVE": 0.01,
    "MIN_NPTS_BELOW_COMPLIANCE_FLAG": 5,
}


def _round_to_significant_digit(number: float, digits: int) -> float:
    """
    round a float number to a specified number of sig figs

    Args:
        number (float): a floating point number
        digits (int): an integer number of sig figs

    Returns:
        float:
            the input integer, rounded off to the specified number of sig figs
    """
    return float("%s" % float(f"%.{digits}g" % number))


def resistorIV(
    measurement_id: int,
    n_zero_bias: int = 2,
    ignore_compliance: bool = False,
    ignore_outliers: bool = False,
    max_iter: int = 5,
) -> AnalysisFunctionOutput:
    """
    Main routine. Linear fit and error of electrical IV data.
    This function has an associated analysis view (analysis_resistoriv).

    Args:
        measurement_id (int): Measurement ID (integer)
        n_zero_bias (int): number of points to use to extract low-bias resistance
        ignore_compliance (bool): compliance hits and do not handle them
        ignore_outliers (bool): ignore outliers and do not handle them
        max_iter (int): maximum number of iterations to remove outliers

    Returns:
        An 'AnalysisFunctionOutput'
        object, which has the following attributes within :code:`output`::

            {
                'iv_applied_unit': str,             # flag identifying applied units
                'iv_measured_unit': str,            # flag identifying measured units
                'resistance': float,                # V = IR, fitted line slope # noqa
                'resistance_std': float,            # standard error of the resistance
                'r_squared': float,                 # V = IR, fitted line error # noqa
                'resistance_zero_bias': float,      # V = IR, fitted line slope # noqa
                'resistance_zero_bias_std': float,  # standard error of the low-bias resistance
                'r_squared_zero_bias': float,       # V = IR, fitted line error at low bias
                'dr_dp': float,                     # dR/dP, fitted line slope # noqa
                'dr_dp_std': float,                 # standard error of the dR/dP
                'dr_dp_r_squared': float,           # dR/dP r_squared, fitted line error
                'dr_dp_zero_bias': float,           # dR/dP, fitted line slope at low bias
                'dr_dp_zero_bias_std': float,       # standard error of the dR/dP at low bias
                'dr_dp_r_squared_zero_bias': float, # dR/dP r_squared, fitted line error at low bias
                'dr_dp_over_R': float,              # (1/R) * (dR/dP)
                'routing_resistance': float,        # routing resistance
                'electrical_io': str,               # electrical io # noqa
            }

    Owner:
        Samuel Hardy (shardy@psiquantum.com)
    """

    # Initialize analysis state
    analysis_state = {
        "measurement_id": measurement_id,
        "args": {
            "ignore_compliance": ignore_compliance,
            "ignore_outliers": ignore_outliers,
            "max_iter": max_iter,
            "n_zero_bias": n_zero_bias,
        },
        "output": {},
        "flags": [],
    }

    # Fetch measurement and metadata
    analysis_state["measurement"] = models.Measurement.query.get(analysis_state["measurement_id"])
    analysis_state["device"] = analysis_state["measurement"].device
    analysis_state["df_downloaded"] = measurement_to_dataframe(analysis_state["measurement"])
    analysis_state["df"] = analysis_state["df_downloaded"].copy()  # Store copy for editing
    analysis_state["metadata"] = extract_common_metadata(analysis_state["measurement"], extended_search=True)

    # Determine bias type
    _determine_bias_type(analysis_state)

    # Handle compliance
    _handle_compliance(analysis_state)

    # Fit data to Ohm's law
    _fit_data_to_ohms_law(analysis_state)
    _fit_joule_heating(analysis_state)

    # Create plot
    _generate_summary_fig(analysis_state)
    _generate_supplementary_figs(analysis_state)

    # Prepare output
    _prepare_output(analysis_state)

    # Return results
    return AnalysisFunctionOutput(
        output=analysis_state["output"],
        meta={"execution_flags": analysis_state["flags"]},
        summary_plot=matplotlib_fig_to_png(analysis_state["summary_fig"]),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(analysis_state["supplementary_figs"]),
        measurement_id=measurement_id,
    )


def _determine_bias_type(analysis_state):
    # For now, determine bias type by inspecting column names in measurement DataFrame
    column_names = analysis_state["df_downloaded"].columns
    if ("voltage_source_applied_V" in column_names) or ("voltage_snspd_measure_V" in column_names) or ("voltage_source_V" in column_names):
        analysis_state["bias_type"] = "voltage_bias"
        analysis_state["column_sweep"] = "voltage_source_applied_V"
        analysis_state["column_measure"] = "current_measure_A"
        analysis_state["unit_sweep"] = "Voltage (V)"
        analysis_state["unit_measure"] = "Current (A)"
        # handle the snspd corner case
        if "voltage_snspd_measure_V" in column_names:
            analysis_state["column_sweep"] = "voltage_snspd_measure_V"

    elif ("current_source_applied_A" in column_names) or ("current_source_A" in column_names):
        analysis_state["bias_type"] = "current_bias"
        analysis_state["column_sweep"] = "current_source_applied_A"
        analysis_state["column_measure"] = "voltage_measure_V"
        analysis_state["unit_sweep"] = "Current (A)"
        analysis_state["unit_measure"] = "Voltage (V)"

    else:
        raise ValueError("Bias type could not be inferred from column names")

    return


def _handle_compliance(analysis_state):
    # Per-station address of compliance in metadata
    COMPLIANCE_METADATA_LOCATION = {
        "meta": (analysis_state["measurement"].meta, [["measurement_intent", "measurement", "measurement", "compliance"]]),
        "test_meta": (analysis_state["measurement"].test_meta, [["test_conditions", "KeysightB1500", "compliance_limit"]]),
    }
    # print(COMPLIANCE_METADATA_LOCATION)

    # Proceed without further action if `ignore_compliance` toggle is enabled
    if analysis_state["args"]["ignore_compliance"]:
        analysis_state["flags"].append("IGNORED_COMPLIANCE")
        return

    # Define shorthands for variables in analysis state and config
    df = analysis_state["df"]
    column_measure = analysis_state["column_measure"]
    compliance_tol = ANALYSIS_CONFIG["COMPLIANCE_TOLERANCE_RELATIVE"]
    compliance = _safe_get(*COMPLIANCE_METADATA_LOCATION["meta"])[0]
    if compliance is None:
        compliance = _safe_get(*COMPLIANCE_METADATA_LOCATION["test_meta"])[0]
    if compliance is None:
        raise ValueError(
            "SMU compliance not found in metadata. Please check `COMPLIANCE_METADATA_LOCATION` and compare to actual measurement metadata"
        )

    # Save compliance to analysis state, and create corresponding df column for per-datapoint compliance status
    analysis_state["compliance"] = compliance
    df["at_compliance"] = np.abs(df[column_measure]) > (1 - compliance_tol) * compliance

    # If compliance was reached, add a flag
    if len(df[df["at_compliance"]]) > 0:
        analysis_state["flags"].append("REACHED_COMPLIANCE")

    return


def _safe_get(d: dict, key_paths: list[list[str | int]]):
    val = []
    for key_path in key_paths:
        d_temp = d.copy()
        for key in key_path:
            if (isinstance(d_temp, dict) and key in d_temp) or (isinstance(d_temp, list) and isinstance(key, int)):
                d_temp = d_temp[key]
            else:
                return [None]
        val.append(d_temp)

    return val


def _get_r_squared(fit: ModelResult) -> float:
    # Manual function to ensure clarity
    yvals = fit.data
    residuals = fit.residual
    ss_res = np.sum(residuals**2)
    ss_tot = np.sum((yvals - np.mean(yvals)) ** 2)
    r2 = 1 - ss_res / ss_tot

    return r2


def _fit_data_to_ohms_law(analysis_state):
    # Load data
    df = analysis_state["df"]
    column_measure = analysis_state["column_measure"]
    column_sweep = analysis_state["column_sweep"]
    df["outlier"] = False
    n_zero_bias = analysis_state["args"]["n_zero_bias"]

    # Define fittable data
    if not analysis_state["args"]["ignore_compliance"]:
        df_below_compliance = df[df["at_compliance"] == False]
        df_fit = df_below_compliance
        if len(df_below_compliance) < ANALYSIS_CONFIG["MIN_NPTS_BELOW_COMPLIANCE_FLAG"]:
            analysis_state["flags"].append("FEW_POINTS_BELOW_COMPLIANCE")

    # Perform fit using LinearModel of lmfit
    fit = LinearModel().fit(df_fit[column_measure], x=df_fit[column_sweep])
    # Fit first n_zero_bias points to get zero-bias resistance
    df_fit_0 = df_fit.iloc[0:n_zero_bias]
    fit_0 = LinearModel().fit(df_fit_0[column_measure], x=df_fit_0[column_sweep])

    if not analysis_state["args"]["ignore_outliers"]:
        for _ in range(analysis_state["args"]["max_iter"]):
            if len(df_fit) < ANALYSIS_CONFIG["MIN_NPTS_BELOW_COMPLIANCE_FLAG"]:
                analysis_state["flags"].append("FEW_GOOD_DATA_POINTS")
                break
            if _get_r_squared(fit) > 0.99:
                break
            residuals = df[column_measure] - fit.eval(x=df[column_sweep])
            df["outlier"] = df["outlier"] | (np.abs(residuals) >= 1.5 * np.std(residuals))
            df_fit = df[(df["outlier"] == False) & (df["at_compliance"] == False)]
            fit = LinearModel().fit(df_fit[column_measure], x=df_fit[column_sweep])
            df_fit_0 = df_fit.iloc[0:n_zero_bias]
            fit_0 = LinearModel().fit(df_fit_0[column_measure], x=df_fit_0[column_sweep])

    analysis_state["fit"] = fit
    analysis_state["fit_0"] = fit_0
    # Save values depending on bias type
    if analysis_state["bias_type"] == "voltage_bias":
        analysis_state["fit_r"] = 1 / fit.params["slope"].value
        analysis_state["fit_r_stderr"] = fit.params["slope"].stderr / (fit.params["slope"].value ** 2)  # Error propagation
        analysis_state["fit_r_0"] = 1 / fit_0.params["slope"].value
        analysis_state["fit_r_0_stderr"] = fit_0.params["slope"].stderr / (fit_0.params["slope"].value ** 2)  # Error propagation
    elif analysis_state["bias_type"] == "current_bias":
        analysis_state["fit_r"] = fit.params["slope"].value
        analysis_state["fit_r_stderr"] = fit.params["slope"].stderr  # Error propagation
        analysis_state["fit_r_0"] = fit_0.params["slope"].value
        analysis_state["fit_r_0_stderr"] = fit_0.params["slope"].stderr

    # Add manually computed r_squared value
    analysis_state["fit_r_squared"] = _get_r_squared(fit)
    analysis_state["fit_r_0_squared"] = _get_r_squared(fit_0)

    # Save npts used for fit
    analysis_state["fit_r_npts"] = len(df_fit)
    analysis_state["fit_r_0_npts"] = len(df_fit_0)

    if len(df[df["outlier"] == True]) > 0:
        analysis_state["flags"].append("OUTLIERS_DETECTED")

    if analysis_state["fit_r_squared"] < 0.99:
        if "BAD_LINEAR_FIT" not in analysis_state["flags"]:
            analysis_state["flags"].append("BAD_LINEAR_FIT")

    return


def _fit_joule_heating(analysis_state):
    df = analysis_state["df"]
    column_sweep = analysis_state["column_sweep"]
    column_measure = analysis_state["column_measure"]
    n_zero_bias = analysis_state["args"]["n_zero_bias"]

    nan_mask = (df[column_sweep] != 0) & (df[column_measure] != 0)
    compliance_mask = df["at_compliance"] == False
    outlier_mask = df["outlier"] == False
    mask = nan_mask & compliance_mask & outlier_mask
    df["is_good"] = compliance_mask & outlier_mask
    df["is_nan"] = ~nan_mask
    df["power"] = df[column_measure] * df[column_sweep]

    if analysis_state["bias_type"] == "current_bias":
        resistance = df[mask][column_measure] / df[mask][column_sweep]
    else:
        resistance = df[mask][column_sweep] / df[mask][column_measure]

    try:
        fit = LinearModel().fit(resistance, x=df[mask]["power"])
        fit_0 = LinearModel().fit(resistance[:n_zero_bias], x=df[mask]["power"][:n_zero_bias])

        analysis_state["fit_joule_heating"] = fit
        analysis_state["fit_joule_heating_r_squared"] = _get_r_squared(fit)
        analysis_state["dr_dp"] = fit.params["slope"].value
        analysis_state["dr_dp_std"] = fit.params["slope"].stderr

        analysis_state["fit_joule_heating_zero_bias"] = fit_0
        analysis_state["fit_joule_heating_zero_bias_r_squared"] = _get_r_squared(fit_0)
        analysis_state["dr_dp_zero_bias"] = fit_0.params["slope"].value
        analysis_state["dr_dp_zero_bias_std"] = fit_0.params["slope"].stderr
    except Exception as e:
        print(e)
        analysis_state["flags"].append("NONLINEAR_FIT_FAILED")

    return


def _generate_summary_fig(analysis_state):
    """
    Plot IV Data
    Plot linear fit
    Mark compliances and outliers
    """
    # Load data from analysis state
    df = analysis_state["df"]
    fit = analysis_state["fit"]
    column_sweep = analysis_state["column_sweep"]
    column_measure = analysis_state["column_measure"]
    unit_measure = analysis_state["unit_measure"][-2]
    fit_r_squared = analysis_state["fit_r_squared"]
    fit_r = analysis_state["fit_r"]
    fit_r_stderr = analysis_state["fit_r_stderr"]

    # Set up figure
    fig = plt.figure(figsize=(8, 6))
    plt.plot(analysis_state["df_downloaded"][column_sweep], analysis_state["df_downloaded"][column_measure], "ko-", label="Measured data")
    fit_x = np.linspace(df[column_sweep].min(), df[column_sweep].max(), 5)
    fit_label = (
        f"Resistance (Ohms) = {_round_to_significant_digit(fit_r, 4)} $\\pm$ {_round_to_significant_digit(fit_r_stderr, 4)}\n"
        f"Fit $R^2$ = {_round_to_significant_digit(fit_r_squared, 4)}"
    )
    plt.plot(fit_x, fit.eval(x=fit_x), "-", color=cc.glasbey_hv[0], label=fit_label)

    if not analysis_state["args"]["ignore_compliance"]:
        compliance = analysis_state["compliance"]
        df_at_compliance = df[df["at_compliance"] == True]
        if len(df_at_compliance) > 0:
            plt.plot(
                df_at_compliance[column_sweep],
                df_at_compliance[column_measure],
                "o",
                color=cc.glasbey_hv[1],
                markeredgecolor="k",
                label="Compliance reached (excluded from fit)",
            )

        compliance_str = f"{compliance} {unit_measure}"
        saved_ylim = plt.ylim()
        plt.axhspan(compliance, plt.ylim()[1], color="gray", alpha=0.2, label=f"Above compliance: {compliance_str}")
        plt.axhspan(plt.ylim()[0], -compliance, color="gray", alpha=0.2)
        plt.ylim(saved_ylim)

    if not analysis_state["args"]["ignore_outliers"]:
        df_outliers = analysis_state["df"][analysis_state["df"]["outlier"] == True]
        if len(df_outliers) > 0:
            plt.plot(
                df_outliers[column_sweep], df_outliers[column_measure], "x", color=cc.glasbey_hv[1], label="Outliers (excluded from fit)"
            )

    # Figure formatting
    plt.xlabel(column_sweep)
    plt.ylabel(column_measure)
    plt.legend(loc="lower right")
    plt.text(0.02, 0.98, f"MaskHub v{configs.VERSION}", transform=fig.transFigure, ha="left", va="top", fontfamily="monospace", fontsize=9)

    # Add metadata header
    mdata_str = metadata_header_str(analysis_state["metadata"], analysis_state["measurement_id"])
    plt.title(mdata_str)
    plt.tight_layout()
    plt.grid()
    plt.close()
    analysis_state["summary_fig"] = fig

    return


def _generate_supplementary_figs(analysis_state):
    """
    Generate three subplots:
    1. IV plot (without outliers and hitting compliance)
    2. IV slope uniformity (pt-by-pt diff)
    3. Joule heating
    """
    # Load data from analysis state
    df = analysis_state["df"]
    df_good = df[df["is_good"] == True]
    df_nonzero = df_good[df_good["is_nan"] == False]
    column_sweep = analysis_state["column_sweep"]
    column_measure = analysis_state["column_measure"]

    fig, axs = plt.subplots(1, 3, figsize=(12, 4))

    # IV Plot
    axs[0].plot(df_good[column_sweep], df_good[column_measure], "k.-", label="Good data")
    fit_x = np.linspace(df_good[column_sweep].min(), df_good[column_sweep].max(), 5)
    fit_y = analysis_state["fit"].eval(x=fit_x)
    axs[0].plot(fit_x, fit_y, "-", color=cc.glasbey_hv[0], label="Fit")
    axs[0].set_title("IV Plot (data pts cleaned)")
    axs[0].set_xlabel(column_sweep)
    axs[0].set_ylabel(column_measure)

    # IV Slope Uniformity
    axs[1].plot(
        df_good[column_sweep][1:], np.diff(df_good[column_measure]) / np.diff(df_good[column_sweep]), "k.-", label="IV Slope Uniformity"
    )
    axs[1].set_title("IV Slope Uniformity")
    axs[1].set_xlabel(column_sweep)
    axs[1].set_ylabel(f"Slope ({column_measure})")

    # Joule Heating
    if analysis_state["bias_type"] == "current_bias":
        resistance = df_nonzero[column_measure] / df_nonzero[column_sweep]
    elif analysis_state["bias_type"] == "voltage_bias":
        resistance = df_nonzero[column_sweep] / df_nonzero[column_measure]
    else:
        raise ValueError(f"Bias type {analysis_state['bias_type']} not supported")
    # Sort power and resistance in increasing order of power
    sorted_indices = df_nonzero["power"].argsort()
    power_sorted = df_nonzero["power"].iloc[sorted_indices]
    resistance_sorted = resistance.iloc[sorted_indices]
    axs[2].plot(power_sorted * 1e3, resistance_sorted, "k.-", label="Resistance")
    axs[2].set_title("Joule Heating")
    axs[2].set_xlabel("Power (mW)")
    axs[2].set_ylabel("Resistance (V/I, Ohms)")

    for ax in axs:
        ax.grid()
        ax.legend()

    # Figure formatting
    mdata_str = metadata_header_str(analysis_state["metadata"], analysis_state["measurement_id"])
    plt.suptitle(mdata_str)
    plt.tight_layout()
    plt.close()
    analysis_state["supplementary_figs"] = {"Supplementary Resistor IV": fig}

    return


def _prepare_output(analysis_state):
    """
    Collect all data to be returned by analysis function.
    Also, ensure conformity to Maskhub rules for types (e.g., use lists instead of numpy arrays)
    """
    # Create shorthand for output dict
    output = analysis_state["output"]

    # Determine FOMs to output based on sweep type
    output["iv_applied_unit"] = analysis_state["unit_sweep"]
    output["iv_measured_unit"] = analysis_state["unit_measure"]

    output["resistance"] = float(analysis_state["fit_r"])
    output["resistance_std"] = float(analysis_state["fit_r_stderr"]) if analysis_state["fit_r_stderr"] is not None else None
    output["r_squared"] = float(analysis_state["fit_r_squared"])

    output["resistance_zero_bias"] = float(analysis_state["fit_r_0"])
    if analysis_state["fit_r_0_stderr"] is not None:
        output["resistance_zero_bias_std"] = float(analysis_state["fit_r_0_stderr"])
    else:
        output["resistance_zero_bias_std"] = None
    output["r_squared_zero_bias"] = float(analysis_state["fit_r_0_squared"])

    if "NONLINEAR_FIT_FAILED" not in analysis_state["flags"]:
        output["dr_dp"] = float(analysis_state["dr_dp"])
        output["dr_dp_std"] = float(analysis_state["dr_dp_std"]) if analysis_state["dr_dp_std"] is not None else None
        output["dr_dp_r_squared"] = float(analysis_state["fit_joule_heating_r_squared"])
        output["dr_dp_zero_bias"] = float(analysis_state["dr_dp_zero_bias"])
        if analysis_state["dr_dp_zero_bias_std"] is not None:
            output["dr_dp_zero_bias_std"] = float(analysis_state["dr_dp_zero_bias_std"])
        else:
            output["dr_dp_zero_bias_std"] = None
        output["dr_dp_zero_bias_r_squared"] = float(analysis_state["fit_joule_heating_zero_bias_r_squared"])
        output["dr_dp_over_R"] = float(analysis_state["dr_dp"] / analysis_state["fit_r"])

    try:
        analysis_keys = get_analysis_keys(analysis_state["device"])
        routing_resistance = SHEET_RESISTANCE["M1"] * (analysis_keys["signal_R_geometry"] + analysis_keys["gnd_R_geometry"])
        output["routing_resistance"] = float(routing_resistance)
    except Exception as e:
        print(f"{e}: Missing routing resistance in analysis keys")
        output["routing_resistance"] = None

    ELECTRICAL_IO_METADATA_LOCATION = {
        "meta": (
            analysis_state["measurement"].meta,
            [
                ["measurement_intent", "measurement", "electrical_routing", "elec_io", 0, 1, 0],
                ["measurement_intent", "measurement", "electrical_routing", "elec_io", 1, 1, 0],
            ],
        ),
        "test_meta": (
            analysis_state["measurement"].test_meta,
            [["test_conditions", "KeysightB2200", "force_hi", 0], ["test_conditions", "KeysightB2200", "force_lo", 0]],
        ),
    }

    electric_io = _safe_get(*ELECTRICAL_IO_METADATA_LOCATION["meta"])
    if electric_io[0] is None:
        electric_io = _safe_get(*ELECTRICAL_IO_METADATA_LOCATION["test_meta"])
    output["electrical_io"] = electric_io

    for key, val in output.items():
        if isinstance(val, float):
            # output[key] = _round_to_significant_digit(val, 8)
            output[key] = round(val, 7)

    return
