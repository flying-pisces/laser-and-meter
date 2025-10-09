"""
Data API Blueprint - Handle data export and download
"""

from flask import Blueprint, jsonify, send_file, request
import pandas as pd
import io
from datetime import datetime
from webapp.services.test_engine import test_engine

data_api_bp = Blueprint('data_api', __name__)


@data_api_bp.route('/export/csv', methods=['GET'])
def export_csv():
    """Export test data as CSV"""
    data = test_engine.get_test_data()

    if not data:
        return jsonify({'error': 'No data available'}), 404

    df = pd.DataFrame(data)

    # Create CSV in memory
    output = io.StringIO()
    df.to_csv(output, index=False)
    output.seek(0)

    # Send file
    filename = f"laser_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

    return send_file(
        io.BytesIO(output.getvalue().encode()),
        mimetype='text/csv',
        as_attachment=True,
        download_name=filename
    )


@data_api_bp.route('/export/excel', methods=['GET'])
def export_excel():
    """Export test data as Excel"""
    data = test_engine.get_test_data()

    if not data:
        return jsonify({'error': 'No data available'}), 404

    df = pd.DataFrame(data)

    # Create Excel in memory
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='Test Results')

    output.seek(0)

    # Send file
    filename = f"laser_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=filename
    )


@data_api_bp.route('/plot-data', methods=['GET'])
def get_plot_data():
    """Get plot data in JSON format for Plotly"""
    data = test_engine.get_test_data()

    if not data:
        return jsonify({'error': 'No data available'}), 404

    df = pd.DataFrame(data)

    # Format for Plotly
    plot_data = {
        'meter1': {
            'x': df.index.tolist(),
            'y': df.get('meter1_power_dbm', []).tolist(),
            'type': 'scatter',
            'mode': 'lines+markers',
            'name': 'Meter 1 (N7748C)'
        },
        'meter2': {
            'x': df.index.tolist(),
            'y': df.get('meter2_power_dbm', []).tolist(),
            'type': 'scatter',
            'mode': 'lines+markers',
            'name': 'Meter 2 (PM100USB)'
        }
    }

    return jsonify(plot_data)
