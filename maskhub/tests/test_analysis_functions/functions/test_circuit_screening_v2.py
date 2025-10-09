"""
Regression tests for `circuit_screening_v2`.

The tests compare the end‑to‑end output DataFrame produced by the screening
pipeline with previously‑validated gold standard parquet snapshots.  Any
difference indicates a breaking change either in the analysis code or the
underlying data.
"""

from pathlib import Path
from typing import Any

import os
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from maskhub.analysis_functions.screening.main import circuit_screening_v2
from tests import TEST_DATA_PATH

if not os.environ.get("INCLUDE_READ_REPLICA_TESTS"):
    pytest.skip(
        allow_module_level=True,
        reason="Tests need access to data; should only run on CI",
    )


# ----------------------------------------------------------------------------
# Helper utilities
# ----------------------------------------------------------------------------


def _assert_against_golden(df: pd.DataFrame, golden_file: Path, rtol: float = 1e-1) -> None:
    """Assert *df* matches the reference parquet snapshot."""
    expected = pd.read_parquet(golden_file)
    # Ignore column ordering differences to avoid brittle failures.
    assert_frame_equal(df, expected, check_like=True, rtol=rtol)


# ----------------------------------------------------------------------------
# Test case definitions
# ----------------------------------------------------------------------------

EXAMPLE_1: dict[str, Any] = {
    "wafer_id": 7520,
    "run_ids": [41063, 41142, 41869],
    "subdie_name": "HSPS",
    "analysis_configs": [
        {
            "id": 0,
            "function_name": "ring_bs",
            "device_name": "WG_CBAND_RING_DB_DIG2_TCRYO",
            "parameters": ["w0_THz"],
        },
        {
            "id": 1,
            "function_name": "EO_resonance_shift",
            "device_name": "AMZI_O1_APOG",
            "parameters": ["EO_slope", "optical_in", "optical_out"],
        },
        {
            "id": 2,
            "function_name": "resistorIV",
            "device_group_name": "HPS_E1_SOURCE",
            "parameters": ["resistance"],
        },
        {"id": 3, "file_id": 24431},
    ],
    "fom_netlist": {
        "0": [
            {
                "name": "w0_THz",
                "code": "fom_df = a[0].df",
            },
            {"name": "EO_slope", "code": ("fom_df = hf.filter_params(a[1].df,param_select={'optical_in': 1, 'optical_out': 4})")},
            {
                "name": "resistance_mean",
                "code": "fom_df = hf.multi_devices(a[2].df)",
            },
        ],
        "1": [
            {
                "name": "downloaded_fom",
                "code": (
                    "eo_df = fom[0, 'EO_slope'].df\n"
                    "eo_df['downloaded_fom'] = hf.interp_1d("
                    "a[3].df,"
                    "x_col='number',"
                    "y_col='square',"
                    "queries=eo_df['EO_slope']*10"
                    ")\n"
                    "fom_df = eo_df"
                ),
            }
        ],
    },
    "bins": {
        "A": "w0_THz < 192.1 and EO_slope < 1800",
        "B": "w0_THz < 193 and EO_slope < 1900",
    },
    "golden": TEST_DATA_PATH / "analysis_functions/screening/example_1.parquet",
}

EXAMPLE_2: dict[str, Any] = {
    "wafer_id": 8818,
    "run_ids": [59316, 59926, 59145],
    "subdie_name": "TEG_HSPS",
    "analysis_configs": [
        {
            "id": "opcm",
            "function_name": "opcm_poly",
            "device_group_name": [
                "OPCM_WG350_COPY_0",
                "OPCM_WG350_COPY_1",
                "OPCM_WG350_COPY_2",
                "OPCM_WG350_COPY_3",
                "OPCM_WG350_COPY_4",
                "OPCM_WG350_COPY_5",
            ],
            "parameters": ["w", "t", "n"],
        }
    ],
    "fom_netlist": {
        "0": [
            {
                "name": "lc_opcm_means",
                "code": ("df = hf.multi_devices(a['opcm'].df)\ndf['lc_opcm_means'] = 2 * df['w_mean'] + 3 * df['t_mean']\nfom_df = df"),
            },
            {
                "name": "w_mean",
                "code": "fom_df = hf.multi_devices(a['opcm'].df)",
                # "spec": "4 < w_mean < 6",
            },
        ],
        "1": [
            {
                "name": "stage2_fom",
                "code": ("df = fom[0,'lc_opcm_means'].df\ndf['stage2_fom'] = 2 * df['lc_opcm_means']\nfom_df = df"),
            }
        ],
    },
    "bins": {
        "A": "0 < lc_opcm_means < 100 and 0 < w_mean < 3",
        "B": "0 < lc_opcm_means < 100 and 0 < w_mean < 5",
    },
    "golden": TEST_DATA_PATH / "analysis_functions/screening/example_2.parquet",
}

EXAMPLE_3: dict[str, Any] = {
    "wafer_id": 7519,
    "run_ids": [43790, 43817, 43889, 44004, 44015, 43869],
    "subdie_name": "TEG_HSPS",
    "analysis_configs": [
        {
            "id": 0,
            "function_name": "ring_bs",
            "device_name": "WG_CBAND_RING_SB_DIG2_TCRYO_TCAP_HCHT",
            "parameters": ["w0_THz"],
        },
        {
            "id": 1,
            "function_name": "ring_bs",
            "device_name": "HRD_RING_APOG",
            "measurement_type": "Spectrum IV",
            "parameters": ["w0_THz"],
        },
    ],
    "fom_netlist": {
        0: [
            {
                "name": "wl_c_nm_1",
                "code": (
                    "df = a[0].df.sort_values(by=['die_x', 'die_y'])\n"
                    "df = hf.interp_on_test("
                    "df,'w0_THz',die_sizes_mm=(25.79, 32.79),"
                    "test_coords_mm=(3.25, 27.43),device_coords_mm=(5.751, 26.96))\n"
                    "df['wl_c_nm_1'] = 299_792_458 / df['w0_THz_interp'] / 1e3 - 2.45 - 1560.61\n"
                    "fom_df = df"
                ),
            },
            {
                "name": "wl_c_nm_2",
                "code": (
                    "df = a[1].df.sort_values(by=['die_x', 'die_y'])\n"
                    "df = hf.interp_on_test("
                    "df,'w0_THz',die_sizes_mm=(25.79, 32.79),"
                    "test_coords_mm=(10.41, 27.05),device_coords_mm=(14.17, 27.05))\n"
                    "df['wl_c_nm_2'] = 299_792_458 / "
                    "(df['w0_THz_interp'] + 0.744*2) / 1e3 - 2.45 - 1547.68\n"
                    "fom_df = df"
                ),
            },
        ]
    },
    "bins": {
        "A": "-2 < wl_c_nm_1 < 0 and -5 < wl_c_nm_2 < 0",
        "B": "-3 < wl_c_nm_1 < 0 and -7 < wl_c_nm_2 < 0",
        "C": "-4 < wl_c_nm_1 < 0 and -15 < wl_c_nm_2 < 0",
        "D": "-5 < wl_c_nm_1 < 0 and -20 < wl_c_nm_2 < 0",
    },
    "golden": TEST_DATA_PATH / "analysis_functions/screening/example_3.parquet",
}


EXAMPLE_1_DATASET: dict[str, Any] = {
    "wafer_id": 7520,
    "dataset_ids": [644],
    "subdie_name": "HSPS",
    "analysis_configs": [
        {
            "id": 0,
            "function_name": "ring_bs",
            "device_name": "WG_CBAND_RING_DB_DIG2_TCRYO",
            "parameters": ["w0_THz"],
        },
        {
            "id": 1,
            "function_name": "EO_resonance_shift",
            "device_name": "AMZI_O1_APOG",
            "parameters": ["EO_slope", "optical_in", "optical_out"],
        },
        {
            "id": 2,
            "function_name": "resistorIV",
            "device_group_name": "HPS_E1_SOURCE",
            "parameters": ["resistance"],
        },
        {"id": 3, "file_id": 24431},
    ],
    "fom_netlist": {
        "0": [
            {
                "name": "w0_THz",
                "code": "fom_df = a[0].df",
            },
            {"name": "EO_slope", "code": ("fom_df = hf.filter_params(a[1].df,param_select={'optical_in': 1, 'optical_out': 4})")},
            {
                "name": "resistance_mean",
                "code": "fom_df = hf.multi_devices(a[2].df)",
            },
        ],
        "1": [
            {
                "name": "downloaded_fom",
                "code": (
                    "eo_df = fom[0, 'EO_slope'].df\n"
                    "eo_df['downloaded_fom'] = hf.interp_1d("
                    "a[3].df,"
                    "x_col='number',"
                    "y_col='square',"
                    "queries=eo_df['EO_slope']*10"
                    ")\n"
                    "fom_df = eo_df"
                ),
            }
        ],
    },
    "bins": {
        "A": "w0_THz < 192.1 and EO_slope < 1800",
        "B": "w0_THz < 193 and EO_slope < 1900",
    },
    "golden": TEST_DATA_PATH / "analysis_functions/screening/example_1.parquet",
}

EXAMPLE_2_DATASETS: dict[str, Any] = {
    "wafer_id": 8818,
    "dataset_ids": [672, 673],
    "subdie_name": "TEG_HSPS",
    "analysis_configs": [
        {
            "id": "opcm",
            "function_name": "opcm_poly",
            "device_group_name": [
                "OPCM_WG350_COPY_0",
                "OPCM_WG350_COPY_1",
                "OPCM_WG350_COPY_2",
                "OPCM_WG350_COPY_3",
                "OPCM_WG350_COPY_4",
                "OPCM_WG350_COPY_5",
            ],
            "parameters": ["w", "t", "n"],
        }
    ],
    "fom_netlist": {
        "0": [
            {
                "name": "lc_opcm_means",
                "code": ("df = hf.multi_devices(a['opcm'].df)\ndf['lc_opcm_means'] = 2 * df['w_mean'] + 3 * df['t_mean']\nfom_df = df"),
            },
            {
                "name": "w_mean",
                "code": "fom_df = hf.multi_devices(a['opcm'].df)",
                # "spec": "4 < w_mean < 6",
            },
        ],
        "1": [
            {
                "name": "stage2_fom",
                "code": ("df = fom[0,'lc_opcm_means'].df\ndf['stage2_fom'] = 2 * df['lc_opcm_means']\nfom_df = df"),
            }
        ],
    },
    "bins": {
        "A": "0 < lc_opcm_means < 100 and 0 < w_mean < 3",
        "B": "0 < lc_opcm_means < 100 and 0 < w_mean < 5",
    },
    "golden": TEST_DATA_PATH / "analysis_functions/screening/example_2.parquet",
}

TEST_CASES = [EXAMPLE_1, EXAMPLE_2, EXAMPLE_3, EXAMPLE_1_DATASET, EXAMPLE_2_DATASETS]

# ----------------------------------------------------------------------------
# Tests
# ----------------------------------------------------------------------------


@pytest.mark.parametrize("case", TEST_CASES, ids=["example_1", "example_2", "example_3", "dataset_example1", "datasets_example2"])
def test_circuit_screening_pipeline(app_with_replica, case: dict[str, Any]) -> None:
    """
    Run the full *circuit_screening_v2* pipeline on a selection of wafers and
    ensure the resulting DataFrame matches the validated snapshots.
    """
    result = circuit_screening_v2(
        wafer_id=case["wafer_id"],
        run_ids=case.get("run_ids"),
        dataset_ids=case.get("dataset_ids"),
        subdie_name=case["subdie_name"],
        analysis_configs=case["analysis_configs"],
        fom_netlist=case["fom_netlist"],
        bins=case["bins"],
    )

    df = pd.DataFrame(result.output["df"])
    _assert_against_golden(df, Path(case["golden"]))
