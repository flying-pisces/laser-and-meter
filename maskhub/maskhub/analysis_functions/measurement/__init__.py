from maskhub.analysis_functions.measurement.amzi_bandwidth import (
    amzi_bandwidth,
)
from maskhub.analysis_functions.measurement.amzi_filter import amzi_filter
from maskhub.analysis_functions.measurement.amzi_loss_imba import amzi_loss_imba
from maskhub.analysis_functions.measurement.amzi_ring_array import (
    amzi_ring_array,
)
from maskhub.analysis_functions.measurement.DE1_bright_threshold_sweep_correction import (
    DE1_bright_threshold_sweep_correction,
)
from maskhub.analysis_functions.measurement.DE1_detection_efficiency import (
    DE1_detection_efficiency,
)
from maskhub.analysis_functions.measurement.DE3_detection_efficiency import (
    DE3_detection_efficiency,
)
from maskhub.analysis_functions.measurement.DE1_scattered_light import (
    DE1_scattered_light,
)
from maskhub.analysis_functions.measurement.detector_histograms import (
    detector_histograms,
)
from maskhub.analysis_functions.measurement.detector_pcr import detector_pcr
from maskhub.analysis_functions.measurement.detector_timetraces import (
    detector_timetraces,
)
from maskhub.analysis_functions.measurement.detector_timetraces_gridplot import (
    detector_timetraces_gridplot,
)
from maskhub.analysis_functions.measurement.detectors_angle_scan import (
    analyze_angle_scan,
)
from maskhub.analysis_functions.measurement.detectors_resistor_iv import (
    detectors_resistor_iv,
)
from maskhub.analysis_functions.measurement.detectors_snspd_pcr import analyze_snspd_pcr
from maskhub.analysis_functions.measurement.detectors_spectrum_abs import (
    analyze_absorption,
)
from maskhub.analysis_functions.measurement.detectors_tc import analyze_Tc
from maskhub.analysis_functions.measurement.detectors_tc_MTC import analyze_Tc_MTC
from maskhub.analysis_functions.measurement.envelope_gc import envelope_gc
from maskhub.analysis_functions.measurement.EO_resonance_shift import EO_resonance_shift
from maskhub.analysis_functions.measurement.example import device_group_column_mean
from maskhub.analysis_functions.measurement.gc_de_embed import (
    gc_de_embed,
)
from maskhub.analysis_functions.measurement.gmzi_dc_bruteforce_calibration import (
    gmzi_dc_bruteforce_calibration,
)
from maskhub.analysis_functions.measurement.hadamard_phase import (
    interference_ellipse,
    interference_phase_offset,
)
from maskhub.analysis_functions.measurement.hadamard import (
    hadamard_b2b_gmzi_passive,
    hadamard_crosstalk,
)
from maskhub.analysis_functions.measurement.insertion_loss import insertion_loss
from maskhub.analysis_functions.measurement.large_signal_dc_vpil import (
    large_signal_dc_vpil,
)
from maskhub.analysis_functions.measurement.notch_finder import notch_finder
from maskhub.analysis_functions.measurement.obr_waveguide_loss import obr_waveguide_loss
from maskhub.analysis_functions.measurement.opticaliv_fine_analysis import (
    optical_iv_fine_analysis,
)
from maskhub.analysis_functions.measurement.peak_finder import peak_finder
from maskhub.analysis_functions.measurement.peak_finder_v2 import peak_finder_v2
from maskhub.analysis_functions.measurement.pnrd_attenuation_sweep import (
    pnrd_attenuation_sweep,
)
from maskhub.analysis_functions.measurement.pnrd_cr_threshold_flat import (
    pnrd_cr_threshold_flat,
)
from maskhub.analysis_functions.measurement.pnrd_iv import pnrd_iv
from maskhub.analysis_functions.measurement.pnrd_noise_threshold import (
    pnrd_noise_threshold,
)
from maskhub.analysis_functions.measurement.qsv_analysis import (
    analyze_amzi_optical_tuning,
    analyze_coupled_amzi_optical_tuning,
    analyze_optimization,
    analyze_ring_optical_tuning,
    analyze_tuner_iv,
)
from maskhub.analysis_functions.measurement.relative_field_dependent_loss import (
    get_relative_fdl,
)
from maskhub.analysis_functions.measurement.resistor_ht import resistor_ht
from maskhub.analysis_functions.measurement.resistor_iv import resistorIV
from maskhub.analysis_functions.measurement.ring import ring_bs
from maskhub.analysis_functions.measurement.sfwms_spectrum_iv import (
    analyze_SFWMS_spectrumIV,
)
from maskhub.analysis_functions.measurement.small_signal_dc_vpil import (
    small_signal_dc_vpil,
)
from maskhub.analysis_functions.measurement.snspd_iv import snspd_iv
from maskhub.analysis_functions.measurement.snspd_pcr import snspd_pcr
from maskhub.analysis_functions.measurement.spectrum import (
    extinction_ratio,
    spectrum_roi,
)
from maskhub.analysis_functions.measurement.splitter import (
    amzi_splitter_error,
    hadamard_splitter,
    standalone_splitter_1x2,
    standalone_splitter_1xn,
    standalone_splitter_2x2,
)
from maskhub.analysis_functions.measurement.ssv_oopop_insertion_loss_measurement import (
    get_insertion_loss_from_oopop_measurement,
)
from maskhub.analysis_functions.measurement.thermal_tuner import (
    analyze_optical_iv,
)
from maskhub.analysis_functions.measurement.optical_iv import full_optical_iv
from maskhub.analysis_functions.measurement.time_domain_ac_vpi import time_domain_ac_vpi
from maskhub.analysis_functions.measurement.tron_two_port_correlation import (
    analyze_tron_two_port_correlation,
)
from maskhub.analysis_functions.measurement.two_port_correlation import (
    analyze_two_port_correlation,
)
from maskhub.analysis_functions.measurement.s21_extract import s21_extract

FUNCTIONS = [
    amzi_filter,
    standalone_splitter_2x2,
    standalone_splitter_1x2,
    standalone_splitter_1xn,
    amzi_splitter_error,
    amzi_bandwidth,
    amzi_loss_imba,
    insertion_loss,
    amzi_ring_array,
    hadamard_splitter,
    hadamard_crosstalk,
    spectrum_roi,
    device_group_column_mean,
    extinction_ratio,
    analyze_SFWMS_spectrumIV,
    detector_timetraces,
    detector_timetraces_gridplot,
    get_relative_fdl,
    envelope_gc,
    ring_bs,
    resistorIV,
    resistor_ht,
    pnrd_iv,
    snspd_iv,
    snspd_pcr,
    detectors_resistor_iv,
    pnrd_noise_threshold,
    pnrd_cr_threshold_flat,
    pnrd_attenuation_sweep,
    detector_pcr,
    detector_histograms,
    analyze_angle_scan,
    analyze_snspd_pcr,
    peak_finder,
    notch_finder,
    peak_finder_v2,
    analyze_two_port_correlation,
    analyze_tron_two_port_correlation,
    obr_waveguide_loss,
    small_signal_dc_vpil,
    analyze_Tc,
    analyze_Tc_MTC,
    hadamard_b2b_gmzi_passive,
    interference_ellipse,
    interference_phase_offset,
    DE1_detection_efficiency,
    DE3_detection_efficiency,
    DE1_scattered_light,
    analyze_absorption,
    EO_resonance_shift,
    DE1_bright_threshold_sweep_correction,
    time_domain_ac_vpi,
    large_signal_dc_vpil,
    optical_iv_fine_analysis,
    analyze_amzi_optical_tuning,
    analyze_coupled_amzi_optical_tuning,
    analyze_ring_optical_tuning,
    analyze_tuner_iv,
    analyze_optimization,
    analyze_optical_iv,
    full_optical_iv,
    gmzi_dc_bruteforce_calibration,
    gc_de_embed,
    analyze_angle_scan,
    s21_extract,
    get_insertion_loss_from_oopop_measurement,
]

FUNCTION_LOOKUP = {f.__name__: f for f in FUNCTIONS}

# These functions run automatically based on the measurement type
MEASUREMENT_TYPE_MAP = {
    "SNSPD IV": ["pnrd_iv", "snspd_iv"],
    "AngleScan": ["analyze_angle_scan"],
    "SNSPD Efficiency-SNSPD IV": ["pnrd_iv"],
    "SNSPD Flood-SNSPD IV": ["pnrd_iv"],
    "SNSPD IV TRON HEATER": ["pnrd_iv"],
    "SNSPD IV TRON CHANNEL": ["pnrd_iv"],
    "SNSPD IV PORT 1": ["pnrd_iv"],
    "SNSPD IV PORT 2": ["pnrd_iv"],
    "Snspd Time Trace": ["detector_timetraces", "detector_timetraces_gridplot"],
    "IV": ["resistorIV", "analyze_tuner_iv", "detectors_resistor_iv"],
    "SNSPD Flood": ["analyze_snspd_pcr", "detector_pcr"],
    "SNSPD Efficiency": ["analyze_snspd_pcr", "detector_pcr"],
    "Tc": ["analyze_Tc"],
    "Tc-MTC": ["analyze_Tc_MTC"],
    "PNRD Flood - PNRD IV": ["pnrd_iv"],
    "PNRD Flood - PNRD thresh": ["pnrd_noise_threshold"],
    "PNRD Flood - PNRD Atten": ["pnrd_attenuation_sweep"],
    "PNRD Time Trace": ["detector_timetraces", "detector_timetraces_gridplot"],
    "PNRD Time Trace Detector Trigger": [
        "detector_timetraces",
        "detector_timetraces_gridplot",
    ],
    "PNRD Flood - PNRD PCR": ["detector_pcr"],
    "PNRD Time Trace Histograms": ["detector_histograms"],
    "DE1 Detector CR vs Bias": ["DE1_detection_efficiency", "detector_pcr"],
    "DE3 Detector CR vs Bias": ["DE3_detection_efficiency", "detector_pcr"],
    "DE6 Detector CR vs Bias (BAR)": ["detector_pcr"],
    "DE6 Detector CR vs Bias (CROSS)": ["detector_pcr"],
    "DE1 Detector CR vs Attenuation": ["DE1_detection_efficiency"],
    "DE3 Detector CR vs Attenuation": ["DE3_detection_efficiency"],
    "DE1 Scattered Light Check at Best Polarization for Loopback": [
        "DE1_scattered_light"
    ],
    "DE1 Scattered Light Check at Worst Polarization for Loopback": [
        "DE1_scattered_light"
    ],
    "DE3 Scattered Light Check at Best Polarization for Loopback": [
        "DE1_scattered_light"
    ],
    "DE3 Scattered Light Check at Worst Polarization for Loopback": [
        "DE1_scattered_light"
    ],
    "Tron Two Port Correlation": ["analyze_tron_two_port_correlation"],
    "Counter Threshold Sweep with Laser On": [
        "DE1_bright_threshold_sweep_correction",
    ],
    "Optical IV": ["large_signal_dc_vpil"],
    "Optical Time Series": ["interference_ellipse", "interference_phase_offset"],
    "DS1 Time Trace Detector Trigger": [
        "detector_timetraces",
        "detector_timetraces_gridplot",
    ],
    "DS1 Time Trace Laser Trigger": [
        "detector_timetraces",
        "detector_timetraces_gridplot",
    ],
    "DS1 CR vs Power": ["pnrd_attenuation_sweep"],
    "DS1 CR vs Bias": ["pnrd_attenuation_sweep", "snspd_pcr"],
    "DS1 CR vs Threshold Noise Floor": [
        "pnrd_noise_threshold",
        "pnrd_cr_threshold_flat",
    ],
    "AmziOpticalTuningData": ["analyze_amzi_optical_tuning"],
    "CoupledAmziOpticalTuningData": ["analyze_coupled_amzi_optical_tuning"],
    "RingOpticalTuningData": ["analyze_ring_optical_tuning"],
    "TunerIV": ["analyze_tuner_iv"],
    "OpticalSpectrum": ["insertion_loss"],
    "DetectorIV": ["analyze_tuner_iv"],
    "CryoDetectorIV": ["pnrd_iv"],
    "OptimizationResult": ["analyze_optimization"],
    "SNSPD PCR": ["analyze_snspd_pcr", "detector_pcr"],
    "Optimize Output Power over Polarization": ["get_insertion_loss_from_oopop_measurement"],
}

MEASUREMENT_FUNCTIONS_TO_RUN_AT_DIE_TRIGGER = [
    gc_de_embed.__name__,
    s21_extract.__name__,
]
