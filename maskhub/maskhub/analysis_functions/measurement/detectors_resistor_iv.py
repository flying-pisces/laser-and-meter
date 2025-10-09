import matplotlib.pyplot as plt
import numpy as np
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
)
from matplotlib.ticker import EngFormatter
from maskhub.analysis_functions.measurement.utils import (
    extract_common_metadata,
    measurement_to_dataframe,
)
from maskhub import models
from maskhub.core import configs
from typing import Optional
from lmfit.models import LinearModel
from lmfit.model import ModelResult
from matplotlib.ticker import MaxNLocator
from datetime import datetime


ANALYSIS_CONFIG = {
    "COMPLIANCE_TOLERANCE_RELATIVE": 0.01,
    "MIN_NPTS_BELOW_COMPLIANCE_FLAG": 5,
    "COMPLIANCE_GUESS_VALUE_CURRENT_A": 100e-6,
    "COMPLIANCE_GUESS_VALUE_VOLTAGE_V": 5.0,
}


def _metadata_header_str_extended(analysis_state):

    m = analysis_state['metadata']
    date = datetime.fromisoformat(m["start_time"]).date() if "start_time" in m else ""
    substrings = [
        f"MID: {analysis_state['measurement_id']} [{date}]",
        f"Temp: {(m.get('temperature_k', np.nan) or np.nan):.2f} K",
        f"Wafer/Die: {m['wafer_name']} ({m['die_x']},{m['die_y']})",
        f"Device: {m['device_group']} [{m['cell_name']}]",
        f"Station: {analysis_state['measurement'].teststation.name}",
        f"Mask: {m['mask_name']}",
    ]
    L = [len(s) for s in substrings]
    return "\n".join(
        [
            f"{substrings[0]:{max(L[:2])}}  {substrings[2]:{max(L[2:4])}}  {substrings[4]:{max(L[4:])}}",
            f"{substrings[1]:{max(L[:2])}}  {substrings[3]:{max(L[2:4])}}  {substrings[5]:{max(L[4:])}}",
        ]
    )


def _safe_get(d, keys):
    """
    Safely retrieves a nested value from a dictionary.

    Parameters:
        d (dict): The dictionary to traverse.
        keys (iterable): A sequence of keys representing the path to the desired value.

    Returns:
        The nested value if all keys exist; otherwise, returns None.
    """
    for k in keys:
        if isinstance(d, dict) and k in d:
            d = d[k]
        else:
            return None
    return d


def _safe_get_multiple(pairs):
    """
    This function was developed with ChatGPT.
    Attempts to retrieve a nested value from multiple (dict, key_sequence) pairs.

    Parameters:
        pairs (iterable of tuples): Each tuple contains a dictionary and a sequence of keys.

    Returns:
        The first successfully retrieved value using one of the (dict, keys) pairs; otherwise, None.
    """
    for d, keys in pairs:
        result = _safe_get(d, keys)
        if result is not None:
            return result
    return None


def _get_r_squared(fit: ModelResult) -> float:
    # Manual function to ensure clarity
    yvals = fit.data
    residuals = fit.residual
    ss_res = np.sum(residuals**2)
    ss_tot = np.sum((yvals - np.mean(yvals)) ** 2)
    r2 = 1 - ss_res / ss_tot
    return r2


def _determine_bias_type(analysis_state):
    # For now, determine bias type by inspecting column names in measurement DataFrame
    column_names = analysis_state["df_downloaded"].columns
    if ("voltage_source_applied_V" in column_names) and ("current_measure_A" in column_names):
        analysis_state["bias_type"] = "voltage_bias"
        if "voltage_snspd_measure_V" in column_names:
            analysis_state["column_sweep"] = "voltage_snspd_measure_V"
        else:
            analysis_state["column_sweep"] = "voltage_source_applied_V"
        analysis_state["column_measure"] = "current_measure_A"
        analysis_state["unit_sweep"] = "V"
        analysis_state["unit_measure"] = "A"
    elif ("current_source_applied_A" in column_names) and ("voltage_measure_V" in column_names):
        analysis_state["bias_type"] = "current_bias"
        analysis_state["column_sweep"] = "current_source_applied_A"
        analysis_state["column_measure"] = "voltage_measure_V"
        analysis_state["unit_sweep"] = "A"
        analysis_state["unit_measure"] = "V"
    else:
        raise ValueError("Bias type could not be inferred from column names")

    return


def _guess_compliance(analysis_state):
    # Handle guessing compliance, if not found in metadata
    # If no compliance is found in metadata, raise flag and use standard values as guess
    analysis_state["flags"].append("NO_COMPLIANCE_DEFINED")
    analysis_state['compliance_was_guessed'] = True
    if analysis_state["bias_type"] == 'voltage_bias':
        compliance = ANALYSIS_CONFIG["COMPLIANCE_GUESS_VALUE_CURRENT_A"]
    elif analysis_state["bias_type"] == 'current_bias':
        compliance = ANALYSIS_CONFIG["COMPLIANCE_GUESS_VALUE_VOLTAGE_A"]
    else:
        raise ValueError(f"Unknown bias type {analysis_state['bias_type']}")
    return compliance


def _handle_compliance(analysis_state):
    # Per-station address of compliance in metadata
    COMPLIANCE_METADATA_LOCATION = {
        "CM*": [
            # New format (`psiqic`)
            (analysis_state["measurement"].meta, ["measurement_intent", "measurement", "measurement", "compliance"]),
            # Old format (`psiqtest`)
            (analysis_state["measurement"].test_meta, ["test_conditions", "KeysightB1500", "compliance_limit"]),
        ],
        "MPH04": [
            (analysis_state["measurement"].test_meta, ["test_conditions", "Keithley2612B", "current_compliance_limit"])
        ],
        "MEL04": [
            (analysis_state["measurement"].test_meta, ["test_conditions", "Keithley2612B", "current_compliance_limit"])
        ],
    }

    # Proceed without further action if `ignore_compliance` toggle is enabled
    if analysis_state["args"]["ignore_compliance"]:
        analysis_state["flags"].append("IGNORED_COMPLIANCE")
        return

    # Define shorthands for variables in analysis state and config
    df = analysis_state["df"]
    column_measure = analysis_state["column_measure"]
    compliance_tol = ANALYSIS_CONFIG["COMPLIANCE_TOLERANCE_RELATIVE"]
    teststation_name = analysis_state["measurement"].teststation.name

    # Fetch compliance from metadata
    analysis_state['compliance_was_guessed'] = False  # Initialize to false, update if guessing occurs
    if analysis_state["args"]["manual_compliance"] is not None:
        compliance = analysis_state["args"]["manual_compliance"]
    else:
        if teststation_name in ['CM3001', 'CM3002', 'CM3003', 'CM3004']:
            compliance_metadata_locations = COMPLIANCE_METADATA_LOCATION["CM*"]
            compliance = _safe_get_multiple(compliance_metadata_locations)
        elif teststation_name not in COMPLIANCE_METADATA_LOCATION.keys():
            compliance = _guess_compliance(analysis_state)
        else:
            compliance_metadata_locations = COMPLIANCE_METADATA_LOCATION[teststation_name]
            compliance = _safe_get_multiple(compliance_metadata_locations)

        # If not found, guess value
        if compliance is None:
            compliance = _guess_compliance(analysis_state)

    # Save compliance to analysis state, and create corresponding df column for per-datapoint compliance status
    analysis_state["compliance"] = compliance
    df["at_compliance"] = np.abs(df[column_measure]) > (1 - compliance_tol) * compliance

    # If compliance was reached, add a flag
    if len(df[df["at_compliance"]]) > 0:
        analysis_state["flags"].append("REACHED_COMPLIANCE")

    return


def _fit_data_to_ohms_law(analysis_state):
    # Load data
    df = analysis_state["df"]
    column_measure = analysis_state["column_measure"]
    column_sweep = analysis_state["column_sweep"]

    # Define fittable data
    if not analysis_state["args"]["ignore_compliance"]:
        df_below_compliance = df[df["at_compliance"] == False]  # noqa (seems pandas want this syntax?)
        if len(df_below_compliance) < ANALYSIS_CONFIG["MIN_NPTS_BELOW_COMPLIANCE_FLAG"]:
            analysis_state["flags"].append("FEW_POINTS_BELOW_COMPLIANCE")
        if len(df_below_compliance) < 2 and (len(df) >= 2):
            # If there are less than 2 points below compliance, it is impossible to fit
            analysis_state['flags'].append('INSUFFICIENT_POINTS_BELOW_COMPLIANCE')
            analysis_state['fit_performed'] = False
            return
        df_fit = df_below_compliance
    else:
        df_fit = df

    # Create LinearModel and set deterministic initial parameter values
    model = LinearModel()
    params = model.make_params(intercept=0, slope=1)
    fit = model.fit(
        df_fit[column_measure],
        x=df_fit[column_sweep],
        params=params,
        method="leastsq",
    )
    analysis_state["fit"] = fit

    # Save values depending on bias type
    analysis_state['fit_performed'] = True
    if analysis_state["bias_type"] == "voltage_bias":
        analysis_state["fit_r"] = 1 / fit.params["slope"].value
        # Error propagation
        analysis_state["fit_r_stderr"] = fit.params["slope"].stderr / (fit.params["slope"].value ** 2)
    elif analysis_state["bias_type"] == "current_bias":
        analysis_state["fit_r"] = fit.params["slope"].value
        analysis_state["fit_r_stderr"] = fit.params["slope"].stderr

    # Add manually computed r_squared value
    analysis_state["fit_r_squared"] = _get_r_squared(analysis_state["fit"])

    # Save npts used for fit
    analysis_state["fit_r_npts"] = len(df_fit)

    return


def _generate_summary_fig(analysis_state):

    # Load data from analysis state
    df = analysis_state["df"]
    column_sweep = analysis_state["column_sweep"]
    column_measure = analysis_state["column_measure"]
    unit_sweep = analysis_state["unit_sweep"]
    unit_measure = analysis_state["unit_measure"]

    # Set up figure
    fig, axs = plt.subplots(squeeze=False)
    axsf = axs.flatten()
    for ax in axsf:
        ax.grid()
        ax.set_axisbelow(True)
    fig.patch.set_linewidth(1)
    fig.patch.set_edgecolor("black")
    axsf[0].xaxis.set_major_formatter(EngFormatter(unit_sweep))
    axsf[0].yaxis.set_major_formatter(EngFormatter(unit_measure))

    # Plot all data points
    axsf[0].plot(
        analysis_state["df_downloaded"][column_sweep],
        analysis_state["df_downloaded"][column_measure],
        marker="o", linestyle="-", color="k", label="Measured data")

    # Fit-related plots
    if analysis_state['fit_performed']:
        fit = analysis_state['fit']
        fit_r_squared = analysis_state['fit_r_squared']
        fit_r = analysis_state['fit_r']
        fit_r_stderr = analysis_state['fit_r_stderr']

        # Assemble formatted strings
        fit_r_str = EngFormatter("Ω", places=2).format_data(fit_r)
        fit_r_stderr_str = EngFormatter("Ω", places=2).format_data(fit_r_stderr)
        fit_label = (
            '$R$ = ' +
            f'{fit_r_str} $\\pm$ {fit_r_stderr_str} (' +
            '$R^2_{fit}$' + f' = {fit_r_squared:.4f}' + ')'
        )

        # Plot evaluated fit
        fit_eval_range = np.linspace(df[analysis_state['column_sweep']].min(),
                                     df[analysis_state['column_sweep']].max(),
                                     5)
        axsf[0].plot(fit_eval_range, fit.eval(x=fit_eval_range), color='C0', label=fit_label)

        # Decorate with fit label
        axsf[0].set_title(fit_label, fontsize=14)
    else:
        axsf[0].set_title("⚠️ Fit not performed: Too few points below compliance",
                          bbox=dict(facecolor="#C47B7B", edgecolor='black', boxstyle='round,pad=0.5'),
                          fontsize=10,
                          pad=12.5)

    # All compliance-related plotting. unless disabled
    if not analysis_state['args']['ignore_compliance']:
        # Load data
        compliance = analysis_state['compliance']

        # Plot points at compliance
        df_at_compliance = df[df['at_compliance'] == True]  # noqa (seems pandas want this syntax?)
        if len(df_at_compliance) > 0:
            axsf[0].plot(df_at_compliance[column_sweep],
                         df_at_compliance[column_measure],
                         marker='o', linestyle='None', color='red', markeredgecolor='black',
                         label='Compliance reached (Not used in fit)')

        # Indicate compliance level in figure
        compliance_str = EngFormatter(unit_measure, places=1).format_data(compliance)
        compliance_text_str = f"Compliance: {compliance_str}"
        if analysis_state['compliance_was_guessed']:
            compliance_text_str += ' (Guess)'
        saved_ylim = axsf[0].get_ylim()
        axsf[0].axhline(compliance, label=compliance_text_str, color='C3', linestyle='--')
        axsf[0].axhline(-compliance, color='C3', linestyle='--')
        axsf[0].set_ylim(saved_ylim)

    # Figure formatting
    axsf[0].legend(loc="lower right", framealpha=1)
    axsf[0].set_xlabel(column_sweep, fontfamily="monospace")
    axsf[0].set_ylabel(column_measure, fontfamily="monospace")
    axsf[0].xaxis.set_major_locator(MaxNLocator(nbins=5))
    axsf[0].yaxis.set_major_locator(MaxNLocator(nbins=5))
    origin_lines_color = "#2B2B2B"
    axsf[0].axhline(0, color=origin_lines_color, zorder=-1)
    axsf[0].axvline(0, color=origin_lines_color, zorder=-1)
    axsf[0].tick_params(axis="both", labelsize=12)
    axsf[0].text(
        0.02, 0.98, f"MaskHub v{configs.VERSION}",
        transform=fig.transFigure, ha="left", va="top", fontfamily="monospace", fontsize=9
    )
    if len(analysis_state['flags']) == 0:
        axsf[0].text(
            0.98, 0.98, "No flags",
            transform=fig.transFigure, ha="right", va="top", fontfamily="monospace", fontsize=9
        )
    else:
        axsf[0].text(
            0.98, 0.98, "* Flagged *",
            transform=fig.transFigure, ha="right", va="top", fontfamily="monospace", fontsize=9,
            color="#9E5D18"
        )

    # Add metadata header
    mdata_str = _metadata_header_str_extended(analysis_state)
    fig.suptitle(mdata_str, fontfamily="monospace", y=0.925, fontsize=9.5)

    # Close and save
    plt.close(fig)
    analysis_state["summary_fig"] = fig
    return


def _prepare_output(analysis_state):
    """
    Collect all data to be returned by analysis function.
    Also, ensure conformity to Maskhub rules for types (e.g., use lists instead of numpy arrays)
    """

    # Load data from analysis state
    df = analysis_state["df_downloaded"]

    # Create shorthand for output dict
    output = analysis_state["output"]

    # Output fit results
    if analysis_state['fit_performed']:
        output["resistance_Ohm"] = float(analysis_state["fit_r"])
        output["resistance_stderr_Ohm"] = float(analysis_state["fit_r_stderr"])
        output["resistance_fit_r_squared"] = float(analysis_state["fit_r_squared"])
        output["resistance_fit_npts"] = int(analysis_state["fit_r_npts"])

    # To faciliate DA2 analysis, add additional outputs
    iv_quantities = ["voltage_source_applied_V", "current_measure_A",
                     "current_source_applied_A", "voltage_snspd_measure_V"]
    for iv_quantity in iv_quantities:
        name, unit = iv_quantity[:-2], iv_quantity[-1:]
        if iv_quantity in df.columns:
            output[f"{name}_ptp_{unit}"] = float(np.ptp(df[iv_quantity]))
            output[f"{name}_min_{unit}"] = float(df[iv_quantity].min())
            output[f"{name}_max_{unit}"] = float(df[iv_quantity].max())
        else:
            output[f"{name}_ptp_{unit}"] = None
            output[f"{name}_min_{unit}"] = None
            output[f"{name}_max_{unit}"] = None

    return


def detectors_resistor_iv(
    measurement_id: int,
    ignore_compliance: bool = False,
    manual_compliance: Optional[float] = None,
) -> AnalysisFunctionOutput:
    """
    Fit linear IV data to Ohm's law V = IR. Based on existing function `resistorIV`, here tailored to specific
    analysis needs of detectors team. Works with both voltage and current bias data. Handles SMU compliance by metadata
    lookup, and using a guess value if not found.

    Args:
        measurement_id:                   Measurement ID to be analyzed
        ignore_compliance:                If enabled, will not attempt to handle compliance
        manual_compliance:                Manually specified compliance, in units of either V or A (should match
                                          units of measured quantity). If provided (non-None), overrides metadata
                                          lookup.

    Returns:
        The Analysis output given the measurement id.
        The :code:`output` fields is specified as follows:
        :code:`output`: ::
            {
                "resistance_Ohm": float,                    # Resistance from fit, using `lmfit.models.LinearModel`
                "resistance_stderr_Ohm"                     # Standard error of fitted resistance
                "resistance_fit_r_squared": float,          # Coefficient of determination (R^2) of fit
                "resistance_fit_npts": int,                         # Number of points used in fit
                "voltage_source_applied_ptp_V": Optional[float],    # Applied voltage range (None for current bias)
                "voltage_source_applied_min_V": Optional[float],    # Min applied voltage (None for current bias)
                "voltage_source_applied_max_V": Optional[float],    # Max applied voltage (None for current bias)
                "current_measure_ptp_A": Optional[float],           # Measured current range (None for current bias)
                "current_measure_min_A": Optional[float],           # Min measured current (None for current bias)
                "current_measure_max_A": Optional[float],           # Max measured current (None for current bias)
                "current_source_applied_ptp_A": Optional[float],    # Applied current range (None for voltage bias)
                "current_source_applied_min_A": Optional[float],    # Min applied current (None for voltage bias)
                "current_source_applied_max_A": Optional[float],    # Max applied current (None for voltage bias)
                "voltage_measure_ptp_V": Optional[float],           # Measured voltage range (None for voltage bias)
                "voltage_measure_min_V": Optional[float],           # Min measured voltage (None for voltage bias)
                "voltage_measure_max_V": Optional[float],           # Max measured voltage (None for voltage bias)
            }

    Metadata:
        The analysis function has the following metadata output.
        :code:`meta`: ::
            {
                "execution_flags": List[str],               # Flags, see below.
            }

    List of flags:
        The analysis function can raise the following flags (strings in meta['execution_flags']).
            {
                "IGNORED_COMPLIANCE",              # Analysis was performed with the `ignore_compliance` toggle enabled
                "REACHED_COMPLIANCE",              # Compliance reached in measurement
                "FEW_POINTS_BELOW_COMPLIANCE",     # Small number of points below compliance
                "NO_COMPLIANCE_DEFINED",           # Compliance was not found in metadata, guess value used instead.
            }

    Owner:
        Oscar Erlandsson (oerlandsson@psiquantum.com)
    """

    # Initialize analysis state
    analysis_state = {
        "measurement_id": measurement_id,
        "args": {"ignore_compliance": ignore_compliance, "manual_compliance": manual_compliance},
        "output": {},
        "flags": [],
    }

    # Fetch measurement and metadata
    analysis_state["measurement"] = models.Measurement.query.get(analysis_state["measurement_id"])
    analysis_state["df_downloaded"] = measurement_to_dataframe(analysis_state["measurement"])
    analysis_state["df"] = analysis_state["df_downloaded"].copy()  # Store copy for editing
    analysis_state["metadata"] = extract_common_metadata(analysis_state["measurement"], extended_search=True)

    # Determine sweep type (voltage vs bias sweep)
    _determine_bias_type(analysis_state)

    # Handle compliance
    _handle_compliance(analysis_state)

    # Fit data to Ohm's law
    _fit_data_to_ohms_law(analysis_state)

    # Create plot
    _generate_summary_fig(analysis_state)

    # Prepare output
    _prepare_output(analysis_state)

    # Return results
    return AnalysisFunctionOutput(
        output=analysis_state["output"],
        meta={"execution_flags": analysis_state["flags"]},
        summary_plot=matplotlib_fig_to_png(analysis_state["summary_fig"]),
        measurement_id=measurement_id,
    )
