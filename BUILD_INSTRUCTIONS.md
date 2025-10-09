# Build Instructions

## Building Standalone .exe with PyInstaller

### Overview
The PyInstaller build creates a standalone Windows executable for the **Tkinter GUI** version of the Edge Coupling Station.

**Important**: The .exe builds from `main_tk.py` (Tkinter desktop GUI), NOT the web GUI.

### Quick Build

```bash
# Install PyInstaller (if not already installed)
pip install pyinstaller

# Build the .exe using the spec file
pyinstaller main.spec

# Output will be in dist/LaserTestSystem.exe
```

### What Gets Built

- **Source file**: `main_tk.py` (Tkinter desktop GUI)
- **Output**: `dist/LaserTestSystem.exe` (~80 MB standalone executable)
- **Includes**:
  - All instrument drivers (pump lasers, signal laser, power meters)
  - Thorlabs .NET DLL files for PM100USB
  - Tkinter GUI with matplotlib plotting
  - All Python dependencies bundled

### What Is Excluded

- Web GUI (`webapp/` directory and Flask dependencies)
- Test files
- Development tools

### Running the Built .exe

Simply double-click `dist/LaserTestSystem.exe` or run from command line:

```bash
cd dist
LaserTestSystem.exe
```

The Tkinter GUI will launch automatically with:
- Instrument status panel
- Real-time meter displays
- Test configuration UI
- Plotting capabilities

## Alternative: Running from Source

### Tkinter GUI (Desktop)
```bash
python main.py --tk
```

### Web GUI (Browser-based)
```bash
python main.py          # Default: web GUI on http://127.0.0.1:5000
python main.py --web    # Explicit web GUI
```

## File Structure

```
main.py           - Unified launcher (defaults to web GUI)
main_tk.py        - Tkinter GUI source (used for .exe build)
main.spec         - PyInstaller spec file (builds from main_tk.py)
dist/             - Build output directory
    LaserTestSystem.exe  - Standalone executable
```

## Troubleshooting

### Build fails with missing modules
- Ensure all dependencies are installed: `pip install -r requirements-web.txt`
- Check that Thorlabs DLL files exist in `Python-Driver-for-Thorlabs-power-meter/`

### .exe won't run
- Make sure all instruments are connected
- Check that Windows Defender/antivirus isn't blocking the .exe
- Run from command line to see error messages

### Wrong GUI launches
- The .exe always launches the Tkinter GUI (from main_tk.py)
- To use the web GUI, run from source: `python main.py`

## Development Notes

When updating the application:
1. Make changes to `main_tk.py` for Tkinter GUI
2. Make changes to `webapp/` for web GUI
3. Rebuild .exe only if Tkinter GUI changed: `pyinstaller main.spec`
4. Commit both source files and updated .spec if dependencies changed
