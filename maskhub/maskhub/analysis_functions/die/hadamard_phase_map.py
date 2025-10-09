"""
Maskhub Analysis
hadamard_phase_map

September 8, 2025 - (v0.0.1) Data format and integraty validation.

September 20, 2025 - (v0.0.2) Check if any measurements have dphi values being None and remove if any.

"""

__author__ = "Kaikai Liu"
__maintainer__ = "Kaikai Liu"
__date__ = "September, 2025"

from typing import Tuple, Optional, Iterable, Dict
import pandas as pd
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla
from matplotlib import pyplot as plt
from dataclasses import dataclass, asdict, field
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png, matplotlib_fig_dict_to_png_dict

ANALYSIS_CONFIG = {
    "version": "v0.0.1",
    "FORWARD": "w_to_e",
    "REVERSE": "e_to_w",
    "FORWARD_THRESHOLD": 20,  # Threshold for forward/reverse data selection
}


def hadamard_phase_map(
    die_id: int,
    run_id: int = None,
    device_id: int = None,
    MN: Tuple[int, int] = (32, 32),
    is_forward: bool = True,
):
    """
    Generate a 2D phase map for a N-by-N Hadamard / GMZI.

    Args:
        die_id (int): die id
        run_id (int): run id
        device_id (int): device id
        MN (tuple[int, int]): Number of inputs and outputs
        is_forward (bool): True for forward or False for reverse

    Returns:
        The Analysis output given the run_id, die_id, device_id.

        The :code:`meta` and :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'run_id': int,                       # run_id
                'wafer_id': int,                     # run_id
                'die_id': int,                       # die_id
                'cell_name': str,                    # cell_name
                'device_id': int,                    # device_id
                'direction': str,                    # direction of the phase measurement, forward or reverse
                'phi_error_abs_mean': [float],       # mean of the phase error absolute values, compared to ideal Hadamard phases
                'sig_meas_mean': [float],            # mean of the reconstructed phase uncertainty from edge phase measurements
                'sig_fit_mean': [float],             # mean of the reconstructed phase uncertainty from phase reconstruction
                'residual_abs_mean': [float],        # mean of the residual absolute values in phase reconstruction
            }

        :code:`meta`: ::

            {
                'status': str,                       # status of the analysis
                'messages': list[str],               # lists of messages such as logs and errors
                'execution_flags': list[str],        # flags
                'measurement_count': list[int],      # number of measurements used in this die-level analysis
                'edge_phase_count': list[int],       # number of measured edge phases, dphi_{m, n}^(i, j)
                'version': str,                      # MAAF function verion
                'phi': list[float] | None,           # reconstructed phases
                'phi_error': list[float] | None,     # phase error compared to the ideal Hadamard phases
                'sig_meas': list[float] | None,      # reconstructed phase uncertainty from edge phase measurements
                'sig_fit': list[float] | None,       # reconstructed phase uncertainty from phase reconstruction
                'residual': list[float] | None,      # residuals in phase reconstruction, res = predicted_edge_phase - measured_edge_phase
            }

    """

    # outputs
    output_dict = {
        "run_id": int,
        "wafer_id": int,
        "die_id": int,
        "cell_name": str,
        "device_id": int,
        "direction": str,
        "phi_error_abs_mean": None,
        "sig_meas_mean": None,
        "sig_fit_mean": None,
        "residual_abs_mean": None,
    }
    meta_dict = {
        "status": str,
        "messages": [],
        "execution_flags": [],
        "measurement_count": int,
        "edge_phase_count": int,
        "is_only_forward": None,
        "is_any_dphi_None": None,
        "is_partial_mapping": None,
        "is_complete_mapping": None,
        "version": ANALYSIS_CONFIG["version"],
        "phi": None,
        "phi_error": None,
        "sig_meas": None,
        "sig_fit": None,
        "residual": None,
        "measurement_ids": None,
    }
    record = _AnalysisRecord()
    analysis_result = None
    summary_fig = None
    supplementary_fig_dict = {}
    summary_plot = None
    supplementary_plots = None

    # 1) fetch data
    df = _query_analysis_run_die_device(run_id=run_id, die_id=die_id, device_id=device_id)

    # Add meas_count, dphi and measurement_id to meta_dict
    _ensure_columns(df, ["wafer_id", "run_id", "die_id", "cell_name", "device_id"])
    output_dict.update(df[["wafer_id", "run_id", "die_id", "cell_name", "device_id"]].iloc[0].to_dict())
    record.direction = "forward" if is_forward else "reverse"

    try:
        # 2) validate the data schema and split the data to two copies for forward and reverse
        df_forward, df_reverse = _validate_schema(df, record)  # raises on schema issues
        df_valid = df_forward if is_forward else df_reverse
        record.measurement_ids = df_valid["measurement_id"].unique()
        record.measurement_count = len(record.measurement_ids)
        record.edge_phase_count = len(df_valid)

        # 3) Map the unique inputs/outputs to idx and validate the number of inputs/outputs
        # Raises on a fatal condition
        MNplot = _validate_io_counts(df_valid, MN, record)
        summary_fig = MNplot
        supplementary_fig_dict["MN_counts"] = MNplot

        # 4) Analysis (raises DataProcessingError on failure; does not mutate caller df)
        analysis_result = _phase_reconstruction(df_valid)
        record.messages.append("Phase reconstruction successful.")

        # 5) Uncertainty evaluation (optional, can fail)
        n_row, n_col = analysis_result.phi.shape
        sig_1, sig_2 = _node_phase_uncertainty(df_valid, n_col=n_col, n_row=n_row)

        # 6) Update record
        record.status = "SUCCESS"
        record.is_uncertainty_failed = False
        record.messages.append("Uncertainty evaluation successful.")

        # Update the analysis result with uncertainty data
        analysis_result.sig_meas = sig_1
        analysis_result.sig_fit = sig_2
        analysis_result.sig_meas_mean = float(np.mean(sig_1))
        analysis_result.sig_fit_mean = float(np.mean(sig_2))

        # Generate figs on the results
        figs = _matplotlib_report_figs(df_valid.dphi.to_numpy(), analysis_result, record.direction)
        summary_fig = figs.get("phase_map")
        supplementary_fig_dict.update(figs)

    except _NumberOfInputsOutputsError as e:
        summary_fig = e.MNplot
        record.status = "INPUT_OUTPUT_NUMBER_ERROR"
        record.messages.append(str(e))
        meta_dict["execution_flags"].append(record.status)
        # No analysis_result processing

    except _UncertaintyFailed as e:
        # 6) Update record with uncertainty estimation failed
        record.status = "Okay, but uncertainty estimation failed"
        record.messages.append("Uncertainty estimation failed: " + str(e))
        meta_dict["execution_flags"].append("UNCERTAINTY_FAILED")
        # Continue with analysis_result processing

        # Analysis_result remains with sig_meas=None, sig_fit=None
        figs = _matplotlib_report_figs(df_valid.dphi.to_numpy(), analysis_result, record.direction)
        summary_fig = figs.get("phase_map")
        supplementary_fig_dict.update(figs)

    except _PhaseReconstructionError as e:
        record.status = "PHASE_RECONSTRUCTION_ERROR"
        record.messages.append("Phase reconstruction failed: " + str(e))
        meta_dict["execution_flags"].append("PHASE_RECONSTRUCTION_ERROR")
        # No analysis_result processing

    # Prepare for AnalysisFunctionOutput
    # Allowed keys
    output_keys = set(output_dict.keys())
    meta_keys = set(meta_dict.keys())
    if analysis_result:
        analysis_dict = asdict(analysis_result)
        for k, v in analysis_dict.items():
            if k in output_keys:
                output_dict[k] = v
            if k in meta_keys:
                meta_dict[k] = v

    record_dict = asdict(record)
    for k, v in record_dict.items():
        if k in output_keys:
            output_dict[k] = v
        if k in meta_keys:
            meta_dict[k] = v

    # Convert np.dnarray to lists
    for k, v in meta_dict.items():
        if isinstance(v, np.ndarray):
            meta_dict[k] = v.tolist()

    # Convert figs to pngs
    if summary_fig:
        summary_plot = matplotlib_fig_to_png(summary_fig)

    if "MN_counts" in supplementary_fig_dict:
        MNplot = supplementary_fig_dict.pop("MN_counts")
        supplementary_fig_dict["MN_counts"] = MNplot
    if supplementary_fig_dict:
        supplementary_plots = matplotlib_fig_dict_to_png_dict(supplementary_fig_dict)

    return AnalysisFunctionOutput(
        output=output_dict,
        meta=meta_dict,
        summary_plot=summary_plot,
        supplementary_plots=supplementary_plots,
        die_id=die_id,
    )


# ---------- Exceptions ----------
"""
PipelineError
├── DataValidationError
│   ├── NumberOfInputsOutputsError
│   ├── ...
├── DataProcessingError
│   ├── PhaseReconstructionError
|   ├── UncertaintyFailed
|   ├── ...
└── ...
"""


class _PipelineError(Exception):
    """Base class for exceptions in this module."""

    pass


class _DataValidationError(_PipelineError):
    """Exception raised for errors in the input data validation."""

    pass


class _NumberOfInputsOutputsError(_DataValidationError):
    """Exception raised when the number of inputs or outputs is not as expected, and is not eqaul."""

    def __init__(self, MN_layout: Tuple[int, int], MN_expr: Tuple[int, int], MNplot=None):
        super().__init__(f"Fatal error: number of inputs and outputs, {MN_expr}, does not match expected, {MN_layout}, nor are they equal.")
        self.MN_layout, self.MN_expr = MN_layout, MN_expr
        self.MNplot = MNplot


class _DataProcessingError(_PipelineError):
    """Exception raised for errors during data processing."""

    pass


class _PhaseReconstructionError(_DataProcessingError):
    """Exception raised for errors during phase reconstruction."""

    pass


class _UncertaintyFailed(_DataProcessingError):
    """Exception raised for errors during evaluating the phase uncertainty."""

    pass


@dataclass
class _AnalysisResult:
    phi: Optional[np.array] = None  # your matrix type
    phi_error: Optional[np.array] = None  # your matrix type
    residual: Optional[np.array] = None  # array-like
    sig_meas: Optional[np.array] = None
    sig_fit: Optional[np.array] = None
    phi_error_abs_mean: Optional[float] = None
    residual_abs_mean: Optional[float] = None
    sig_meas_mean: Optional[float] = None
    sig_fit_mean: Optional[float] = None


@dataclass
class _AnalysisRecord:
    status: str = None
    messages: list[str] = field(default_factory=list)
    MN_layout: Tuple[int, int] = None
    MN_expr: Tuple[int, int] = None
    measurement_ids: list[int] = field(default_factory=list)
    measurement_count: int = None
    edge_phase_count: int = None
    direction: str = None
    is_FAU_key_missing: bool = None
    is_direction_key_missing: bool = None
    is_only_forward: bool = None
    is_any_dphi_None: bool = None
    is_MN_matching_expected: bool = None
    is_MN_equal: bool = None
    is_partial_mapping: bool = None
    is_complete_mapping: bool = None


# ---------- Query analysis ----------
def _query_analysis_run_die_device(run_id: int, die_id: int, device_id: int) -> pd.DataFrame:
    """
    Query based on run_id, die_id, device_id.
    Returns a dataframe.
    """
    function_name = "interference_phase_offset"
    q = (
        models.Analysis.query
        # Base table
        .outerjoin(models.Measurement, models.Analysis.measurement_id == models.Measurement.id)
        .outerjoin(models.Device, models.Measurement.device_id == models.Device.id)
        .outerjoin(models.device_device_group_association)
        .outerjoin(models.DeviceGroup)
        .outerjoin(models.Cell, models.Device.cell_id == models.Cell.id)
        .outerjoin(models.Mask, models.Cell.mask_id == models.Mask.id)
        .outerjoin(models.Die, models.Measurement.die_id == models.Die.id)
        .outerjoin(models.Wafer, models.Die.wafer_id == models.Wafer.id)
        # Required filters
        .filter(models.Analysis.function_name == function_name)
        .filter(models.Measurement.run_id == run_id)
        .filter(models.Die.id == die_id)
        .filter(models.Device.id == device_id)
        # .filter(models.DeviceGroup.name == device_group_name)
        # .filter(models.Cell.name == cell_name)
        .filter(models.Analysis.is_latest.is_(True))
        # Column selection (labels match your original DataFrame)
        .with_entities(
            models.Analysis.id.label("analysis_id"),
            models.Analysis.measurement_id,
            models.Analysis.is_flagged,
            models.Analysis.is_bad,
            models.Analysis.is_por,
            models.Analysis.timestamp,
            models.Measurement.test_meta.label("test_meta"),
            models.Analysis.output,
            models.Wafer.id.label("wafer_id"),
            models.Measurement.run_id.label("run_id"),
            models.Die.id.label("die_id"),
            models.Die.x.label("die_x"),
            models.Die.y.label("die_y"),
            models.Mask.name.label("mask_name"),
            models.DeviceGroup.name.label("device_group_name"),
            models.Cell.name.label("cell_name"),
            models.Measurement.device_id.label("device_id"),
        )
    )

    rows = q.all()

    # Derive column names dynamically from the query
    try:
        columns = [desc["name"] for desc in q.column_descriptions]
    except Exception:
        columns = None

    return pd.DataFrame.from_records(rows, columns=columns)


# ---------- helper functions  ----------
def _ensure_columns(df: pd.DataFrame, cols: Iterable[str]) -> None:
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise _DataValidationError(f"Missing required columns: {missing}")


def _hadamard_ideal(n: int):
    if n & (n - 1) or n < 1:
        raise ValueError("n must be 2ᵏ")
    bits = n.bit_length() - 1
    phases = []
    for out in range(n):
        r = int(f"{out:0{bits}b}"[::-1], 2)
        p = np.pi * np.fromiter(
            (((r & j).bit_count() & 1) for j in range(n)),
            dtype=int,
            count=n,
        )
        p[p > 3 * np.pi / 2] = 0
        phases.append(p)
    return np.array(phases)


def _matplotlib_report_figs(dphi: np.ndarray, result: _AnalysisResult, direction: str = "forward") -> Dict:
    """
    Recreate the plots with matplotlib.
    """
    dpi = 200
    phi = result.phi
    phi_error = result.phi_error
    residual = result.residual
    sig_meas = result.sig_meas
    sig_fit = result.sig_fit

    fig_dict = {}

    if phi is not None:
        # heatmap phi/pi
        fig, ax = plt.subplots(figsize=(6, 4), dpi=dpi)
        im = ax.imshow(phi / np.pi, cmap="twilight")
        plt.colorbar(im, ax=ax, label=r"$\phi_{m,n}/\pi$")
        ax.set_title(direction + ": " + r"phase map $\phi_{m,n}/\pi$")
        fig_dict["phase_map"] = fig

        # phase error
        fig, ax = plt.subplots(figsize=(6, 4), dpi=dpi)
        im = ax.imshow(phi_error * 1e3, cmap="twilight_shifted")
        plt.colorbar(im, ax=ax, label=r"$\delta\phi_{m,n}$ (mrad)")
        ax.set_title(r"phase error $\delta\phi_{m,n} = \phi_{m,n} - \phi^{(ideal)}_{m,n}$")
        fig_dict["phase_error_map"] = fig

        # histogram of phi/pi
        fig, ax = plt.subplots(figsize=(5, 3), dpi=dpi)
        ax.hist(phi[1:, 1:].ravel() / np.pi, bins=200)
        ax.set_xlabel(r"$\phi_{m,n}/\pi$")
        ax.set_ylabel("Counts")
        ax.set_title(r"Histogram of phases $\phi_{m,n}/\pi$")
        fig_dict["phase_hist"] = fig

        if (sig_meas is not None) and (sig_fit is not None):
            fig, ax = plt.subplots(figsize=(5, 3), dpi=dpi)
            ax.scatter(range(sig_fit[1:, 1:].size), (sig_fit[1:, 1:].ravel() + sig_meas[1:, 1:].ravel()) * 1e3)
            ax.set_xlabel(r"Index $\{ii: (m, n)\}$")
            ax.set_ylabel(r"$\sigma_{\phi}$ (mrad)")
            ax.set_title("Total uncertainty")
            fig_dict["total_uncertainty"] = fig

    if residual is not None:
        fig, ax = plt.subplots(figsize=(5, 3), dpi=dpi)
        ax.hist(np.abs(residual).ravel() * 1e3, bins=200)
        ax.set_xlabel("Residuals (mrad)")
        ax.set_ylabel("Counts")
        ax.set_title("Residual histogram")
        fig_dict["residual_hist"] = fig

    # histogram of dphi/pi
    fig, ax = plt.subplots(figsize=(5, 3), dpi=dpi)
    ax.hist(dphi.ravel() / np.pi, bins=200)
    ax.set_xlabel(r"$\delta\phi/\pi$")
    ax.set_ylabel("Counts")
    ax.set_title(r"Measured edge phases $\delta\phi_{m,n}^{(i,j)} = (\phi_{m,i} - \phi_{m,j}) - (\phi_{n,i} - \phi_{n,j})$")
    fig_dict["edge_phase_hist"] = fig

    return fig_dict


# ---------- Data Validation ----------
def _validate_schema(df: pd.DataFrame, record: _AnalysisRecord) -> pd.DataFrame:
    """Validate the input data.

    Args:
        df: input dataframe
        analysis_record: record analysis record

    Returns:
        df_out: validated and processed dataframe with necessary columns
    """

    if df is None or len(df) == 0:
        raise _PipelineError("Input data for validation is None or empty.")

    # Ensure key ID columns exist, then enforce uniqueness = 1
    _ensure_columns(df, ["wafer_id", "run_id", "die_id", "measurement_id", "timestamp", "test_meta", "output"])

    if df["wafer_id"].nunique() != 1 or df["run_id"].nunique() != 1 or df["die_id"].nunique() != 1:
        raise _DataValidationError("Data must contain exactly one unique wafer_id, run_id, and die_id.")

    df_out = df.copy()

    # Apply once → expand dict into columns
    def extract_channel(meta):
        keys = meta.get("analysis_metadata", {}).get("analysis_keys", {})
        result = {
            "east_channel_0": keys.get("east_channel_0"),
            "west_channel_32": keys.get("west_channel_32"),
            "direction": keys.get("direction"),
        }
        return result

    df_out = df_out.join(df_out["test_meta"].apply(extract_channel).apply(pd.Series))

    # Update record if missing FAU location keys
    record.is_FAU_key_missing = df_out["east_channel_0"].isna().any() or df_out["west_channel_32"].isna().any()
    if record.is_FAU_key_missing:
        record.messages.append("FAU location key is missing.")
        record.messages.append("Simply set df['input_FAU_loc'] = 0 to determine port index.")
    else:
        record.messages.append("FAU location key is available, and is used to determine port index.")
    # True if missing direction keys
    record.is_direction_key_missing = df_out["direction"].isna().any()
    # Still True if direction is NOT ["e_to_w", "w_to_e"]
    valid_directions = {ANALYSIS_CONFIG["FORWARD"], ANALYSIS_CONFIG["REVERSE"]}
    unique_directions = set(df_out["direction"].dropna().unique())
    record.is_direction_key_missing = unique_directions != valid_directions
    if record.is_direction_key_missing:
        record.messages.append("Test meta data does not have direction key: 'w_to_e', 'e_to_w'.")
        record.messages.append(
            f"Hard-coded data selection critiria for forward or reverse is used: 'input_io_0' > {ANALYSIS_CONFIG['FORWARD_THRESHOLD']}."
        )
    else:
        record.messages.append("Test meta data has direction key: 'w_to_e', 'e_to_w'.")
        record.messages.append("They are used as data selection critiria for forward or reverse.")

    # Extract and explode input/output IO lists and dphi, sig
    REQUIRED_KKEYS = ["input_io_0", "input_io_1", "output_io_0", "output_io_1", "dphi", "sig"]
    missing = [c for c in REQUIRED_KKEYS if c not in df_out.output.iloc[0].keys()]
    if missing:
        raise _DataValidationError(f"Missing required keys in df.output: {missing}")

    def extract_output_data(output):
        return pd.Series(
            {
                "input_io_0": output.get("input_io_0"),
                "input_io_1": output.get("input_io_1"),
                "output_io_0": output.get("output_io_0"),
                "output_io_1": output.get("output_io_1"),
                "dphi": output.get("dphi"),
                "sig": output.get("sig"),
            }
        )

    df_out = df_out.join(df_out["output"].apply(extract_output_data))
    df_out = (
        df_out.explode(["dphi", "sig", "output_io_0", "output_io_1"], ignore_index=True)
        .sort_values(by=["input_io_0", "input_io_1", "output_io_0", "output_io_1"])
        .reset_index(drop=True)
    )

    # Keep only necessary columns
    cols_to_keep = [
        "measurement_id",
        "timestamp",
        "direction",
        "east_channel_0",
        "west_channel_32",
        "input_io_0",
        "input_io_1",
        "output_io_0",
        "output_io_1",
        "dphi",
        "sig",
    ]
    df_out = df_out[cols_to_keep].reset_index(drop=True)

    # Check if any dphi is None
    meas_to_remove = df_out["measurement_id"][pd.isna(df_out["dphi"])].unique()
    if len(meas_to_remove) > 0:
        record.is_any_dphi_None = True
        record.messages.append("Edge phases contain None, and related measurements are dropped.")
        df_out = df_out[~df_out["measurement_id"].isin(meas_to_remove)].copy()
    else:
        record.is_any_dphi_None = False

    # Generate two copys for forward and reverse
    if record.is_direction_key_missing:
        # use FORWARD_THRESHOLD the direction key to select two data copies for forward and reverse
        df_forward = df_out[df_out["input_io_0"] > ANALYSIS_CONFIG["FORWARD_THRESHOLD"]].reset_index(drop=True)
        df_reverse = df_out[df_out["input_io_0"] <= ANALYSIS_CONFIG["FORWARD_THRESHOLD"]].reset_index(drop=True)
    else:
        # use the direction key to select two data copies for forward and reverse
        df_forward = df_out[df_out["direction"] == ANALYSIS_CONFIG["FORWARD"]].reset_index(drop=True)
        df_reverse = df_out[df_out["direction"] == ANALYSIS_CONFIG["REVERSE"]].reset_index(drop=True)

    df_forward["input_FAU_loc"] = 0 if record.is_FAU_key_missing else df_forward["west_channel_32"]
    df_forward["output_FAU_loc"] = 0 if record.is_FAU_key_missing else df_forward["east_channel_0"]
    df_reverse["input_FAU_loc"] = 0 if record.is_FAU_key_missing else df_reverse["east_channel_0"]
    df_reverse["output_FAU_loc"] = 0 if record.is_FAU_key_missing else df_reverse["west_channel_32"]

    # Check if measurements only took forward data
    record.is_only_forward = df_forward.empty or df_reverse.empty
    if record.is_only_forward:
        record.messages.append("Measurement data only contains forward.")
        if not df_forward.empty:
            df_reverse = df_forward
        elif not df_reverse.empty:
            df_forward = df_reverse

    # print("Data schema validation successful.")

    return df_forward, df_reverse


def _validate_io_counts(df: pd.DataFrame, MN_layout: Tuple[int, int], record: _AnalysisRecord) -> plt.Figure:
    """Validate the number of unique inputs and outputs in the data.

    Decition table:
    | `M==N`        | `sorted(actual)==sorted(MN_layout)` | Raises? | `is_partial_mapping`     |
    | `is_MN_equal` | `is_MN_matching_expected`           |         |                          |
    | ------------- | ----------------------------------- | ------- | ------------------------ |
    | True          | True                                | No      | False                    |
    | True          | False                               | No      | True                     |
    | False         | True                                | No      | False                    |
    | False         | False                               | Yes     | Not set (remains `None`) |

    Args:
        df: input dataframe
        MN_layout: expected (M, N) tuple of number of outputs and inputs from layout
        analysis_record: record analysis record

    Returns:
        ValidationResult: dataclass containing validation results
    """

    # Inputs are scalars; outputs are lists per row
    df["input_io_0"] = df["input_io_0"] + df["input_FAU_loc"]
    df["input_io_1"] = df["input_io_1"] + df["input_FAU_loc"]
    df["output_io_0"] = df["output_io_0"] + df["output_FAU_loc"]
    df["output_io_1"] = df["output_io_1"] + df["output_FAU_loc"]

    all_inputs = np.unique(np.concatenate([df["input_io_0"].values, df["input_io_1"].values]))
    all_outputs = np.unique(np.concatenate([df["output_io_0"].values, df["output_io_1"].values]))

    # port to index mapping
    input2idx = {port: idx for idx, port in enumerate(all_inputs)}
    output2idx = {port: idx for idx, port in enumerate(all_outputs)}
    df["input_idx_0"] = df["input_io_0"].map(input2idx)
    df["input_idx_1"] = df["input_io_1"].map(input2idx)
    df["output_idx_0"] = df["output_io_0"].map(output2idx)
    df["output_idx_1"] = df["output_io_1"].map(output2idx)

    # plot inputs and outputs
    fig = plt.figure(figsize=(5, 4), dpi=200)
    plt.plot(all_inputs, "o", label=f"{len(all_inputs)} inputs")
    plt.plot(all_outputs, "o", label=f"{len(all_outputs)} outputs")
    plt.xlabel("Index")
    plt.ylabel("FAU location + port numbering")
    plt.title(record.direction)
    plt.legend()
    plt.close()

    # Checking (M, N)
    M, N = len(all_inputs), len(all_outputs)
    actual = (M, N)
    record.MN_expr = actual

    # Booleans
    exact_match = tuple(sorted(actual)) == tuple(sorted(MN_layout))  # order-insensitive match
    equal_counts = M == N  # square vs rectangle
    record.is_MN_equal = equal_counts
    record.is_MN_matching_expected = exact_match

    # Append messages
    if record.is_MN_equal:
        record.messages.append(f"(M, N) from measurement is equal dimension: {actual}.")
    else:
        record.messages.append(f"(M, N) from measurement is NOT equal dimension: {actual}.")
    if record.is_MN_matching_expected:
        record.messages.append(f"(M, N) from measurement {actual} matches the expected {MN_layout}.")
    else:
        record.messages.append(f"(M, N) from measurement {actual} does not match the expected {MN_layout}.")

    # Raise if (M, N) is not equal dimention, and (M, N) does not match expected
    if (not record.is_MN_equal) and (not record.is_MN_matching_expected):
        raise _NumberOfInputsOutputsError(MN_layout, actual, MNplot=fig)

    # Determine is_partial_mapping only after no raise
    record.is_partial_mapping = (not exact_match) and equal_counts
    record.is_complete_mapping = not record.is_partial_mapping
    if record.is_partial_mapping:
        record.messages.append(f"This is a partial mapping as {actual} is equal but does not match the layout {MN_layout}.")
    else:
        record.messages.append(f"This is a complete mapping as {actual} matches the layout {MN_layout}.")

    return fig


# ---------- Phase reconstruction ----------
def _phase_reconstruction(df: pd.DataFrame) -> _AnalysisResult:
    """Phase reconstruction data processing

    Core phase reconstruction (alphas -> phi -> residual) is REQUIRED.
    On failure: raise PhaseReconstructionError.
    The function does not mutate the caller's DataFrame.

    """
    # ---- infer shape: input -> col, output -> row ----
    try:
        # Shape inference with context
        in0 = df["input_idx_0"].max() if not df["input_idx_0"].empty else -1
        in1 = df["input_idx_1"].max() if not df["input_idx_1"].empty else -1
        out0 = df["output_idx_0"].max() if not df["output_idx_0"].empty else -1
        out1 = df["output_idx_1"].max() if not df["output_idx_1"].empty else -1
        n_col = int(max(in0, in1)) + 1
        n_row = int(max(out0, out1)) + 1

        if n_col <= 0 or n_row <= 0:
            raise ValueError(f"Non-positive inferred shape: (rows={n_row}, cols={n_col})")
    except Exception as e:
        raise _DataProcessingError(f"Shape inference failed: {e}")

    # Stage A + B phase reconstruction and residuals
    alphas = phi = res = None
    try:
        alphas = _stageA_alphas(df, M=n_row, input_pairs=None, weight_col=None)
        phi = _stageB_phi_from_alphas(M=n_row, N=n_col, alphas=alphas)
        res = _compute_residuals(df, phi)
        df = df.copy()  # avoid mutating caller
        df["residual"] = res
        # print("Phase reconstruction successful.")
    except Exception as e:
        raise _PhaseReconstructionError(f"Phase reconstruction failed: {e}")

    # evaluate phase error compared to ideal matrix phases
    phi_ideal = _hadamard_ideal(n_row)
    phi_error = np.angle(np.exp(1j * phi) / np.exp(1j * phi_ideal))

    return _AnalysisResult(
        phi=phi,
        phi_error=phi_error,
        residual=res,
        sig_meas=None,
        sig_fit=None,
        phi_error_abs_mean=float(np.mean(np.abs(phi_error))),
        residual_abs_mean=float(np.mean(np.abs(res))),
        sig_meas_mean=None,
        sig_fit_mean=None,
    )


##### Core algorithm -> Angular synchronization #####
def _angular_sync(num_nodes, edges, weights=None):
    """
    Angular sync for the phase nodes with many measured edge phases.
    num_nodes: number of nodes
    edges: list of (u, v, theta) with theta in radians
    weights: optional list of nonnegative weights same length as edges
    Returns: angles psi (length num_nodes), with psi[0] = 0 gauge
    """
    H = np.zeros((num_nodes, num_nodes), dtype=complex)
    if weights is None:
        weights = [1.0] * len(edges)

    for w, (u, v, theta) in zip(weights, edges):
        z = w * np.exp(1j * theta)
        H[u, v] += z
        H[v, u] += np.conj(z)

    # Leading eigenvector (Hermitian)
    vals, vecs = np.linalg.eigh(H)
    v = vecs[:, -1]
    psi = np.angle(v)
    psi -= psi[0]  # gauge: node 0 -> 0
    return psi


# ---- Stage A: per (i,j), sync across outputs to get alpha^(i,j) = phi_{mi} - phi_{mj} ----
def _stageA_alphas(df, M, input_pairs=None, weight_col=None):
    """
    Get the synchronized phases for all the output nodes with each input pair (i, j)
    M: number of outputs
    input_pairs: optional list of (i,j) to process; if None, infer from df
    Returns dict[(i,j)] -> alpha^(i,j) (length M), each with alpha[0]=0
    """
    if input_pairs is None:
        input_pairs = sorted(set(zip(df["input_idx_0"], df["input_idx_1"])))

    alphas = {}
    for i, j in input_pairs:
        mask = (df.input_idx_0 == i) & (df.input_idx_1 == j)
        rows = df[mask]
        # Edges across outputs for this pair
        edges, weights = [], []
        for _, r in rows.iterrows():
            m, n = int(r.output_idx_0), int(r.output_idx_1)
            theta = float(r.dphi)
            edges.append((m, n, theta))
            if weight_col is not None:
                weights.append(float(r[weight_col]))
        alpha = _angular_sync(M, edges, weights if weight_col else None)
        alphas[(i, j)] = alpha
    return alphas


# ---- Stage B: per output row, sync across inputs to get phi_{mi} (first col gauge=0) ----
def _stageB_phi_from_alphas(M, N, alphas):
    """
    alphas: dict[(i,j)] -> alpha^(i,j) of length M (Stage A output)
    Returns Phi[M, N] with first row & first col = 0 (gauge fixed).
    """
    Phi = np.zeros((M, N))

    # Try the easy path first: if we have (i,0) pairs, we can read columns directly.
    have_j0 = any((i, 0) in alphas for i in range(1, N))
    if have_j0:
        for i in range(1, N):
            if (i, 0) in alphas:
                Phi[:, i] = alphas[(i, 0)]  # already has Phi[0,i]=0
            else:
                # fall back to full sync for that column via multiple alphas
                pass  # handled by generic method below if needed

    # Generic method: for each row m, sync across inputs using alpha_m^(i,j)
    for m in range(M):
        edges = []
        pairs = sorted(alphas.keys())
        for i, j in pairs:
            theta = float(alphas[(i, j)][m])  # alpha_m^(i,j) = phi_mi - phi_mj
            edges.append((i, j, theta))
        # Inputs are nodes 0..N-1; we may not have all edges, but sync works if graph is connected
        phi_row = _angular_sync(N, edges)
        # Gauge for row: angular_sync already sets node 0 (input 0) to 0
        Phi[m, :] = phi_row

    # Final gauge: enforce first row zero (subtract row 0 from all rows)
    Phi = Phi - Phi[0, :][None, :]
    Phi = np.mod(Phi, 2 * np.pi)
    return Phi


def _compute_residuals(df, Phi):
    """
    Residual for each measurement row r:
    r = ang( (phi_{mi}-phi_{mj}) - (phi_{ni}-phi_{nj}) - dphi )
    """
    m = df["output_idx_0"].astype(int).to_numpy()
    n = df["output_idx_1"].astype(int).to_numpy()
    ii = df["input_idx_0"].astype(int).to_numpy()
    jj = df["input_idx_1"].astype(int).to_numpy()
    meas = df["dphi"].astype(float).to_numpy()

    pred = np.angle(np.exp(1j * Phi[m, ii]) / np.exp(1j * Phi[m, jj]) / np.exp(1j * Phi[n, ii]) * np.exp(1j * Phi[n, jj]))
    res = np.angle(np.exp(1j * pred) / np.exp(1j * meas))

    return res


def _diag_inverse_from_spd(G, chunk=256):
    """
    Compute diag(G^{-1}) for symmetric positive-definite sparse G
    without sksparse. Uses a single SuperLU factorization + chunked solves.
    Exact result (same as sksparse path), but potentially slower/more memory
    than CHOLMOD for very large matrices.

    Parameters
    ----------
    G : (n,n) sparse matrix (preferably CSC)
    chunk : int
        Number of RHS basis vectors to solve at once (tradeoff: memory vs speed).
    """
    if not sp.isspmatrix_csc(G):
        G = G.tocsc()

    n = G.shape[0]
    lu = spla.splu(G)
    diag_inv = np.empty(n, dtype=float)

    for start in range(0, n, chunk):
        m = min(chunk, n - start)

        # Build E with columns e_{start},...,e_{start+m-1}
        E = np.zeros((n, m), dtype=float)
        E[start : start + m, np.arange(m)] = 1.0

        Z = lu.solve(E)  # shape (n, m)
        # pick (start+i, i) for i=0..m-1
        rows = np.arange(start, start + m)
        cols = np.arange(m)
        diag_inv[start : start + m] = Z[rows, cols]

    return diag_inv


def _node_phase_uncertainty(df, n_row, n_col):
    """
    Node phase uncertainty quantification from (1) the edge phase measurement errors,
    and from (2) the edge-to-node phase fitting residual.

    Args:
        df: input dataframe
        n_row: number of rows of the node phase matrix
        n_col: number of cols of the node phase matrix
    """
    mn_pairs = [(m, n) for n in np.arange(n_col).tolist() for m in np.arange(n_row).tolist()]
    index_map = {(m, n): idx for idx, (m, n) in enumerate(mn_pairs)}
    n_x = len(index_map)
    n_y = len(df)

    # linear equations A x = y
    df = df.reset_index(drop=True)
    idx_sp = []
    data_sp = []
    for idx, row in df.iterrows():
        # dphi_{m,n}^{i,j} = phi_{m,i} - phi_{m,j} - phi_{n,i} + phi_{n,j}
        i, j = row["input_idx_0"], row["input_idx_1"]
        m, n = row["output_idx_0"], row["output_idx_1"]
        idx_sp.append([idx, index_map[(m, i)]])
        idx_sp.append([idx, index_map[(m, j)]])
        idx_sp.append([idx, index_map[(n, i)]])
        idx_sp.append([idx, index_map[(n, j)]])

    data_sp = np.tile(np.array([1, -1, -1, 1]), n_y)
    idx_sp = np.array(idx_sp)
    row_sp = idx_sp[:, 0]
    col_sp = idx_sp[:, 1]

    # remove the cols that corresponds to m = 0 or n = 0
    keep = [k for (m, n), k in index_map.items() if (m != 0) & (n != 0)]

    A = sp.coo_matrix((data_sp, (row_sp, col_sp)), shape=(n_y, n_x), dtype=np.float64).tocsr()
    A = A[:, keep]
    # A = A.toarray()

    # 1st uncertainty from edge phase measurement uncertainty
    # W = diag(1/sigma_y^2) as sparse
    sig_y = df["sig"].to_numpy(dtype=np.float64)
    w = 1.0 / (sig_y**2)
    W = sp.diags(w)  # (m_meas x m_meas) sparse diagonal

    # G = A.T @ W @ A   (sparse)
    G = (A.T @ W @ A).tocsc()

    try:
        cov = _diag_inverse_from_spd(G)
    except Exception as e:
        raise _UncertaintyFailed(f"Cannot calculate inverse of A.T @ W @ A: {e}")

    sig_node = np.zeros(n_x)
    sig_node[keep] = np.sqrt(cov)
    sig_phi_1 = np.zeros((n_row, n_col))
    for (m, n), idx in index_map.items():
        sig_phi_1[m, n] = sig_node[idx]

    # 2nd uncertainty from fitting residual
    if "residual" in df.columns:
        res = df["residual"]
        res = df["residual"].to_numpy()
        # sigma^2_hat = ||r||^2 / (m - n)
        sigma2_hat = (res @ res) / (n_y - n_x)

        # A.T @ A (sparse)
        G = (A.T @ A).tocsc()

        # diag( (A^T A)^{-1} ), then multiply by sigma^2_hat
        try:
            diag_inv_G = _diag_inverse_from_spd(G)
        except Exception as e:
            raise _UncertaintyFailed(f"Cannot calculate inverse of A.T @ W @ A: {e}")
        cov = diag_inv_G * sigma2_hat
    else:
        cov = np.zeros(len(keep))

    sig_node = np.zeros(n_x)
    sig_node[keep] = np.sqrt(cov)
    sig_phi_2 = np.zeros((n_row, n_col))
    for (m, n), idx in index_map.items():
        sig_phi_2[m, n] = sig_node[idx]

    return sig_phi_1, sig_phi_2
