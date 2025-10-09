#!/usr/bin/env python3
"""
Comprehensive Test GUI for Multi-Instrument Laser Characterization

Features:
- 5 instruments: 2 pump lasers, 1 signal laser, 2 power meters
- Paired pump laser selection (Pump1 + Pump2 share checkboxes)
- Independent signal laser selection
- Real-time power meter displays (Meter 1 & Meter 2)
- Automated test sweep with progress tracking
- Data export to CSV/Excel
- Plotting capabilities
- File upload for test configuration

Test Logic:
- Pump pairs (18 pairs) × Signal powers (10 dBm values) = Total iterations
- Example: 3 pump pairs selected × 5 signal powers = 15 tests
- Yellow line limits: Values above yellow line unchecked by default for safety

Instruments:
1. Pump Laser 1: Thorlabs CLD1015 (M01093719) - Current in mA
2. Pump Laser 2: Thorlabs CLD1015 (M00859480) - Current in mA
3. Signal Laser: Agilent 8164A (GPIB) - Power in dBm
4. Power Meter 1: Keysight N7748C (TCPIP) - Channel 1
5. Power Meter 2: Thorlabs PM100USB (USB .NET)
"""

import sys
import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
import threading
import time
import pandas as pd
import numpy as np
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

# Add paths for local modules
sys.path.insert(0, os.path.abspath('.'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'Python-Driver-for-Thorlabs-power-meter'))

# Import drivers
from src.drivers.pump_laser_driver import PumpLaserDriver
from signallaser.hp8164a import HP8164A as SignalLaserDriver
from src.drivers.power_meter_driver_dotnet import KeysightN7748CDriver, ThorlabsPM100USBDriver
from src.config.instrument_addresses import (
    PUMP_LASER_1_ADDRESS,
    PUMP_LASER_2_ADDRESS,
    SIGNAL_LASER_ADDRESS,
    KEYSIGHT_N7748C_RESOURCE as POWER_METER_N7748C_ADDRESS,
    THORLABS_PM100USB_ADDRESS as POWER_METER_PM100USB_ADDRESS
)

# SOW: Pump current pairs from specification
# Yellow line limits: Pump#1 max=50mA, Pump#2 max=200mA (below yellow line for safe testing)
PUMP_CURRENT_PAIRS = [
    # (Item#, Pump1 mA, Pump2 mA, Default_Checked)
    (1, 1450, 1300, False),
    (2, 1400, 1200, False),
    (3, 1300, 1100, False),
    (4, 1200, 1000, False),
    (5, 1100, 900, False),
    (6, 1000, 800, False),
    (7, 900, 700, False),
    (8, 800, 600, False),
    (9, 700, 500, False),
    (10, 600, 400, False),
    (11, 500, 300, False),
    (12, 400, 200, False),
    (13, 300, 100, False),
    (14, 200, 100, False),
    (15, 100, 100, False),
    (16, 50, 200, True),   # Below yellow line - safe default
    (17, 50, 100, True),   # Below yellow line - safe default
    (18, 50, 50, True),    # Below yellow line - ADDED per SOW (extend Pump2 to 50mA)
]

# SOW1: 10 signal laser power settings (dBm)
SIGNAL_LASER_POWERS_DBM = [0, 1, 3, 5, 7, 9, 11, 13, 15, 17]


class InstrumentPanel(ttk.LabelFrame):
    """Panel showing connection status for all 5 instruments"""

    def __init__(self, parent):
        super().__init__(parent, text="Instrument Status", padding=10)
        self.instruments = {}
        self.status_labels = {}
        self.identity_labels = {}
        self.setup_ui()

    def setup_ui(self):
        """Create instrument status display"""
        headers = ["Instrument", "Address", "Status", "Identity"]
        for col, header in enumerate(headers):
            ttk.Label(self, text=header, font=('Arial', 9, 'bold')).grid(
                row=0, column=col, padx=5, pady=5, sticky='w'
            )

        instruments = [
            ("Pump Laser 1", "pump1"),
            ("Pump Laser 2", "pump2"),
            ("Signal Laser", "signal"),
            ("Power Meter 1", "meter1"),
            ("Power Meter 2", "meter2"),
        ]

        for idx, (name, key) in enumerate(instruments, start=1):
            ttk.Label(self, text=name).grid(row=idx, column=0, padx=5, pady=2, sticky='w')

            address_label = ttk.Label(self, text="", foreground="gray", font=('Courier', 8))
            address_label.grid(row=idx, column=1, padx=5, pady=2, sticky='w')
            self.instruments[key] = address_label

            status_label = ttk.Label(self, text="Not Connected", foreground="red")
            status_label.grid(row=idx, column=2, padx=5, pady=2, sticky='w')
            self.status_labels[key] = status_label

            identity_label = ttk.Label(self, text="", foreground="gray", font=('Courier', 8))
            identity_label.grid(row=idx, column=3, padx=5, pady=2, sticky='w')
            self.identity_labels[key] = identity_label

    def set_address(self, instrument: str, address: str):
        """Set instrument address"""
        if instrument in self.instruments:
            self.instruments[instrument].config(text=address[:30])

    def update_status(self, instrument: str, connected: bool, identity: str = ""):
        """Update connection status"""
        if instrument in self.status_labels:
            if connected:
                self.status_labels[instrument].config(text="Connected", foreground="green")
                if identity:
                    self.identity_labels[instrument].config(text=identity[:40])
            else:
                self.status_labels[instrument].config(text="Failed", foreground="red")
                self.identity_labels[instrument].config(text="")


class PowerMeterDisplay(ttk.LabelFrame):
    """Real-time power meter display with large dBm value and small mW"""

    def __init__(self, parent, meter_name, color="blue"):
        super().__init__(parent, text=meter_name, padding=10)
        self.color = color
        self.dbm_var = tk.StringVar(value="---")
        self.mw_var = tk.StringVar(value="")
        self.setup_ui()

    def setup_ui(self):
        """Create display widgets"""
        # Large dBm display
        dbm_label = ttk.Label(
            self,
            textvariable=self.dbm_var,
            font=('Arial', 24, 'bold'),
            foreground=self.color,
            width=12,
            anchor='center'
        )
        dbm_label.pack(pady=(5, 0))

        # Small mW display
        mw_label = ttk.Label(
            self,
            textvariable=self.mw_var,
            font=('Arial', 10),
            foreground="gray",
            anchor='center'
        )
        mw_label.pack(pady=(0, 5))

    def update_reading(self, dbm: Optional[float]):
        """Update power reading"""
        if dbm is not None:
            self.dbm_var.set(f"{dbm:.2f} dBm")
            # Calculate mW from dBm
            if dbm > -100:  # Only show mW for meaningful signals
                mw = 10 ** (dbm / 10.0)
                self.mw_var.set(f"{mw:.6f} mW")
            else:
                self.mw_var.set(f"{10 ** (dbm / 10.0):.6e} mW")
        else:
            self.dbm_var.set("--- dBm")
            self.mw_var.set("")


class LaserCurrentDisplay(ttk.LabelFrame):
    """Real-time laser current display (for pump lasers) with set/actual comparison"""

    def __init__(self, parent, laser_name, color="orange"):
        super().__init__(parent, text=laser_name, padding=10)
        self.color = color
        self.actual_var = tk.StringVar(value="---")
        self.set_var = tk.StringVar(value="---")
        self.diff_var = tk.StringVar(value="")
        self.setup_ui()

    def setup_ui(self):
        """Create display widgets with labeled set/actual comparison"""
        # Frame for set value
        set_frame = ttk.Frame(self)
        set_frame.pack(fill='x', pady=(5, 2))

        ttk.Label(
            set_frame,
            text="Set:",
            font=('Arial', 10, 'bold'),
            foreground="gray"
        ).pack(side='left', padx=(5, 5))

        ttk.Label(
            set_frame,
            textvariable=self.set_var,
            font=('Arial', 16),
            foreground="gray"
        ).pack(side='left')

        # Frame for actual value (emphasized)
        actual_frame = ttk.Frame(self)
        actual_frame.pack(fill='x', pady=2)

        ttk.Label(
            actual_frame,
            text="Actual:",
            font=('Arial', 10, 'bold'),
            foreground=self.color
        ).pack(side='left', padx=(5, 5))

        ttk.Label(
            actual_frame,
            textvariable=self.actual_var,
            font=('Arial', 20, 'bold'),
            foreground=self.color
        ).pack(side='left')

        # Difference indicator (small, italic)
        diff_label = ttk.Label(
            self,
            textvariable=self.diff_var,
            font=('Arial', 9, 'italic'),
            foreground="darkred",
            anchor='center'
        )
        diff_label.pack(pady=(0, 5))

    def update_reading(self, current_ma: Optional[float], setpoint_ma: Optional[float] = None):
        """Update current reading with optional setpoint comparison"""
        if current_ma is not None:
            self.actual_var.set(f"{current_ma:.2f} mA")

            if setpoint_ma is not None:
                self.set_var.set(f"{setpoint_ma:.2f} mA")
                diff = current_ma - setpoint_ma
                diff_sign = "+" if diff > 0 else ""

                # Color code difference based on magnitude
                if abs(diff) < 0.1:
                    self.diff_var.set(f"(Δ {diff_sign}{diff:.2f} mA) ✓")
                else:
                    self.diff_var.set(f"(Δ {diff_sign}{diff:.2f} mA)")
            else:
                self.set_var.set("--- mA")
                self.diff_var.set("")
        else:
            self.actual_var.set("--- mA")
            self.set_var.set("--- mA")
            self.diff_var.set("")


class SignalLaserPowerDisplay(ttk.LabelFrame):
    """Real-time signal laser power display (in dBm) with set/get comparison"""

    def __init__(self, parent, laser_name, color="purple"):
        super().__init__(parent, text=laser_name, padding=10)
        self.color = color
        self.set_var = tk.StringVar(value="---")
        self.get_var = tk.StringVar(value="---")
        self.setup_ui()

    def setup_ui(self):
        """Create display widgets with labeled set/get comparison"""
        # Frame for set value
        set_frame = ttk.Frame(self)
        set_frame.pack(fill='x', pady=(5, 2))

        ttk.Label(
            set_frame,
            text="Set:",
            font=('Arial', 10, 'bold'),
            foreground="gray"
        ).pack(side='left', padx=(5, 5))

        ttk.Label(
            set_frame,
            textvariable=self.set_var,
            font=('Arial', 16),
            foreground="gray"
        ).pack(side='left')

        # Frame for get value (readback from instrument)
        get_frame = ttk.Frame(self)
        get_frame.pack(fill='x', pady=2)

        ttk.Label(
            get_frame,
            text="Get:",
            font=('Arial', 10, 'bold'),
            foreground=self.color
        ).pack(side='left', padx=(5, 5))

        ttk.Label(
            get_frame,
            textvariable=self.get_var,
            font=('Arial', 20, 'bold'),
            foreground=self.color
        ).pack(side='left')

    def update_reading(self, power_dbm: Optional[float], set_power_dbm: Optional[float] = None):
        """Update power reading with optional set/get comparison"""
        if power_dbm is not None:
            self.get_var.set(f"{power_dbm:.2f} dBm")

            if set_power_dbm is not None:
                self.set_var.set(f"{set_power_dbm:.2f} dBm")
            else:
                self.set_var.set("--- dBm")
        else:
            self.get_var.set("--- dBm")
            self.set_var.set("--- dBm")


class PairedPumpLaserPanel(ttk.LabelFrame):
    """Paired pump laser panel with shared checkboxes for Pump1 and Pump2"""

    def __init__(self, parent):
        super().__init__(parent, text="Pump Laser Current Pairs (mA)", padding=10)
        self.checkboxes = []
        self.pump1_entries = []
        self.pump2_entries = []
        self.setup_ui()

    def setup_ui(self):
        """Create scrollable table with shared checkboxes"""
        # Canvas with scrollbar
        canvas = tk.Canvas(self, height=300, width=400)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)

        scrollable_frame = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")

        def on_frame_configure(event):
            canvas.configure(scrollregion=canvas.bbox("all"))

        scrollable_frame.bind("<Configure>", on_frame_configure)

        # Headers
        headers = ["✓", "Item", "Pump Laser 1 (mA)", "Pump Laser 2 (mA)"]
        for col, header in enumerate(headers):
            ttk.Label(scrollable_frame, text=header, font=('Arial', 9, 'bold')).grid(
                row=0, column=col, padx=5, pady=5
            )

        # Data rows - shared checkbox for both pump lasers
        for idx, (item_num, pump1, pump2, default_checked) in enumerate(PUMP_CURRENT_PAIRS, start=1):
            # Shared checkbox for this pump pair - use default_checked from config
            var = tk.BooleanVar(value=default_checked)
            cb = ttk.Checkbutton(scrollable_frame, variable=var)
            cb.grid(row=idx, column=0, padx=5, pady=2)
            self.checkboxes.append(var)

            # Item number
            ttk.Label(scrollable_frame, text=str(item_num), width=5).grid(
                row=idx, column=1, padx=5, pady=2
            )

            # Pump 1 current (editable)
            entry1 = ttk.Entry(scrollable_frame, width=10, justify='right')
            entry1.insert(0, str(pump1))
            entry1.grid(row=idx, column=2, padx=5, pady=2)
            self.pump1_entries.append(entry1)

            # Pump 2 current (editable)
            entry2 = ttk.Entry(scrollable_frame, width=10, justify='right')
            entry2.insert(0, str(pump2))
            entry2.grid(row=idx, column=3, padx=5, pady=2)
            self.pump2_entries.append(entry2)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Selection buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill='x', pady=(10, 0))

        ttk.Button(btn_frame, text="Select All", command=self.select_all, width=12).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Deselect All", command=self.deselect_all, width=12).pack(side='left', padx=5)

    def select_all(self):
        """Select all pump pairs"""
        for var in self.checkboxes:
            var.set(True)

    def deselect_all(self):
        """Deselect all pump pairs"""
        for var in self.checkboxes:
            var.set(False)

    def get_selected_pairs(self) -> List[Tuple[float, float]]:
        """Get selected pump current pairs as (pump1_ma, pump2_ma)"""
        selected = []
        for checked, entry1, entry2 in zip(self.checkboxes, self.pump1_entries, self.pump2_entries):
            if checked.get():
                try:
                    pump1 = float(entry1.get())
                    pump2 = float(entry2.get())
                    selected.append((pump1, pump2))
                except ValueError:
                    continue
        return selected

    def load_values(self, pump_pairs: List[Tuple[float, float]], checked: List[bool] = None):
        """Load pump pair values and optionally set checkbox states"""
        for idx, (pump1, pump2) in enumerate(pump_pairs):
            if idx < len(self.pump1_entries):
                self.pump1_entries[idx].delete(0, tk.END)
                self.pump1_entries[idx].insert(0, str(pump1))
            if idx < len(self.pump2_entries):
                self.pump2_entries[idx].delete(0, tk.END)
                self.pump2_entries[idx].insert(0, str(pump2))
            if checked and idx < len(self.checkboxes):
                self.checkboxes[idx].set(checked[idx])


class SignalLaserPanel(ttk.LabelFrame):
    """Signal laser power selection panel (independent from pump lasers)"""

    def __init__(self, parent):
        super().__init__(parent, text="Signal Laser Power (dBm)", padding=10)
        self.checkboxes = []
        self.entries = []
        self.setup_ui()

    def setup_ui(self):
        """Create scrollable column with checkboxes and editable values"""
        # Canvas with scrollbar
        canvas = tk.Canvas(self, height=300, width=200)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)

        scrollable_frame = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")

        def on_frame_configure(event):
            canvas.configure(scrollregion=canvas.bbox("all"))

        scrollable_frame.bind("<Configure>", on_frame_configure)

        # Headers
        ttk.Label(scrollable_frame, text="✓", font=('Arial', 9, 'bold')).grid(
            row=0, column=0, padx=5, pady=5
        )
        ttk.Label(scrollable_frame, text="Power (dBm)", font=('Arial', 9, 'bold')).grid(
            row=0, column=1, padx=5, pady=5
        )

        # Data rows with checkboxes and editable entries
        for idx, power_dbm in enumerate(SIGNAL_LASER_POWERS_DBM, start=1):
            # Checkbox
            var = tk.BooleanVar(value=True)  # All checked by default
            cb = ttk.Checkbutton(scrollable_frame, variable=var)
            cb.grid(row=idx, column=0, padx=5, pady=2)
            self.checkboxes.append(var)

            # Editable entry
            entry = ttk.Entry(scrollable_frame, width=10, justify='right')
            entry.insert(0, str(power_dbm))
            entry.grid(row=idx, column=1, padx=5, pady=2)
            self.entries.append(entry)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Selection buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill='x', pady=(10, 0))

        ttk.Button(btn_frame, text="Select All", command=self.select_all, width=12).pack(side='top', pady=2)
        ttk.Button(btn_frame, text="Deselect All", command=self.deselect_all, width=12).pack(side='top', pady=2)

    def select_all(self):
        """Select all signal powers"""
        for var in self.checkboxes:
            var.set(True)

    def deselect_all(self):
        """Deselect all signal powers"""
        for var in self.checkboxes:
            var.set(False)

    def get_selected_powers(self) -> List[float]:
        """Get selected signal powers in dBm as floats"""
        selected = []
        for checked, entry in zip(self.checkboxes, self.entries):
            if checked.get():
                try:
                    power_dbm = float(entry.get())
                    selected.append(power_dbm)
                except ValueError:
                    continue
        return selected

    def load_values(self, powers_dbm: List[float], checked: List[bool] = None):
        """Load signal power values (dBm) and optionally set checkbox states"""
        for idx, power_dbm in enumerate(powers_dbm):
            if idx < len(self.entries):
                self.entries[idx].delete(0, tk.END)
                self.entries[idx].insert(0, str(power_dbm))
            if checked and idx < len(self.checkboxes):
                self.checkboxes[idx].set(checked[idx])


class ComprehensiveTestGUI:
    """Main GUI application for comprehensive laser testing"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Comprehensive Multi-Instrument Laser Test System")
        self.root.geometry("1400x900")

        # Instruments
        self.pump1 = None
        self.pump2 = None
        self.signal = None
        self.meter1 = None
        self.meter2 = None

        # Track last commanded values for comparison
        self.last_signal_power_set = None

        # Test state
        self.test_running = False
        self.test_data = []
        self.stop_requested = False

        # Real-time plot window
        self.plot_window = None
        self.plot_fig = None
        self.plot_axes = None
        self.plot_canvas = None

        # Create UI
        self.setup_ui()

        # Start real-time meter updates
        self.start_meter_updates()

        # Register cleanup on window close
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Auto-trigger connection test after GUI loads
        self.root.after(500, self.test_all_connections)

    def setup_ui(self):
        """Create main GUI layout"""
        # Top section: Instrument status and real-time meters
        top_frame = ttk.Frame(self.root)
        top_frame.pack(fill='x', padx=10, pady=10)

        # Left: Instrument status
        self.instrument_panel = InstrumentPanel(top_frame)
        self.instrument_panel.pack(side='left', fill='both', expand=True, padx=(0, 10))

        # Set addresses
        self.instrument_panel.set_address("pump1", PUMP_LASER_1_ADDRESS)
        self.instrument_panel.set_address("pump2", PUMP_LASER_2_ADDRESS)
        self.instrument_panel.set_address("signal", SIGNAL_LASER_ADDRESS)
        self.instrument_panel.set_address("meter1", POWER_METER_N7748C_ADDRESS)
        self.instrument_panel.set_address("meter2", POWER_METER_PM100USB_ADDRESS)

        # Right top: Real-time displays (lasers + meters)
        displays_frame = ttk.Frame(top_frame)
        displays_frame.pack(side='left', fill='y')

        # Row 1: Pump laser current displays
        pump_displays_frame = ttk.Frame(displays_frame)
        pump_displays_frame.pack(fill='x', pady=(0, 5))

        self.pump1_display = LaserCurrentDisplay(pump_displays_frame, "Pump Laser 1 Current", "darkorange")
        self.pump1_display.pack(side='left', padx=5)

        self.pump2_display = LaserCurrentDisplay(pump_displays_frame, "Pump Laser 2 Current", "orangered")
        self.pump2_display.pack(side='left', padx=5)

        # Row 2: Signal laser power display
        signal_display_frame = ttk.Frame(displays_frame)
        signal_display_frame.pack(fill='x', pady=(0, 5))

        self.signal_display = SignalLaserPowerDisplay(signal_display_frame, "Signal Laser Power", "purple")
        self.signal_display.pack(side='left', padx=5)

        # Row 3: Power meter displays
        meters_frame = ttk.Frame(displays_frame)
        meters_frame.pack(fill='x')

        self.meter1_display = PowerMeterDisplay(meters_frame, "Meter 1 (N7748C Ch1)", "blue")
        self.meter1_display.pack(side='left', padx=5)

        self.meter2_display = PowerMeterDisplay(meters_frame, "Meter 2 (PM100USB)", "green")
        self.meter2_display.pack(side='left', padx=5)

        # Middle section: Test parameter selection
        matrix_frame = ttk.LabelFrame(self.root, text="Test Parameter Selection", padding=10)
        matrix_frame.pack(fill='both', expand=True, padx=10, pady=10)

        # File upload button
        upload_frame = ttk.Frame(matrix_frame)
        upload_frame.pack(fill='x', pady=(0, 10))

        ttk.Button(upload_frame, text="📁 Load Configuration from File", command=self.load_config_file).pack(side='left', padx=5)
        ttk.Label(upload_frame, text="Test iterations = Pump pairs × Signal currents", foreground="gray", font=('Arial', 9, 'italic')).pack(side='left', padx=10)

        # 2 panels side by side: Paired pumps + Signal
        panels_frame = ttk.Frame(matrix_frame)
        panels_frame.pack(fill='both', expand=True)

        # Left: Paired pump lasers (wider)
        self.pump_panel = PairedPumpLaserPanel(panels_frame)
        self.pump_panel.pack(side='left', fill='both', expand=True, padx=5)

        # Right: Signal laser
        self.signal_panel = SignalLaserPanel(panels_frame)
        self.signal_panel.pack(side='left', fill='both', expand=True, padx=5)

        # Bottom section: Control buttons, progress, and status
        control_frame = ttk.Frame(self.root, padding=10)
        control_frame.pack(fill='x', padx=10, pady=(0, 10))

        # Buttons
        btn_row = ttk.Frame(control_frame)
        btn_row.pack(fill='x')

        ttk.Button(btn_row, text="▶ RUN", command=self.start_test, width=15, style="Accent.TButton").pack(side='left', padx=5)
        ttk.Button(btn_row, text="■ STOP", command=self.stop_test, width=15).pack(side='left', padx=5)
        ttk.Button(btn_row, text="💾 Save Results", command=self.save_results, width=15).pack(side='left', padx=5)
        ttk.Button(btn_row, text="📊 View Plot", command=self.plot_results, width=15).pack(side='left', padx=5)

        # Progress section
        progress_frame = ttk.Frame(control_frame)
        progress_frame.pack(fill='x', pady=(10, 0))

        # Progress bar with iteration count label
        progress_info_frame = ttk.Frame(progress_frame)
        progress_info_frame.pack(fill='x', pady=(0, 5))

        ttk.Label(progress_info_frame, text="Progress:", font=('Arial', 9, 'bold')).pack(side='left', padx=(0, 10))

        self.iteration_var = tk.StringVar(value="0/0")
        ttk.Label(progress_info_frame, textvariable=self.iteration_var, font=('Arial', 11, 'bold'), foreground='blue').pack(side='left', padx=(0, 10))

        self.progress_percent_var = tk.StringVar(value="0%")
        ttk.Label(progress_info_frame, textvariable=self.progress_percent_var, font=('Arial', 10), foreground='gray').pack(side='left')

        # Progress bar
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(progress_frame, variable=self.progress_var, maximum=100)
        self.progress_bar.pack(fill='x', pady=(0, 5))

        # Status label
        self.status_var = tk.StringVar(value="Ready. Select test parameters and click RUN to start sweep.")
        status_label = ttk.Label(control_frame, textvariable=self.status_var, font=('Arial', 10))
        status_label.pack(fill='x')

    def load_config_file(self):
        """Load test configuration from file"""
        filename = filedialog.askopenfilename(
            title="Load Test Configuration",
            filetypes=[("Text files", "*.txt"), ("CSV files", "*.csv"), ("All files", "*.*")]
        )

        if not filename:
            return

        try:
            with open(filename, 'r') as f:
                lines = f.readlines()

            # Parse file format:
            # PUMP_PAIRS: pump1_1,pump2_1; pump1_2,pump2_2; ...
            # SIGNAL: power1,power2,power3,... (in dBm)

            pump_pairs = []
            signal_powers_dbm = []

            for line in lines:
                line = line.strip()
                if line.startswith("PUMP_PAIRS:"):
                    # Format: PUMP_PAIRS: 50,200; 50,100; 50,50
                    pairs_str = line.split(":")[1].strip()
                    for pair_str in pairs_str.split(";"):
                        if pair_str.strip():
                            parts = pair_str.split(",")
                            if len(parts) == 2:
                                pump_pairs.append((float(parts[0].strip()), float(parts[1].strip())))
                elif line.startswith("SIGNAL:"):
                    signal_powers_dbm = [float(x.strip()) for x in line.split(":")[1].split(",")]

            # Apply to GUI
            if pump_pairs:
                self.pump_panel.load_values(pump_pairs)
            if signal_powers_dbm:
                self.signal_panel.load_values(signal_powers_dbm)

            messagebox.showinfo("Configuration Loaded", f"Loaded configuration from {os.path.basename(filename)}")

        except Exception as e:
            messagebox.showerror("Load Error", f"Failed to load configuration: {e}")

    def test_all_connections(self):
        """Test connections to all instruments"""
        self.status_var.set("Testing connections...")
        start_time = time.time()

        def test_connections_thread():
            connection_times = {}

            # Pump Laser 1
            try:
                t0 = time.time()
                self.pump1 = PumpLaserDriver(PUMP_LASER_1_ADDRESS)
                connected = self.pump1.connect()
                identity = self.pump1.get_identity() if connected else ""
                connection_times['pump1'] = time.time() - t0
                self.root.after(0, lambda: self.instrument_panel.update_status("pump1", connected, identity))
            except Exception as e:
                connection_times['pump1'] = time.time() - t0
                self.root.after(0, lambda: self.instrument_panel.update_status("pump1", False))

            # Pump Laser 2
            try:
                t0 = time.time()
                self.pump2 = PumpLaserDriver(PUMP_LASER_2_ADDRESS)
                connected = self.pump2.connect()
                identity = self.pump2.get_identity() if connected else ""
                connection_times['pump2'] = time.time() - t0
                self.root.after(0, lambda: self.instrument_panel.update_status("pump2", connected, identity))
            except Exception as e:
                connection_times['pump2'] = time.time() - t0
                self.root.after(0, lambda: self.instrument_panel.update_status("pump2", False))

            # Signal Laser
            try:
                t0 = time.time()
                self.signal = SignalLaserDriver(SIGNAL_LASER_ADDRESS)
                connected = self.signal.connect()
                identity = self.signal.get_identity() if connected else ""
                connection_times['signal'] = time.time() - t0
                self.root.after(0, lambda: self.instrument_panel.update_status("signal", connected, identity))
            except Exception as e:
                connection_times['signal'] = time.time() - t0
                self.root.after(0, lambda: self.instrument_panel.update_status("signal", False))

            # Power Meter 1 (N7748C)
            try:
                t0 = time.time()
                self.meter1 = KeysightN7748CDriver(POWER_METER_N7748C_ADDRESS, channel=1)
                connected = self.meter1.connect()
                identity = self.meter1.get_identity() if connected else ""
                connection_times['meter1'] = time.time() - t0
                self.root.after(0, lambda: self.instrument_panel.update_status("meter1", connected, identity))
                if connected:
                    self.meter1.configure_for_measurement()
            except Exception as e:
                connection_times['meter1'] = time.time() - t0
                self.root.after(0, lambda: self.instrument_panel.update_status("meter1", False))

            # Power Meter 2 (PM100USB)
            try:
                t0 = time.time()
                self.meter2 = ThorlabsPM100USBDriver(POWER_METER_PM100USB_ADDRESS)
                connected = self.meter2.connect()
                identity = self.meter2.get_identity() if connected else ""
                connection_times['meter2'] = time.time() - t0
                self.root.after(0, lambda: self.instrument_panel.update_status("meter2", connected, identity))
                if connected:
                    self.meter2.configure_for_measurement()
            except Exception as e:
                connection_times['meter2'] = time.time() - t0
                self.root.after(0, lambda: self.instrument_panel.update_status("meter2", False))

            total_time = time.time() - start_time
            timing_msg = f"Connection test complete ({total_time:.2f}s): " + ", ".join(
                f"{k}={v:.2f}s" for k, v in connection_times.items()
            )
            self.root.after(0, lambda: self.status_var.set(timing_msg))

        threading.Thread(target=test_connections_thread, daemon=True).start()

    def start_meter_updates(self):
        """Start background thread for real-time updates of lasers and meters"""
        def update_loop():
            while True:
                # Update pump laser 1 current (actual + setpoint for comparison)
                if self.pump1 and self.pump1.is_connected:
                    try:
                        actual1 = self.pump1.get_current_actual()
                        setpoint1 = self.pump1.get_current_setpoint()
                        self.root.after(0, lambda a=actual1, s=setpoint1: self.pump1_display.update_reading(a, s))
                    except Exception as e:
                        print(f"Pump 1 update error: {e}")

                # Update pump laser 2 current (actual + setpoint for comparison)
                if self.pump2 and self.pump2.is_connected:
                    try:
                        actual2 = self.pump2.get_current_actual()
                        setpoint2 = self.pump2.get_current_setpoint()
                        self.root.after(0, lambda a=actual2, s=setpoint2: self.pump2_display.update_reading(a, s))
                    except Exception as e:
                        print(f"Pump 2 update error: {e}")

                # Update signal laser power (get from API + track last set value)
                if self.signal and self.signal.is_connected:
                    try:
                        power_get = self.signal.get_power_dbm()
                        power_set = self.last_signal_power_set
                        self.root.after(0, lambda g=power_get, s=power_set: self.signal_display.update_reading(g, s))
                    except Exception as e:
                        print(f"Signal laser update error: {e}")

                # Update power meter 1
                if self.meter1 and self.meter1.is_connected:
                    try:
                        dbm1 = self.meter1.get_power_dbm()
                        self.root.after(0, lambda d=dbm1: self.meter1_display.update_reading(d))
                    except Exception as e:
                        print(f"Meter 1 update error: {e}")

                # Update power meter 2
                if self.meter2 and self.meter2.is_connected:
                    try:
                        dbm2 = self.meter2.get_power_dbm()
                        self.root.after(0, lambda d=dbm2: self.meter2_display.update_reading(d))
                    except Exception as e:
                        print(f"Meter 2 update error: {e}")

                time.sleep(0.5)  # Update every 0.5 seconds

        threading.Thread(target=update_loop, daemon=True).start()

    def start_test(self):
        """Start automated test sweep"""
        if self.test_running:
            messagebox.showwarning("Test Running", "Test is already running")
            return

        # Get selected values
        pump_pairs = self.pump_panel.get_selected_pairs()
        signal_powers_dbm = self.signal_panel.get_selected_powers()

        if not pump_pairs or not signal_powers_dbm:
            messagebox.showwarning("No Selection", "Please select at least one pump pair and one signal power")
            return

        # Calculate total iterations: pump_pairs × signal_powers
        total_points = len(pump_pairs) * len(signal_powers_dbm)

        # Confirm with user
        msg = f"Start test sweep?\n\n"
        msg += f"Pump pairs: {len(pump_pairs)}\n"
        msg += f"Signal powers: {len(signal_powers_dbm)} (dBm)\n"
        msg += f"\nTotal measurements: {total_points} ({len(pump_pairs)} × {len(signal_powers_dbm)})"

        if not messagebox.askyesno("Confirm Test", msg):
            return

        # Open live plot window
        self.create_live_plot_window()

        # Start test thread
        self.test_running = True
        self.stop_requested = False
        self.test_data = []
        threading.Thread(target=self._run_test_sweep, args=(pump_pairs, signal_powers_dbm), daemon=True).start()

    def _run_test_sweep(self, pump_pairs, signal_powers_dbm):
        """Run the test sweep (background thread)"""
        total_points = len(pump_pairs) * len(signal_powers_dbm)
        current_point = 0

        try:
            # Enable laser outputs before starting sweep (CRITICAL!)
            self.root.after(0, lambda: self.status_var.set("Enabling laser outputs..."))
            if self.pump1 and self.pump1.is_connected:
                self.pump1.set_output(True)
            if self.pump2 and self.pump2.is_connected:
                self.pump2.set_output(True)
            if self.signal and self.signal.is_connected:
                self.signal.set_output(True)
            time.sleep(1.0)  # Wait for outputs to stabilize

            # Nested loop: pump_pairs × signal_powers_dbm
            for pump1_ma, pump2_ma in pump_pairs:
                if self.stop_requested:
                    break

                # Set pump currents
                if self.pump1 and self.pump1.is_connected:
                    self.pump1.set_current(pump1_ma)
                if self.pump2 and self.pump2.is_connected:
                    self.pump2.set_current(pump2_ma)

                # Force immediate GUI update to show new pump currents
                try:
                    if self.pump1 and self.pump1.is_connected:
                        actual1 = self.pump1.get_current_actual()
                        setpoint1 = self.pump1.get_current_setpoint()
                        self.root.after(0, lambda a=actual1, s=setpoint1: self.pump1_display.update_reading(a, s))
                    if self.pump2 and self.pump2.is_connected:
                        actual2 = self.pump2.get_current_actual()
                        setpoint2 = self.pump2.get_current_setpoint()
                        self.root.after(0, lambda a=actual2, s=setpoint2: self.pump2_display.update_reading(a, s))
                    self.root.update_idletasks()  # Force Tkinter to refresh NOW
                except Exception as e:
                    print(f"GUI update error: {e}")

                time.sleep(2)  # Stabilization time for pumps

                for signal_dbm in signal_powers_dbm:
                    if self.stop_requested:
                        break

                    current_point += 1
                    progress = (current_point / total_points) * 100

                    # Set signal power in dBm and track it
                    if self.signal and self.signal.is_connected:
                        self.signal.set_power_dbm(signal_dbm)
                        self.last_signal_power_set = signal_dbm

                    time.sleep(2)  # Stabilization time for signal

                    # Update progress indicators
                    self.root.after(0, lambda p=progress: self.progress_var.set(p))
                    self.root.after(0, lambda c=current_point, t=total_points: self.iteration_var.set(f"{c}/{t}"))
                    self.root.after(0, lambda p=progress: self.progress_percent_var.set(f"{p:.1f}%"))

                    # Update status
                    status_msg = f"Testing: Pump1={pump1_ma:.0f}mA, Pump2={pump2_ma:.0f}mA, Signal={signal_dbm:.1f}dBm"
                    self.root.after(0, lambda s=status_msg: self.status_var.set(s))

                    # Read power meters
                    meter1_dbm = self.meter1.get_power_dbm() if self.meter1 and self.meter1.is_connected else None
                    meter2_dbm = self.meter2.get_power_dbm() if self.meter2 and self.meter2.is_connected else None

                    # Store data
                    data_point = {
                        'timestamp': datetime.now().isoformat(),
                        'pump1_current_ma': pump1_ma,
                        'pump2_current_ma': pump2_ma,
                        'signal_power_dbm': signal_dbm,
                        'meter1_power_dbm': meter1_dbm,
                        'meter2_power_dbm': meter2_dbm,
                    }
                    self.test_data.append(data_point)

                    # Update live plot with new data point
                    self.root.after(0, self.update_live_plot)

            # Test complete
            if self.stop_requested:
                self.root.after(0, lambda: self.status_var.set(f"Test stopped. {len(self.test_data)} points collected."))
            else:
                self.root.after(0, lambda: self.status_var.set(f"Test complete! {len(self.test_data)} points collected."))
                self.root.after(0, lambda: self.progress_var.set(100))

        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Test Error", f"Error during test: {e}"))
            self.root.after(0, lambda: self.status_var.set(f"Test error: {e}"))

        finally:
            # Disable laser outputs for safety
            self.root.after(0, lambda: self.status_var.set("Disabling laser outputs..."))
            try:
                if self.pump1 and self.pump1.is_connected:
                    self.pump1.set_output(False)
                if self.pump2 and self.pump2.is_connected:
                    self.pump2.set_output(False)
                if self.signal and self.signal.is_connected:
                    self.signal.set_output(False)
            except Exception as e:
                print(f"Error disabling outputs: {e}")

            self.test_running = False

    def stop_test(self):
        """Stop the running test"""
        if self.test_running:
            self.stop_requested = True
            self.status_var.set("Stopping test...")

    def save_results(self):
        """Save test results to CSV/Excel"""
        if not self.test_data:
            messagebox.showwarning("No Data", "No test data to save")
            return

        filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("Excel files", "*.xlsx"), ("All files", "*.*")]
        )

        if not filename:
            return

        try:
            df = pd.DataFrame(self.test_data)

            if filename.endswith('.xlsx'):
                df.to_excel(filename, index=False)
            else:
                df.to_csv(filename, index=False)

            messagebox.showinfo("Saved", f"Data saved to {filename}")

        except Exception as e:
            messagebox.showerror("Save Error", f"Failed to save: {e}")

    def create_live_plot_window(self):
        """Create and open real-time plot window"""
        if self.plot_window is not None:
            # Window already exists
            try:
                self.plot_window.lift()  # Bring to front
                return
            except:
                # Window was destroyed, create new one
                pass

        # Create new plot window
        self.plot_window = tk.Toplevel(self.root)
        self.plot_window.title("Live Test Results Plot")
        self.plot_window.geometry("1000x700")

        # Create figure with 2 subplots
        self.plot_fig, self.plot_axes = plt.subplots(2, 1, figsize=(10, 8))

        # Initialize empty plots
        self.plot_axes[0].set_ylabel('Power (dBm)')
        self.plot_axes[0].set_title('Meter 1 (N7748C) Power Readings')
        self.plot_axes[0].legend()
        self.plot_axes[0].grid(True)

        self.plot_axes[1].set_xlabel('Measurement Point')
        self.plot_axes[1].set_ylabel('Power (dBm)')
        self.plot_axes[1].set_title('Meter 2 (PM100USB) Power Readings')
        self.plot_axes[1].legend()
        self.plot_axes[1].grid(True)

        plt.tight_layout()

        # Create canvas and add to window
        self.plot_canvas = FigureCanvasTkAgg(self.plot_fig, master=self.plot_window)
        self.plot_canvas.draw()
        self.plot_canvas.get_tk_widget().pack(fill='both', expand=True)

        # Handle window close
        def on_plot_close():
            self.plot_window.destroy()
            self.plot_window = None
            self.plot_fig = None
            self.plot_axes = None
            self.plot_canvas = None

        self.plot_window.protocol("WM_DELETE_WINDOW", on_plot_close)

    def update_live_plot(self):
        """Update the live plot with current test data"""
        if self.plot_window is None or self.plot_axes is None or not self.test_data:
            return

        try:
            # Convert test data to dataframe
            df = pd.DataFrame(self.test_data)

            # Clear both axes
            self.plot_axes[0].clear()
            self.plot_axes[1].clear()

            # Plot Meter 1
            if 'meter1_power_dbm' in df.columns:
                self.plot_axes[0].plot(df.index, df['meter1_power_dbm'], 'b.-', label='Meter 1')
                self.plot_axes[0].set_ylabel('Power (dBm)')
                self.plot_axes[0].set_title('Meter 1 (N7748C) Power Readings')
                self.plot_axes[0].legend()
                self.plot_axes[0].grid(True)

            # Plot Meter 2
            if 'meter2_power_dbm' in df.columns:
                self.plot_axes[1].plot(df.index, df['meter2_power_dbm'], 'g.-', label='Meter 2')
                self.plot_axes[1].set_xlabel('Measurement Point')
                self.plot_axes[1].set_ylabel('Power (dBm)')
                self.plot_axes[1].set_title('Meter 2 (PM100USB) Power Readings')
                self.plot_axes[1].legend()
                self.plot_axes[1].grid(True)

            plt.tight_layout()

            # Redraw the canvas
            self.plot_canvas.draw()
            self.plot_canvas.flush_events()

        except Exception as e:
            print(f"Live plot update error: {e}")

    def plot_results(self):
        """Plot test results"""
        if not self.test_data:
            messagebox.showwarning("No Data", "No test data to plot")
            return

        try:
            df = pd.DataFrame(self.test_data)

            # Create plot window
            plot_window = tk.Toplevel(self.root)
            plot_window.title("Test Results Plot")
            plot_window.geometry("1000x700")

            fig, axes = plt.subplots(2, 1, figsize=(10, 8))

            # Plot Meter 1
            if 'meter1_power_dbm' in df.columns:
                axes[0].plot(df.index, df['meter1_power_dbm'], 'b.-', label='Meter 1')
                axes[0].set_ylabel('Power (dBm)')
                axes[0].set_title('Meter 1 (N7748C) Power Readings')
                axes[0].legend()
                axes[0].grid(True)

            # Plot Meter 2
            if 'meter2_power_dbm' in df.columns:
                axes[1].plot(df.index, df['meter2_power_dbm'], 'g.-', label='Meter 2')
                axes[1].set_xlabel('Measurement Point')
                axes[1].set_ylabel('Power (dBm)')
                axes[1].set_title('Meter 2 (PM100USB) Power Readings')
                axes[1].legend()
                axes[1].grid(True)

            plt.tight_layout()

            canvas = FigureCanvasTkAgg(fig, master=plot_window)
            canvas.draw()
            canvas.get_tk_widget().pack(fill='both', expand=True)

        except Exception as e:
            messagebox.showerror("Plot Error", f"Failed to create plot: {e}")

    def disconnect_all_instruments(self):
        """Disconnect all instruments and return timing information"""
        disconnect_times = {}

        # Disconnect Pump Laser 1
        if self.pump1:
            try:
                t0 = time.time()
                self.pump1.disconnect()
                disconnect_times['pump1'] = time.time() - t0
            except Exception as e:
                disconnect_times['pump1'] = f"Error: {e}"

        # Disconnect Pump Laser 2
        if self.pump2:
            try:
                t0 = time.time()
                self.pump2.disconnect()
                disconnect_times['pump2'] = time.time() - t0
            except Exception as e:
                disconnect_times['pump2'] = f"Error: {e}"

        # Disconnect Signal Laser
        if self.signal:
            try:
                t0 = time.time()
                self.signal.disconnect()
                disconnect_times['signal'] = time.time() - t0
            except Exception as e:
                disconnect_times['signal'] = f"Error: {e}"

        # Disconnect Power Meter 1
        if self.meter1:
            try:
                t0 = time.time()
                self.meter1.disconnect()
                disconnect_times['meter1'] = time.time() - t0
            except Exception as e:
                disconnect_times['meter1'] = f"Error: {e}"

        # Disconnect Power Meter 2
        if self.meter2:
            try:
                t0 = time.time()
                self.meter2.disconnect()
                disconnect_times['meter2'] = time.time() - t0
            except Exception as e:
                disconnect_times['meter2'] = f"Error: {e}"

        return disconnect_times

    def on_closing(self):
        """Handle window close event with proper cleanup"""
        if self.test_running:
            result = messagebox.askyesno(
                "Test Running",
                "A test is currently running. Stop the test and exit?"
            )
            if not result:
                return
            self.stop_requested = True
            time.sleep(0.5)  # Give test thread time to stop

        # Create progress window
        progress_window = tk.Toplevel(self.root)
        progress_window.title("Closing Application")
        progress_window.geometry("500x200")
        progress_window.transient(self.root)
        progress_window.grab_set()

        # Center the window
        progress_window.update_idletasks()
        x = (progress_window.winfo_screenwidth() // 2) - (500 // 2)
        y = (progress_window.winfo_screenheight() // 2) - (200 // 2)
        progress_window.geometry(f"500x200+{x}+{y}")

        ttk.Label(
            progress_window,
            text="Disconnecting instruments...",
            font=('Arial', 12)
        ).pack(pady=20)

        status_text = scrolledtext.ScrolledText(
            progress_window,
            height=6,
            width=60,
            font=('Courier', 9)
        )
        status_text.pack(padx=10, pady=10)

        progress_window.update()

        # Disconnect all instruments
        start_time = time.time()
        status_text.insert(tk.END, "Disconnecting instruments...\n")
        status_text.update()

        disconnect_times = self.disconnect_all_instruments()

        # Display timing
        for instrument, timing in disconnect_times.items():
            if isinstance(timing, str):
                status_text.insert(tk.END, f"{instrument}: {timing}\n")
            else:
                status_text.insert(tk.END, f"{instrument}: {timing:.2f}s\n")
        status_text.update()

        total_time = time.time() - start_time
        status_text.insert(tk.END, f"\nTotal disconnect time: {total_time:.2f}s\n")
        status_text.insert(tk.END, "Cleanup complete. Closing...\n")
        status_text.update()

        # Brief delay to show completion
        time.sleep(1.0)

        # Close windows
        progress_window.destroy()
        self.root.destroy()

    def run(self):
        """Start the GUI"""
        self.root.mainloop()


if __name__ == "__main__":
    app = ComprehensiveTestGUI()
    app.run()
