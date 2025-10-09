import sys
from flask import Flask

from maskhub.models import db
from maskhub.analysis_functions.screening.main import circuit_screening_v2
# from maskhub.analysis_functions.trigger import trigger_circuit_screening


def create_app():
    """Factory function to create and configure the Flask app."""
    app = Flask(__name__)

    # Configure the read-only database
    app.config['SQLALCHEMY_DATABASE_URI'] = (
        "postgresql://readonly:porygon@sql.maskhub.psiquantum.lan/tmdb"
    )
    # Optional, but recommended to disable track modifications for performance
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # Initialize SQLAlchemy
    db.init_app(app)

    return app


app = create_app()

with app.app_context():

    # wafer_id = 9494
    # run_ids = [74121]
    #
    # analysis_configs = [
    #     {
    #         "id": "wg_w1100_loss",
    #         "function_name": "ring_loss_cutback",
    #         "device_group_name": ["RT_WG_W1100"],
    #         # "device_name": "RT_WG_W1100_G1700_Len1000000",
    #         "parameters": [
    #             'signal_loss',
    #         ]
    #     },
    # ]
    #
    # output = circuit_screening_v2(
    #     wafer_id=wafer_id,
    #     run_ids=run_ids,
    #     subdie_name=None,
    #     analysis_configs=analysis_configs,
    #     fom_netlist={
    #         0: [
    #             {
    #                 "name": "signal_loss",
    #                 "code": "fom_df = a['wg_w1100_loss'].df"
    #             }
    #         ]
    #     },
    #     bins=None,
    # )
    # sys.exit(0)

    # -----------------------------------------------------------------------
    # Example 1
    # -----------------------------------------------------------------------
    #
    # wafer_id = 9494
    # run_ids = [74121]
    #
    # analysis_configs = [
    #     {
    #         "id": "wg_w1100_loss",
    #         "function_name": "ring_bs",
    #         "device_group_name": ["RT_WG_W1100"],
    #         # "device_name": "RT_WG_W1100_G1700_Len1000000",
    #         "parameters": [
    #             'roundtrip_loss',
    #         ]
    #     },
    # ]
    # output = circuit_screening_v2(
    #     wafer_id=wafer_id,
    #     run_ids=run_ids,
    #     subdie_name=None,
    #     analysis_configs=analysis_configs,
    #     fom_netlist={
    #         0: [
    #             {
    #                 "name": "roundtrip_loss",
    #                 "code": "fom_df = a['wg_w1100_loss'].df"
    #             }
    #         ]
    #     },
    #     bins=None,
    # )
    # sys.exit(0)

    # -----------------------------------------------------------------------
    # Example 1
    # -----------------------------------------------------------------------

    wafer_id = 7520
    run_ids = [41063, 41142, 41869]
    subdie_name = "HSPS"

    analysis_configs = [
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
            "parameters": [
                "EO_slope",
                "optical_in",
                "optical_out"
            ],
        },
        {
            "id": 2,
            "function_name": "resistorIV",
            "device_group_name": "HPS_E1_SOURCE",
            "parameters": ["resistance"],
        },
        {
            "id": 3,
            "file_id": 24431,
        },
    ]
    fom_netlist = {
        "0": [
            {
                "name": "w0_THz",
                "code": "fom_df = a[0].df",
            },
            {
                "name": "EO_slope",
                "code": (
                    "fom_df = hf.filter_params("
                    "a[1].df,"
                    "param_select={'optical_in': 1, 'optical_out': 4}"
                    ")"
                )
            },
            {
                "name": "resistance_mean",
                "code": "fom_df = hf.multi_devices(a[2].df)",
            }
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
                )
            }
        ]
    }
    bins = {
        "A": "w0_THz < 192.1 and EO_slope < 1800 and resistance_mean > 1700 and downloaded_fom > 0",
        "B": "w0_THz < 193 and EO_slope < 1900 and (resistance_mean < 1700 or downloaded_fom < 0)",
    }
    output = circuit_screening_v2(
        wafer_id=wafer_id,
        run_ids=run_ids,
        subdie_name=subdie_name,
        analysis_configs=analysis_configs,
        fom_netlist=fom_netlist,
        bins=bins,
        save_debug=True,
    )
    # response = trigger_circuit_screening(
    #     wafer_id=wafer_id,
    #     run_ids=run_ids,
    #     subdie_name=subdie_name,
    #     analysis_configs=analysis_configs,
    #     fom_netlist=fom_netlist,
    #     bins=bins,
    # )
    # print(response)
    sys.exit(0)

    # -----------------------------------------------------------------------
    # Example 2
    # -----------------------------------------------------------------------

    wafer_id = 8818
    run_ids = [59316, 59926, 59145]
    subdie_name = "TEG_HSPS"

    circuit_screening_v2(
        wafer_id=wafer_id,
        run_ids=run_ids,
        subdie_name=subdie_name,
        analysis_configs=[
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
            },
        ],
        fom_netlist={
            "0": [
                {
                    "name": "lc_opcm_means",
                    "code": (
                        "df = hf.multi_devices(a['opcm'].df)\n"
                        "df['lc_opcm_means'] = 2 * df['w_mean'] + 3 * df['t_mean']\n"
                        "fom_df = df"
                    )
                },
                {
                    "name": "w_mean",
                    "code": "fom_df = hf.multi_devices(a['opcm'].df)",
                }
            ],
            "1": [
                {
                    "name": "stage2_fom",
                    "code": (
                        "df = fom[0,'lc_opcm_means'].df\n"
                        "df['stage2_fom'] = 2 * df['lc_opcm_means']\n"
                        "fom_df = df"
                    ),
                }
            ]
        },
        bins={
            "A": "0 < lc_opcm_means < 100 and 0 < w_mean < 3",
            "B": "0 < lc_opcm_means < 100 and 0 < w_mean < 5"
        },
        save_debug=True,
    )

    # -----------------------------------------------------------------------
    # Example 3
    # -----------------------------------------------------------------------

    wafer_id = 7519
    run_ids = [43790, 43817, 43889, 44004, 44015, 43869]
    subdie_name = "TEG_HSPS"

    circuit_screening_v2(
        wafer_id=wafer_id,
        run_ids=run_ids,
        subdie_name=subdie_name,
        analysis_configs=[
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
        fom_netlist={
            "0": [
                {
                    "name": "wl_c_nm_1",
                    "code": (
                        "df = a[0].df.sort_values(by=['die_x', 'die_y'])\n"
                        "df = hf.interp_on_test("
                            "df,"
                            "'w0_THz',"
                            "die_sizes_mm=(25.79, 32.79),"
                            "test_coords_mm=(3.25, 27.43),"
                            "device_coords_mm=(5.751, 26.96)"
                        ")\n"
                        "df['wl_c_nm_1'] = ("
                            "299_792_458 / df['w0_THz_interp'] / 1e3-2.45 - 1560.61"
                        ")\n"
                        "fom_df = df"
                    )
                },
                {
                    "name": "wl_c_nm_2",
                    "code": (
                        "df = a[1].df.sort_values(by=['die_x', 'die_y'])\n"
                        "df = hf.interp_on_test("
                            "df,"
                            "'w0_THz',"
                            "die_sizes_mm=(25.79, 32.79),"
                            "test_coords_mm=(10.41, 27.05),"
                            "device_coords_mm=(14.17, 27.05)"
                        ")\n"
                        "df['wl_c_nm_2'] = ("
                            "299_792_458 / (df['w0_THz_interp']+0.744*2) / 1e3 - 2.45 - 1547.68"
                        ")\n"
                        "fom_df = df"
                    ),
                },
            ],
        },
        bins={
            "A": "-2 < wl_c_nm_1 < 0 and -5 < wl_c_nm_2 < 0",
            "B": "-3 < wl_c_nm_1 < 0 and -7 < wl_c_nm_2 < 0",
            "C": "-4 < wl_c_nm_1 < 0 and -15 < wl_c_nm_2 < 0",
            "D": "-5 < wl_c_nm_1 < 0 and -20 < wl_c_nm_2 < 0"
        },
        save_debug=True,
    )
