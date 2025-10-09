"""TBC"""

import os
import pytest

import pandas as pd
import numpy as np

from pandas.testing import assert_series_equal
from flask import Flask
from dotenv import load_dotenv

from maskhub.models import db
from maskhub.analysis_functions.wafer import circuit_screening
from maskhub.analysis_functions.wafer import circuit_screening_refactor
from maskhub.analysis_functions.wafer.screening.binning import apply_binning
from maskhub.analysis_functions.wafer.screening.device_ranking import apply_device_ranking
from maskhub.analysis_functions.wafer.screening.failures import identify_failures
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.wafer.screening.post_process import post_process
from maskhub.analysis_functions.wafer.screening.overall_ranking import (
    _parse_id_expression,
    _extract_columns_by_id,
    _apply_function_str,
    apply_overall_ranking,
)

if not os.environ.get("INCLUDE_READ_REPLICA_TESTS"):
    pytest.skip(
        allow_module_level=True,
        reason="Tests need access to data; should only run on CI",
    )


@pytest.fixture
def dummy_wafer_df():
    return pd.DataFrame({"dev0_param": [1, 2, 3], "dev1_param": [4, 5, 6], "dev2_param": [7, 8, 9]})


@pytest.fixture
def dummy_device_infos():
    return [{"name": "dev0", "value": "param"}, {"name": "dev1", "value": "param"}, {"name": "dev2", "value": "param"}]


@pytest.fixture
def base_ranking_df():
    df_processed = pd.DataFrame({"dev0_param": [10, 5, 8], "bin_priority": [1, 1, 2]})
    df_rank = df_processed.copy()
    device_infos = [{"name": "dev0", "value": "param", "sort_direction": "minimize", "analysis_type": "circuit", "priority": 1}]
    return df_processed, df_rank, device_infos


@pytest.fixture
def device_rank_dataframes():
    df = pd.DataFrame({"dev1_param1": [10, 20, 15, None, 5], "dev2_paramX": [0.2, 0.1, 0.3, 0.5, None]})
    df_processed = df.copy()
    df_rank = df.copy()
    device_ranking_mask = pd.Series([True, True, False, True, False])
    return df_processed, df_rank, device_ranking_mask


@pytest.fixture
def base_dataframe():
    return pd.DataFrame({"value": [10, 20, 30, 40, 50]})


@pytest.fixture
def simple_device_infos():
    return [{"name": "dev1", "value": "param", "analysis_type": "circuit", "function": "x * 2", "filter": "1sigma"}]


@pytest.fixture
def simple_df_processed():
    return pd.DataFrame(
        {
            "dev1_param": [10, 12, 14, 100],  # One outlier
            "die_x": [0, 1, 2, 3],
            "die_y": [0, 0, 0, 0],
        }
    )


def test_single_device_sigma_filter(simple_device_infos, simple_df_processed):
    (mask_filters, mask_filters_A, mask_filters_B, mask_dict, filters_str) = post_process(
        simple_device_infos, simple_df_processed.copy(), {}
    )

    # The outlier (100) should be filtered out
    assert mask_filters.sum() == 3
    assert "dev1_param" in mask_dict
    assert filters_str["dev1_param"] == "1sigma"
    assert simple_df_processed["dev1_param"].apply(lambda x: x * 2).equals(simple_df_processed["dev1_param"] * 2)


def test_dual_filter_list():
    device_infos = [{"name": "dev1", "value": "param", "analysis_type": "circuit", "filter": ["1sigma", "x < 30"]}]
    df_processed = pd.DataFrame({"dev1_param": [10, 12, 14, 100], "die_x": [0, 1, 2, 3], "die_y": [0, 0, 0, 0]})

    mask_filters, mask_A, mask_B, mask_dict, filters_str = post_process(device_infos, df_processed.copy(), {})

    assert "dev1_param_A" in mask_dict
    assert "dev1_param_B" in mask_dict
    assert filters_str["dev1_param_A"] == "1sigma"
    assert filters_str["dev1_param_B"] == "x < 30"
    assert mask_A.sum() == 3  # 100 fails 1sigma
    assert mask_B.sum() == 3  # 100 fails x < 30
    # Single `filter` not applied globally when list is used
    assert mask_filters.all()


def test_multidevice_filter():
    device_infos = [{"name": "md", "value": "param", "analysis_type": "multi-devices", "filter": "x < 5"}]

    df_processed = pd.DataFrame({"md_mean_param": [1, 2, 3], "die_x": [0, 1, 2], "die_y": [0, 0, 0]})

    # Each row in multidevice df has a set of values
    dfs_multidevices = {
        "md_param": pd.DataFrame(
            [[1, 2, 3], [1, 2, 4], [1, 6, 7]], index=pd.MultiIndex.from_tuples([(0, 0), (1, 0), (2, 0)], names=["die_x", "die_y"])
        )
    }

    mask_filters, _, _, mask_dict, filters_str = post_process(device_infos, df_processed.copy(), dfs_multidevices)

    assert mask_filters.tolist() == [True, True, False]
    # assert "md_param" in mask_dict
    # assert filters_str["md_param"] == "x < 5"


def test_invalid_filter_type():
    device_infos = [{"name": "dev1", "value": "param", "analysis_type": "circuit", "filter": {"bad": "format"}}]
    df_processed = pd.DataFrame({"dev1_param": [1, 2, 3], "die_x": [0, 1, 2], "die_y": [0, 0, 0]})

    with pytest.raises(ValueError, match="device_info\\['filter'] must be a string or a list"):
        post_process(device_infos, df_processed.copy(), {})


def test_parse_id_expression_range():
    assert _parse_id_expression("1:3", 5) == [1, 2]


def test_parse_id_expression_open_end():
    assert _parse_id_expression("2:", 4) == [2, 3]


def test_parse_id_expression_single():
    assert _parse_id_expression("0", 5) == [0]


def test_parse_id_expression_invalid_range():
    with pytest.raises(ValueError):
        _parse_id_expression("3:1", 5)


def test_parse_id_expression_out_of_bounds():
    with pytest.raises(ValueError):
        _parse_id_expression("10", 5)


def test_extract_single_column(dummy_wafer_df, dummy_device_infos):
    result = _extract_columns_by_id(dummy_wafer_df, dummy_device_infos, "1")
    expected = pd.Series([4, 5, 6], name="dev1_param")
    assert_series_equal(result, expected)


def test_extract_multiple_columns(dummy_wafer_df, dummy_device_infos):
    result = _extract_columns_by_id(dummy_wafer_df, dummy_device_infos, "0:2")
    assert result.shape == (3, 2)
    assert list(result.columns) == ["dev0_param", "dev1_param"]


def test_extract_invalid_column(dummy_wafer_df, dummy_device_infos):
    df = dummy_wafer_df.drop(columns=["dev1_param"])
    with pytest.raises(ValueError, match="Missing columns"):
        _extract_columns_by_id(df, dummy_device_infos, "1")


# ---------------------
# apply_function_str
# ---------------------


def test_apply_function_str(dummy_wafer_df, dummy_device_infos):
    func = "fom = a[0] + a[1]"
    result = _apply_function_str(func, dummy_wafer_df, dummy_device_infos)
    expected = dummy_wafer_df["dev0_param"] + dummy_wafer_df["dev1_param"]
    assert_series_equal(result, expected, check_dtype=False)


# ---------------------
# apply_overall_ranking
# ---------------------


def test_apply_overall_ranking_no_fom(base_ranking_df):
    df_processed, df_rank, device_infos = base_ranking_df
    fom_name, result_df = apply_overall_ranking(None, df_processed.copy(), df_rank.copy(), device_infos)

    assert "ranking_overall" in result_df.columns
    assert result_df["ranking_overall"].tolist() == [2, 1, 3]
    assert fom_name is None


def test_apply_overall_ranking_with_fom(base_ranking_df):
    df_processed, df_rank, device_infos = base_ranking_df
    overall_fom = {"function": "fom = a[0] * 2", "name": "custom_fom"}
    fom_name, result_df = apply_overall_ranking(overall_fom, df_processed.copy(), df_rank.copy(), device_infos)

    assert "custom_fom" in result_df.columns
    assert "ranking_overall" in result_df.columns
    assert fom_name == "custom_fom"


def test_identify_failures_basic():
    df_processed = pd.DataFrame({"dummy_col": range(5)})

    mask_filters_dict = {
        "filter_1": pd.Series([True, False, True, False, True]),
        "filter_2": pd.Series([True, True, False, False, True]),
        # Should be ignored
        "filter_3_A": pd.Series([False, False, False, False, False]),
    }

    failed_keys, filters_dict, device_map = identify_failures(df_processed, mask_filters_dict)

    # Step 1: Check that keys were assigned
    assert set(filters_dict.keys()) == {"a", "b"}
    assert filters_dict["a"][0] == "filter_1"
    assert filters_dict["b"][0] == "filter_2"

    # Step 2: Check failed keys per row
    assert failed_keys == [
        "",  # passed both
        "a",  # failed filter_1
        "b",  # failed filter_2
        "ab",  # failed both
        "",  # passed both
    ]

    # Step 3: Check device_map formatting
    expected_map = "a: filter_1\nb: filter_2"
    assert device_map == expected_map


def test_identify_failures_all_pass():
    df_processed = pd.DataFrame(index=range(3))
    mask_filters_dict = {
        "filter_X": pd.Series([True, True, True]),
        "filter_Y_A": pd.Series([False, False, False]),  # should be ignored
    }

    failed_keys, filters_dict, device_map = identify_failures(df_processed, mask_filters_dict)

    assert failed_keys == ["", "", ""]
    assert set(filters_dict.keys()) == {"a"}
    assert filters_dict["a"][0] == "filter_X"
    assert device_map == "a: filter_X"


def test_identify_failures_all_fail():
    df_processed = pd.DataFrame(index=range(2))
    mask_filters_dict = {"flt_1": pd.Series([False, False]), "flt_2": pd.Series([False, False])}

    failed_keys, filters_dict, device_map = identify_failures(df_processed, mask_filters_dict)

    assert failed_keys == ["ab", "ab"]
    assert device_map == "a: flt_1\nb: flt_2"


def test_minimize_ranking(device_rank_dataframes):
    df_processed, df_rank, device_ranking_mask = device_rank_dataframes

    device_infos = [{"name": "dev1", "value": "param1", "sort_direction": "minimize", "analysis_type": "circuit"}]

    apply_device_ranking(device_infos, df_processed, df_rank, device_ranking_mask)

    expected_ranking = pd.Series([1.0, 2.0, np.nan, np.nan, np.nan], name="ranking_dev1_param1")

    assert "ranking_dev1_param1" in df_rank.columns
    assert_series_equal(df_rank["ranking_dev1_param1"], expected_ranking, check_dtype=False)


def test_maximize_ranking_with_param_select(device_rank_dataframes):
    df_processed, df_rank, device_ranking_mask = device_rank_dataframes

    device_infos = [
        {"name": "dev2", "parameter_select": {"circuit_key": "paramX"}, "sort_direction": "maximize", "analysis_type": "circuit"}
    ]

    apply_device_ranking(device_infos, df_processed, df_rank, device_ranking_mask)

    expected_ranking = pd.Series([2.0, 3.0, None, 1.0, None], name="ranking_dev2_paramX")

    assert "ranking_dev2_paramX" in df_rank.columns
    pd.testing.assert_series_equal(df_rank["ranking_dev2_paramX"], expected_ranking)


def test_ignore_device_with_none_sort_direction(device_rank_dataframes):
    df_processed, df_rank, device_ranking_mask = device_rank_dataframes

    device_infos = [{"name": "dev1", "value": "param1", "sort_direction": None, "analysis_type": "circuit"}]

    original_cols = df_rank.columns.tolist()
    apply_device_ranking(device_infos, df_processed, df_rank, device_ranking_mask)

    # No new column should be added
    assert df_rank.columns.tolist() == original_cols


def test_all_true_filters(base_dataframe):
    mask_filters = pd.Series([True, True, True, True, True])
    mask_filters_A = pd.Series([True, False, False, False, False])
    mask_filters_B = pd.Series([False, True, False, False, False])

    result, _ = apply_binning(mask_filters, mask_filters_A, mask_filters_B, base_dataframe.copy())

    expected_bins = pd.Series(["A", "B", "C", "C", "C"], name="bin")
    expected_priorities = pd.Series([1, 2, 3, 3, 3], name="bin_priority")

    assert_series_equal(result["bin"], expected_bins)
    assert_series_equal(result["bin_priority"], expected_priorities)


def test_none_filters_A_B(base_dataframe):
    mask_filters = pd.Series([True, False, True, False, True])

    result, _ = apply_binning(mask_filters, None, None, base_dataframe.copy())

    expected_bins = pd.Series(["A", "C", "A", "C", "A"], name="bin")
    expected_priorities = pd.Series([1, 3, 1, 3, 1], name="bin_priority")

    assert_series_equal(result["bin"], expected_bins)
    assert_series_equal(result["bin_priority"], expected_priorities)


def test_no_matches_for_A_or_B(base_dataframe):
    mask_filters = pd.Series([True, True, True, True, True])
    mask_filters_A = pd.Series([False, False, False, False, False])
    mask_filters_B = pd.Series([False, False, False, False, False])

    result, _ = apply_binning(mask_filters, mask_filters_A, mask_filters_B, base_dataframe.copy())

    expected_bins = pd.Series(["C", "C", "C", "C", "C"], name="bin")
    expected_priorities = pd.Series([3, 3, 3, 3, 3], name="bin_priority")

    assert_series_equal(result["bin"], expected_bins)
    assert_series_equal(result["bin_priority"], expected_priorities)


def test_partial_match_for_B(base_dataframe):
    mask_filters = pd.Series([True, True, True, True, True])
    mask_filters_A = pd.Series([True, True, False, False, False])
    mask_filters_B = pd.Series([False, True, True, False, False])

    result, _ = apply_binning(mask_filters, mask_filters_A, mask_filters_B, base_dataframe.copy())

    expected_bins = pd.Series(["A", "A", "B", "C", "C"], name="bin")
    expected_priorities = pd.Series([1, 1, 2, 3, 3], name="bin_priority")

    assert_series_equal(result["bin"], expected_bins)
    assert_series_equal(result["bin_priority"], expected_priorities)


def compare_analysis_outputs(a: AnalysisFunctionOutput, b: AnalysisFunctionOutput) -> bool:
    """
    Compares two AnalysisFunctionOutput objects by value, ignoring
    reference-based attributes.
    """
    return (
        a.output == b.output
        and a.meta == b.meta
        and a.is_bad == b.is_bad
        and a.is_por == b.is_por
        and a.measurement_id == b.measurement_id
        and a.die_id == b.die_id
        and a.wafer_id == b.wafer_id
        and a.run_id == b.run_id
        and a.subassembly_id == b.subassembly_id
        and a.dataset_id == b.dataset_id
    )


def compare_screening(*args, **kwargs):
    result_a = circuit_screening(*args, **kwargs)
    result_b = circuit_screening_refactor(*args, **kwargs)
    return compare_analysis_outputs(result_a, result_b)


def create_app():
    """Factory function to create and configure the Flask app."""
    app = Flask(__name__)
    load_dotenv()

    # Configure the read-only database
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ["MASKHUB_DB"]
    # Optional, but recommended to disable track modifications for performance
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # Initialize SQLAlchemy
    db.init_app(app)

    return app


@pytest.mark.skip(reason="does not need to run on pipeline")
def test_circuit_screening(app_with_replica):
    device_infos_8144 = []
    for i in range(1, 3):
        device_infos_8144.append(
            {
                "is_device_name": True,
                "name": f"STANDALONE_RAC_COPY_L147p0_G305_RT_COPY_{i}",
                "analysis": "standalone_splitter_2x2",
                "value": "signal_cross_power_fraction",
                "function": None,
                "filter": None,
                "sort_direction": "maximize",
                "analysis_type": "default",
                "priority": 1,
            },
        )

    assert compare_screening(
        wafer_id=8144,
        subdie_name="MUX64",
        run_ids=[51525],
        overall_fom={
            "name": "rms",
            "function": ("s = np.sqrt((a[0:].mean(axis=1) - 0.5)**2 + a[0:].std(axis=1)**2) \nN = 8 \nfom = -10*np.log10(2 * N * s**2)"),
            "ascending": True,
            "filter": None,
        },
        device_infos=device_infos_8144,
    )

    assert compare_screening(
        wafer_id=7520,
        subdie_name="HSPS",
        run_ids=[41063, 41142, 41869],
        device_infos=[
            {
                "is_device_name": True,
                "name": "WG_CBAND_RING_DB_DIG2_TCRYO",
                "analysis": "ring_bs",
                "value": "w0_THz",
                "function": "round(299_792_458/x/1e3-2.45-1560.61, 3)",
                "filter": "-3 < x < -0.5",
                "sort_direction": "maximize",
                "analysis_type": "default",
                "interp_info": {
                    "test": [21496.171, 28349.516],
                    "circuit": [5751, 26956],
                    "die_length_x": 25_790,
                    "die_length_y": 32_790,
                },
                "priority": 1,
            },
            {
                "is_device_name": False,
                "name": ["HPS_E1_SOURCE"],
                "analysis": "resistorIV",
                "value": "resistance",
                "sort_direction": None,
                "function": None,
                "filter": "3sigma",
                "analysis_type": "multi-devices",
            },
            {
                "is_device_name": True,
                "name": ["AMZI_O1_APOG"],
                "analysis": "EO_resonance_shift",
                "value": "EO_slope",
                "function": None,
                "filter": "1sigma",
                "sort_direction": "minimize",
                "analysis_type": "default",
                "parameter_select": {"optical_in": 1, "optical_out": 4},
            },
        ],
    )

    device_infos = []

    for idx in range(8):
        device_infos.append(
            {
                "name": "OPCM_WG350_COPY_" + str(idx),
                "value": "t",
                "filter": "3sigma",
                "analysis": "opcm_poly",
                "function": None,
                "analysis_type": "default",
                "sort_direction": None,
                "is_device_name": False,
            },
        )

    device_infos.extend(
        [
            {
                "name": "DCCM_1P1UM_V1_1560_L17826_G700",
                "value": "herald_cross_power_fraction",
                "filter": "3sigma",
                "analysis": "standalone_splitter_2x2",
                "function": None,
                "analysis_type": "default",
                "sort_direction": None,
                "is_device_name": True,
            },
            {
                "name": "DCCM_1P1UM_V1_1560_L7259_G700",
                "value": "herald_cross_power_fraction",
                "filter": "3sigma",
                "analysis": "standalone_splitter_2x2",
                "function": None,
                "analysis_type": "default",
                "sort_direction": None,
                "is_device_name": True,
            },
            {
                "name": "DCCM_1P1UM_V1_1560_L3711_G700",
                "value": "herald_cross_power_fraction",
                "filter": "3sigma",
                "analysis": "standalone_splitter_2x2",
                "function": None,
                "analysis_type": "default",
                "sort_direction": None,
                "is_device_name": True,
            },
            {
                "name": "DCCM_1P1UM_V2_1560_L14381_G840",
                "value": "herald_cross_power_fraction",
                "filter": "3sigma",
                "analysis": "standalone_splitter_2x2",
                "function": None,
                "analysis_type": "default",
                "sort_direction": None,
                "is_device_name": True,
            },
            {
                "name": "DCCM_1P1UM_V3_1560_L5506_G990",
                "value": "herald_cross_power_fraction",
                "filter": "3sigma",
                "analysis": "standalone_splitter_2x2",
                "function": None,
                "analysis_type": "default",
                "sort_direction": None,
                "is_device_name": True,
            },
            {
                "name": "AMZI_WDM_0_COPY_0",
                "value": "pulse_extinction",
                "filter": "x<-25",
                "analysis": "amzi_bandwidth",
                "function": None,
                # 'priority': 1,
                "analysis_type": "default",
                "sort_direction": "minimize",
                "is_device_name": True,
            },
            {
                "name": "AMZI_WDM_0_COPY_1",
                "value": "pulse_extinction",
                "filter": "x<-25",
                "analysis": "amzi_bandwidth",
                "function": None,
                "analysis_type": "default",
                "sort_direction": "minimize",
                "is_device_name": True,
            },
        ]
    )
