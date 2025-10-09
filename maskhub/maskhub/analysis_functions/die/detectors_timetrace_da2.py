# import itertools

import numpy as np


from matplotlib import pyplot as plt

# from maskhub import models
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.queries import get_da1_data


def _get_foms_figure(df_in, cutoff_percent=10):
    df = df_in.copy(deep=True)
    df = df[df["N_sq"] != 0]

    # Compute initial deviation and flag outliers
    # Group sizes and within-cutoff fractions
    df["relative_deviation_pct"] = np.nan  # placeholder
    # We'll compute median per group below using monotonicity if needed

    # Identify groups with too much variability
    group_stats = (
        df.groupby("N_sq")["tau_dec_ns"]
        .agg(count="size", within_cutoff=lambda x: ((x - x.median()).abs() / x.median() * 100 <= cutoff_percent).sum())
        .reset_index()
    )
    group_stats["within_frac"] = group_stats["within_cutoff"] / group_stats["count"]

    # Flags for groups with >50% outliers
    bad_groups = group_stats.loc[group_stats["within_frac"] < 0.5, "N_sq"].tolist()
    flags_list = []
    for n in bad_groups:
        flags_list.append(f"Too much variability in decay times for N_sq={n}")

    # Monotonic median computation
    medians = {}
    last_median = -np.inf
    for n in sorted(df["N_sq"].unique()):
        group = df.loc[df["N_sq"] == n, "tau_dec_ns"]
        if n in bad_groups:
            # enforce monotonicity: keep only values > last_median
            valid = group[group > last_median]
            # mark violations
            df.loc[(df["N_sq"] == n) & (df["tau_dec_ns"] <= last_median), "monotonic_violation"] = True
            if len(valid) > 0:
                med = valid.median()
            else:
                med = group.median()
        else:
            med = group.median()
            df.loc[df["N_sq"] == n, "monotonic_violation"] = False
        medians[n] = med
        last_median = med

    # Assign median_tau_dec_ns
    df["median_tau_dec_ns"] = df["N_sq"].map(medians)

    # Compute relative deviation now
    df["relative_deviation_pct"] = ((df["tau_dec_ns"] - df["median_tau_dec_ns"]).abs() / df["median_tau_dec_ns"]) * 100

    # Identify measurement_ids with any outliers
    outlier_ids = df.loc[df["relative_deviation_pct"] > cutoff_percent, "measurement_id"].unique()
    for mid in outlier_ids:
        flags_list.append(f"measurement_id {int(mid)} has decay times with deviation > {cutoff_percent}% relative to the median")

    # Filter by cutoff
    filtered_df = df[df["relative_deviation_pct"] <= cutoff_percent].copy()

    # Fit a line to the filtered tau_dec_ns means per N_sq
    grouped_filtered_mean = filtered_df.groupby("N_sq")["tau_dec_ns"].mean().reset_index()
    fit = np.polyfit(grouped_filtered_mean["N_sq"], grouped_filtered_mean["tau_dec_ns"], deg=1)

    # Apply fit parameters to df
    df["L_sq_nH"] = 50 * fit[0]
    df["L0_nH"] = 50 * fit[1]

    # Generate figure
    fig = _get_figure(df, cutoff_percent=cutoff_percent, fit=fit, sorted_df=grouped_filtered_mean)

    # Prepare result
    columns = [
        "wafer_id",
        "die",
        "die_id",
        "device_group_id",
        "measurement_type_name",
        "L_sq_nH",
        "L0_nH",
    ]
    result_df = df[columns].drop_duplicates().copy()
    result_df["flags"] = [flags_list]

    return result_df, fig


def _get_figure(df, cutoff_percent=10, fit=None, sorted_df=None):
    # Determine which rows are within the cutoff
    df["within_cutoff"] = df["relative_deviation_pct"] <= cutoff_percent

    # Pull the (unique) identifiers out of the first row
    wafer_str = df["wafer_id"].iat[0]
    die_str = df["die"].iat[0]
    die_id_str = df["die_id"].iat[0]

    # Begin plotting
    fig, ax = plt.subplots(figsize=(20, 12))

    # Plot within-cutoff (blue) and outliers (red)
    ax.scatter(df[df["within_cutoff"]]["N_sq"], df[df["within_cutoff"]]["tau_dec_ns"], label=f"Deviation ≤ {cutoff_percent}% of median")
    ax.scatter(df[~df["within_cutoff"]]["N_sq"], df[~df["within_cutoff"]]["tau_dec_ns"], label=f"Deviation > {cutoff_percent}% of median")

    # Plot monotonicity violations in violet (if any)
    if "monotonic_violation" in df.columns:
        vio = df[df["monotonic_violation"] == True]
        ax.scatter(vio["N_sq"], vio["tau_dec_ns"], color="violet", marker="x", s=100, label="Violate monotonic increase")

    # Plot the fitted line (if provided)
    if fit is not None and sorted_df is not None:
        fit_line = np.poly1d(fit)
        ax.plot(
            sorted_df["N_sq"],
            fit_line(sorted_df["N_sq"]),
            linestyle="--",
            label=(f"L_sq_nH = {50 * fit[0]:.3f}\nL0_nH   = {50 * fit[1]:.3f}"),
        )

    # Set labels
    ax.set_xlabel("N_sq")
    ax.set_ylabel("tau_dec_ns")

    # Compose multi-line title with identifiers
    ax.set_title(f"wafer_id: {wafer_str}   |   die: {die_str}   |   die_id: {die_id_str}\ntau_dec_ns vs N_sq")

    ax.grid()
    ax.legend()
    plt.close()
    return fig


def timetrace_da2(
    die_id, dataset_id=None, function_name=None, cell_meta_keys=["nwLength_sq"], keep_only_latest_meas=False, run_ids=[], cutoff_percent=10
):
    """

    Note:
        This function does the following:
         - Plots decay time tau_dec_ns as a function of number of squares in the meander which should be the first cell_meta_keys entry.
         - The slope gives L_sq_nH (inductance per square)
         - The intersept gives L0_nH (the inductance of the zero square devices).
         - keep_only_latest_meas should always be false for timetrace

    Args:
        die_id: die id for the analysis
        wafer_name:
        dataset_id:
        die_x:
        die_y:

    Returns:
        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
            'device_group_id'
            'measurement_type_name'
            'width_detector_um'
            'L_sq_nH': inductance per square
            'L0_nH': inducatance zero square devices
            'measurement_ids'
            }
    """
    # da2_input = _get_da1_data(die_id, wafer_name)
    da2_input = get_da1_data(die_id, dataset_id, function_name, cell_meta_keys, keep_only_latest_meas, run_ids)[0]
    N_sq_string = cell_meta_keys[0]
    da2_input["N_sq"] = da2_input[N_sq_string]
    da2_input = da2_input[da2_input["decay_times"].apply(lambda x: isinstance(x, list) and len(x) == 1)]
    # only keep rows where the single decay_time ≥ 0
    da2_input = da2_input[da2_input["decay_times"].apply(lambda x: x[0] >= 0)]

    da2_input["tau_dec_ns"] = da2_input["decay_times"].apply(lambda x: x[0] * 1e9)
    #
    df_da2_foms, fig1 = _get_foms_figure(da2_input, cutoff_percent)
    flags = df_da2_foms["flags"].iloc[0]
    output = df_da2_foms.replace(np.nan, None).to_dict("list")
    return AnalysisFunctionOutput(
        output=output,
        meta={
            "measurement_ids": da2_input.measurement_id.unique().tolist(),
            "execution_flags": flags,
        },
        summary_plot=matplotlib_fig_to_png(fig1),
        supplementary_plots={},
        die_id=die_id,
    )
