"""
Test Runner Blueprint - Handle test sweep execution
"""

from flask import Blueprint, jsonify, request
from webapp.services.test_engine import test_engine

test_runner_bp = Blueprint('test_runner', __name__)


@test_runner_bp.route('/start', methods=['POST'])
def start_test():
    """Start test sweep"""
    print("[API] /test/start endpoint called")
    data = request.get_json()
    print(f"[API] Request data: {data}")

    pump_pairs = data.get('pump_pairs', [])
    signal_powers = data.get('signal_powers', [])

    print(f"[API] pump_pairs: {pump_pairs}")
    print(f"[API] signal_powers: {signal_powers}")

    if not pump_pairs or not signal_powers:
        print("[API] ERROR: Missing pump_pairs or signal_powers")
        return jsonify({
            'success': False,
            'error': 'Missing pump_pairs or signal_powers'
        }), 400

    # Start test in background thread
    print("[API] Starting test engine...")
    try:
        test_id = test_engine.start_test(pump_pairs, signal_powers)
        print(f"[API] Test started with ID: {test_id}")

        return jsonify({
            'success': True,
            'test_id': test_id,
            'total_points': len(pump_pairs) * len(signal_powers)
        })
    except Exception as e:
        import traceback
        print(f"[API] ERROR starting test: {e}")
        print(traceback.format_exc())
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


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
