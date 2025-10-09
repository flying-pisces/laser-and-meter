from maskhub.analysis_functions.run.DE1_polarization_mismatch import (
    DE1_polarization_mismatch,
)
from maskhub.analysis_functions.run.optpkg_f2c_attach_extraction import (
    optpkg_f2c_attach_extraction
)
from maskhub.analysis_functions.run.optpkg_PCL_extraction import (
    optpkg_PCL_extraction
)
from maskhub.analysis_functions.run.optpkg_cryo_cycling_extraction import (
    optpkg_cryo_cycling_extraction
)
from maskhub.analysis_functions.run.SSV_OOPOP_insertion_loss import (
    get_insertion_loss_from_oopop_run
)


FUNCTIONS = [
    DE1_polarization_mismatch,
    optpkg_f2c_attach_extraction,
    optpkg_PCL_extraction,
    optpkg_cryo_cycling_extraction,
    get_insertion_loss_from_oopop_run
]

FUNCTION_LOOKUP = {f.__name__: f for f in FUNCTIONS}
