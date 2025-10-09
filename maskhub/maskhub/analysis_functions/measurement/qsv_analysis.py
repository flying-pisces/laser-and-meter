"""
These are passthrough analyses defined by the Quantum Systems Validation Team (QSV).
See `system-validation-analysis <https://software.pages.psiquantum.com/system-validation-analysis/>`_.
"""
from typing import Optional

from system_validation_analysis.amzi import analyze_and_plot_amzi_optical_tuning
from system_validation_analysis.base import as_json_serializable
from system_validation_analysis.coupled_amzi import analyze_and_plot_coupled_amzi_optical_tuning
from system_validation_analysis.dataset import Dataset, Plots
from system_validation_analysis.maskhub.optimization import analyze_and_plot_optimization
from system_validation_analysis.maskhub.tuner import analyze_and_plot_tuner_iv
from system_validation_analysis.ring import analyze_and_plot_ring_optical_tuning

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png


def analyze_amzi_optical_tuning(measurement_id: int):
    """
    Analyze the setpoints for an AMZI.
    This is defined in system-validation-analysis and designed to be compatible with MaskHub's Analysis.
    See `SVA Documentation <https://software.pages.psiquantum.com/system-validation-analysis/analysis_functions/#system_validation_analysis.amzi.analyze_and_plot_amzi_optical_tuning>`_.

    Owner:
        Quantum Systems Validation Team (QSV)
    """  # noqa: E501
    dataset, title = _get_dataset_and_title(measurement_id)
    analysis, plots = analyze_and_plot_amzi_optical_tuning(title, dataset)
    return _to_maskhub_output(analysis, plots, measurement_id=measurement_id)


def summarize_amzi_optical_tuning(analysis: models.Analysis):
    measurement = analysis.measurements[0]
    dataset = _as_dataset(measurement)

    return {
        'Device': _get_title(measurement, dataset),
        'Open (A)': _round(analysis.output.get('cross_open_current_A'), 3),
        'Closed (A)': _round(analysis.output.get('cross_closed_current_A'), 3),
        'Width (P_pi)': _round(analysis.output.get('pi_tuning_width_W'), 3),
    }


def analyze_coupled_amzi_optical_tuning(measurement_id: int):
    """
    Analyze the setpoints for a Coupled AMZI.
    This is defined in system-validation-analysis and designed to be compatible with MaskHub's Analysis.
    See `SVA Documentation <https://software.pages.psiquantum.com/system-validation-analysis/analysis_functions/#system_validation_analysis.coupled_amzi.analyze_and_plot_coupled_amzi_optical_tuning>`_.

    Owner:
        Quantum Systems Validation Team (QSV)
    """  # noqa: E501
    dataset, title = _get_dataset_and_title(measurement_id)
    analysis, plots = analyze_and_plot_coupled_amzi_optical_tuning(title, dataset)
    return _to_maskhub_output(analysis, plots, measurement_id=measurement_id)


def summarize_coupled_amzi_optical_tuning(analysis: models.Analysis):
    measurement = analysis.measurements[0]
    dataset = _as_dataset(measurement)

    stage_0_open = _round(analysis.output.get('stage_0_cross_open_current_A'), 3)
    stage_1_open = _round(analysis.output.get('stage_1_cross_open_current_A'), 3)
    open_message = f'{stage_0_open}, {stage_1_open}'

    stage_0_closed = _round(analysis.output.get('stage_0_cross_closed_current_A'), 3)
    stage_1_closed = _round(analysis.output.get('stage_1_cross_closed_current_A'), 3)
    closed_message = f'{stage_0_closed}, {stage_1_closed}'

    stage_0_width = _round(analysis.output.get('stage_0_pi_tuning_width_W'), 3)
    stage_1_width = _round(analysis.output.get('stage_1_pi_tuning_width_W'), 3)
    width_message = f'{stage_0_width}, {stage_1_width}'

    return {
        'Device': _get_title(measurement, dataset),
        'Open (A)': open_message,
        'Closed (A)': closed_message,
        'Width (P_pi)': width_message,
    }


def analyze_ring_optical_tuning(measurement_id: int):
    """
    Analyze the setpoints for a Ring Resonator.
    This is defined in system-validation-analysis and designed to be compatible with MaskHub's Analysis.
    See `SVA Documentation <https://software.pages.psiquantum.com/system-validation-analysis/analysis_functions/#system_validation_analysis.ring.analyze_and_plot_ring_optical_tuning>`_.

    Owner:
        Quantum Systems Validation Team (QSV)
    """  # noqa: E501
    dataset, title = _get_dataset_and_title(measurement_id)
    analysis, plots = analyze_and_plot_ring_optical_tuning(title, dataset)
    return _to_maskhub_output(analysis, plots, measurement_id=measurement_id)


def summarize_ring_optical_tuning(analysis: models.Analysis):
    measurement = analysis.measurements[0]
    dataset = _as_dataset(measurement)

    return {
        'Device': _get_title(measurement, dataset),
        'Target (W)': _round(analysis.output.get('target_power_W'), 3),
        'Wavelength (m)': dataset.settings.get('laser_wavelength_m'),
    }


def analyze_tuner_iv(measurement_id: int):
    """
    Analyze the resistance behavior for a Tuner.
    This is defined in system-validation-analysis and designed to be compatible with MaskHub's Analysis.
    See `SVA Documentation <https://software.pages.psiquantum.com/system-validation-analysis/maskhub_integration/#system_validation_analysis.maskhub.tuner.analyze_and_plot_tuner_iv>`_.

    The analysis combines the outputs of these functions where possible:
        * `system_validation_analysis.tuner.analyze_tuner_iv`
        * `system_validation_analysis.tuner.plot_tuner_iv`
        * `maskhub.analysis_functions.measurement.resistor_iv.resistorIV`

    Owner:
        Quantum Systems Validation Team (QSV)
    """  # noqa: E501
    dataset, title = _get_dataset_and_title(measurement_id)
    analysis, plots = analyze_and_plot_tuner_iv(title, dataset)
    return _to_maskhub_output(analysis, plots, measurement_id=measurement_id)


def summarize_tuner_iv(analysis: models.Analysis):
    measurement = analysis.measurements[0]
    dataset = _as_dataset(measurement)

    return {
        'Device': _get_title(measurement, dataset),
        'R (Ohms)': _round(analysis.output.get('resistance'), 3),
        'R^2': _round(analysis.output.get('r_squared'), 3),
        'Status': analysis.output.get('tuner_status'),
    }


def analyze_optimization(measurement_id: int):
    """
    Analyze the fine-tuning optimization for any component.
    See `SVA Documentation <https://software.pages.psiquantum.com/system-validation-analysis/maskhub_integration/#system_validation_analysis.maskhub.optimization.analyze_and_plot_optimization>`_.

    Owner:
        Quantum Systems Validation Team (QSV)
    """  # noqa: E501
    dataset, device_name = _get_dataset_and_title(measurement_id)
    analysis, plots = analyze_and_plot_optimization(device_name, dataset)
    return _to_maskhub_output(analysis, plots, measurement_id=measurement_id)


def summarize_optimization(analysis: models.Analysis):
    measurement = analysis.measurements[0]
    dataset = _as_dataset(measurement)
    result = {
        'Device': _get_title(measurement, dataset),
        'Setpoint': analysis.meta.get('settings', {}).get('setpoint_name'),
    }

    try:
        for i, input_settings in enumerate(analysis.meta['settings']['inputs']):
            optimized_input = analysis.output[f'input_{i}_optimized_input'][0]
            units = input_settings.get('input_units')
            result[f'Input{i} ({units})'] = _round(optimized_input, 3)
    except (KeyError, IndexError):
        pass
    finally:
        return result


def _get_dataset_and_title(measurement_id):
    measurement: models.Measurement = models.Measurement.query.get(measurement_id)
    dataset = _as_dataset(measurement)
    title = _get_title(measurement, dataset)
    return dataset, title


def _get_title(measurement: models.Measurement, dataset: Dataset) -> str:
    test_meta_key = 'test_station_metadata'

    if 'tuner_name' in dataset.settings:
        return dataset.settings['tuner_name']  # QSV measure_tuner_iv
    elif test_meta_key in measurement.test_meta and 'device_name' in measurement.test_meta[test_meta_key]:
        return measurement.test_meta[test_meta_key]['device_name']  # Subassembly Station
    elif measurement.device:
        return measurement.device.cell.name  # Generic Device Measurement
    elif measurement.subassembly:
        return measurement.subassembly.container_name  # Generic Subassembly Measurement

    # Fallback
    return f'#{measurement.id}'


def _to_maskhub_output(dataset: Dataset, plots: Plots, **kwargs) -> AnalysisFunctionOutput:
    meta = as_json_serializable(dataset.copy_to_dict())
    result = meta.pop("data")

    return AnalysisFunctionOutput(
        **kwargs, output=result, meta=meta,
        summary_plot=matplotlib_fig_to_png(plots.summary_plot),
        supplementary_plots={
            key: matplotlib_fig_to_png(figure)
            for key, figure
            in plots.supplementary_plots.items()
        },
    )


def _as_dataset(measurement: models.Measurement):
    dataframe = measurement_to_dataframe(measurement)
    return Dataset(
        name=measurement.type,
        data=dataframe.to_dict(orient='list'),
        settings=measurement.meta.get("settings", {}),
        state=measurement.meta.get("state", {}),
        metadata=measurement.meta.get("metadata", {}),
    )


def _round(value: Optional[float], ndigits: int):
    return round(value, ndigits) if value is not None else None
