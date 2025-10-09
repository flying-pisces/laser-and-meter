
import numbers
from datetime import datetime
from typing import Iterable

import numpy as np
import pandas as pd
import xarray as xr
from scipy.stats import t

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.analysis_keys import get_analysis_keys
from maskhub.analysis_functions.utils.constants import SIGNAL_WAVELENGTH_NM
from maskhub.analysis_functions.utils.conversion import _dBm_to_mW, _mW_to_dBm, make_key_safe
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png,
)
from maskhub.analysis_functions.utils.queries import (
    measurement_query,
    measurement_title,
)
from maskhub.analysis_functions.utils.xarray import (
    dataframe_to_dataset,
    polyfit,
    select_wavelength,
)
from maskhub.analysis_functions.utils.xarray_plotting import (
    deembed_meta_plots,
    fom_xarray_plot,
    plot_spectrum,
    plot_spectrum_polyfit,
)
from maskhub.entities.measurement.load import get_measurement_data

SPECTRUM_MEASUREMENTS = ["Spectrum", "OpticalSpectrum", "Spectrum IV", "SpectrumIVSmuB1500SwB2200"]


def get_dataframe_from_measurement(measurement_id, meta_specify: bool = False):
    measurement = models.Measurement.query.get(measurement_id)
    df_raw = measurement_to_dataframe(measurement)
    metadata = measurement.meta if meta_specify else measurement.test_meta
    metadata["device_id"] = measurement.device.id if measurement.device else None
    metadata["measurement_id"] = measurement_id
    return df_raw, metadata


def metadata_header_str(metadata, measurement_id):
    m = metadata
    date = datetime.fromisoformat(m["start_time"]).date() if "start_time" in m else ""
    substrings = [
        f"MID: {measurement_id} [{date}]",
        f"Temp: {(m.get('temperature_k', np.nan) or np.nan):.2f} K",
        f"Wafer/Die: {m['wafer_name']} ({m['die_x']},{m['die_y']})",
        f"Device: {m['device_group']} [{m['cell_name']}]",
    ]
    L = [len(s) for s in substrings]
    return "\n".join(
        [
            f"{substrings[0]:{max(L[:2])}}  {substrings[2]:{max(L[2:])}}",
            f"{substrings[1]:{max(L[:2])}}  {substrings[3]:{max(L[2:])}}",
        ]
    )


def _cast_val(val):
    if val == "True" or val == '"True"':
        return True
    elif val == "False" or val == '"False"':
        return False
    elif str.isnumeric(val):
        return int(val)
    else:
        try:
            return float(val)
        except ValueError:
            return val


def stringify(d: dict) -> str:
    """Turns dictionary in the format of {str: Union[str, float]} and makes it a string."""
    key_val_list = [str(x) for kv in d.items() for x in kv]
    return make_key_safe("__".join(key_val_list).replace("p", "pp").replace(".", "p"))


def destringify(s: str) -> dict:
    unescaped = s.replace("pp", "$").replace("p", ".").replace("$", "p")
    split_str = unescaped.split("__")
    split_str = [_cast_val(s) for s in split_str]
    return {key: val for key, val in zip(split_str[0::2], split_str[1::2])}


def measurement_to_dataframe(measurement: models.Measurement | int):
    if isinstance(measurement, int):
        measurement = models.Measurement.query.get(measurement)

    data = get_measurement_data(measurement)

    if not data:
        return None

    measurement_df = pd.DataFrame()

    if measurement.format == "parquet":
        measurement_df = pd.read_parquet(data, engine="fastparquet")
    elif measurement.format == "json":
        measurement_df = pd.DataFrame(**data)

    if (
        not measurement_df.empty
        and measurement.run.test_software_name
        and measurement.run.test_software_name.lower() == "psiqic"
        and measurement.type in SPECTRUM_MEASUREMENTS
    ):
        measurement_df = _interpolate_spectrum_measurement(measurement_df)

    return measurement_df if not measurement_df.empty else None


def measurement_to_dataset(
    measurement: models.Measurement,
    stack_columns: Iterable[str] = ("optical_out", "optical_in", "wavelength_m"),
    wavelength_nm: bool = True,
):
    data = measurement_to_dataframe(measurement)
    if wavelength_nm:
        data["wavelength_m"] *= 1e9  # convert to nm
    dataset = dataframe_to_dataset(data, stack_columns).rename(
        {
            "optical_out": "output",
            "optical_in": "input",
            "wavelength_m": "wavelength_nm" if wavelength_nm else "wavelength_m",
        }
    )
    return dataset


def measurement_id_to_dataset_and_measurement(
    measurement_id: int,
    stack_columns: Iterable[str] = ("optical_out", "optical_in", "wavelength_m"),
    wavelength_in_microns: bool = True,
) -> tuple[xr.Dataset, models.Measurement]:
    measurement = measurement_query(measurement_id).one()
    return measurement_to_dataset(measurement, stack_columns, wavelength_in_microns), measurement


def polyfit_analysis_result_measurement(
    data_to_fit: xr.DataArray,
    measurement: models.Measurement,
    plot_title: str,
    polyfit_dim: str = "wavelength_nm",
    polyfit_degree: int = 3,
    center: float = SIGNAL_WAVELENGTH_NM,
    figsize: tuple[int, int] = (6.4, 4.8),
):
    """Polynomial fit analysis result for compact model coefficients.

    Notes:
        Generally. an analysis will be done on some data
        to reduce I/O behavior to some single parameter.
        However, in many cases, polynomial fits are
        desired to further reduce the data.
        This is common in spectrum-type measurements.

    Args:
        dataset: Dataset output by autodeembedding.
        data_to_fit: Data to fit to a polynomial.
        measurement: Measurement along with meta data.
        function_name: Plot title for the polyfit.
        polyfit_dim: Dimension to reduce via polyfit. Defaults to 'wavelength_um'.
        polyfit_degree: Polynomial fit degree. Defaults to 3.
        center_wavelength: Center wavelength. Defaults to 1560.
        figsize: Figure size for summary plot used in thumbnail. Defaults to (6.4, 4.8).

    Returns:
        The Analysis dictionary with compact model params.
    """
    result = polyfit(data_to_fit, dim=polyfit_dim, degree=polyfit_degree, center=center)
    coeffs = result["coeffs"]

    return AnalysisFunctionOutput(
        output={"coeffs": coeffs.data.tolist(), "value": coeffs.data[-1].tolist()},
        meta={
            "degree": polyfit_degree,
            "r2": result["r2"].data.tolist(),
            "conf_interval": result["conf_interval"].data.tolist(),
            "die_xy": (measurement.die.x, measurement.die.y),
            "device_xy": (measurement.device.x, measurement.device.y),
            "cell_name": measurement.device.cell.name,
            f"center_{polyfit_dim}": center,
        },
        summary_plot=matplotlib_fig_to_png(
            plot_spectrum_polyfit(
                data=data_to_fit,
                coeffs=coeffs,
                plot_title=plot_title,
                center=center,
                figsize=figsize,
            )
        ),
        supplementary_plots={},
        measurement_id=measurement.id,
    )


def add_deembed_meta_plots(analysis_dict: AnalysisFunctionOutput, dataset: xr.Dataset):
    analysis_dict.supplementary_plots.update(matplotlib_fig_dict_to_png_dict(deembed_meta_plots(dataset)))
    return analysis_dict


def _try_get(d, paths, default=np.nan, require_type=None):
    """
    Attempts to retrieve a value from a nested dict by trying multiple key/index paths.

    Parameters:
        d (dict): Dictionary or nested structure.
        paths (list of lists): Each inner list is a key/index path to try.
        default (any): Returned if all paths fail.
        require_type (type or tuple of types, optional): If set, only values of this type are accepted.

    Returns:
        Value at first valid path (non-None, and matching type if required), or `default`.
    """
    for path in paths:
        try:
            val = d
            for key in path:
                val = val[key]
            if require_type and not isinstance(val, require_type):
                raise TypeError
            return val
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return default


def extract_common_metadata(measurement: models.Measurement, extended_search=False):
    # `extended_search`:  Expands search for temperature if expected field contains `null`. Background: Some stations
    # store temperature in a field called "temperature_chuck_k", and leave the standard field (`temperature_k`) as
    # `null`. I introduced a behavior in this function that checks `temperature_chuck_k` if `temperature_k` is null, but
    # this made `test-analysis-functions` pipeline fail for functions that had stored the null value in test reference
    # data. In order to maintain backwards compatability, MH admin recommended that I make the extended search optional,
    # hence this kwarg. /@oerlandsson
    metadata = {
        "wafer_name": measurement.die.wafer.name,
        "die_x": measurement.die.x,
        "die_y": measurement.die.y,
        "run_id": measurement.run_id,
        "device_x": measurement.device.x,
        "device_y": measurement.device.y,
        "cell_name": measurement.device.cell.name,
        "mask_name": measurement.device.cell.mask.name,
        "run_name": measurement.run.name,
        "lot_name": measurement.die.wafer.lot.name,
        "device_group": next(dg.name for dg in measurement.device.device_groups),
    }
    metadata["start_time"] = _try_get(measurement.test_meta, [["test_run", "start_time"]], default=np.nan)
    require_type = numbers.Number if extended_search else None
    metadata["temperature_k"] = _try_get(measurement.test_meta, [
        ["test_station_metadata", "temperature_sample_k"],
        ["test_run", "temperature_k"],
        ["test_station_metadata", "temperature_chuck_k"]
    ], require_type=require_type, default=np.nan)

    return metadata


def get_length_analysis_key_from_cell_meta(measurement: models.Measurement):
    analysis_keys = get_analysis_keys(measurement.device)
    akeys_w_length = [k for k in analysis_keys.keys() if "length" in k]
    if len(akeys_w_length) > 0:
        akey_length = akeys_w_length[0]
        unit = akey_length.split("length_")[1]
        conversion = {"m": 1, "dm": 0.1, "cm": 1e-2, "mm": 1e-3, "um": 1e-6, "nm": 1e-9}
        return analysis_keys[akey_length] * conversion[unit]
    else:
        raise ValueError("Could not find length analysis keys in cell meta data!")


def fom_spectrum_roi(
    foms: dict[str, xr.DataArray],
    coeff_foms: list[str],
    wavelength_map: dict[str, float],
    wavelengths: list[float],
    center_wavelength_nm: float,
    polyfit_degree: float,
    polyfit_window_nm: float,
    measurement: models.Measurement,
    plot_markers: list[str],
    include_average: bool = False,
):
    output = extract_common_metadata(measurement)
    meta = {
        "degree": polyfit_degree,
        "center_wavelength_nm": center_wavelength_nm,
        "sampled_wavelength_nm": wavelengths.tolist(),
    }
    plots = {}
    t90 = t.ppf(0.5 + 0.90 / 2, len(wavelengths) - polyfit_degree - 1)
    t95 = t.ppf(0.5 + 0.95 / 2, len(wavelengths) - polyfit_degree - 1)
    for name, fom in foms.items():
        fom_window = fom.sel(
            wavelength_nm=slice(
                center_wavelength_nm - polyfit_window_nm / 2,
                center_wavelength_nm + polyfit_window_nm / 2,
            )
        )
        fom_fit = polyfit(fom_window, "wavelength_nm", polyfit_degree, center_wavelength_nm)
        fom_s = xr.polyval(fom_window["wavelength_nm"] - center_wavelength_nm, fom_fit["coeffs"]).rename(fom.name)
        for wl, wavelength in wavelength_map.items():
            output[f"{wl}_{name}"] = select_wavelength(fom, wavelength)
            output[f"{wl}_polyfit_{name}"] = select_wavelength(fom_s, wavelength)
            output[f"{wl}_{name}_std"] = (np.asarray(select_wavelength(fom_fit["sigma"], wavelength)) * t90 / t95).tolist()
            output[f"{wl}_{name}_conf_interval"] = (np.asarray(select_wavelength(fom_fit["conf_interval"], wavelength))
                                                    * t90 / t95).tolist()
        output[f"r2_{name}"] = fom_fit["r2"].data.tolist()
        if include_average:
            output[f"mean_{name}"] = fom.mean("wavelength_nm").data.tolist()
        if name in coeff_foms:
            output[f"coeffs_{name}"] = fom_fit["coeffs"].data.tolist()
        meta[f"std_{name}"] = fom_fit["coeff_sigma"].data.tolist()
        meta[f"confidence_interval_{name}"] = fom_fit["coeff_conf_interval"].data.tolist()
        meta[f"sampled_{name}"] = select_wavelength(fom, wavelengths)
        plots[name] = matplotlib_fig_to_png(
            plot_spectrum(
                raw=fom,
                processed=fom_s,
                plot_title=measurement_title(name, measurement),
                titles=("smoothed", "polyfit"),
                markers={m: (wavelength_map[m], select_wavelength(fom, wavelength_map[m])) for m in plot_markers},
            )
        )

    return output, meta, plots


def foms_xarray_plot(fom_dict: dict[str, xr.DataArray], title_prefix: str, measurement: models.Measurement):
    figs = {}
    for fom in fom_dict:
        figs[fom] = fom_xarray_plot(fom_dict, fom, measurement_title(f"{title_prefix}: {fom}", measurement))
    return figs


def _interpolate_spectrum_measurement(df: pd.DataFrame) -> pd.DataFrame:
    try:
        io_groups = df.groupby(["optical_in", "optical_out"])
        min_wl = np.round(df["wavelength_m"].min(), decimals=9)
        max_wl = np.round(df["wavelength_m"].max(), decimals=9)
        n_step = int(io_groups.count().reset_index()["wavelength_m"][0])
        wavelength_m_interp = np.linspace(min_wl, max_wl, n_step)
        io_groups_interp = io_groups.apply(_interpolate_group, include_groups=False, wavelength_m_interp=wavelength_m_interp)
        df2 = io_groups_interp.reset_index(level=[2], drop=True).reset_index()
        if "optical_power_dBm" in df2.columns:
            df2.loc[df2["optical_power_dBm"] > 300, "optical_power_dBm"] = 400
            df2.loc[df2["optical_power_dBm"] < -150, "optical_power_dBm"] = -200
        return df2
    except Exception:
        return df


def format_electrical_iv_data(data: pd.DataFrame) -> pd.DataFrame:
    """
    Args:
        data: A dataframe containing currents in amps and voltages.

    Returns: The data in expected format for PNRD_IV Analyis

    """
    data["current_measure_A"] = next(
        (data[col] for col in ["Current_source_applied_A", "current_source_A", "current_measure_A"] if col in data.columns), None
    )
    data["voltage_snspd_measure_V"] = next(
        (data[col] for col in ["voltage_source_applied_V", "voltage_source_V", "voltage_measure_V"] if col in data.columns), None
    )
    data["voltage_source_V"] = data["voltage_snspd_measure_V"]
    return data


def _interpolate_group(group: pd.DataFrame, wavelength_m_interp: np.array) -> pd.DataFrame:
    optical_power_mW = _dBm_to_mW(group["optical_power_dBm"])
    optical_power_mW_interp = np.interp(wavelength_m_interp, group["wavelength_m"], optical_power_mW)
    return pd.DataFrame(
        {
            "wavelength_m": wavelength_m_interp,
            "optical_power_dBm": _mW_to_dBm(optical_power_mW_interp),
        }
    )


def get_device_type(measurement):
    if measurement.device:
        return measurement.device.cell.meta.get("device_type")

    return None
