# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for Tkinter GUI (main_tk.py)

Builds a standalone .exe for the desktop Tkinter GUI version.
Multi-instrument laser characterization system with all dependencies bundled.

NOTE: This builds the Tkinter GUI, NOT the web GUI.
      - main_tk.py = Tkinter desktop application (this build)
      - main.py --web = Flask web server (not suitable for .exe)
"""

import os
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

# Get the current directory
current_dir = os.path.abspath('.')

# Collect all Python packages from local modules
src_packages = collect_submodules('src')
pumplaser_packages = collect_submodules('pumplaser')
signallaser_packages = collect_submodules('signallaser')

# Data files for Thorlabs .NET driver (DLL files)
thorlabs_dll_path = os.path.join(current_dir, 'Python-Driver-for-Thorlabs-power-meter')
thorlabs_datas = []

# Find all DLL files in the Thorlabs driver directory
if os.path.exists(thorlabs_dll_path):
    for root, dirs, files in os.walk(thorlabs_dll_path):
        for file in files:
            if file.endswith('.dll'):
                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, current_dir)
                thorlabs_datas.append((full_path, os.path.dirname(rel_path)))

a = Analysis(
    ['main_tk.py'],
    pathex=[
        current_dir,
        os.path.join(current_dir, 'src'),
        os.path.join(current_dir, 'pumplaser'),
        os.path.join(current_dir, 'signallaser'),
        os.path.join(current_dir, 'Python-Driver-for-Thorlabs-power-meter'),
    ],
    binaries=[],
    datas=thorlabs_datas,
    hiddenimports=[
        # Core dependencies
        'pyvisa',
        'pyvisa_py',
        'pyvisa.resources',
        'pyvisa.ctwrapper',
        'pyvisa.thirdparty',
        'pyvisa.util',
        'pandas',
        'numpy',
        'matplotlib',
        'matplotlib.backends.backend_tkagg',
        'PIL',
        'PIL._tkinter_finder',
        'requests',
        'tenacity',
        'psutil',
        'pyarrow',

        # .NET support for Thorlabs
        'clr',
        'pythonnet',
        'System',
        'System.IO',
        'System.Text',

        # Local packages
        'src',
        'src.drivers',
        'src.drivers.pump_laser_driver',
        'src.drivers.signal_laser_driver',
        'src.drivers.power_meter_driver',
        'src.drivers.power_meter_driver_dotnet',
        'src.config',
        'src.config.instrument_addresses',
        'src.gui',
        'src.gui.main_window',

        'pumplaser',
        'pumplaser.pump_laser',

        'signallaser',
        'signallaser.hp8164a',

        'Python-Driver-for-Thorlabs-power-meter',
        'ThorlabsPowerMeter',

        # Tkinter and GUI dependencies
        'tkinter',
        'tkinter.ttk',
        'tkinter.filedialog',
        'tkinter.messagebox',
        'tkinter.scrolledtext',
        '_tkinter',
    ] + src_packages + pumplaser_packages + signallaser_packages,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'test',
        'tests',
        'pytest',
        'unittest',
        # Exclude web GUI dependencies (not needed for Tkinter .exe)
        'webapp',
        'flask',
        'flask_socketio',
        'socketio',
        'eventlet',
        'werkzeug',
        'jinja2',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='LaserTestSystem',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,  # Set to False if you want a GUI-only app without console
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,  # Add icon path here if you have one
)
