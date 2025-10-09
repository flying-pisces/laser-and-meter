"""
Flask Application Factory for Laser Characterization Web GUI
"""

from flask import Flask, render_template
from flask_socketio import SocketIO
import os

# Initialize SocketIO
socketio = SocketIO(cors_allowed_origins="*", async_mode='eventlet')


def create_app(config=None):
    """Create and configure the Flask application"""

    app = Flask(__name__)

    # Configuration
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
    app.config['TEMPLATES_AUTO_RELOAD'] = True

    if config:
        app.config.update(config)

    # Auto-connect instruments on startup
    @app.before_first_request
    def auto_connect_instruments():
        """Automatically connect to all instruments when app starts"""
        from webapp.services.instrument_manager import instrument_manager

        print("Auto-connecting instruments...")
        try:
            results = instrument_manager.connect_all()
            connected_count = sum(1 for v in results.values() if v)
            print(f"Connected {connected_count}/{len(results)} instruments")

            # Start real-time updates
            instrument_manager.start_realtime_updates()
            print("Real-time updates started")
        except Exception as e:
            print(f"Warning: Auto-connect error: {e}")
            print("Continuing anyway - instruments can be connected manually")

    # Initialize SocketIO with app
    socketio.init_app(app)

    # Register blueprints
    from webapp.blueprints.instruments import instruments_bp
    from webapp.blueprints.test_runner import test_runner_bp
    from webapp.blueprints.data_api import data_api_bp

    app.register_blueprint(instruments_bp, url_prefix='/instruments')
    app.register_blueprint(test_runner_bp, url_prefix='/test')
    app.register_blueprint(data_api_bp, url_prefix='/api')

    # Main routes
    @app.route('/')
    def index():
        """Main dashboard page"""
        return render_template('index.html')

    @app.route('/config')
    def test_config():
        """Test configuration page"""
        return render_template('test_config.html')

    @app.route('/live')
    def live_plot():
        """Live plotting page"""
        return render_template('live_plot.html')

    @app.route('/health')
    def health():
        """Health check endpoint"""
        return {'status': 'ok', 'version': '1.0.0'}

    # Error handlers
    @app.errorhandler(404)
    def not_found(e):
        return render_template('404.html'), 404

    @app.errorhandler(500)
    def server_error(e):
        return render_template('500.html'), 500

    return app
