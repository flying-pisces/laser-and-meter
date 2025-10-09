import pandas as pd
from maskhub import models
from maskhub.analysis_functions.run import optpkg_PCL_extraction
from maskhub.entities.subassembly.mes_api import push_subassembly_bins_to_mes


PSIFAU_SAD_IDs = [112, 128, 129, 130, 177, 185]


def push_pcl_extraction_bins_to_mes(analysis: models.Analysis):
    if analysis.function_name == optpkg_PCL_extraction.__name__:
        run = models.Run.query.get(analysis.run_id)
        if run.is_por:
            analysis_df = pd.DataFrame(analysis.output)
            grouped_df = analysis_df.groupby("SAR_mhid")
            _bin = ""

            for s_id, s_df in grouped_df:
                subassembly = models.Subassembly.query.get(s_id)
                subassembly_definition = s_df.SAD_mhid.unique()[0]
                if subassembly_definition in PSIFAU_SAD_IDs:
                    loopback_values = s_df.single_facet_transmission_dB
                    _bin = _apply_binning(loopback_values)
                    params = {
                        "Container": subassembly.name,
                        "psiBin": _bin,
                        "AnalysisId": analysis.id,
                        "psiMedian": round(float(s_df.median_of_sf_transmissions_dB[0]), 6),
                    }
                    push_subassembly_bins_to_mes(params=params)


def _apply_binning(loopback_values: list[float]) -> str:
    if all(lv > -0.2 for lv in loopback_values):
        return "A"
    elif _match_loopbacks(loopback_values, -0.25):
        return "A*"
    elif _match_loopbacks(loopback_values, -0.3):
        return "B"
    elif _match_loopbacks(loopback_values, -0.325):
        return "B*"
    elif any(lv < -0.325 for lv in loopback_values):
        return "F"


def _match_loopbacks(loopback_values: list[float], greater_than_val: float) -> bool:
    return all([greater_than_val < lv for lv in loopback_values])
