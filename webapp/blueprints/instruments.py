"""
Instruments Blueprint - Handle instrument connection and status
"""

from flask import Blueprint, jsonify, render_template
from flask_socketio import emit
from webapp.app import socketio
from webapp.services.instrument_manager import instrument_manager

instruments_bp = Blueprint('instruments', __name__)


@instruments_bp.route('/connect', methods=['POST'])
def connect_instruments():
    """Connect to all instruments"""
    results = instrument_manager.connect_all()

    # Start real-time updates
    instrument_manager.start_realtime_updates()

    # Emit status update via WebSocket
    socketio.emit('instrument_status', instrument_manager.get_status())

    return jsonify({
        'success': all(results.values()),
        'results': results,
        'status': instrument_manager.get_status()
    })


@instruments_bp.route('/disconnect', methods=['POST'])
def disconnect_instruments():
    """Disconnect all instruments"""
    instrument_manager.disconnect_all()

    return jsonify({
        'success': True,
        'status': instrument_manager.get_status()
    })


@instruments_bp.route('/status', methods=['GET'])
def get_status():
    """Get current instrument status"""
    return jsonify(instrument_manager.get_status())


@instruments_bp.route('/readings', methods=['GET'])
def get_readings():
    """Get latest instrument readings"""
    return jsonify(instrument_manager.get_readings())


@instruments_bp.route('/panel')
def instrument_panel():
    """Render instrument status panel component"""
    status = instrument_manager.get_status()
    return render_template('components/instrument_panel.html', status=status)


# WebSocket event handlers
@socketio.on('connect')
def handle_connect():
    """Client connected to WebSocket"""
    print("Client connected to WebSocket")
    emit('instrument_status', instrument_manager.get_status())


@socketio.on('disconnect')
def handle_disconnect():
    """Client disconnected from WebSocket"""
    print("Client disconnected from WebSocket")


@socketio.on('request_readings')
def handle_request_readings():
    """Client requesting latest readings"""
    emit('readings_update', instrument_manager.get_readings())


# Background task to broadcast real-time data
def broadcast_realtime_data():
    """Background task to send real-time data to all connected clients"""
    import time
    while True:
        time.sleep(0.5)  # Send updates every 500ms
        readings = instrument_manager.get_readings()
        socketio.emit('readings_update', readings, broadcast=True)
