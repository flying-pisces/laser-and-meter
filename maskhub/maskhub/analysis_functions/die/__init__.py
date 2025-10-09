from maskhub.analysis_functions.die.aggregation import (
    aggregate_measurement_coeffs_by_die,
)
from maskhub.analysis_functions.die.DE1_grating_coupler_fabrication_variability import (
    DE1_grating_coupler_fabrication_variability,
)
from maskhub.analysis_functions.die.detectors_al_res_da2 import al_res_da2
from maskhub.analysis_functions.die.detectors_electrical_pnrd_iv_da2 import pnrd_iv_da2
from maskhub.analysis_functions.die.detectors_electrical_snspd_iv_da2 import (
    snspd_iv_da2,
)
from maskhub.analysis_functions.die.detectors_electrical_iv_RT_da2 import iv_RT_da2
from maskhub.analysis_functions.die.detectors_electrical_iv_da2_contact_res import (
    iv_contact_res_da2,
)
from maskhub.analysis_functions.die.detectors_electrical_iv_da2_res import iv_res_da2
from maskhub.analysis_functions.die.detectors_electrical_iv_rsq_da2 import iv_rsq_da2
from maskhub.analysis_functions.die.detectors_pcr_da2 import compute_pcr_da2
from maskhub.analysis_functions.die.detectors_tc_da2 import compute_tc_da2
from maskhub.analysis_functions.die.detectors_timetrace_da2 import timetrace_da2
from maskhub.analysis_functions.die.example import get_die_optical_power_by_io_counts
from maskhub.analysis_functions.die.field_dependent_loss import (
    field_dependent_loss_cutback,
)
from maskhub.analysis_functions.die.amzi_field_depedent_loss_dl import (
    amzi_fdl_cutback_dl,
)
from maskhub.analysis_functions.die.hadamard_phase_map import hadamard_phase_map
from maskhub.analysis_functions.die.loss import loss_cutback
from maskhub.analysis_functions.die.ring_loss_cutback import ring_loss_cutback
from maskhub.analysis_functions.die.ring_loss_general import ring_loss_general
from maskhub.analysis_functions.die.cutback_resonator import cutback_resonator
from maskhub.analysis_functions.die.opcm import opcm_poly, opcm_sorted
from maskhub.analysis_functions.die.neff_ng import neff_ng
from maskhub.analysis_functions.die.photostimulated_noise import photostimulated_noise
from maskhub.analysis_functions.die.da1_slope_with_group_by import (
    da1_slope_with_group_by,
)

from maskhub.analysis_functions.die.circuits import (
    hadamard_loss,
    bto_phase_shifter_loss,
    mux_loss_single_die,
    circuit_loss,
)
from maskhub.analysis_functions.die.amzi_curvefit import amzi_curvefit
from maskhub.analysis_functions.die.dc_compact_model import dc_compact_model

FUNCTIONS = [
    amzi_curvefit,
    amzi_fdl_cutback_dl,
    hadamard_phase_map,
    loss_cutback,
    ring_loss_cutback,
    ring_loss_general,
    cutback_resonator,
    aggregate_measurement_coeffs_by_die,
    iv_rsq_da2,
    pnrd_iv_da2,
    snspd_iv_da2,
    iv_RT_da2,
    iv_res_da2,
    iv_contact_res_da2,
    compute_pcr_da2,
    compute_tc_da2,
    timetrace_da2,
    al_res_da2,
    field_dependent_loss_cutback,
    get_die_optical_power_by_io_counts,
    opcm_poly,
    opcm_sorted,
    DE1_grating_coupler_fabrication_variability,
    neff_ng,
    photostimulated_noise,
    hadamard_loss,
    bto_phase_shifter_loss,
    mux_loss_single_die,
    circuit_loss,
    da1_slope_with_group_by,
    dc_compact_model,
]

FUNCTION_LOOKUP = {f.__name__: f for f in FUNCTIONS}
