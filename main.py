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
import os
import argparse
import subprocess
import time
import webbrowser
import threading


def cleanup_existing_processes():
    """
    Kill any existing Python processes to free up resources and ports.
    This prevents 'port already in use' errors and instrument conflicts.
    """
    print("Checking for existing Python processes...")

    if sys.platform == 'win32':
        try:
            # Get current process ID to avoid killing ourselves
            current_pid = os.getpid()

            # Use tasklist to find Python processes
            result = subprocess.run(
                ['tasklist', '/FI', 'IMAGENAME eq python.exe', '/FO', 'CSV', '/NH'],
                capture_output=True,
                text=True,
                timeout=5
            )

            if result.returncode == 0 and result.stdout:
                lines = result.stdout.strip().split('\n')
                python_processes = []

                for line in lines:
                    if 'python.exe' in line.lower():
                        parts = line.split(',')
                        if len(parts) >= 2:
                            try:
                                pid = int(parts[1].strip('"'))
                                if pid != current_pid:
                                    python_processes.append(pid)
                            except ValueError:
                                pass

                if python_processes:
                    print(f"Found {len(python_processes)} existing Python process(es). Cleaning up...")

                    # Kill other Python processes
                    subprocess.run(
                        ['taskkill', '/F', '/IM', 'python.exe', '/T'],
                        capture_output=True,
                        timeout=5
                    )

                    # Also kill pythonw.exe (headless)
                    subprocess.run(
                        ['taskkill', '/F', '/IM', 'pythonw.exe', '/T'],
                        capture_output=True,
                        timeout=5
                    )

                    time.sleep(1)  # Give processes time to terminate
                    print("[OK] Cleanup complete")
                else:
                    print("[OK] No conflicting processes found")

        except Exception as e:
            print(f"Warning: Could not check for existing processes: {e}")
            print("Continuing anyway...")

    else:
        # Linux/macOS - simpler approach
        try:
            subprocess.run(['pkill', '-f', 'python.*main.py'], capture_output=True, timeout=5)
            time.sleep(0.5)
        except Exception:
            pass


def main():
    """Main entry point with argument parsing"""
    parser = argparse.ArgumentParser(
        description='Multi-Instrument Laser Characterization System',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py              Launch web GUI (default, auto-cleanup)
  python main.py --web        Launch web GUI explicitly
  python main.py --tk         Launch Tkinter GUI
  python main.py --port 8080  Change web server port (default: 5000)
  python main.py --no-cleanup Skip cleanup of existing Python processes

Note: By default, the launcher will automatically kill any existing Python
      processes to free up ports and instrument resources. Use --no-cleanup
      to skip this behavior.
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

    parser.add_argument(
        '--no-cleanup',
        action='store_true',
        help='Skip automatic cleanup of existing Python processes'
    )

    args = parser.parse_args()

    # Clean up existing processes unless --no-cleanup flag is set
    if not args.no_cleanup:
        cleanup_existing_processes()
    else:
        print("Skipping automatic cleanup (--no-cleanup flag set)")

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
    """Launch the Flask web-based GUI with automatic browser opening"""
    try:
        from webapp.app import create_app, socketio

        print("\nStarting Flask web server...")
        url = f"http://{host}:{port}"
        print(f"Server URL: {url}")
        print("Press Ctrl+C to stop the server.\n")

        app = create_app()

        # Auto-open browser after a short delay (to ensure server is ready)
        def open_browser():
            time.sleep(1.5)  # Wait for server to start
            print(f"Opening browser at {url}...")
            try:
                # Try Chrome first, then fall back to default browser
                chrome_path = None
                if sys.platform == 'win32':
                    # Common Chrome paths on Windows
                    chrome_paths = [
                        r'C:\Program Files\Google\Chrome\Application\chrome.exe',
                        r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
                        os.path.expanduser(r'~\AppData\Local\Google\Chrome\Application\chrome.exe')
                    ]
                    for path in chrome_paths:
                        if os.path.exists(path):
                            chrome_path = path
                            break

                if chrome_path:
                    webbrowser.register('chrome', None, webbrowser.BackgroundBrowser(chrome_path))
                    webbrowser.get('chrome').open(url, new=2)
                else:
                    # Fall back to default browser
                    webbrowser.open(url, new=2)
            except Exception as e:
                print(f"Could not auto-open browser: {e}")
                print(f"Please manually open: {url}")

        # Start browser opener in background thread
        browser_thread = threading.Thread(target=open_browser, daemon=True)
        browser_thread.start()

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
