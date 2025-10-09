"""
Test Runner Blueprint - Handle test sweep execution
"""

from flask import Blueprint, jsonify, request
from webapp.services.test_engine import test_engine

test_runner_bp = Blueprint('test_runner', __name__)


@test_runner_bp.route('/start', methods=['POST'])
def start_test():
    """Start test sweep"""
    data = request.get_json()

    pump_pairs = data.get('pump_pairs', [])
    signal_powers = data.get('signal_powers', [])

    if not pump_pairs or not signal_powers:
        return jsonify({
            'success': False,
            'error': 'Missing pump_pairs or signal_powers'
        }), 400

    # Start test in background thread
    test_id = test_engine.start_test(pump_pairs, signal_powers)

    return jsonify({
        'success': True,
        'test_id': test_id,
        'total_points': len(pump_pairs) * len(signal_powers)
    })


@test_runner_bp.route('/stop', methods=['POST'])
def stop_test():
    """Stop running test"""
    test_engine.stop_test()

    return jsonify({
        'success': True,
        'status': test_engine.get_status()
    })


@test_runner_bp.route('/status', methods=['GET'])
def get_test_status():
    """Get current test status"""
    return jsonify(test_engine.get_status())


@test_runner_bp.route('/data', methods=['GET'])
def get_test_data():
    """Get current test data"""
    return jsonify({
        'data': test_engine.get_test_data(),
        'status': test_engine.get_status()
    })
