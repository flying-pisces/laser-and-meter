#!/usr/bin/env python3
"""
Comprehensive Test GUI for Multi-Instrument Laser Characterization

Features:
- 5 instruments: 2 pump lasers, 1 signal laser, 2 power meters
- 3-column independent selection: Pump1 (13 values), Pump2 (13 values), Signal (10 values)
- Real-time power meter displays (Meter 1 & Meter 2)
- Automated test sweep with progress tracking
- Data export to CSV/Excel
- Plotting capabilities
- File upload for test configuration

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

# Extract pump1 and pump2 values separately
PUMP1_CURRENTS_MA = [pair[1] for pair in PUMP_CURRENT_PAIRS]  # 13 values
PUMP2_CURRENTS_MA = [pair[2] for pair in PUMP_CURRENT_PAIRS]  # 13 values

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
        if dbm is not None and dbm > -199:
            self.dbm_var.set(f"{dbm:.2f} dBm")
            mw = 10 ** (dbm / 10.0)
            self.mw_var.set(f"{mw:.6f} mW")
        else:
            self.dbm_var.set("--- dBm")
            self.mw_var.set("")


class EditableTestColumn(ttk.LabelFrame):
    """Editable column with checkboxes and entry fields for test parameters"""

    def __init__(self, parent, title, values, unit=""):
        super().__init__(parent, text=title, padding=10)
        self.values = values
        self.unit = unit
        self.checkboxes = []
        self.entries = []
        self.setup_ui()

    def setup_ui(self):
        """Create scrollable column with checkboxes and editable values"""
        # Canvas with scrollbar
        canvas = tk.Canvas(self, height=300, width=180)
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
        ttk.Label(scrollable_frame, text=f"Value {self.unit}", font=('Arial', 9, 'bold')).grid(
            row=0, column=1, padx=5, pady=5
        )

        # Data rows with checkboxes and editable entries
        for idx, value in enumerate(self.values, start=1):
            # Checkbox
            var = tk.BooleanVar(value=True)  # All checked by default
            cb = ttk.Checkbutton(scrollable_frame, variable=var)
            cb.grid(row=idx, column=0, padx=5, pady=2)
            self.checkboxes.append(var)

            # Editable entry
            entry = ttk.Entry(scrollable_frame, width=10, justify='right')
            entry.insert(0, str(value))
            entry.grid(row=idx, column=1, padx=5, pady=2)
            self.entries.append(entry)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Selection buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill='x', pady=(10, 0))

        ttk.Button(btn_frame, text="Select All", command=self.select_all, width=10).pack(side='top', pady=2)
        ttk.Button(btn_frame, text="Deselect All", command=self.deselect_all, width=10).pack(side='top', pady=2)

    def select_all(self):
        """Select all rows"""
        for var in self.checkboxes:
            var.set(True)

    def deselect_all(self):
        """Deselect all rows"""
        for var in self.checkboxes:
            var.set(False)

    def get_selected_values(self) -> List[float]:
        """Get selected values as floats"""
        selected = []
        for checked, entry in zip(self.checkboxes, self.entries):
            if checked.get():
                try:
                    value = float(entry.get())
                    selected.append(value)
                except ValueError:
                    continue
        return selected

    def load_values_from_list(self, values: List[float], checked: List[bool] = None):
        """Load values from a list and optionally set checkbox states"""
        for idx, value in enumerate(values):
            if idx < len(self.entries):
                self.entries[idx].delete(0, tk.END)
                self.entries[idx].insert(0, str(value))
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

        # Test state
        self.test_running = False
        self.test_data = []
        self.stop_requested = False

        # Create UI
        self.setup_ui()

        # Start real-time meter updates
        self.start_meter_updates()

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

        # Right top: Meter displays side by side
        meters_frame = ttk.Frame(top_frame)
        meters_frame.pack(side='left', fill='y')

        self.meter1_display = PowerMeterDisplay(meters_frame, "Meter 1 (N7748C Ch1)", "blue")
        self.meter1_display.pack(side='left', padx=5)

        self.meter2_display = PowerMeterDisplay(meters_frame, "Meter 2 (PM100USB)", "green")
        self.meter2_display.pack(side='left', padx=5)

        # Middle section: 3-column test parameter selection
        matrix_frame = ttk.LabelFrame(self.root, text="Test Parameter Selection (Independent Columns)", padding=10)
        matrix_frame.pack(fill='both', expand=True, padx=10, pady=10)

        # File upload button
        upload_frame = ttk.Frame(matrix_frame)
        upload_frame.pack(fill='x', pady=(0, 10))

        ttk.Button(upload_frame, text="📁 Load Configuration from File", command=self.load_config_file).pack(side='left', padx=5)
        ttk.Label(upload_frame, text="Select test parameters below or load from file", foreground="gray").pack(side='left', padx=10)

        # 3 columns side by side
        columns_frame = ttk.Frame(matrix_frame)
        columns_frame.pack(fill='both', expand=True)

        # Column 1: Pump Laser 1
        self.pump1_column = EditableTestColumn(columns_frame, "Pump Laser 1 (mA)", PUMP1_CURRENTS_MA, "(mA)")
        self.pump1_column.pack(side='left', fill='both', expand=True, padx=5)

        # Column 2: Pump Laser 2
        self.pump2_column = EditableTestColumn(columns_frame, "Pump Laser 2 (mA)", PUMP2_CURRENTS_MA, "(mA)")
        self.pump2_column.pack(side='left', fill='both', expand=True, padx=5)

        # Column 3: Signal Laser
        self.signal_column = EditableTestColumn(columns_frame, "Signal Power (dBm)", SIGNAL_POWER_LEVELS_DBM, "(dBm)")
        self.signal_column.pack(side='left', fill='both', expand=True, padx=5)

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

        # Progress bar
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(control_frame, variable=self.progress_var, maximum=100)
        self.progress_bar.pack(fill='x', pady=(10, 5))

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

            # Parse file format: pump1_values, pump2_values, signal_values
            # Example format:
            # PUMP1: 1411,1200,1100,1000
            # PUMP2: 1335,1200,1100,1020
            # SIGNAL: 0,1,3,5,7

            pump1_values = []
            pump2_values = []
            signal_values = []

            for line in lines:
                line = line.strip()
                if line.startswith("PUMP1:"):
                    pump1_values = [float(x.strip()) for x in line.split(":")[1].split(",")]
                elif line.startswith("PUMP2:"):
                    pump2_values = [float(x.strip()) for x in line.split(":")[1].split(",")]
                elif line.startswith("SIGNAL:"):
                    signal_values = [float(x.strip()) for x in line.split(":")[1].split(",")]

            # Apply to GUI
            if pump1_values:
                self.pump1_column.load_values_from_list(pump1_values)
            if pump2_values:
                self.pump2_column.load_values_from_list(pump2_values)
            if signal_values:
                self.signal_column.load_values_from_list(signal_values)

            messagebox.showinfo("Configuration Loaded", f"Loaded configuration from {os.path.basename(filename)}")

        except Exception as e:
            messagebox.showerror("Load Error", f"Failed to load configuration: {e}")

    def test_all_connections(self):
        """Test connections to all instruments"""
        self.status_var.set("Testing connections...")

        def test_connections_thread():
            # Pump Laser 1
            try:
                self.pump1 = PumpLaserDriver(PUMP_LASER_1_ADDRESS)
                connected = self.pump1.connect()
                identity = self.pump1.get_identity() if connected else ""
                self.root.after(0, lambda: self.instrument_panel.update_status("pump1", connected, identity))
            except Exception as e:
                self.root.after(0, lambda: self.instrument_panel.update_status("pump1", False))

            # Pump Laser 2
            try:
                self.pump2 = PumpLaserDriver(PUMP_LASER_2_ADDRESS)
                connected = self.pump2.connect()
                identity = self.pump2.get_identity() if connected else ""
                self.root.after(0, lambda: self.instrument_panel.update_status("pump2", connected, identity))
            except Exception as e:
                self.root.after(0, lambda: self.instrument_panel.update_status("pump2", False))

            # Signal Laser
            try:
                self.signal = SignalLaserDriver(SIGNAL_LASER_ADDRESS)
                connected = self.signal.connect()
                identity = self.signal.get_identity() if connected else ""
                self.root.after(0, lambda: self.instrument_panel.update_status("signal", connected, identity))
            except Exception as e:
                self.root.after(0, lambda: self.instrument_panel.update_status("signal", False))

            # Power Meter 1 (N7748C)
            try:
                self.meter1 = KeysightN7748CDriver(POWER_METER_N7748C_ADDRESS, channel=1)
                connected = self.meter1.connect()
                identity = self.meter1.get_identity() if connected else ""
                self.root.after(0, lambda: self.instrument_panel.update_status("meter1", connected, identity))
                if connected:
                    self.meter1.configure_for_measurement()
            except Exception as e:
                self.root.after(0, lambda: self.instrument_panel.update_status("meter1", False))

            # Power Meter 2 (PM100USB)
            try:
                self.meter2 = ThorlabsPM100USBDriver(POWER_METER_PM100USB_ADDRESS)
                connected = self.meter2.connect()
                identity = self.meter2.get_identity() if connected else ""
                self.root.after(0, lambda: self.instrument_panel.update_status("meter2", connected, identity))
                if connected:
                    self.meter2.configure_for_measurement()
            except Exception as e:
                self.root.after(0, lambda: self.instrument_panel.update_status("meter2", False))

            self.root.after(0, lambda: self.status_var.set("Connection test complete. Ready to run sweep."))

        threading.Thread(target=test_connections_thread, daemon=True).start()

    def start_meter_updates(self):
        """Start background thread for real-time meter updates"""
        def update_loop():
            while True:
                if self.meter1 and self.meter1.is_connected:
                    try:
                        dbm1 = self.meter1.get_power_dbm()
                        self.root.after(0, lambda d=dbm1: self.meter1_display.update_reading(d))
                    except:
                        pass

                if self.meter2 and self.meter2.is_connected:
                    try:
                        dbm2 = self.meter2.get_power_dbm()
                        self.root.after(0, lambda d=dbm2: self.meter2_display.update_reading(d))
                    except:
                        pass

                time.sleep(0.5)  # Update every 0.5 seconds

        threading.Thread(target=update_loop, daemon=True).start()

    def start_test(self):
        """Start automated test sweep"""
        if self.test_running:
            messagebox.showwarning("Test Running", "Test is already running")
            return

        # Get selected values
        pump1_values = self.pump1_column.get_selected_values()
        pump2_values = self.pump2_column.get_selected_values()
        signal_values = self.signal_column.get_selected_values()

        if not pump1_values or not pump2_values or not signal_values:
            messagebox.showwarning("No Selection", "Please select at least one value from each column")
            return

        # Calculate total combinations
        total_points = len(pump1_values) * len(pump2_values) * len(signal_values)

        # Confirm with user
        msg = f"Start test sweep?\n\n"
        msg += f"Pump1: {len(pump1_values)} values\n"
        msg += f"Pump2: {len(pump2_values)} values\n"
        msg += f"Signal: {len(signal_values)} values\n"
        msg += f"\nTotal measurements: {total_points}"

        if not messagebox.askyesno("Confirm Test", msg):
            return

        # Start test thread
        self.test_running = True
        self.stop_requested = False
        self.test_data = []
        threading.Thread(target=self._run_test_sweep, args=(pump1_values, pump2_values, signal_values), daemon=True).start()

    def _run_test_sweep(self, pump1_values, pump2_values, signal_values):
        """Run the test sweep (background thread)"""
        total_points = len(pump1_values) * len(pump2_values) * len(signal_values)
        current_point = 0

        try:
            # Triple nested loop for all combinations
            for pump1_current in pump1_values:
                if self.stop_requested:
                    break

                for pump2_current in pump2_values:
                    if self.stop_requested:
                        break

                    # Set pump currents
                    if self.pump1 and self.pump1.is_connected:
                        self.pump1.set_current_ma(pump1_current)
                    if self.pump2 and self.pump2.is_connected:
                        self.pump2.set_current_ma(pump2_current)

                    time.sleep(2)  # Stabilization time

                    for signal_power in signal_values:
                        if self.stop_requested:
                            break

                        current_point += 1
                        progress = (current_point / total_points) * 100

                        # Set signal power
                        if self.signal and self.signal.is_connected:
                            self.signal.set_power_dbm(signal_power)

                        time.sleep(2)  # Stabilization time

                        # Update status
                        status_msg = f"Point {current_point}/{total_points}: Pump1={pump1_current}mA, Pump2={pump2_current}mA, Signal={signal_power}dBm"
                        self.root.after(0, lambda s=status_msg: self.status_var.set(s))
                        self.root.after(0, lambda p=progress: self.progress_var.set(p))

                        # Read power meters
                        meter1_dbm = self.meter1.get_power_dbm() if self.meter1 and self.meter1.is_connected else None
                        meter2_dbm = self.meter2.get_power_dbm() if self.meter2 and self.meter2.is_connected else None

                        # Store data
                        data_point = {
                            'timestamp': datetime.now().isoformat(),
                            'pump1_current_ma': pump1_current,
                            'pump2_current_ma': pump2_current,
                            'signal_power_dbm': signal_power,
                            'meter1_power_dbm': meter1_dbm,
                            'meter2_power_dbm': meter2_dbm,
                        }
                        self.test_data.append(data_point)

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

    def run(self):
        """Start the GUI"""
        self.root.mainloop()


if __name__ == "__main__":
    app = ComprehensiveTestGUI()
    app.run()
