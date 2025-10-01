#!/usr/bin/env python3
"""
Comprehensive Test GUI for Multi-Instrument Laser Characterization

Features:
- 5 instruments: 2 pump lasers, 1 signal laser, 2 power meters
- 13-row editable test matrix from SOW0 (pump current pairs)
- 10 signal power levels from SOW1 (0-17 dBm)
- Real-time power meter displays (Meter 1 & Meter 2)
- Automated test sweep with progress tracking
- Data export to CSV/Excel
- Plotting capabilities

Instruments:
1. Pump Laser 1: Thorlabs CLD1015 (M01093719)
2. Pump Laser 2: Thorlabs CLD1015 (M00859480)
3. Signal Laser: Agilent 8164A (GPIB)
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
from src.drivers.signal_laser_driver import SignalLaserDriver
from src.drivers.power_meter_driver_dotnet import KeysightN7748CDriver, ThorlabsPM100USBDriver
from src.config.instrument_addresses import (
    PUMP_LASER_1_ADDRESS,
    PUMP_LASER_2_ADDRESS,
    SIGNAL_LASER_ADDRESS,
    KEYSIGHT_N7748C_RESOURCE as POWER_METER_N7748C_ADDRESS,
    THORLABS_PM100USB_ADDRESS as POWER_METER_PM100USB_ADDRESS
)

# SOW0: 13 pump current pairs from specification
PUMP_CURRENT_PAIRS = [
    (1, 1411, 1335),
    (2, 1200, 1200),
    (3, 1100, 1100),
    (4, 1000, 1020),
    (5, 900, 900),
    (6, 800, 800),
    (7, 700, 700),
    (8, 600, 600),
    (9, 512, 509),
    (10, 400, 400),
    (11, 300, 300),
    (12, 200, 200),
    (13, 100, 100),
]

# SOW1: 10 signal power levels from specification
SIGNAL_POWER_LEVELS_DBM = [0, 1, 3, 5, 7, 9, 11, 13, 15, 17]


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

            addr_label = ttk.Label(self, text="---", font=('Courier', 8))
            addr_label.grid(row=idx, column=1, padx=5, pady=2, sticky='w')

            status_label = ttk.Label(self, text="Not tested", foreground="gray")
            status_label.grid(row=idx, column=2, padx=5, pady=2, sticky='w')

            identity_label = ttk.Label(self, text="---", font=('Courier', 8))
            identity_label.grid(row=idx, column=3, padx=5, pady=2, sticky='w')

            self.status_labels[key] = status_label
            self.identity_labels[key] = identity_label
            self.instruments[key] = {'address': addr_label}

    def update_status(self, key: str, status: str, identity: str = "---", color: str = "gray"):
        """Update instrument status"""
        if key in self.status_labels:
            self.status_labels[key].config(text=status, foreground=color)
            self.identity_labels[key].config(text=identity[:60])

    def set_address(self, key: str, address: str):
        """Set instrument address display"""
        if key in self.instruments:
            short_addr = address[:40] + "..." if len(address) > 40 else address
            self.instruments[key]['address'].config(text=short_addr)


class PowerMeterDisplay(ttk.LabelFrame):
    """Real-time power meter display"""

    def __init__(self, parent, meter_name: str, color: str = "blue"):
        super().__init__(parent, text=meter_name, padding=10)
        self.color = color
        self.setup_ui()

    def setup_ui(self):
        """Create power meter display widgets"""
        # Large dBm display
        self.dbm_var = tk.StringVar(value="---")
        self.dbm_label = ttk.Label(
            self,
            textvariable=self.dbm_var,
            font=('Arial', 24, 'bold'),
            foreground=self.color
        )
        self.dbm_label.pack(pady=(0, 5))

        ttk.Label(self, text="dBm", font=('Arial', 12)).pack()

        # Small mW display
        self.mw_var = tk.StringVar(value="---")
        self.mw_label = ttk.Label(
            self,
            textvariable=self.mw_var,
            font=('Arial', 10)
        )
        self.mw_label.pack(pady=(10, 0))

    def update_reading(self, dbm: Optional[float]):
        """Update display with new reading"""
        if dbm is None or dbm < -100:
            self.dbm_var.set("---")
            self.mw_var.set("No Signal")
        else:
            self.dbm_var.set(f"{dbm:.2f}")
            # Convert dBm to mW: mW = 10^(dBm/10)
            mw = 10 ** (dbm / 10.0)
            if mw < 0.000001:
                self.mw_var.set("< 0.000001 mW")
            else:
                self.mw_var.set(f"{mw:.6f} mW")


class TestMatrixPanel(ttk.LabelFrame):
    """13-row editable test matrix from SOW0"""

    def __init__(self, parent):
        super().__init__(parent, text="Pump Current Test Matrix (SOW0)", padding=10)
        self.checkboxes = []
        self.item_entries = []
        self.pump1_entries = []
        self.pump2_entries = []
        self.setup_ui()

    def setup_ui(self):
        """Create test matrix table"""
        # Create scrollable frame
        canvas = tk.Canvas(self, height=300)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        # Headers
        headers = ["✓", "Item #", "Pump Laser 1 (mA)", "Pump Laser 2 (mA)"]
        for col, header in enumerate(headers):
            ttk.Label(scrollable_frame, text=header, font=('Arial', 9, 'bold')).grid(
                row=0, column=col, padx=5, pady=5
            )

        # Data rows
        for idx, (item_num, pump1, pump2) in enumerate(PUMP_CURRENT_PAIRS, start=1):
            # Checkbox
            var = tk.BooleanVar(value=True)  # All checked by default
            cb = ttk.Checkbutton(scrollable_frame, variable=var)
            cb.grid(row=idx, column=0, padx=5, pady=2)
            self.checkboxes.append(var)

            # Item number (not editable in this version, but displayed)
            item_label = ttk.Label(scrollable_frame, text=str(item_num), width=5)
            item_label.grid(row=idx, column=1, padx=5, pady=2)
            self.item_entries.append(item_num)

            # Pump 1 current (display only in this version)
            pump1_label = ttk.Label(scrollable_frame, text=str(pump1), width=12)
            pump1_label.grid(row=idx, column=2, padx=5, pady=2)
            self.pump1_entries.append(pump1)

            # Pump 2 current (display only in this version)
            pump2_label = ttk.Label(scrollable_frame, text=str(pump2), width=12)
            pump2_label.grid(row=idx, column=3, padx=5, pady=2)
            self.pump2_entries.append(pump2)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Selection buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill='x', pady=(10, 0))

        ttk.Button(btn_frame, text="Select All", command=self.select_all).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Deselect All", command=self.deselect_all).pack(side='left', padx=5)
        ttk.Button(btn_frame, text="Invert Selection", command=self.invert_selection).pack(side='left', padx=5)

    def select_all(self):
        """Select all rows"""
        for var in self.checkboxes:
            var.set(True)

    def deselect_all(self):
        """Deselect all rows"""
        for var in self.checkboxes:
            var.set(False)

    def invert_selection(self):
        """Invert selection"""
        for var in self.checkboxes:
            var.set(not var.get())

    def get_selected_pairs(self) -> List[Tuple[int, int, int]]:
        """Get selected pump current pairs"""
        selected = []
        for idx, (checked, item, pump1, pump2) in enumerate(
            zip(self.checkboxes, self.item_entries, self.pump1_entries, self.pump2_entries)
        ):
            if checked.get():
                selected.append((item, pump1, pump2))
        return selected


class SignalPowerPanel(ttk.LabelFrame):
    """Signal laser power levels display (SOW1)"""

    def __init__(self, parent):
        super().__init__(parent, text="Signal Laser Power Levels (SOW1)", padding=10)
        self.setup_ui()

    def setup_ui(self):
        """Create signal power display"""
        ttk.Label(self, text="All 10 levels tested for each pump pair:", font=('Arial', 9, 'bold')).pack(pady=(0, 10))

        # Create grid for power levels
        frame = ttk.Frame(self)
        frame.pack()

        for idx, power_dbm in enumerate(SIGNAL_POWER_LEVELS_DBM):
            row = idx // 2
            col = idx % 2

            power_frame = ttk.Frame(frame)
            power_frame.grid(row=row, column=col, padx=10, pady=5, sticky='w')

            # Checkmark + value
            ttk.Label(power_frame, text="✓", foreground="green", font=('Arial', 10, 'bold')).pack(side='left', padx=(0, 5))
            ttk.Label(power_frame, text=f"{power_dbm} dBm", font=('Courier', 10)).pack(side='left')

        # Info label
        info_text = f"Total: {len(SIGNAL_POWER_LEVELS_DBM)} power levels\n(Fixed sequence from SOW1)"
        ttk.Label(self, text=info_text, font=('Arial', 8), foreground="gray").pack(pady=(10, 0))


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

        # Test state
        self.test_running = False
        self.test_data = []
        self.stop_requested = False

        # Create UI
        self.setup_ui()

        # Start real-time meter updates
        self.start_meter_updates()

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

        # Connection test button
        btn_frame = ttk.Frame(top_frame)
        btn_frame.pack(side='left', fill='y')

        ttk.Button(
            btn_frame,
            text="Test All\nConnections",
            command=self.test_all_connections,
            width=15
        ).pack(pady=10)

        # Right: Real-time power meters
        meters_frame = ttk.Frame(top_frame)
        meters_frame.pack(side='right', fill='both')

        self.meter1_display = PowerMeterDisplay(meters_frame, "Meter 1 (N7748C - Ch1)", "blue")
        self.meter1_display.pack(side='left', padx=5)

        self.meter2_display = PowerMeterDisplay(meters_frame, "Meter 2 (PM100USB)", "green")
        self.meter2_display.pack(side='left', padx=5)

        # Middle: Test matrix (in two columns)
        matrix_frame = ttk.Frame(self.root)
        matrix_frame.pack(fill='both', expand=True, padx=10, pady=10)

        # Left: Pump current matrix
        self.test_matrix = TestMatrixPanel(matrix_frame)
        self.test_matrix.pack(side='left', fill='both', expand=True, padx=(0, 5))

        # Right: Signal laser power levels
        self.signal_panel = SignalPowerPanel(matrix_frame)
        self.signal_panel.pack(side='right', fill='both', expand=False, padx=(5, 0))

        # Bottom: Controls and progress
        control_frame = ttk.Frame(self.root)
        control_frame.pack(fill='x', padx=10, pady=10)

        # Control buttons
        btn_panel = ttk.Frame(control_frame)
        btn_panel.pack(fill='x')

        self.start_btn = ttk.Button(btn_panel, text="▶ Start Test Sweep", command=self.start_test, width=20)
        self.start_btn.pack(side='left', padx=5)

        self.stop_btn = ttk.Button(btn_panel, text="■ Stop Test", command=self.stop_test, width=15, state='disabled')
        self.stop_btn.pack(side='left', padx=5)

        ttk.Button(btn_panel, text="💾 Save Results", command=self.save_results, width=15).pack(side='left', padx=5)
        ttk.Button(btn_panel, text="📊 View Plot", command=self.view_plot, width=15).pack(side='left', padx=5)

        # Progress bar
        progress_frame = ttk.Frame(control_frame)
        progress_frame.pack(fill='x', pady=(10, 0))

        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(progress_frame, variable=self.progress_var, maximum=100)
        self.progress_bar.pack(fill='x', pady=5)

        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(progress_frame, textvariable=self.status_var).pack()

    def start_meter_updates(self):
        """Start continuous meter reading updates"""
        def update_loop():
            while True:
                try:
                    # Update Meter 1
                    if self.meter1 and hasattr(self.meter1, 'is_connected') and self.meter1.is_connected:
                        dbm1 = self.meter1.get_power_dbm()
                        self.root.after(0, lambda: self.meter1_display.update_reading(dbm1))

                    # Update Meter 2
                    if self.meter2 and hasattr(self.meter2, 'is_connected') and self.meter2.is_connected:
                        dbm2 = self.meter2.get_power_dbm()
                        self.root.after(0, lambda: self.meter2_display.update_reading(dbm2))

                    time.sleep(0.5)  # Update every 0.5 seconds
                except Exception as e:
                    time.sleep(1)

        thread = threading.Thread(target=update_loop, daemon=True)
        thread.start()

    def test_all_connections(self):
        """Test connections to all 5 instruments"""
        self.status_var.set("Testing connections...")

        def test_thread():
            # Test Pump Laser 1
            try:
                self.pump1 = PumpLaserDriver(PUMP_LASER_1_ADDRESS)
                if self.pump1.connect():
                    identity = self.pump1.get_identity()
                    self.root.after(0, lambda: self.instrument_panel.update_status(
                        "pump1", "Connected", identity, "green"
                    ))
                else:
                    raise Exception("Connection failed")
            except Exception as e:
                self.root.after(0, lambda: self.instrument_panel.update_status(
                    "pump1", "Failed", str(e)[:50], "red"
                ))
                self.pump1 = None

            # Test Pump Laser 2
            try:
                self.pump2 = PumpLaserDriver(PUMP_LASER_2_ADDRESS)
                if self.pump2.connect():
                    identity = self.pump2.get_identity()
                    self.root.after(0, lambda: self.instrument_panel.update_status(
                        "pump2", "Connected", identity, "green"
                    ))
                else:
                    raise Exception("Connection failed")
            except Exception as e:
                self.root.after(0, lambda: self.instrument_panel.update_status(
                    "pump2", "Failed", str(e)[:50], "red"
                ))
                self.pump2 = None

            # Test Signal Laser
            try:
                self.signal = SignalLaserDriver(SIGNAL_LASER_ADDRESS)
                if self.signal.connect():
                    identity = self.signal.get_identity()
                    self.root.after(0, lambda: self.instrument_panel.update_status(
                        "signal", "Connected", identity, "green"
                    ))
                else:
                    raise Exception("Connection failed")
            except Exception as e:
                self.root.after(0, lambda: self.instrument_panel.update_status(
                    "signal", "Failed", str(e)[:50], "red"
                ))
                self.signal = None

            # Test Power Meter 1 (N7748C)
            try:
                self.meter1 = KeysightN7748CDriver(POWER_METER_N7748C_ADDRESS)
                if self.meter1.connect():
                    identity = self.meter1.get_identity()
                    self.meter1.configure_for_measurement()
                    self.root.after(0, lambda: self.instrument_panel.update_status(
                        "meter1", "Connected", identity, "green"
                    ))
                else:
                    raise Exception("Connection failed")
            except Exception as e:
                self.root.after(0, lambda: self.instrument_panel.update_status(
                    "meter1", "Failed", str(e)[:50], "red"
                ))
                self.meter1 = None

            # Test Power Meter 2 (PM100USB)
            try:
                self.meter2 = ThorlabsPM100USBDriver(POWER_METER_PM100USB_ADDRESS)
                if self.meter2.connect():
                    identity = self.meter2.get_identity()
                    self.meter2.configure_for_measurement()
                    self.root.after(0, lambda: self.instrument_panel.update_status(
                        "meter2", "Connected", identity, "green"
                    ))
                else:
                    raise Exception("Connection failed")
            except Exception as e:
                self.root.after(0, lambda: self.instrument_panel.update_status(
                    "meter2", "Failed", str(e)[:50], "red"
                ))
                self.meter2 = None

            # Update status
            connected = sum([
                self.pump1 is not None,
                self.pump2 is not None,
                self.signal is not None,
                self.meter1 is not None,
                self.meter2 is not None
            ])
            self.root.after(0, lambda: self.status_var.set(f"Connected: {connected}/5 instruments"))

        thread = threading.Thread(target=test_thread, daemon=True)
        thread.start()

    def start_test(self):
        """Start automated test sweep"""
        # Get selected pairs
        selected_pairs = self.test_matrix.get_selected_pairs()
        if not selected_pairs:
            messagebox.showerror("Error", "Please select at least one pump current pair")
            return

        # Check connections
        if not all([self.pump1, self.pump2, self.signal, self.meter1, self.meter2]):
            result = messagebox.askyesno(
                "Warning",
                "Not all instruments are connected. Continue anyway?"
            )
            if not result:
                return

        # Show confirmation
        total_points = len(selected_pairs) * len(SIGNAL_POWER_LEVELS_DBM)
        est_time = total_points * 5  # ~5 seconds per point

        msg = f"""Start test sweep?

Pump current pairs: {len(selected_pairs)}
Signal power levels: {len(SIGNAL_POWER_LEVELS_DBM)}
Total measurements: {total_points}
Estimated time: {est_time//60} minutes

Continue?"""

        if not messagebox.askyesno("Confirm Test", msg):
            return

        # Start test in background thread
        self.test_running = True
        self.stop_requested = False
        self.test_data = []
        self.start_btn.config(state='disabled')
        self.stop_btn.config(state='normal')

        thread = threading.Thread(target=self.run_test_sweep, args=(selected_pairs,), daemon=True)
        thread.start()

    def run_test_sweep(self, pump_pairs: List[Tuple[int, int, int]]):
        """Run the automated test sweep"""
        try:
            total_points = len(pump_pairs) * len(SIGNAL_POWER_LEVELS_DBM)
            point_num = 0

            for item_num, pump1_ma, pump2_ma in pump_pairs:
                if self.stop_requested:
                    break

                # Set pump currents
                self.root.after(0, lambda p1=pump1_ma, p2=pump2_ma:
                    self.status_var.set(f"Setting pumps: L1={p1}mA, L2={p2}mA"))

                if self.pump1:
                    self.pump1.set_current(pump1_ma)
                    self.pump1.enable_output()
                if self.pump2:
                    self.pump2.set_current(pump2_ma)
                    self.pump2.enable_output()

                time.sleep(2.0)  # Stabilization

                # For each signal power
                for signal_dbm in SIGNAL_POWER_LEVELS_DBM:
                    if self.stop_requested:
                        break

                    point_num += 1
                    progress = (point_num / total_points) * 100
                    self.root.after(0, lambda p=progress, n=point_num, t=total_points, s=signal_dbm:
                        self.update_progress(p, f"Point {n}/{t}: Signal={s}dBm"))

                    # Set signal power
                    if self.signal:
                        self.signal.set_power_dbm(signal_dbm)
                        self.signal.enable_output()

                    time.sleep(2.0)  # Stabilization

                    # Take measurements (5 readings, average)
                    meter1_readings = []
                    meter2_readings = []

                    for _ in range(5):
                        if self.meter1:
                            reading = self.meter1.get_power_dbm()
                            if reading is not None and reading > -100:
                                meter1_readings.append(reading)

                        if self.meter2:
                            reading = self.meter2.get_power_dbm()
                            if reading is not None and reading > -100:
                                meter2_readings.append(reading)

                        time.sleep(0.2)

                    # Average readings
                    meter1_dbm = np.mean(meter1_readings) if meter1_readings else None
                    meter2_dbm = np.mean(meter2_readings) if meter2_readings else None

                    # Store data
                    self.test_data.append({
                        'point': point_num,
                        'item_num': item_num,
                        'pump1_ma': pump1_ma,
                        'pump2_ma': pump2_ma,
                        'signal_dbm': signal_dbm,
                        'meter1_dbm': meter1_dbm,
                        'meter2_dbm': meter2_dbm,
                        'timestamp': datetime.now()
                    })

            # Disable all outputs
            if self.pump1:
                self.pump1.disable_output()
            if self.pump2:
                self.pump2.disable_output()
            if self.signal:
                self.signal.disable_output()

            # Show completion
            if not self.stop_requested:
                self.root.after(0, lambda: self.status_var.set(f"Test complete! {len(self.test_data)} points"))
                self.root.after(0, lambda: messagebox.showinfo("Complete", f"Test completed successfully!\n{len(self.test_data)} measurements taken"))
            else:
                self.root.after(0, lambda: self.status_var.set("Test stopped by user"))

        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Error", f"Test failed: {e}"))
            self.root.after(0, lambda: self.status_var.set(f"Test failed: {e}"))

        finally:
            self.test_running = False
            self.root.after(0, lambda: self.start_btn.config(state='normal'))
            self.root.after(0, lambda: self.stop_btn.config(state='disabled'))

    def update_progress(self, percentage: float, status: str):
        """Update progress bar and status"""
        self.progress_var.set(percentage)
        self.status_var.set(status)

    def stop_test(self):
        """Stop the running test"""
        self.stop_requested = True
        self.status_var.set("Stopping test...")

    def save_results(self):
        """Save test results to CSV/Excel"""
        if not self.test_data:
            messagebox.showwarning("No Data", "No test data to save")
            return

        # Create DataFrame
        df = pd.DataFrame(self.test_data)

        # Ask for filename
        default_name = f"laser_test_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("Excel files", "*.xlsx"), ("All files", "*.*")],
            initialfile=default_name
        )

        if filename:
            try:
                if filename.endswith('.xlsx'):
                    df.to_excel(filename, index=False)
                else:
                    df.to_csv(filename, index=False)
                messagebox.showinfo("Success", f"Results saved to:\n{filename}")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to save: {e}")

    def view_plot(self):
        """View results plot"""
        if not self.test_data:
            messagebox.showwarning("No Data", "No test data to plot")
            return

        df = pd.DataFrame(self.test_data)

        # Create plot window
        plot_window = tk.Toplevel(self.root)
        plot_window.title("Test Results")
        plot_window.geometry("1000x800")

        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8))

        # Plot Meter 1
        for item_num in df['item_num'].unique():
            subset = df[df['item_num'] == item_num]
            pump1 = subset['pump1_ma'].iloc[0]
            pump2 = subset['pump2_ma'].iloc[0]
            ax1.plot(subset['signal_dbm'], subset['meter1_dbm'],
                    marker='o', label=f"P1={pump1}mA, P2={pump2}mA")

        ax1.set_xlabel("Signal Power (dBm)")
        ax1.set_ylabel("Meter 1 Power (dBm)")
        ax1.set_title("Meter 1 (N7748C) vs Signal Power")
        ax1.legend(bbox_to_anchor=(1.05, 1), loc='upper left', fontsize=8)
        ax1.grid(True)

        # Plot Meter 2
        for item_num in df['item_num'].unique():
            subset = df[df['item_num'] == item_num]
            pump1 = subset['pump1_ma'].iloc[0]
            pump2 = subset['pump2_ma'].iloc[0]
            ax2.plot(subset['signal_dbm'], subset['meter2_dbm'],
                    marker='s', label=f"P1={pump1}mA, P2={pump2}mA")

        ax2.set_xlabel("Signal Power (dBm)")
        ax2.set_ylabel("Meter 2 Power (dBm)")
        ax2.set_title("Meter 2 (PM100USB) vs Signal Power")
        ax2.legend(bbox_to_anchor=(1.05, 1), loc='upper left', fontsize=8)
        ax2.grid(True)

        plt.tight_layout()

        canvas = FigureCanvasTkAgg(fig, master=plot_window)
        canvas.draw()
        canvas.get_tk_widget().pack(fill='both', expand=True)

    def run(self):
        """Start the GUI application"""
        try:
            self.root.mainloop()
        finally:
            # Cleanup
            if self.pump1:
                self.pump1.disconnect()
            if self.pump2:
                self.pump2.disconnect()
            if self.signal:
                self.signal.disconnect()
            if self.meter1:
                self.meter1.disconnect()
            if self.meter2:
                self.meter2.disconnect()


def main():
    """Main entry point"""
    app = ComprehensiveTestGUI()
    app.run()


if __name__ == "__main__":
    main()
