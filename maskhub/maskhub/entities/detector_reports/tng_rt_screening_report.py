import base64
import io
import matplotlib.pyplot as plt
import matplotlib.transforms as transforms
import numpy as np
import pandas as pd
from flask import current_app, send_file
from maskhub import models
from maskhub.core import configs
from matplotlib.ticker import EngFormatter
from sqlalchemy import bindparam, text
from typing import Optional
from pathlib import Path
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.colorbar import ColorbarBase

# ____________________________________________________________________________________________________________________ #
# __________ Define global constants   _______________________________________________________________________________ #
# ____________________________________________________________________________________________________________________ #


# Specify dataset IDs
MASK_ID_TNG1 = 1252
MASK_ID_TNG2 = 1298
DATASET_IDS = {
    "AL_CONN": [369, 387],
    "WIRES_RSQ": [373, 384],
    "YIELD_STRUCTURES": [403, 389],
    "COMPACT_RESISTORS": [404, 388],
}

SDGE3_WIDTHS_TNG1 = [80.0, 90.0, 100.0, 150.0, 200.0, 300.0, 500.0, 750.0, 1000.0, 2000.0, 5000.0]
SDGE3_WIDTHS_TNG2 = [80.0, 90.0, 100.0, 150.0, 200.0, 300.0, 500.0, 750.0]

# Yield criteria values for all device groups except SDGe6
I_FLOOR_A = 100e-9
R_SQUARED_MIN = 0.98

# Yield criteria for SDGe6 (current bias)
SDGE6_TOLERANCE_RANGES_RESISTANCE_BY_LENGTH_SQ_OHM = {
    1: [0, 50],
    30: [0, 500],
    3500: [0, 1000],
    7000: [0, 1500],
}
R_SQUARED_MIN_SDGE6 = 0.98

# Masks and paths manually added here
# TODO: Would probably be better to just have a column in mask manifest that indicates whether a device is
# part of test plan or not.
TEST_PLANS_DIR = Path(__file__).parent / "assets" / "tng_rt_screening_report"
TEST_PLAN_DFS = {
    MASK_ID_TNG1: pd.read_csv(TEST_PLANS_DIR / "test_plan_rt_tng1.csv", index_col=0).reset_index(drop=True),
    MASK_ID_TNG2: pd.read_csv(TEST_PLANS_DIR / "test_plan_rt_tng2.csv", index_col=0).reset_index(drop=True),
}

MIN_REF_WIDTH_FOR_R_SQ_UM = {'TNG1': 2.0, 'TNG2': 0.75}

# For TNG1, different subdies are sometimes used, instead of Subdie 1 (standard)
TEST_PLAN_TNG1_SUBDIE_3 = pd.read_csv(TEST_PLANS_DIR / "test_plan_rt_tng1_subdie_3.csv", index_col=0).reset_index(drop=True)
TNG1_SUBDIE_EXCEPTIONS = {
    9610: TEST_PLAN_TNG1_SUBDIE_3,
    9609: TEST_PLAN_TNG1_SUBDIE_3,
    9608: TEST_PLAN_TNG1_SUBDIE_3,
    9607: TEST_PLAN_TNG1_SUBDIE_3,
    8079: TEST_PLAN_TNG1_SUBDIE_3,
    8816: TEST_PLAN_TNG1_SUBDIE_3,
    8811: TEST_PLAN_TNG1_SUBDIE_3,
    8321: TEST_PLAN_TNG1_SUBDIE_3,
    8313: TEST_PLAN_TNG1_SUBDIE_3,
    8310: TEST_PLAN_TNG1_SUBDIE_3,
    8302: TEST_PLAN_TNG1_SUBDIE_3,
    8294: TEST_PLAN_TNG1_SUBDIE_3,
    8292: TEST_PLAN_TNG1_SUBDIE_3,
    8288: TEST_PLAN_TNG1_SUBDIE_3,
    8287: TEST_PLAN_TNG1_SUBDIE_3,
    8813: TEST_PLAN_TNG1_SUBDIE_3,
    9207: TEST_PLAN_TNG1_SUBDIE_3,
    9206: TEST_PLAN_TNG1_SUBDIE_3,
    9205: TEST_PLAN_TNG1_SUBDIE_3,
    9204: TEST_PLAN_TNG1_SUBDIE_3,
    9203: TEST_PLAN_TNG1_SUBDIE_3,
}

# ____________________________________________________________________________________________________________________ #
# __________ Auxillary functions   ___________________________________________________________________________________ #
# ____________________________________________________________________________________________________________________ #


def get_wafer_ids_by_mask_id_dict(mask_ids):
    sql_query = text("""
                     SELECT DISTINCT wafer.id, wafer.name, mask.id, mask.name
                     FROM wafer
                     INNER JOIN die
                         ON die.wafer_id = wafer.id
                     INNER JOIN measurement
                         ON measurement.die_id = die.id
                     INNER JOIN device
                         ON device.id = measurement.device_id
                     INNER JOIN cell
                         ON cell.id = device.cell_id
                     INNER JOIN mask
                         ON mask.id = cell.mask_id
                     WHERE EXISTS (
                         SELECT 1
                         FROM measurement
                         INNER JOIN device
                             ON device.id = measurement.device_id
                         INNER JOIN cell
                             ON cell.id = device.cell_id
                         INNER JOIN die
                             ON die.id = measurement.die_id
                         WHERE
                             (cell.mask_id IN :mask_ids)
                             AND (die.wafer_id = wafer.id)
                     )
    """).bindparams(bindparam("mask_ids", expanding=True))

    with models.db.engine.connect() as conn:
        result = conn.execute(sql_query, {"mask_ids": mask_ids})
        rows = result.fetchall()
    if rows:
        wafer_ids_by_mask_id_dict = dict()
        df_rows = pd.DataFrame(rows, columns=["wafer_id", "wafer_name", "mask_id", "mask_name"])
        for mask_id in mask_ids:
            unique_wafer_ids = df_rows[df_rows["mask_id"] == mask_id]["wafer_id"].unique()
            wafer_ids_by_mask_id_dict[mask_id] = unique_wafer_ids
    else:
        wafer_ids_by_mask_id_dict = dict()
    return wafer_ids_by_mask_id_dict


def generate_r_sq_wafer_map(df_analysis, title_text_str, r_scale_min, r_scale_max):

    # Visual settings
    fontsize = 8

    # Process all dies found in dataset
    dies_to_process = df_analysis["die"].unique()

    # Create copy of incoming DataFrame
    df_plot = df_analysis.copy()

    fig, ax = plt.subplots(figsize=(6, 6))
    ax.set_aspect("equal", adjustable="box")

    # Get span of positions
    max_abs_die_coord = int(np.max(np.concatenate([np.abs(df_analysis["die_x"].unique()),
                                                   np.abs(df_analysis["die_y"].unique())])))

    # Confirm incoming DataFrame pertains to a single wagfer
    wafer_name_unique = df_analysis["wafer_name"].unique()
    if len(wafer_name_unique) != 1:
        raise ValueError("Incoming dataframe contains multiple unique wafer_name")
    else:
        wafer_name = wafer_name_unique[0]

    # Get minimum reference width based on mask
    dataset_id = lookup_enforce_unique(df_analysis, 'dataset_id')
    if dataset_id == DATASET_IDS['WIRES_RSQ'][0]:
        min_ref_width = 2.0  # TNG1
    elif dataset_id == DATASET_IDS['WIRES_RSQ'][1]:
        min_ref_width = 0.75  # TNG2
    else:
        raise ValueError(f'Expected dataset ID {dataset_id} to correspond to an SDGe3 dataset')

    for die_x in range(-max_abs_die_coord, max_abs_die_coord + 1):
        for die_y in range(-max_abs_die_coord, max_abs_die_coord + 1):
            die_tuple = (die_x, die_y)
            if str(die_tuple) in dies_to_process:
                df_panel = df_plot[(df_plot["die_x"] == die_x) & (df_plot["die_y"] == die_y)]
                if len(df_panel) != 1:
                    raise ValueError(f"Expected 1 row for die {str(die_tuple)}, got {len(df_panel)}")
                row = df_panel.iloc[0]
                if row['width_ref_um'] >= min_ref_width:
                    r_sq_Ohm = row['r_sq_Ohm']
                    r_sq_Ohm_str = EngFormatter("Ω", places=2).format_data(r_sq_Ohm)
                    panel_color = blue_to_red(r_sq_Ohm, vmin=r_scale_min, vmax=r_scale_max)
                    ax.text(die_x, die_y, f"({die_x}, {die_y})\n{r_sq_Ohm_str}",
                            color="white", ha="center", va="center", fontsize=fontsize)
                    ax.add_patch(
                        plt.Rectangle((die_x - 0.5, die_y - 0.5), 1, 1,
                                      fill=True, facecolor=panel_color, edgecolor="black", linewidth=0.5)
                    )
                else:
                    ax.text(die_x, die_y, f"({die_x}, {die_y})\nNo yield*",
                            color="black", ha="center", va="center", fontsize=fontsize)
                    ax.add_patch(
                        plt.Rectangle((die_x - 0.5, die_y - 0.5), 1, 1, fill=True, facecolor='yellow',
                                      edgecolor="black", linewidth=0.5)
                    )

    # Further formatting
    fig.text(
        0,
        0.925,
        f"  {title_text_str}  \n  {wafer_name}  ",
        fontsize=12,
        bbox=dict(facecolor="white", edgecolor="none"),
        ha="center",
        va="top",
        transform=transforms.blended_transform_factory(ax.transData, fig.transFigure),
    )
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_xlim(-max_abs_die_coord - 1, max_abs_die_coord + 1)
    ax.set_ylim(-max_abs_die_coord - 1, max_abs_die_coord + 1)
    ax.axis("off")

    circle = plt.Circle((0, 0), max_abs_die_coord + 1, color="black", fill=False, linewidth=2, clip_on=False, zorder=-99)
    ax.add_patch(circle)

    plt.close(fig)

    return fig


def create_vertical_colorbar(vmin, vmax, height=6, width=0.5):
    # Dev
    cmap = LinearSegmentedColormap.from_list("blue_red", [(0, 0, 1), (1, 0, 0)])
    fig, ax = plt.subplots(figsize=(width, height))
    norm = Normalize(vmin=vmin, vmax=vmax)
    cb = ColorbarBase(ax, cmap=cmap, norm=norm, orientation='vertical', ticks=[vmin, vmax])
    cb.ax.yaxis.set_major_formatter(EngFormatter('Ω', places=2))
    plt.close()
    return fig


def generate_wafer_data_availability_summary_table(measurements_all,
                                                   measurements_with_analysis,
                                                   wafer_ids,
                                                   wafer_names_dict,
                                                   wafer_ids_by_mask_id_dict):
    df_wafers = pd.DataFrame(wafer_ids, columns=["wafer_id"])

    # Populate wafer name
    df_wafers["wafer_name"] = df_wafers["wafer_id"].map(wafer_names_dict)

    # Populate mask_id, mask_name columns
    def assign_mask_to_wafer(row):
        if row["wafer_id"] in wafer_ids_by_mask_id_dict[MASK_ID_TNG1]:
            mask_id = MASK_ID_TNG1
            mask_name = "TNG1"
        elif row["wafer_id"] in wafer_ids_by_mask_id_dict[MASK_ID_TNG2]:
            mask_id = MASK_ID_TNG2
            mask_name = "TNG2"
        else:
            mask_id = None
            mask_name = None
        return [mask_id, mask_name]

    df_wafers[["mask_id", "mask_name"]] = df_wafers.apply(assign_mask_to_wafer, axis=1, result_type="expand")

    def populate_measurement_availability(row):
        if row["wafer_id"] in wafer_ids_by_mask_id_dict[MASK_ID_TNG1]:
            if row["wafer_id"] in TNG1_SUBDIE_EXCEPTIONS:
                test_plan = TNG1_SUBDIE_EXCEPTIONS[row["wafer_id"]]
                msg_subdie = 'Subdie 3 (Exception)'  # TODO: If more than one type of exception is introduced, need to handle differently
            else:
                test_plan = TEST_PLAN_DFS[MASK_ID_TNG1]
                msg_subdie = 'Subdie 1 (Standard)'
            dataset_ids = [x[0] for x in DATASET_IDS.values()]
        elif row["wafer_id"] in wafer_ids_by_mask_id_dict[MASK_ID_TNG2]:
            test_plan = TEST_PLAN_DFS[MASK_ID_TNG2]
            dataset_ids = [x[1] for x in DATASET_IDS.values()]
            msg_subdie = 'Subdies 1 and 2 (Standard)'

        # Handle measurements, regardless of analysis
        df_measurements = measurements_all[
            (measurements_all['wafer_id'] == row["wafer_id"]) &
            (measurements_all['dataset_id'].isin(dataset_ids))
        ]
        num_dies = len(df_measurements["wafer_die"].unique())
        expected_num_measurements = num_dies * len(test_plan)
        actual_num_measurements = len(df_measurements["measurement_id"].unique())
        measurement_availability_pct = 100 * actual_num_measurements / expected_num_measurements
        msg_measurement = f"{measurement_availability_pct:.1f}% ({actual_num_measurements}/{expected_num_measurements})"

        # Handle analysis
        df_measurements_and_analyses = measurements_with_analysis[
            (measurements_with_analysis['wafer_id'] == row["wafer_id"]) &
            (measurements_with_analysis['dataset_id'].isin(dataset_ids))
        ]
        actual_num_measurements_with_analysis = len(df_measurements_and_analyses["measurement_id"].unique())
        measurement_with_analysis_availability_pct = 100 * actual_num_measurements_with_analysis / expected_num_measurements
        msg_analysis = (
            f"{measurement_with_analysis_availability_pct:.1f}% ({actual_num_measurements_with_analysis}/{expected_num_measurements})"
        )

        # Return results
        return [num_dies, msg_measurement, msg_analysis, msg_subdie]

    df_wafers[["num_dies", "msg_measurement", "msg_analysis", "msg_subdie"]] = df_wafers.apply(
        populate_measurement_availability, axis=1, result_type="expand"
    )

    return df_wafers


def red_to_green(value):
    # Returns a RGB tuple fading from red to green as `value` goes from 0 to 1
    val = max(0, min(1, value))
    color = (1 - val, val, 0)
    return color


def blue_to_red(value, vmin=0, vmax=1):
    val = (value - vmin) / (vmax - vmin)
    val = max(0, min(1, val))
    return (val, 0, 1 - val)


def generate_device_group_yield_wafer_map(df_measurements, title_text_str):
    # Process all dies found in dataset
    dies_to_process = df_measurements["die"].unique()

    # Create copy of incoming DataFrame
    df_plot = df_measurements.copy()

    fig, ax = plt.subplots(figsize=(6, 6))
    ax.set_aspect("equal", adjustable="box")

    # Get number of unique dies
    max_abs_die_coord = int(np.max(np.concatenate([np.abs(df_measurements["die_x"].unique()), np.abs(df_measurements["die_y"].unique())])))

    wafer_name_unique = df_measurements["wafer_name"].unique()
    if len(wafer_name_unique) != 1:
        raise ValueError("Incoming dataframe contains multiple unique wafer_name")
    else:
        wafer_name = wafer_name_unique[0]

    for die_x in range(-max_abs_die_coord, max_abs_die_coord + 1):
        for die_y in range(-max_abs_die_coord, max_abs_die_coord + 1):
            die_tuple = (die_x, die_y)
            if str(die_tuple) in dies_to_process:
                df_panel = df_plot[(df_plot["die_x"] == die_x) & (df_plot["die_y"] == die_y)]
                df_panel_good = df_panel[df_panel["yield_status"] == "Good"]
                yield_is_good_fraction = len(df_panel_good) / len(df_panel)
                panel_color = red_to_green(yield_is_good_fraction)
                ax.text(die_x, die_y, f"({die_x}, {die_y})\n{len(df_panel_good)}/{len(df_panel)}", color="black", ha="center", va="center")
                ax.add_patch(
                    plt.Rectangle((die_x - 0.5, die_y - 0.5), 1, 1, fill=True, facecolor=panel_color, edgecolor="black", linewidth=0.5)
                )

    # Further formatting
    fig.text(
        0,
        0.925,
        f"  {title_text_str}  \n  {wafer_name}  ",
        fontsize=12,
        bbox=dict(facecolor="white", edgecolor="none"),
        ha="center",
        va="top",
        transform=transforms.blended_transform_factory(ax.transData, fig.transFigure),
    )
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_xlim(-max_abs_die_coord - 1, max_abs_die_coord + 1)
    ax.set_ylim(-max_abs_die_coord - 1, max_abs_die_coord + 1)
    ax.axis("off")

    circle = plt.Circle((0, 0), max_abs_die_coord + 1, color="black", fill=False, linewidth=2, clip_on=False, zorder=-99)
    ax.add_patch(circle)

    plt.close(fig)

    return fig


def get_wafer_names_dict(wafer_ids):
    sql_query = text("""
        SELECT DISTINCT wafer.id AS wafer_id,
                        wafer.name AS wafer_name
        FROM wafer
        WHERE wafer.id IN :wafer_ids
    """).bindparams(bindparam("wafer_ids", expanding=True))

    with models.db.engine.connect() as conn:
        result = conn.execute(sql_query, {"wafer_ids": wafer_ids})
        rows = result.fetchall()
    if rows:
        wafers_from_query = pd.DataFrame(rows, columns=["wafer_id", "wafer_name"])
        wafer_names_dict = dict(zip(wafers_from_query["wafer_id"], wafers_from_query["wafer_name"]))
    else:
        wafer_names_dict = dict()
    return wafer_names_dict


def fig_to_base64(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    buf.seek(0)
    img_base64 = base64.b64encode(buf.read()).decode("utf-8")
    return f'<img src="data:image/png;base64,{img_base64}" style="max-width:100%; height:auto;"/>'


def fig_to_base64_raw(fig):
    buf = io.BytesIO()
    # fig.tight_layout()
    fig.savefig(buf, format="png")
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("utf-8")


def fig_to_uri(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    buf.seek(0)
    img_base64 = base64.b64encode(buf.read()).decode("utf-8")
    return f"data:image/png;base64,{img_base64}"


def lookup_enforce_unique(df, column_name):
    unique_values = df[column_name].unique()
    if len(unique_values) != 1:
        raise ValueError(f"Expected exactly 1 unique value of {column_name} in DataFrame, instead found {len(unique_values)}")
    else:
        unique_value = unique_values[0]
    return unique_value


def _get_yield_status(row):
    # Add yield status (used for every device group except SDGe6)
    if row["device_group_name"] in ["SDGe6"]:
        yield_status = None  # For SDGe6, current bias is used and yield is handled differently
    elif row["current_measure_ptp_A"] < I_FLOOR_A:
        yield_status = "Open / Immeasurably large R"
    elif row["resistance_fit_r_squared"] < R_SQUARED_MIN:
        yield_status = "Connected but non-linear"
    else:
        yield_status = "Good"
    return yield_status


def _get_tolerance_range_resistance(row):
    # Add tolererance range for resistance (applicable to SDGe6)
    if row["device_group_name"] not in ["SDGe6"]:
        tolerance_range_resistance = np.nan
    else:
        tolerance_range_resistance = SDGE6_TOLERANCE_RANGES_RESISTANCE_BY_LENGTH_SQ_OHM[row["length_sq"]]
    return tolerance_range_resistance


def _cr_count_and_resistance(row):
    # Add CR count, since it's not in manifest
    if row["device_group_name"] not in ["SDGe5", "SDGe5s", "SDGe5c"]:
        # These quantities only applicable to yield structuers, set to None for other device groups
        cr_count = np.nan
        resistance_per_cr_Ohm = np.nan
    elif row["mask_id"] == MASK_ID_TNG1:
        cr_count = 2565
        resistance_per_cr_Ohm = row["resistance_Ohm"] / cr_count
    elif row["mask_id"] == MASK_ID_TNG2:
        # Here we measure 1.Y.47, 1.Y.45, 1.Y.43, 1.Y.41
        cr_count = 1615
        resistance_per_cr_Ohm = row["resistance_Ohm"] / cr_count
    else:
        cr_count = np.nan
        resistance_per_cr_Ohm = np.nan
    return [cr_count, resistance_per_cr_Ohm]


def _via_count_and_resistance(row):
    # Add via_count, since it's not in manifest
    if row["device_group_name"] not in ["SDGe5", "SDGe5s", "SDGe5c"]:
        # These quantities only applicable to yield structuers, set to None for other device groups
        via_unit_series_count = np.nan
        via_count_equivalent = np.nan
        resistance_per_via_Ohm = np.nan
    if (row["columns"] == 1) and (row["rows"] == 1) and (row["dY"] == 120000):
        via_unit_series_count = 332
        via_count_equivalent = 332
        resistance_per_via_Ohm = row["resistance_Ohm"] / via_count_equivalent
    elif (row["columns"] == 1) and (row["rows"] == 1) and (row["dY"] == 440000):
        via_unit_series_count = 958
        via_count_equivalent = 958
        resistance_per_via_Ohm = row["resistance_Ohm"] / via_count_equivalent
    elif (row["columns"] == 3) and (row["rows"] == 3) and (row["dY"] == 120000):
        via_unit_series_count = 12
        via_count_equivalent = 12 / (3 * 3)
        resistance_per_via_Ohm = row["resistance_Ohm"] / via_count_equivalent
    elif (row["columns"] == 3) and (row["rows"] == 3) and (row["dY"] == 440000):
        via_unit_series_count = 134
        via_count_equivalent = 134 / (3 * 3)
        resistance_per_via_Ohm = row["resistance_Ohm"] / via_count_equivalent
    else:
        via_unit_series_count = np.nan
        via_count_equivalent = np.nan
        resistance_per_via_Ohm = np.nan
    return [via_unit_series_count, via_count_equivalent, resistance_per_via_Ohm]


def _download_all_data(dataset_ids, wafer_ids, analysis_name="detectors_resistor_iv"):
    # First, get all latest measurements in dataset, without fetching any analyses
    sql_query = text("""
        SELECT DISTINCT measurement.id AS measurement_id,
                        measurement.timestamp AS measurement_timestamp,
                        measurement.is_bad AS measurement_is_bad,
                        measurement_dataset_association.data_set_id AS dataset_id,
                        run.id AS run_id,
                        run.name AS run_name,
                        run.is_bad AS run_is_bad,
                        wafer.id AS wafer_id,
                        wafer.name AS wafer_name,
                        die.x AS die_x,
                        die.y AS die_y,
                        mask.id AS mask_id,
                        mask.name AS mask_name,
                        cell.name AS cell_name,
                        device_group.id AS device_group_id,
                        device_group.name AS device_group_name,
                        (cell.meta->>'current_carry_width_nm')::FLOAT AS current_carry_width_nm,
                        (cell.meta->>'length_sq')::FLOAT AS length_sq,
                        (cell.meta->>'columns')::FLOAT AS columns,
                        (cell.meta->>'rows')::FLOAT AS rows,
                        (cell.meta->>'dY')::FLOAT AS dY,
                        (cell.meta->>'max_inductor_width_nm')::FLOAT AS max_inductor_width_nm,
                        (cell.meta->>'via_not_res') AS via_not_res,
                        (cell.meta->>'N_resistors') AS N_resistors,
                        measurement.meta->>'station' AS station,
                        (measurement.test_meta->'test_run'->>'temperature_k')::FLOAT AS temperature_target,
                        (measurement.test_meta->'test_station_metadata'->>'temperature_user1_k')::FLOAT AS temperature_measured
        FROM measurement
        INNER JOIN run ON run.id = measurement.run_id
        INNER JOIN device ON device.id = measurement.device_id
        INNER JOIN cell ON cell.id = device.cell_id
        INNER JOIN die ON die.id = measurement.die_id
        INNER JOIN wafer ON wafer.id = die.wafer_id
        INNER JOIN mask ON mask.id = cell.mask_id
        INNER JOIN device_device_group_association ON device_device_group_association.device_id = device.id
        INNER JOIN device_group ON device_group.id = device_device_group_association.device_group_id
        INNER JOIN measurement_dataset_association ON measurement_dataset_association.measurement_id = measurement.id
        INNER JOIN analysis ON analysis.measurement_id = measurement.id
        WHERE wafer.id IN :wafer_ids
          AND measurement_dataset_association.data_set_id IN :dataset_ids
    """).bindparams(bindparam("wafer_ids", expanding=True),
                    bindparam("dataset_ids", expanding=True))

    with models.db.engine.connect() as conn:
        result = conn.execute(sql_query, {"wafer_ids": wafer_ids,
                                          "dataset_ids": dataset_ids})
        rows = result.fetchall()

    if rows:
        measurements_from_query = pd.DataFrame(
            rows,
            columns=[
                "measurement_id",
                "measurement_timestamp",
                "measurement_is_bad",
                "dataset_id",
                "run_id",
                "run_name",
                "run_is_bad",
                "wafer_id",
                "wafer_name",
                "die_x",
                "die_y",
                "mask_id",
                "mask_name",
                "cell_name",
                "device_group_id",
                "device_group_name",
                "current_carry_width_nm",
                "length_sq",
                "columns",
                "rows",
                "dY",
                "max_inductor_width_nm",
                "via_not_res",
                "N_resistors",
                "station",
                "temperature_target",
                "temperature_measured",
            ],
        )
    else:
        raise LookupError("No measurements found for selected wafers")

    # Filter to only include devices in test plan
    def get_is_in_test_plan(row):
        if row["mask_id"] == MASK_ID_TNG1:
            if row["wafer_id"] in TNG1_SUBDIE_EXCEPTIONS:
                test_plan = TNG1_SUBDIE_EXCEPTIONS[row["wafer_id"]]
            else:
                test_plan = TEST_PLAN_DFS[MASK_ID_TNG1]
        elif row["mask_id"] == MASK_ID_TNG2:
            test_plan = TEST_PLAN_DFS[MASK_ID_TNG2]
        else:
            raise ValueError(f"Trying to processing Measurement #{row['measurement_id']} but {row['mask_name']} does not have a test plan")
        is_in_test_plan = row["cell_name"] in test_plan["cell_name"].unique()
        return is_in_test_plan

    measurements_from_query["is_in_test_plan"] = measurements_from_query.apply(get_is_in_test_plan, axis=1)
    measurements_from_query = measurements_from_query[measurements_from_query["is_in_test_plan"] == True]  # noqa

    # Define and append aggregate columns
    measurements_from_query["die"] = measurements_from_query.apply(lambda row: f"({row['die_x']}, {row['die_y']})", axis=1)
    measurements_from_query["die_tuple"] = measurements_from_query.apply(lambda row: (row["die_x"], row["die_y"]), axis=1)
    measurements_from_query["wafer_die"] = measurements_from_query.apply(lambda row: f"{row['wafer_name']} {row['die']}", axis=1)
    measurements_from_query["wafer_die_device"] = measurements_from_query.apply(
        lambda row: f"{row['wafer_die']} {row['cell_name']}", axis=1
    )

    # Add die radius
    dict_radius = {f"({x}, {y})": np.sqrt(x**2 + y**2) for x in range(-10, 11) for y in range(-10, 11)}
    measurements_from_query["die_radius"] = [dict_radius[x] for x in measurements_from_query["die"].values]

    # Assign measurement-level "is_latest", filter for only latest
    measurements_from_query["measurement_is_latest"] = (
        measurements_from_query.groupby("wafer_die_device")["measurement_timestamp"].rank(method="first", ascending=False) == 1
    )
    measurements_from_query = measurements_from_query[measurements_from_query["measurement_is_latest"] == True]  # noqa

    # Second, get all is_latest analyses for the selected measurements
    mid_list = measurements_from_query['measurement_id'].to_list()
    sql_query = text("""
        SELECT DISTINCT measurement.id AS measurement_id,
                        analysis.id AS analysis_id,
                        analysis.function_name AS analysis_function_name,
                        analysis.output AS analysis_output,
                        analysis.meta AS analysis_meta
        FROM measurement
        INNER JOIN analysis ON analysis.measurement_id = measurement.id
        WHERE measurement.id IN :measurement_ids
          AND (analysis.function_name = :analysis_name)
          AND (analysis.is_latest = TRUE)
    """).bindparams(bindparam("measurement_ids", expanding=True),
                    bindparam("analysis_name"))

    with models.db.engine.connect() as conn:
        result = conn.execute(sql_query, {"measurement_ids": mid_list,
                                          "analysis_name": analysis_name})
        rows = result.fetchall()
    if rows:
        analyses_from_query = pd.DataFrame(
            rows,
            columns=[
                "measurement_id",
                "analysis_id",
                "analysis_function_name",
                "analysis_output",
                "analysis_meta",
            ],
        )
    else:
        raise LookupError("No analyses found for selected wafers")

    # Explode and join output
    valid_entries = analyses_from_query["analysis_output"].apply(lambda x: isinstance(x, dict))
    analysis_output_normalized = pd.json_normalize(analyses_from_query.loc[valid_entries, "analysis_output"])
    analysis_output_normalized.index = analyses_from_query[valid_entries].index
    analyses_from_query = analyses_from_query.join(analysis_output_normalized)

    # Explode and join meta
    valid_entries = analyses_from_query["analysis_meta"].apply(lambda x: isinstance(x, dict))
    analysis_meta_normalized = pd.json_normalize(analyses_from_query.loc[valid_entries, "analysis_meta"])
    analysis_meta_normalized.index = analyses_from_query[valid_entries].index
    analyses_from_query = analyses_from_query.join(analysis_meta_normalized)

    # Drop rows where fit was not possible due to <2 points below compliance
    # TODO: Disentangle cases where analysis function fails vs where there are <2 points below compliance
    analyses_from_query = analyses_from_query[
        ~analyses_from_query['execution_flags'].apply(lambda x: 'INSUFFICIENT_POINTS_BELOW_COMPLIANCE' in x)
    ]
    analyses_from_query = analyses_from_query

    # Next, merge measurements and analyses table
    measurements_with_analyses = pd.merge(measurements_from_query,
                                          analyses_from_query,
                                          how='inner',
                                          on='measurement_id')

    # Add auxillary columns to df
    measurements_with_analyses["yield_status"] = measurements_with_analyses.apply(_get_yield_status, axis=1)
    measurements_with_analyses["tolerance_range_resistance"] = measurements_with_analyses.apply(_get_tolerance_range_resistance, axis=1)
    measurements_with_analyses[["via_unit_series_count",
                                "via_count_equivalent",
                                "resistance_per_via_Ohm"]] = measurements_with_analyses.apply(
        _via_count_and_resistance, axis=1, result_type="expand"
    )
    measurements_with_analyses[["cr_count", "resistance_per_cr_Ohm"]] = measurements_with_analyses.apply(
        _cr_count_and_resistance, axis=1, result_type="expand"
    )

    # Return DataFrames
    return measurements_from_query, measurements_with_analyses


def get_r_sq_da2_analyses_for_wafer(wafer_ids):

    # Form  SQL query
    sql_query = text("""
        SELECT analysis.id AS analysis_id,
               analysis.output AS analysis_output,
               analysis.meta AS analysis_meta,
               analysis.parameters AS analysis_parameters,
               analysis.die_id AS analysis_die_id,
               analysis.is_bad AS analysis_is_bad,
               analysis.is_por AS analysis_is_por,
               wafer.name AS wafer_name,
               die.x AS die_x,
               die.y AS die_y,
               (analysis.parameters->>'dataset_id')::INT AS dataset_id
        FROM analysis
        INNER JOIN die
            ON die.id = analysis.die_id
        INNER JOIN wafer
            ON wafer.id = die.wafer_id
        WHERE
            analysis.function_name = 'iv_rsq_da2'
            AND ((analysis.parameters->>'dataset_id')::INT IN :dataset_ids)
            AND (analysis.is_latest = True)
            AND (wafer.id IN :wafer_ids)
    """).bindparams(bindparam("dataset_ids", expanding=True),
                    bindparam("wafer_ids", expanding=True))

    with models.db.engine.connect() as conn:
        result = conn.execute(sql_query, {"dataset_ids": DATASET_IDS["WIRES_RSQ"], "wafer_ids": wafer_ids})
        rows = result.fetchall()
    if rows:
        analyses_from_query = pd.DataFrame(
            rows,
            columns=[
                'analysis_id',
                'analysis_output',
                'analysis_meta',
                'analysis_parameters',
                'analysis_die_id',
                'analysis_is_bad',
                'analysis_is_por',
                'wafer_name',
                'die_x',
                'die_y',
                'dataset_id'
            ],
        )
    else:
        raise LookupError("No valid measurements for the provided query.")

    analyses_from_query = analyses_from_query.join(pd.json_normalize(analyses_from_query['analysis_output']))
    analyses_from_query = analyses_from_query.drop(columns=['die', 'wafer_id'])  # Drop problematic columns
    analyses_from_query["die"] = analyses_from_query.apply(lambda row: f"({row['die_x']}, {row['die_y']})", axis=1)

    return analyses_from_query


def make_sdge6_connectivity_visual(df_measurements):
    # Process all dies found in dataset
    dies_to_process = df_measurements["die"].unique()

    # Create copy of incoming DataFrame
    df_plot = df_measurements.copy()

    fig, ax = plt.subplots(figsize=(6, 6))
    ax.set_aspect("equal", adjustable="box")

    # Get number of unique dies
    max_abs_die_coord = int(np.max(np.concatenate([np.abs(df_measurements["die_x"].unique()),
                                                   np.abs(df_measurements["die_y"].unique())])))

    deviations_str = {}

    wafer_name_unique = df_measurements["wafer_name"].unique()
    if len(wafer_name_unique) != 1:
        raise ValueError("Incoming dataframe contains multiple unique wafer_name")
    else:
        wafer_name = wafer_name_unique[0]

    for die_x in range(-max_abs_die_coord, max_abs_die_coord + 1):
        for die_y in range(-max_abs_die_coord, max_abs_die_coord + 1):
            # Load data
            df_panel = df_plot[(df_plot["die_x"] == die_x) & (df_plot["die_y"] == die_y)]
            die_tuple = (die_x, die_y)

            # Initialize deviations str list
            deviations_str[die_tuple] = []

            if str(die_tuple) in dies_to_process:
                for _, row in df_panel.iterrows():
                    cell_name = row["cell_name"]
                    device_resistance = row["resistance_Ohm"]
                    device_r_squared = row["resistance_fit_r_squared"]
                    device_mid = row["measurement_id"]
                    device_resistance_str = EngFormatter("Ω", places=1).format_data(device_resistance)

                    tolerance_min, tolerance_max = row["tolerance_range_resistance"]
                    tolerance_min_str = EngFormatter("Ω", places=1).format_data(tolerance_min)
                    tolerance_max_str = EngFormatter("Ω", places=1).format_data(tolerance_max)

                    if device_r_squared < R_SQUARED_MIN_SDGE6:
                        deviation_str = (
                            f"Die {die_tuple}, device {cell_name} fails (Measurement #{device_mid}); "
                            f"R-squared {device_r_squared:.4f} not above {R_SQUARED_MIN_SDGE6}"
                        )
                        deviations_str[die_tuple].append(deviation_str)

                    elif not (tolerance_min <= device_resistance <= tolerance_max):
                        deviation_str = (
                            f"Die {die_tuple}, device {cell_name} fails (Measurement #{device_mid}); "
                            f"Resistance {device_resistance_str} not in range {tolerance_min_str} - {tolerance_max_str}"
                        )
                        deviations_str[die_tuple].append(deviation_str)

                num_fails = len(deviations_str[die_tuple])
                num_total = len(df_panel)
                num_good = num_total - num_fails
                yield_is_good_fraction = num_good / num_total
                panel_color = red_to_green(yield_is_good_fraction)

                ax.text(die_x, die_y, f"({die_x}, {die_y})\n{num_good}/{num_total}", color="black", ha="center", va="center")
                ax.add_patch(
                    plt.Rectangle((die_x - 0.5, die_y - 0.5), 1, 1, fill=True, facecolor=panel_color, edgecolor="black", linewidth=0.5)
                )

    # Further formatting
    fig.text(
        0,
        0.925,
        f"  Yield SDGe6 (Al connectivity)  \n  {wafer_name}  ",
        fontsize=12,
        bbox=dict(facecolor="white", edgecolor="none"),
        ha="center",
        va="top",
        transform=transforms.blended_transform_factory(ax.transData, fig.transFigure),
    )
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_xlim(-max_abs_die_coord - 1, max_abs_die_coord + 1)
    ax.set_ylim(-max_abs_die_coord - 1, max_abs_die_coord + 1)
    ax.axis("off")

    circle = plt.Circle((0, 0), max_abs_die_coord + 1, color="black", fill=False, linewidth=2, clip_on=False, zorder=-99)
    ax.add_patch(circle)

    plt.close(fig)

    return fig, deviations_str


def generate_sdge3_resistance_summary(df_sdge3, width_nm):
    if len(df_sdge3["wafer_name"].unique()) == 1:
        wafer_name = df_sdge3["wafer_name"].iloc[0]
    else:
        raise ValueError("Expected DataFrame with a single unique wafer")

    df = df_sdge3[df_sdge3["current_carry_width_nm"] == width_nm]

    fig, axs = plt.subplots(squeeze=False, tight_layout=True)
    axsf = axs.flatten()
    for ax in axsf:
        ax.grid(linestyle="--")
        ax.set_axisbelow(True)
    fig.patch.set_linewidth(1)
    fig.patch.set_edgecolor("black")
    # axsf[0].xaxis.set_major_formatter(EngFormatter('A'))

    # Define groups
    outer_group = "die_radius"
    inner_group = "length_sq"
    color_group = "yield_status"

    # Create combined group key and x positions
    df_copy = df.loc[:, :].copy()
    df_copy.loc[:, "group"] = list(zip(df_copy[outer_group], df_copy[inner_group]))
    group_order = pd.Series(df_copy["group"].unique()).sort_values().reset_index(drop=True)
    group_to_x = {grp: i for i, grp in enumerate(group_order)}
    df_copy.loc[:, "x"] = df_copy["group"].map(group_to_x)

    # Plot points
    color_map = {"Good": "#49B147", "Connected but non-linear": "#FB8E2E", "Open / Immeasurably large R": "#D24848"}

    for label, sub in df_copy.groupby(color_group):
        axsf[0].plot(
            sub["x"],
            sub["resistance_Ohm"],
            label=label,
            c=color_map[label],
            marker="o",
            linestyle="None",
            markersize=6,
            markeredgecolor="k",
            markeredgewidth=0.3,
        )

    # axsf[0].plot(df['x'], df['resistance_Ohm'], marker='o', linestyle='None', markersize=5, markeredgecolor='k', markeredgewidth=0.25)

    # Set inner tick labels
    inner_labels = [f"{i:.1f}" for (_, i) in group_order]
    axsf[0].set_xticks(range(len(group_order)))
    axsf[0].set_xticklabels(inner_labels, rotation=0)
    axsf[0].tick_params(axis="x", length=4)

    # Add outer group labels
    current_outer = None
    start_idx = 0
    for i, (outer_val, inner_val) in enumerate(group_order):
        if outer_val != current_outer:
            if current_outer is not None:
                mid = (start_idx + i - 1) / 2
                axsf[0].text(mid, -0.15, f"{current_outer:.1f}", ha="center", va="top", transform=axsf[0].get_xaxis_transform())
            current_outer = outer_val
            start_idx = i
    mid = (start_idx + len(group_order) - 1) / 2
    axsf[0].text(mid, -0.15, f"{current_outer:.1f}", ha="center", va="top", transform=ax.get_xaxis_transform())

    # Add dividers between outer groups
    divider_locs = [i - 0.5 for i in range(1, len(group_order)) if group_order[i][0] != group_order[i - 1][0]]
    for x in divider_locs:
        axsf[0].axvline(x=x, color="gray", linewidth=1)
        axsf[0].plot([x], [0], marker="|", markersize=12, color="black", transform=ax.get_xaxis_transform(), clip_on=False)

    axsf[0].set_xticklabels(ax.get_xticklabels(), rotation=90)
    [label.set_fontsize("small") for label in ax.get_xticklabels()]

    # axsf[0].set_title
    axsf[0].set_yscale("log")
    axsf[0].set_ylim(0.1, 1000e12)
    axsf[0].yaxis.set_major_formatter(EngFormatter("Ω"))
    axsf[0].set_ylabel("Resistance")
    axsf[0].set_xlabel("length_sq grouped by die_radius", labelpad=25)
    axsf[0].set_title(f"Wafer {wafer_name}\nDevice group SDGe3: {width_nm:.0f} nm wide devices")

    legend = axsf[0].legend(loc="upper right")
    legend.get_frame().set_alpha(0.7)

    plt.close(fig)
    return fig


def generate_sdge3_center_die_yield_table(df_sdge3_all):
    df_sdge3_all_center_dies = df_sdge3_all[(df_sdge3_all["die_x"] == 0) & (df_sdge3_all["die_y"] == 0)]
    pivot = (
        df_sdge3_all_center_dies.assign(match=(df_sdge3_all_center_dies["yield_status"] == "Good").astype(int))
        .groupby(["current_carry_width_nm", "wafer_name"])["match"]
        .mean()
        .unstack(fill_value=0)
        * 100
    )
    pivot.index = pivot.index.map(lambda x: f"{x:.1f}")
    styled = pivot.style.format("{:.0f}%").background_gradient(cmap="RdYlGn", vmin=0, vmax=100)
    return styled


def generate_sdge5s_resistance_summary(df_sdge5s, via_unit_dim):
    # Determine properties of incoming DataFrame
    wafer_name = lookup_enforce_unique(df_sdge5s, "wafer_name")
    mask_id = lookup_enforce_unique(df_sdge5s, "mask_id")

    # With current logic, should need to filter by device group below, and the filter is mask-dependent
    if mask_id == MASK_ID_TNG1:
        df = df_sdge5s[(df_sdge5s["via_not_res"] == "true") & (df_sdge5s["rows"] == via_unit_dim)]  # noqa
    elif mask_id == MASK_ID_TNG2:
        df = df_sdge5s[(df_sdge5s["device_group_name"] == "SDGe5s") & (df_sdge5s["rows"] == via_unit_dim)]

    fig, axs = plt.subplots(squeeze=False, tight_layout=True)
    axsf = axs.flatten()
    for ax in axsf:
        ax.grid(linestyle="--")
        ax.set_axisbelow(True)
    fig.patch.set_linewidth(1)
    fig.patch.set_edgecolor("black")
    # axsf[0].xaxis.set_major_formatter(EngFormatter('A'))

    # Define groups
    outer_group = "die_radius"
    inner_group = "via_unit_series_count"
    color_group = "yield_status"

    # Create combined group key and x positions
    df_copy = df.loc[:, :].copy()
    df_copy.loc[:, "group"] = list(zip(df_copy[outer_group], df_copy[inner_group]))
    group_order = pd.Series(df_copy["group"].unique()).sort_values().reset_index(drop=True)
    group_to_x = {grp: i for i, grp in enumerate(group_order)}
    df_copy.loc[:, "x"] = df_copy["group"].map(group_to_x)

    # Plot points
    color_map = {"Good": "#49B147", "Connected but non-linear": "#FB8E2E", "Open / Immeasurably large R": "#D24848"}

    for label, sub in df_copy.groupby(color_group):
        axsf[0].plot(
            sub["x"],
            sub["resistance_per_via_Ohm"],
            label=label,
            c=color_map[label],
            marker="o",
            linestyle="None",
            markersize=6,
            markeredgecolor="k",
            markeredgewidth=0.3,
        )

    # axsf[0].plot(df['x'], df['resistance_Ohm'], marker='o', linestyle='None', markersize=5, markeredgecolor='k', markeredgewidth=0.25)

    # Set inner tick labels
    inner_labels = [f"{i:.0f}" for (_, i) in group_order]
    axsf[0].set_xticks(range(len(group_order)))
    axsf[0].set_xticklabels(inner_labels, rotation=0)
    axsf[0].tick_params(axis="x", length=4)

    # Add outer group labels
    current_outer = None
    start_idx = 0
    for i, (outer_val, inner_val) in enumerate(group_order):
        if outer_val != current_outer:
            if current_outer is not None:
                mid = (start_idx + i - 1) / 2
                axsf[0].text(mid, -0.125, f"{current_outer:.1f}", ha="center", va="top", transform=axsf[0].get_xaxis_transform())
            current_outer = outer_val
            start_idx = i
    mid = (start_idx + len(group_order) - 1) / 2
    axsf[0].text(mid, -0.125, f"{current_outer:.1f}", ha="center", va="top", transform=ax.get_xaxis_transform())

    # Add dividers between outer groups
    divider_locs = [i - 0.5 for i in range(1, len(group_order)) if group_order[i][0] != group_order[i - 1][0]]
    for x in divider_locs:
        axsf[0].axvline(x=x, color="gray", linewidth=1)
        axsf[0].plot([x], [0], marker="|", markersize=12, color="black", transform=ax.get_xaxis_transform(), clip_on=False)

    axsf[0].set_xticklabels(ax.get_xticklabels(), rotation=90)
    [label.set_fontsize("small") for label in ax.get_xticklabels()]

    axsf[0].set_yscale("log")
    axsf[0].set_ylim(0.1, 1000e12)
    axsf[0].yaxis.set_major_formatter(EngFormatter("Ω"))
    axsf[0].set_ylabel("Resistance per via")
    axsf[0].set_xlabel("via_unit_series_count grouped by die_radius", labelpad=25)
    axsf[0].set_title(f"Wafer {wafer_name}\nDevice group SDGe5s: {via_unit_dim}x{via_unit_dim} via units")

    legend = axsf[0].legend(loc="upper right")
    legend.get_frame().set_alpha(0.7)

    plt.close(fig)
    return fig


def generate_sdge5c_resistance_summary(df_sdge5c):
    # Determine properties of incoming DataFrame
    wafer_name = lookup_enforce_unique(df_sdge5c, "wafer_name")
    mask_id = lookup_enforce_unique(df_sdge5c, "mask_id")

    # With current logic, should need to filter by device group below, and the filter is mask-dependent
    if mask_id == MASK_ID_TNG1:
        df = df_sdge5c[df_sdge5c["via_not_res"] == "false"]  # noqa
    elif mask_id == MASK_ID_TNG2:
        df = df_sdge5c[df_sdge5c["device_group_name"] == "SDGe5c"]

    fig, axs = plt.subplots(squeeze=False, tight_layout=True)
    axsf = axs.flatten()
    for ax in axsf:
        ax.grid(linestyle="--")
        ax.set_axisbelow(True)
    fig.patch.set_linewidth(1)
    fig.patch.set_edgecolor("black")

    # Define groups
    outer_group = "die_radius"
    inner_group = "cr_count"
    color_group = "yield_status"

    # Create combined group key and x positions
    df_copy = df.loc[:, :].copy()
    df_copy.loc[:, "group"] = list(zip(df_copy[outer_group], df_copy[inner_group]))
    group_order = pd.Series(df_copy["group"].unique()).sort_values().reset_index(drop=True)
    group_to_x = {grp: i for i, grp in enumerate(group_order)}
    df_copy.loc[:, "x"] = df_copy["group"].map(group_to_x)

    # Plot points
    color_map = {"Good": "#49B147", "Connected but non-linear": "#FB8E2E", "Open / Immeasurably large R": "#D24848"}

    for label, sub in df_copy.groupby(color_group):
        axsf[0].plot(
            sub["x"],
            sub["resistance_per_cr_Ohm"],
            label=label,
            c=color_map[label],
            marker="o",
            linestyle="None",
            markersize=6,
            markeredgecolor="k",
            markeredgewidth=0.3,
        )

    # Set inner tick labels
    inner_labels = [f"{i:.0f}" for (_, i) in group_order]
    axsf[0].set_xticks(range(len(group_order)))
    axsf[0].set_xticklabels(inner_labels, rotation=0)
    axsf[0].tick_params(axis="x", length=4)

    # Add outer group labels
    current_outer = None
    start_idx = 0
    for i, (outer_val, inner_val) in enumerate(group_order):
        if outer_val != current_outer:
            if current_outer is not None:
                mid = (start_idx + i - 1) / 2
                axsf[0].text(mid, -0.150, f"{current_outer:.1f}", ha="center", va="top", transform=axsf[0].get_xaxis_transform())
            current_outer = outer_val
            start_idx = i
    mid = (start_idx + len(group_order) - 1) / 2
    axsf[0].text(mid, -0.150, f"{current_outer:.1f}", ha="center", va="top", transform=ax.get_xaxis_transform())

    # Add dividers between outer groups
    divider_locs = [i - 0.5 for i in range(1, len(group_order)) if group_order[i][0] != group_order[i - 1][0]]
    for x in divider_locs:
        axsf[0].axvline(x=x, color="gray", linewidth=1)
        axsf[0].plot([x], [0], marker="|", markersize=12, color="black", transform=ax.get_xaxis_transform(), clip_on=False)

    axsf[0].set_xticklabels(ax.get_xticklabels(), rotation=90)
    [label.set_fontsize("small") for label in ax.get_xticklabels()]

    axsf[0].set_yscale("log")
    axsf[0].set_ylim(0.1, 1000e12)
    axsf[0].yaxis.set_major_formatter(EngFormatter("Ω"))
    axsf[0].set_ylabel("Resistance per CR")
    axsf[0].set_xlabel("cr_count grouped by die_radius", labelpad=25)
    axsf[0].set_title(f"Wafer {wafer_name}\nDevice group SDGe5c (Resistor chain)")

    legend = axsf[0].legend(loc="upper right")
    legend.get_frame().set_alpha(0.7)

    plt.close(fig)
    return fig


def generate_dg11_h1_resistance_summary(df_dg11):
    # Determine properties of incoming DataFrame
    wafer_name = lookup_enforce_unique(df_dg11, "wafer_name")
    mask_id = lookup_enforce_unique(df_dg11, "mask_id")

    # For both TNG1 and TNG2, all DG11 devices currently in test plan have 20k square long meanders
    number_of_squares = 20e3

    # With current logic, should need to filter by device group below, and the filter is mask-dependent
    if mask_id == MASK_ID_TNG1:
        df = df_dg11[df_dg11["N_resistors"] == "1.0"]  # noqa
    elif mask_id == MASK_ID_TNG2:
        df = df_dg11[df_dg11["device_group_name"] == "DG11_h1"]

    fig, axs = plt.subplots(squeeze=False, tight_layout=True)
    axsf = axs.flatten()
    for ax in axsf:
        ax.grid(linestyle="--")
        ax.set_axisbelow(True)
    fig.patch.set_linewidth(1)
    fig.patch.set_edgecolor("black")

    # Define groups
    outer_group = "die_radius"
    inner_group = "die_radius"
    color_group = "yield_status"

    # Create combined group key and x positions
    df_copy = df.loc[:, :].copy()
    df_copy.loc[:, "group"] = list(zip(df_copy[outer_group], df_copy[inner_group]))
    group_order = pd.Series(df_copy["group"].unique()).sort_values().reset_index(drop=True)
    group_to_x = {grp: i for i, grp in enumerate(group_order)}
    df_copy.loc[:, "x"] = df_copy["group"].map(group_to_x)

    # Plot points
    color_map = {"Good": "#49B147", "Connected but non-linear": "#FB8E2E", "Open / Immeasurably large R": "#D24848"}

    for label, sub in df_copy.groupby(color_group):
        axsf[0].plot(
            sub["x"],
            sub["resistance_Ohm"] / number_of_squares,
            label=label,
            c=color_map[label],
            marker="o",
            linestyle="None",
            markersize=6,
            markeredgecolor="k",
            markeredgewidth=0.3,
        )

    # Set inner tick labels
    inner_labels = [f"{i:.1f}" for (_, i) in group_order]
    axsf[0].set_xticks(range(len(group_order)))
    axsf[0].set_xticklabels(inner_labels, rotation=0)
    axsf[0].tick_params(axis="x", length=4)

    # Add dividers between outer groups
    divider_locs = [i - 0.5 for i in range(1, len(group_order)) if group_order[i][0] != group_order[i - 1][0]]
    for x in divider_locs:
        axsf[0].axvline(x=x, color="gray", linewidth=1)
        axsf[0].plot([x], [0], marker="|", markersize=12, color="black", transform=ax.get_xaxis_transform(), clip_on=False)

    # [label.set_fontsize('s/mall') for label in ax.get_xticklabels()]

    # axsf[0].set_title
    axsf[0].set_yscale("log")
    axsf[0].set_ylim(0.1, 1000e12)
    axsf[0].yaxis.set_major_formatter(EngFormatter("Ω"))
    axsf[0].set_ylabel("Resistance per meander square")
    axsf[0].set_xlabel("die_radius")
    axsf[0].set_title(f"Wafer {wafer_name}\nDevice group DG11_h1: Single compact resistors")

    legend = axsf[0].legend(loc="upper right")
    legend.get_frame().set_alpha(0.7)

    plt.close(fig)
    return fig


def generate_dg11_h2_resistance_summary(df_dg11):
    # Determine properties of incoming DataFrame
    wafer_name = lookup_enforce_unique(df_dg11, "wafer_name")
    mask_id = lookup_enforce_unique(df_dg11, "mask_id")

    # For both TNG1 and TNG2, all DG11 devices currently in test plan have 20k square long meanders
    number_of_squares = 20e3

    # With current logic, should need to filter by device group below, and the filter is mask-dependent
    if mask_id == MASK_ID_TNG1:
        df = df_dg11[df_dg11["N_resistors"] == "0.25"]  # noqa
    elif mask_id == MASK_ID_TNG2:
        df = df_dg11[df_dg11["device_group_name"] == "DG11_h2"]

    fig, axs = plt.subplots(squeeze=False, tight_layout=True)
    axsf = axs.flatten()
    for ax in axsf:
        ax.grid(linestyle="--")
        ax.set_axisbelow(True)
    fig.patch.set_linewidth(1)
    fig.patch.set_edgecolor("black")

    # Define groups
    outer_group = "die_radius"
    inner_group = "max_inductor_width_nm"
    color_group = "yield_status"

    # Create combined group key and x positions
    df_copy = df.loc[:, :].copy()
    df_copy.loc[:, "group"] = list(zip(df_copy[outer_group], df_copy[inner_group]))
    group_order = pd.Series(df_copy["group"].unique()).sort_values().reset_index(drop=True)
    group_to_x = {grp: i for i, grp in enumerate(group_order)}
    df_copy.loc[:, "x"] = df_copy["group"].map(group_to_x)

    # Plot points
    color_map = {
        "Open / Immeasurably large R": "#D24848",
        "Connected but non-linear": "#FB8E2E",
        "Good": "#49B147",
    }

    for label, sub in df_copy.groupby(color_group):
        axsf[0].plot(
            sub["x"],
            sub["resistance_Ohm"] / number_of_squares,
            label=label,
            c=color_map[label],
            marker="o",
            linestyle="None",
            markersize=6,
            markeredgecolor="k",
            markeredgewidth=0.3,
        )

    # Set inner tick labels
    inner_labels = [f"{1e-3 * i:.0f}k" for (_, i) in group_order]
    axsf[0].set_xticks(range(len(group_order)))
    axsf[0].set_xticklabels(inner_labels, rotation=0)
    axsf[0].tick_params(axis="x", length=4)

    # Add outer group labels
    current_outer = None
    start_idx = 0
    for i, (outer_val, inner_val) in enumerate(group_order):
        if outer_val != current_outer:
            if current_outer is not None:
                mid = (start_idx + i - 1) / 2
                axsf[0].text(mid, -0.120, f"{current_outer:.1f}", ha="center", va="top", transform=axsf[0].get_xaxis_transform())
            current_outer = outer_val
            start_idx = i
    mid = (start_idx + len(group_order) - 1) / 2
    axsf[0].text(mid, -0.120, f"{current_outer:.1f}", ha="center", va="top", transform=ax.get_xaxis_transform())

    # Add dividers between outer groups
    divider_locs = [i - 0.5 for i in range(1, len(group_order)) if group_order[i][0] != group_order[i - 1][0]]
    for x in divider_locs:
        axsf[0].axvline(x=x, color="gray", linewidth=1)
        axsf[0].plot([x], [0], marker="|", markersize=12, color="black", transform=ax.get_xaxis_transform(), clip_on=False)

    axsf[0].set_xticklabels(ax.get_xticklabels(), rotation=90)
    [label.set_fontsize("small") for label in ax.get_xticklabels()]

    axsf[0].set_yscale("log")
    axsf[0].set_ylim(0.1, 1000e12)
    axsf[0].yaxis.set_major_formatter(EngFormatter("Ω"))
    axsf[0].set_ylabel("Resistance per meander square")
    axsf[0].set_xlabel("max_inductor_width_nm grouped by die_radius", labelpad=25)
    axsf[0].set_title(f"Wafer {wafer_name}\nDevice group DG11_h2: Parallel Compact resistors")
    # axsf[0].xaxis.set_major_formatter(EngFormatter(''))

    legend = axsf[0].legend(loc="upper right")
    legend.get_frame().set_alpha(0.7)

    plt.close(fig)
    return fig


def mean_yield_below_200nm_pct(wafer_id, report_state):
    # Load variables
    df_sdge3_all_center_dies = report_state["df_sdge3_all_center_dies"]

    df_group = df_sdge3_all_center_dies[
        (df_sdge3_all_center_dies["wafer_id"] == wafer_id) & (df_sdge3_all_center_dies["current_carry_width_nm"] < 200)
    ]
    df_group_yield = df_group[df_group["yield_status"] == "Good"]
    return 100 * (len(df_group_yield) / len(df_group))


def mean_yield_above_and_at_200nm_pct(wafer_id, report_state):
    # Load variables
    df_sdge3_all_center_dies = report_state["df_sdge3_all_center_dies"]

    df_group = df_sdge3_all_center_dies[
        (df_sdge3_all_center_dies["wafer_id"] == wafer_id) & (df_sdge3_all_center_dies["current_carry_width_nm"] >= 200)
    ]
    df_group_yield = df_group[df_group["yield_status"] == "Good"]
    return 100 * (len(df_group_yield) / len(df_group))


def proceed_to_dicing(row):
    MIN_YIELD_BELOW_200_NM = 30
    MIN_YIELD_ABOVE_OR_EQUAL_200_NM = 70
    if (row["Yield <200 nm"] > MIN_YIELD_BELOW_200_NM) and (row["Yield ≥200 nm"] > MIN_YIELD_ABOVE_OR_EQUAL_200_NM):
        return True
    else:
        return False


# ____________________________________________________________________________________________________________________ #
# __________ Main report-generating function   _______________________________________________________________________ #
# ____________________________________________________________________________________________________________________ #


def generate_report(wafer_ids: list[int], local_output_path: Optional[str] = None):

    # ________________________________________________________________________________________________________________ #
    # __________ Start of Data analysis   ____________________________________________________________________________ #
    # ________________________________________________________________________________________________________________ #

    # Initialize report state
    report_state = {}
    html_content = []  # To be populated with lines of HTML
    wafer_ids_by_mask_id_dict = get_wafer_ids_by_mask_id_dict([MASK_ID_TNG1, MASK_ID_TNG2])

    # Update API URL if local output is specified
    if local_output_path:
        current_app.config['API_URL'] = 'https://maskhub.psiquantum.com/api/v2'

    # Get dict of wafer names and test plan dfs
    wafer_names_dict = get_wafer_names_dict(wafer_ids)

    # Construct dictionary with wafer IDs
    report_state["wafers"] = {}
    for wafer_id in wafer_ids:
        # wafer = models.Wafer.query.get(wafer_id)
        report_state["wafers"][wafer_id] = {
            "id": wafer_id,
            "name": wafer_names_dict[wafer_id],
        }

    # Download all data
    all_dataset_ids = sum(list(DATASET_IDS.values()), [])
    measurements_all, measurements_with_analyses = _download_all_data(all_dataset_ids, wafer_ids)

    # __________ Device group SDGe6   ________________________________________________________________________________ #

    # Produce Al connectivity wafer maps
    for wafer_id, wafer in report_state["wafers"].items():
        df_sdge6 = measurements_with_analyses[
            (measurements_with_analyses['wafer_id'] == wafer_id) &
            (measurements_with_analyses['dataset_id'].isin(DATASET_IDS["AL_CONN"]))
        ]
        wafer["AL_CONN"] = {}
        wafer["AL_CONN"]["fig_wafer_map"], wafer["AL_CONN"]["deviations_str"] = make_sdge6_connectivity_visual(df_sdge6)

    # __________ Device group SDGe3   ________________________________________________________________________________ #

    # Produce SDGe3 center die yield table
    df_sdge3_all = measurements_with_analyses[
        (measurements_with_analyses['wafer_id'].isin(wafer_ids)) &
        (measurements_with_analyses['dataset_id'].isin(DATASET_IDS["WIRES_RSQ"]))
    ]
    df_sdge3_all_center_dies = df_sdge3_all[(df_sdge3_all["die_x"] == 0) & (df_sdge3_all["die_y"] == 0)]
    report_state["sdge3_center_die_yield_table"] = generate_sdge3_center_die_yield_table(df_sdge3_all)
    report_state["df_sdge3_all_center_dies"] = df_sdge3_all_center_dies

    # Produce SDGe3 yield wafer maps
    for wafer_id, wafer in report_state["wafers"].items():
        if wafer_id in wafer_ids_by_mask_id_dict[MASK_ID_TNG1]:
            widths_to_process = SDGE3_WIDTHS_TNG1
        else:
            # Assume in TNG2 if not in TNG1. TODO: Handle more carefully
            widths_to_process = SDGE3_WIDTHS_TNG2

        df_sdge3 = measurements_with_analyses[
            (measurements_with_analyses['wafer_id'] == wafer_id) &
            (measurements_with_analyses['dataset_id'].isin(DATASET_IDS["WIRES_RSQ"]))
        ]

        wafer["WIRES_RSQ"] = {}
        wafer["WIRES_RSQ"]["wafer_map_yield"] = {}
        wafer["WIRES_RSQ"]["fig_resistance_summary"] = {}
        for width_nm in widths_to_process:
            wafer["WIRES_RSQ"]["fig_yield_wafer_map"] = generate_device_group_yield_wafer_map(df_sdge3, "SDGe3 Yield")
            wafer["WIRES_RSQ"]["fig_resistance_summary"][width_nm] = generate_sdge3_resistance_summary(df_sdge3,
                                                                                                       width_nm)

    # Sheet resistance wafer maps
    # Meta aspect: Get overall min and max Rsq, make color bar
    df_analysis_all = get_r_sq_da2_analyses_for_wafer(list(report_state["wafers"].keys()))
    df_analysis_all_good_reference = df_analysis_all.query(
        f"(dataset_id == {DATASET_IDS['WIRES_RSQ'][0]} and width_ref_um >= {MIN_REF_WIDTH_FOR_R_SQ_UM['TNG1']})"
        f" or (dataset_id == {DATASET_IDS['WIRES_RSQ'][1]} and width_ref_um >= {MIN_REF_WIDTH_FOR_R_SQ_UM['TNG2']})"
    )
    r_scale_min = df_analysis_all_good_reference['r_sq_Ohm'].min()
    r_scale_max = df_analysis_all_good_reference['r_sq_Ohm'].max()
    report_state['r_sq_cbar'] = create_vertical_colorbar(r_scale_min, r_scale_max)

    # Generate individual wafer maps
    for wafer_id, wafer in report_state["wafers"].items():
        df_analysis = get_r_sq_da2_analyses_for_wafer([wafer_id])
        wafer["WIRES_RSQ"]["fig_rsq_map"] = generate_r_sq_wafer_map(df_analysis,
                                                                    'Sheet resistance R_sq (RT)',
                                                                    r_scale_min,
                                                                    r_scale_max)

    # __________ Device group SDGe5 (SDGe5s, SDGe5c)   _______________________________________________________________ #

    for wafer_id, wafer in report_state["wafers"].items():
        df_sdge5sc = measurements_with_analyses[
            (measurements_with_analyses['wafer_id'] == wafer_id) &
            (measurements_with_analyses['dataset_id'].isin(DATASET_IDS["YIELD_STRUCTURES"]))
        ]
        mask_id = lookup_enforce_unique(df_sdge5sc, "mask_id")

        wafer["YIELD_STRUCTURES"] = {}
        wafer["YIELD_STRUCTURES"]["fig_yield_wafer_map"] = generate_device_group_yield_wafer_map(df_sdge5sc, "SDGe5s, SDGe5c Yield")
        wafer["YIELD_STRUCTURES"]["fig_via_snakes_resistance_summary_1x1"] = generate_sdge5s_resistance_summary(df_sdge5sc, 1)
        wafer["YIELD_STRUCTURES"]["fig_resistor_chains_resistance_summary"] = generate_sdge5c_resistance_summary(df_sdge5sc)

        # Only measure 3x3 vias for TNG2
        if mask_id == MASK_ID_TNG2:
            wafer["YIELD_STRUCTURES"]["fig_via_snakes_resistance_summary_3x3"] = generate_sdge5s_resistance_summary(df_sdge5sc, 3)

    # __________ Device group DG11 (DG11_h1, DG11_h2)   ______________________________________________________________ #

    for wafer_id, wafer in report_state["wafers"].items():
        df_dg11 = measurements_with_analyses[
            (measurements_with_analyses['wafer_id'] == wafer_id) &
            (measurements_with_analyses['dataset_id'].isin(DATASET_IDS["COMPACT_RESISTORS"]))
        ]
        wafer["COMPACT_RESISTORS"] = {}
        wafer["COMPACT_RESISTORS"]["fig_yield_wafer_map"] = generate_device_group_yield_wafer_map(df_dg11, "DG11_h1, DG11_h2 Yield")
        wafer["COMPACT_RESISTORS"]["fig_single_crs_resistance_summary"] = generate_dg11_h1_resistance_summary(df_dg11)
        wafer["COMPACT_RESISTORS"]["fig_parallel_crs_resistance_summary"] = generate_dg11_h2_resistance_summary(df_dg11)

    # __________ Meta processing   ___________________________________________________________________________________ #

    # Generate dicing table
    report_state["df_dicing"] = pd.DataFrame(
        {
            "Wafer/Die": [f"{report_state['wafers'][wafer_id]['name']} (0, 0)" for wafer_id in wafer_ids],
            "Yield <200 nm": [mean_yield_below_200nm_pct(wafer_id, report_state) for wafer_id in wafer_ids],
            "Yield ≥200 nm": [mean_yield_above_and_at_200nm_pct(wafer_id, report_state) for wafer_id in wafer_ids],
            # 'Proceed to dicing': [proceed_to_dicing(wafer_id) for wafer_id in wafer_ids],
        }
    )
    report_state["df_dicing"]["Proceed to dicing"] = report_state["df_dicing"].apply(proceed_to_dicing, axis=1)

    # Generate wafer measurement/analysis availability table
    report_state["df_wafers"] = generate_wafer_data_availability_summary_table(
        measurements_all,
        measurements_with_analyses,
        wafer_ids,
        wafer_names_dict,
        wafer_ids_by_mask_id_dict
    )

    report_state["df_wafers_readable"] = report_state["df_wafers"][
        ["wafer_name", "mask_name", "msg_subdie", "num_dies", "msg_measurement", "msg_analysis"]
    ]

    report_state["df_wafers_readable"] = report_state["df_wafers_readable"].rename(
        columns={
            "wafer_name": "Wafer",
            "mask_name": "Mask",
            "msg_subdie": "Subdie(s) used",
            "num_dies": "Number of dies in RT datasets",
            "msg_measurement": "Measurement availability",
            "msg_analysis": "Analysis availability",
        }
    )

    # ________________________________________________________________________________________________________________ #
    # __________ Start of Report HTML   ______________________________________________________________________________ #
    # ________________________________________________________________________________________________________________ #

    html_content.append(f"MaskHub v{configs.VERSION}")

    html_content.append("<h1>Report: TNG RT Screening</h1>")

    html_content.append("Contents")

    html_content.append(
        '''<ul>
        <li><a href="#introduction">Introduction</a></li>
        <li><a href="#sdge6">Al Connectivity (SDGe6)</a></li>
        <li><a href="#sdge3">Contacts, Rsq, W_el (SDGe3)</a></li>
            <ul>
            <li><a href="#sdge3_rsq">Sheet resistance wafer maps</a></li>
            </ul>
        <li><a href="#sdge5">Yield structures (SDGe5s, SDGe5c)</a></li>
        <li><a href="#dg11">Compact resistors (CRs; DG11_h1, DG11_h2)</a></li>
        </ul>'''
    )

    # __________ Introduction   ______________________________________________________________________________________ #

    html_content.append('''<h1 id="introduction">Introduction</h1>''')

    # Wafer measurement/analysis availability overview
    html_content.append(f"TNG RT screening report generated for the following {len(wafer_ids)} wafers:")
    html_content.append(report_state["df_wafers_readable"].to_html())

    # Wafer measurement/analysis availability overview
    sdge6_yield_def_str_list = []
    for length_sq, r_interval in SDGE6_TOLERANCE_RANGES_RESISTANCE_BY_LENGTH_SQ_OHM.items():
        sdge6_yield_def_str_list.append(f"{length_sq} squares long device: {r_interval[0]:.0f}-{r_interval[1]:.0f} Ω")
    sdge6_yield_def_str_combined = ", ".join(sdge6_yield_def_str_list)
    i_floor_A_str = EngFormatter("A", places=1).format_data(I_FLOOR_A)
    html_content.append("<h2>Definitions of yield</h2>")
    html_content.append("In this report, yield is defined as follows.<ul>")
    html_content.append(f"""<li><b>For Al shorts (SDGe6):</b> Device classified as good yield if falling within
                        specific resistance intervals, based on historic data. The intervals used are
                        {sdge6_yield_def_str_combined}. Furthermore, the IV curve has to be linear, which is defined
                        as R^2 of fit is >{R_SQUARED_MIN:.4f}.
                        </li>""")
    html_content.append(f"""<li><b>For all other device groups:</b> Device classified as good yield if measured current
                        range is above noise floor (currently set at {i_floor_A_str}) as well as data is linear
                        (R^2 of fit >{R_SQUARED_MIN:.4f}).</li></ul>""")

    # __________ Al Connectivity   ___________________________________________________________________________________ #

    html_content.append('''<h1 id="sdge6">Al connectivity (SDGe6)</h1>''')
    html_content.append("Using threshold-based criteria.")

    # Display wafer maps
    images_html = "\n".join(
        [f"""<img src="{fig_to_uri(report_state["wafers"][x]["AL_CONN"]["fig_wafer_map"])}" style="max-width: 49%;">""" for x in wafer_ids]
    )
    html = f"""
    <div style="display: flex; gap: 10px;">
      {images_html}
    </div>
    """
    html_content.append(html)

    # Bulletize deviation strings
    all_finite_deviations_str = []
    for wafer_id in report_state["wafers"].keys():
        for die in report_state["wafers"][wafer_id]["AL_CONN"]["deviations_str"].keys():
            all_finite_deviations_str = all_finite_deviations_str + report_state["wafers"][wafer_id]["AL_CONN"]["deviations_str"][die]

    # Prepare HTML bullet list
    html_list = "Failure items:<ul>" + "".join(f"<li>{x}</li>" for x in all_finite_deviations_str) + "</ul>"

    html_content.append(html_list)

    # __________ Contacts, Rsq, W_el   _______________________________________________________________________________ #

    html_content.append('''<h1 id="sdge3">Contacts, Rsq, W_el (SDGe3)</h1>''')
    html_content.append("<h2>Yield Wafer map</h2>")
    # Display images
    images_html = "\n".join([(
        f"""<img src="{fig_to_uri(report_state["wafers"][x]["WIRES_RSQ"]["fig_yield_wafer_map"])}" """
        """style="max-width: 49%;">""")
        for x in wafer_ids
    ])
    html = f"""
    <div style="display: flex; gap: 10px;">
    {images_html}
    </div>
    """
    html_content.append(html)
    html_content.append("<h2>Center die yield summary</h2>")
    html_content.append("""Table below indicates percentage of yielding devices for the center die of each wafer.
                        Note, the order of columns below may not match the order of the other plots. Please check
                        column names. This ordering will be fixed.
                        Also note, if the input wafer IDs include a mix of TNG1 and TNG2 wafers, widths >750 nm on TNG2
                        will show up as 0% yield, but this is because those widths (1000 nm, 2000 nm, 5000 nm) are not
                        present in the TNG2 mask. Will replace with N/A.""")
    html_content.append(report_state["sdge3_center_die_yield_table"].to_html())
    html_content.append("<h2>Dicing criteria evaluation</h2>")
    html_content.append((
        "The table below shows SDGe3 yields for center dies, as well as whether "
        "these numbers fulfill the criterion for proceeding to dice the wafer."
    ))
    html_content.append("The criterion used is >30% yield below 200 nm width and >70% yield above or equal to 200 nm.")
    html_content.append(report_state["df_dicing"].to_html())

    html_content.append('''<h2 id="sdge3_rsq">Sheet resistance wafer maps</h2>''')

    images_html = "\n".join([
        f"""<img src="{fig_to_uri(report_state["wafers"][x]["WIRES_RSQ"]["fig_rsq_map"])}" style="max-width: 49%;">"""
        for x in wafer_ids
    ] + [
        f"""<img src="{fig_to_uri(report_state['r_sq_cbar'])}" style="max-width: 49%;">"""
    ])
    html = f"""
    <div style="display: flex; gap: 10px;">
    {images_html}
    </div>
    """
    html_content.append(html)
    html_content.append((
        "*R_sq for the wafer is taken as the fit to R(length in squares) for the widest devices "
        "(2.0 μm for TNG1, 0.75 μm for TNG2.) "
        "The <i>No yield</i> label, if present, means these widest devices did not yield for more than one length, "
        "meaning no R_sq is computed."
    ))

    html_content.append("<h2>Individual device resistances by width</h2>")
    for width_nm in SDGE3_WIDTHS_TNG1:
        if width_nm not in SDGE3_WIDTHS_TNG2:
            wafer_ids_reduced = [x for x in wafer_ids if x in wafer_ids_by_mask_id_dict[MASK_ID_TNG1]]
        else:
            wafer_ids_reduced = wafer_ids
        html_content.append(f"<h3>{width_nm:.1f} nm wide devices</h2>")
        # Display images
        images_html = "\n".join([(
            f"""<img src="{fig_to_uri(report_state["wafers"][x]["WIRES_RSQ"]["fig_resistance_summary"][width_nm])}" """
            """style="max-width: 49%;">"""
        )
            for x in wafer_ids_reduced
        ])
        html = f"""
        <div style="display: flex; gap: 10px;">
        {images_html}
        </div>
        """
        html_content.append(html)

    # __________ Yield structures (SDGe5s, SDGe5c)   _________________________________________________________________ #

    html_content.append('''<h1 id="sdge5">Yield structures (SDGe5s, SDGe5c)</h1>''')
    html_content.append("<h2>Yield Wafer map</h2>")

    # Display images
    images_html = "\n".join([(
        f"""<img src="{fig_to_uri(report_state["wafers"][x]["YIELD_STRUCTURES"]["fig_yield_wafer_map"])}" """
        """style="max-width: 49%;">""")
        for x in wafer_ids
    ])
    html = f"""
    <div style="display: flex; gap: 10px;">
    {images_html}
    </div>
    """
    html_content.append(html)
    html_content.append("<h2>Via snakes (SDGe5s)</h1>")
    html_content.append("<h3>1x1 via units</h1>")
    # Display images
    images_html = "\n".join([(
        f"""<img src="{fig_to_uri(report_state["wafers"][x]["YIELD_STRUCTURES"]["fig_via_snakes_resistance_summary_1x1"])}" """
        """style="max-width: 49%;">""")
        for x in wafer_ids
    ])
    html = f"""
    <div style="display: flex; gap: 10px;">
    {images_html}
    </div>
    """
    html_content.append(html)

    html_content.append("<h3>3x3 via units</h1>")

    html_content.append("Note: Via snakes with 3x3 units are only part of the TNG2 test plan.")

    images_html_parts = []
    for wafer_id in wafer_ids:
        if wafer_id in wafer_ids_by_mask_id_dict[MASK_ID_TNG2]:
            wafer_dict = report_state["wafers"][wafer_id]
            uri = fig_to_uri(wafer_dict["YIELD_STRUCTURES"]["fig_via_snakes_resistance_summary_3x3"])
            images_html_parts.append(
                f"""<img src="{uri}" style="max-width: 49%;">"""
            )

    if len(images_html_parts) > 0:
        # Display images
        images_html = "\n".join(images_html_parts)
        html = f"""
        <div style="display: flex; gap: 10px;">
        {images_html}
        </div>
        """
        html_content.append(html)

    html_content.append("<h2>Resistor chains (SDGe5c)</h1>")
    # Display images
    images_html = "\n".join([(
        f"""<img src="{fig_to_uri(report_state["wafers"][x]["YIELD_STRUCTURES"]["fig_resistor_chains_resistance_summary"])}" """
        """style="max-width: 49%;">""")
        for x in wafer_ids
    ])
    html = f"""
    <div style="display: flex; gap: 10px;">
    {images_html}
    </div>
    """
    html_content.append(html)

    # __________ Compact resistors   _________________________________________________________________________________ #

    html_content.append('''<h1 id="dg11">Compact resistors (CRs; DG11_h1, DG11_h2)</h1>''')
    html_content.append("<h2>Yield Wafer map</h2>")
    # Display images
    images_html = "\n".join([(
        f"""<img src="{fig_to_uri(report_state["wafers"][x]["COMPACT_RESISTORS"]["fig_yield_wafer_map"])}" """
        """style="max-width: 49%;">""")
        for x in wafer_ids
    ])
    html = f"""
    <div style="display: flex; gap: 10px;">
    {images_html}
    </div>
    """
    html_content.append(html)
    html_content.append((
        "At RT, the resistance of this device group expected to be dominated by the 20k squares long series meander. "
        "Plot below shows resistance per square."
    ))
    html_content.append("<h2>Single resistors (DG11_h1)</h2>")

    # Display resistance summary
    images_html = "\n".join([(
        f"""<img src="{fig_to_uri(report_state["wafers"][x]["COMPACT_RESISTORS"]["fig_single_crs_resistance_summary"])}" """
        """style="max-width: 49%;">""")
        for x in wafer_ids
    ])
    html = f"""
    <div style="display: flex; gap: 10px;">
    {images_html}
    </div>
    """
    html_content.append(html)
    html_content.append("<h2>Parallel compact resistors (DG11_h2)</h2>")

    # Display resistance summary
    images_html = "\n".join([(
        f"""<img src="{fig_to_uri(report_state["wafers"][x]["COMPACT_RESISTORS"]["fig_parallel_crs_resistance_summary"])}" """
        """style="max-width: 49%;">""")
        for x in wafer_ids
    ])
    html = f"""
    <div style="display: flex; gap: 10px;">
    {images_html}
    </div>
    """
    html_content.append(html)

    # Generate HTML file from `html_content`
    final_html = "\n".join(html_content)

    if local_output_path is None:
        buffer = io.BytesIO()
        buffer.write(final_html.encode("utf-8"))
        buffer.seek(0)
        return send_file(buffer, mimetype="text/html", as_attachment=True, download_name="tng_rt_screening_report.html")
    else:
        with open(local_output_path, "w", encoding="utf-8") as f:
            f.write(final_html)
        return
