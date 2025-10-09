
from flask import Flask

from maskhub.models import db
from circuit_screening import circuit_screening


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

device_infos_8144 = []
for i in range(1, 3):
    device_infos_8144.append(
        {
            'is_device_name': True,
            'name': f"STANDALONE_RAC_COPY_L147p0_G305_RT_COPY_{i}",
            'analysis': 'standalone_splitter_2x2',
            'value': 'signal_cross_power_fraction',
            'function': None,
            'filter': None,
            'sort_direction': 'maximize',
            'analysis_type': 'default',
            'priority': 1,
        },
    )

with app.app_context():

    circuit_screening(
        wafer_id=8144,
        subdie_name="MUX64",
        run_ids=[51525],
        overall_fom={
            "name": "rms",
            "function": (
                "s = np.sqrt((a[0:].mean(axis=1) - 0.5)**2 + a[0:].std(axis=1)**2) \n"
                "N = 8 \n"
                "fom = -10*np.log10(2 * N * s**2)"
            ),
            "ascending": True,
            "filter": None
        },
        device_infos=device_infos_8144
    )

    circuit_screening(
        wafer_id=7520,
        subdie_name='HSPS',
        run_ids=[41063, 41142, 41869],
        device_infos=[
            {
                'is_device_name': True,
                'name': 'WG_CBAND_RING_DB_DIG2_TCRYO',
                'analysis': 'ring_bs',
                'value': 'w0_THz',
                'function': 'round(299_792_458/x/1e3-2.45-1560.61, 3)',
                'filter': '-3 < x < -0.5',
                'sort_direction': 'maximize',
                'analysis_type': 'default',
                "interp_info": {
                    'test': [21496.171, 28349.516],
                    'circuit': [5751, 26956],
                    'die_length_x': 25_790,
                    'die_length_y': 32_790
                },
                'priority': 1
            },
            {
                'is_device_name': False,
                'name': ['HPS_E1_SOURCE'],
                'analysis': 'resistorIV',
                'value': 'resistance',
                'sort_direction': None,
                'function': None,
                'filter': '3sigma',
                'analysis_type': 'multi-devices'
            },
            {
                'is_device_name': True,
                'name': ['AMZI_O1_APOG'],
                'analysis': 'EO_resonance_shift',
                'value': 'EO_slope',
                'function': None,
                'filter': '1sigma',
                'sort_direction': 'minimize',
                'analysis_type': 'default',
                'parameter_select': {'optical_in': 1, 'optical_out': 4},
            }
        ]
    )
