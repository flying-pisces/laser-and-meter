#!/usr/bin/env python3
"""
Unified Launcher for Multi-Instrument Laser Characterization System

Usage:
    python main.py           # Launch web GUI (default)
    python main.py --web     # Launch web GUI explicitly
    python main.py --tk      # Launch Tkinter GUI

Features:
- 5 instruments: 2 pump lasers, 1 signal laser, 2 power meters
- Real-time data visualization
- MaskHub integration for data upload
- Automated test sweeps with progress tracking
"""

import sys
import argparse


def main():
    """Main entry point with argument parsing"""
    parser = argparse.ArgumentParser(
        description='Multi-Instrument Laser Characterization System',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py           Launch web GUI (default)
  python main.py --web     Launch web GUI explicitly
  python main.py --tk      Launch Tkinter GUI
  python main.py --port 8080  Change web server port (default: 5000)
        """
    )

    parser.add_argument(
        '--web',
        action='store_true',
        help='Launch web-based GUI (default)'
    )

    parser.add_argument(
        '--tk',
        action='store_true',
        help='Launch Tkinter desktop GUI'
    )

    parser.add_argument(
        '--port',
        type=int,
        default=5000,
        help='Port for web server (default: 5000)'
    )

    parser.add_argument(
        '--host',
        type=str,
        default='127.0.0.1',
        help='Host for web server (default: 127.0.0.1)'
    )

    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable debug mode'
    )

    args = parser.parse_args()

    # Determine which GUI to launch
    # Default is web GUI unless --tk is specified
    use_tkinter = args.tk

    if use_tkinter:
        print("=" * 60)
        print("Launching Tkinter Desktop GUI...")
        print("=" * 60)
        launch_tkinter_gui()
    else:
        print("=" * 60)
        print("Launching Web-based GUI...")
        print(f"Server will be available at: http://{args.host}:{args.port}")
        print("=" * 60)
        launch_web_gui(host=args.host, port=args.port, debug=args.debug)


def launch_tkinter_gui():
    """Launch the Tkinter desktop GUI"""
    try:
        from main_tk import ComprehensiveTestGUI

        print("\nStarting Tkinter GUI application...")
        print("NOTE: Close the GUI window to exit.\n")

        app = ComprehensiveTestGUI()
        app.run()

    except ImportError as e:
        print(f"Error: Failed to import Tkinter GUI: {e}")
        print("Make sure main_tk.py exists and all dependencies are installed.")
        sys.exit(1)
    except Exception as e:
        print(f"Error launching Tkinter GUI: {e}")
        sys.exit(1)


def launch_web_gui(host='127.0.0.1', port=5000, debug=False):
    """Launch the Flask web-based GUI"""
    try:
        from webapp.app import create_app, socketio

        print("\nStarting Flask web server...")
        print(f"Open your browser and navigate to: http://{host}:{port}")
        print("Press Ctrl+C to stop the server.\n")

        app = create_app()

        # Run with SocketIO for real-time updates
        socketio.run(
            app,
            host=host,
            port=port,
            debug=debug,
            use_reloader=debug,
            log_output=True
        )

    except ImportError as e:
        print(f"Error: Failed to import web GUI: {e}")
        print("\nMake sure the webapp package is installed:")
        print("  pip install flask flask-socketio python-socketio eventlet")
        print("\nOr check that webapp/app.py exists.")
        sys.exit(1)
    except Exception as e:
        print(f"Error launching web GUI: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
