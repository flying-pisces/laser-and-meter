# Laser Characterization System - Dual GUI Architecture

## Overview

The laser characterization system now supports **TWO GUI modes**:
1. **Web-based GUI** (default) - Modern browser interface
2. **Tkinter Desktop GUI** - Original desktop application

## Quick Start

### Launch Web GUI (Default)
```bash
python main.py
# Opens server at http://127.0.0.1:5000
```

### Launch Tkinter GUI
```bash
python main.py --tk
```

### Custom Port for Web GUI
```bash
python main.py --port 8080
```

## Architecture

```
main.py (Unified Launcher)
├── --web (default)    → webapp/app.py (Flask + SocketIO)
└── --tk               → main_tk.py (Tkinter)
```

## Web GUI Features

### Pages
1. **Dashboard** (`/`) - Instrument status + real-time readings
2. **Test Config** (`/config`) - Configure and start test sweeps
3. **Live Plot** (`/live`) - Real-time Plotly.js visualization

### Technology Stack
- **Backend**: Flask 3.x
- **Real-time**: Flask-SocketIO (WebSocket)
- **Frontend**: Bootstrap 5 + HTMX
- **Plotting**: Plotly.js
- **Styling**: Custom CSS

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/instruments/connect` | POST | Connect all instruments |
| `/instruments/disconnect` | POST | Disconnect all instruments |
| `/instruments/status` | GET | Get connection status |
| `/instruments/readings` | GET | Get latest readings |
| `/test/start` | POST | Start test sweep |
| `/test/stop` | POST | Stop running test |
| `/test/status` | GET | Get test status |
| `/api/export/csv` | GET | Download CSV |
| `/api/export/excel` | GET | Download Excel |
| `/api/plot-data` | GET | Get plot data (JSON) |

### WebSocket Events

**Client → Server:**
- `connect` - Client connected
- `disconnect` - Client disconnected
- `request_readings` - Request latest instrument readings

**Server → Client:**
- `instrument_status` - Instrument connection status update
- `readings_update` - Real-time instrument readings (500ms interval)
- `test_status` - Test status messages
- `test_progress` - Test progress with data point
- `test_complete` - Test finished notification
- `test_error` - Test error notification

## File Structure

```
webapp/
├── __init__.py
├── app.py                          # Flask application factory
├── blueprints/
│   ├── instruments.py              # Instrument endpoints
│   ├── test_runner.py              # Test execution endpoints
│   └── data_api.py                 # Data export endpoints
├── services/
│   ├── instrument_manager.py       # Singleton instrument manager
│   └── test_engine.py              # Test execution engine
├── templates/
│   ├── base.html                   # Base template
│   ├── index.html                  # Dashboard
│   ├── test_config.html            # Test configuration
│   ├── live_plot.html              # Live plotting
│   ├── 404.html
│   └── 500.html
└── static/
    └── css/
        └── main.css                # Custom styles
```

## Installation

### Install Web Dependencies
```bash
pip install -r requirements-web.txt
```

### Required Packages
- Flask==3.0.0
- Flask-SocketIO==5.3.5
- python-socketio==5.10.0
- eventlet==0.33.3
- openpyxl==3.1.2
- (plus existing instrument driver dependencies)

## Usage Examples

### Launch with Debug Mode
```bash
python main.py --debug
```

### Launch on Custom Host/Port
```bash
python main.py --host 0.0.0.0 --port 8080
# Accessible at http://YOUR_IP:8080
```

### Launch Tkinter GUI
```bash
python main.py --tk
```

## How It Works

### 1. Instrument Manager Service
- Singleton pattern manages all 5 instruments
- Background thread updates readings every 500ms
- Thread-safe access with locks
- Broadcasts updates via WebSocket

### 2. Test Engine Service
- Manages test sweep execution in background thread
- Emits real-time progress updates via WebSocket
- Thread-safe state management
- Automatic laser safety (enable before test, disable after)

### 3. Flask Application
- Modular blueprint architecture
- SocketIO for bi-directional communication
- RESTful API for data access
- Server-side rendering with Jinja2

### 4. Frontend
- Bootstrap 5 responsive design
- HTMX for dynamic updates (minimal JS)
- Plotly.js for interactive plots
- WebSocket client for real-time data

## Benefits of Web GUI

✅ **Accessibility** - Access from any device with browser
✅ **Multi-user** - Multiple clients can view simultaneously
✅ **Modern UI** - Responsive Bootstrap design
✅ **No Installation** - No Tkinter/matplotlib dependencies on client
✅ **Remote Access** - Can be accessed over network
✅ **Real-time** - WebSocket for instant updates
✅ **Interactive Plots** - Plotly.js zoom/pan/hover

## Benefits of Tkinter GUI

✅ **Standalone** - No server required
✅ **Local Only** - More secure for sensitive equipment
✅ **Familiar** - Existing workflow preserved
✅ **Matplotlib** - Full matplotlib plot features
✅ **Offline** - No network dependency

## Migration Notes

- Tkinter GUI code preserved in `main_tk.py`
- All instrument drivers shared between both GUIs
- Test logic identical in both versions
- Data format compatible between both GUIs

## Troubleshooting

### Web GUI Won't Start
```bash
# Check if port is in use
netstat -an | findstr 5000

# Try different port
python main.py --port 8080
```

### Can't Connect to Instruments
- Ensure instruments are powered on
- Check VISA resources: `python -c "import pyvisa; print(pyvisa.ResourceManager().list_resources())"`
- Try Tkinter GUI to isolate issue: `python main.py --tk`

### WebSocket Not Connecting
- Check browser console for errors (F12)
- Verify eventlet is installed: `pip show eventlet`
- Try with `--debug` flag to see server logs

## Future Enhancements

- [ ] MaskHub upload integration in web GUI
- [ ] Historical data browser
- [ ] Multi-user authentication
- [ ] Configuration file upload
- [ ] Advanced plot customization
- [ ] Export test reports (PDF)
- [ ] Scheduled/automated tests

## Development

### Run in Debug Mode
```bash
python main.py --debug
# Auto-reloads on file changes
```

### Add New Endpoint
1. Create route in appropriate blueprint (`webapp/blueprints/`)
2. Update template if needed (`webapp/templates/`)
3. Add WebSocket event handler if real-time update needed

### Test Backend Only
```bash
python -c "from webapp.app import create_app; app = create_app(); print(app.url_map)"
```

## License

Same as main project.

---

**For more information, see:**
- `CLAUDE.md` - Overall project documentation
- `MASKHUB_INTEGRATION_SUMMARY.md` - MaskHub integration details
- `main.py` - Launcher source code
- `webapp/app.py` - Flask application source
