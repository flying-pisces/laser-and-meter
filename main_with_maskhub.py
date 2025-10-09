#!/usr/bin/env python3
"""
Comprehensive Test GUI for Multi-Instrument Laser Characterization with MaskHub Integration

NEW FEATURES:
- MaskHub data upload during test sweep
- Plot export and upload to MaskHub
- Run management with MaskHub
- Real-time upload status tracking

Features:
- 5 instruments: 2 pump lasers, 1 signal laser, 2 power meters
- Paired pump laser selection (Pump1 + Pump2 share checkboxes)
- Independent signal laser selection
- Real-time power meter displays (Meter 1 & Meter 2)
- Automated test sweep with progress tracking
- **MaskHub Integration**: Automatic upload during test
- Data export to CSV/Excel
- Plotting capabilities with MaskHub upload
- File upload for test configuration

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
from pathlib import Path
import io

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

# Import MaskHub integration
from maskhub.maskhub_config import MaskHubConfigManager
from maskhub.maskhub_service import MaskHubService, MaskHubConfig, MeasurementData, RunMetadata

# SOW: Pump current pairs from specification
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
    (16, 50, 200, True),
    (17, 50, 100, True),
    (18, 50, 50, True),
]

# SOW1: 10 signal laser power settings (dBm)
SIGNAL_LASER_POWERS_DBM = [0, 1, 3, 5, 7, 9, 11, 13, 15, 17]


class MaskHubPanel(ttk.LabelFrame):
    """MaskHub configuration and status panel"""

    def __init__(self, parent):
        super().__init__(parent, text="MaskHub Integration", padding=10)
        self.maskhub_service = None
        self.current_run_id = None
        self.upload_enabled_var = tk.BooleanVar(value=True)
        self.mask_id_var = tk.StringVar(value="")
        self.run_name_var = tk.StringVar(value="")
        self.operator_var = tk.StringVar(value="Chuck Yin")
        self.status_var = tk.StringVar(value="Not initialized")
        self.upload_count_var = tk.StringVar(value="0/0")
        self.setup_ui()

        # Initialize MaskHub service
        self.initialize_maskhub()

    def setup_ui(self):
        """Create MaskHub configuration UI"""
        # Row 1: Enable checkbox
        row1 = ttk.Frame(self)
        row1.pack(fill='x', pady=5)

        ttk.Checkbutton(
            row1,
            text="Enable MaskHub Upload",
            variable=self.upload_enabled_var,
            command=self.toggle_maskhub
        ).pack(side='left')

        # Status label
        status_label = ttk.Label(
            row1,
            textvariable=self.status_var,
            foreground="gray",
            font=('Arial', 9)
        )
        status_label.pack(side='left', padx=10)

        # Row 2: Mask ID
        row2 = ttk.Frame(self)
        row2.pack(fill='x', pady=5)

        ttk.Label(row2, text="Mask ID:", width=12).pack(side='left')
        ttk.Entry(row2, textvariable=self.mask_id_var, width=15).pack(side='left', padx=5)
        ttk.Label(row2, text="(Required)", foreground="red", font=('Arial', 8)).pack(side='left')

        # Row 3: Run Name
        row3 = ttk.Frame(self)
        row3.pack(fill='x', pady=5)

        ttk.Label(row3, text="Run Name:", width=12).pack(side='left')
        ttk.Entry(row3, textvariable=self.run_name_var, width=30).pack(side='left', padx=5)
        ttk.Button(row3, text="Auto-generate", command=self.auto_generate_run_name).pack(side='left')

        # Row 4: Operator
        row4 = ttk.Frame(self)
        row4.pack(fill='x', pady=5)

        ttk.Label(row4, text="Operator:", width=12).pack(side='left')
        ttk.Entry(row4, textvariable=self.operator_var, width=20).pack(side='left', padx=5)

        # Row 5: Upload stats
        row5 = ttk.Frame(self)
        row5.pack(fill='x', pady=5)

        ttk.Label(row5, text="Uploads:", font=('Arial', 9, 'bold')).pack(side='left')
        ttk.Label(row5, textvariable=self.upload_count_var, font=('Arial', 10), foreground='blue').pack(side='left', padx=5)

    def initialize_maskhub(self):
        """Initialize MaskHub service"""
        try:
            config_manager = MaskHubConfigManager()
            credentials = config_manager.get_credentials()

            if not credentials:
                self.status_var.set("No credentials - check maskhub_config.json")
                self.upload_enabled_var.set(False)
                return

            settings = config_manager.get_settings()
            config = MaskHubConfig(
                api_url=credentials.api_url,
                api_v3_url=credentials.api_v3_url,
                api_token=credentials.api_token,
                **settings
            )

            self.maskhub_service = MaskHubService(config)
            self.status_var.set("✓ Connected")

            # Auto-generate run name
            self.auto_generate_run_name()

        except Exception as e:
            self.status_var.set(f"Init error: {str(e)[:30]}")
            self.upload_enabled_var.set(False)

    def toggle_maskhub(self):
        """Toggle MaskHub upload on/off"""
        if self.upload_enabled_var.get():
            if not self.maskhub_service:
                self.initialize_maskhub()
        else:
            self.status_var.set("Upload disabled")

    def auto_generate_run_name(self):
        """Generate automatic run name"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        operator = self.operator_var.get().replace(" ", "_")
        run_name = f"{operator}_Laser_Test_{timestamp}"
        self.run_name_var.set(run_name)

    def create_run(self) -> Optional[int]:
        """Create a new run in MaskHub"""
        if not self.upload_enabled_var.get() or not self.maskhub_service:
            return None

        mask_id_str = self.mask_id_var.get().strip()
        if not mask_id_str:
            messagebox.showwarning("MaskHub", "Mask ID is required for MaskHub upload")
            return None

        try:
            mask_id = int(mask_id_str)
        except ValueError:
            messagebox.showerror("MaskHub", "Mask ID must be a number")
            return None

        run_name = self.run_name_var.get().strip()
        if not run_name:
            self.auto_generate_run_name()
            run_name = self.run_name_var.get()

        try:
            metadata = RunMetadata(
                mask_id=mask_id,
                run_name=run_name,
                test_software_name="ComprehensiveTestGUI",
                test_software_version="2.0_MaskHub",
                operator=self.operator_var.get(),
                station="EdgeCoupling_Lab"
            )

            run_id = self.maskhub_service.create_run(metadata)
            if run_id:
                self.current_run_id = run_id
                self.status_var.set(f"✓ Run created: ID={run_id}")
                return run_id
            else:
                self.status_var.set("Run creation failed")
                return None

        except Exception as e:
            self.status_var.set(f"Error: {str(e)[:30]}")
            messagebox.showerror("MaskHub Error", f"Failed to create run: {e}")
            return None

    def upload_measurement_point(self, data_point: dict, point_index: int) -> bool:
        """Upload a single measurement point to MaskHub"""
        if not self.upload_enabled_var.get() or not self.maskhub_service:
            return False

        if not self.current_run_id:
            return False

        try:
            # Create temp parquet file with measurement data
            temp_dir = Path("laser_data") / self.run_name_var.get()
            temp_dir.mkdir(parents=True, exist_ok=True)

            temp_file = temp_dir / f"measurement_{point_index:04d}.parquet"

            # Convert data point to DataFrame and save
            df = pd.DataFrame([data_point])
            df.to_parquet(temp_file)

            # Prepare measurement for upload
            measurement_data = MeasurementData(
                mask_id=int(self.mask_id_var.get()),
                run_name=self.run_name_var.get(),
                lot_name="LOT001",  # You can make this configurable
                wafer_name="WAFER001",  # You can make this configurable
                die_x=0,  # You can make this configurable
                die_y=0,  # You can make this configurable
                device_name=f"Laser_Sweep_Point_{point_index}",
                measurement_type="laser_characterization",
                test_station_name="EdgeCoupling_Lab",
                raw_data_path=temp_file,
                test_meta={
                    'pump1_current_ma': data_point.get('pump1_current_ma'),
                    'pump2_current_ma': data_point.get('pump2_current_ma'),
                    'signal_power_dbm': data_point.get('signal_power_dbm'),
                    'meter1_power_dbm': data_point.get('meter1_power_dbm'),
                    'meter2_power_dbm': data_point.get('meter2_power_dbm'),
                    'timestamp': data_point.get('timestamp'),
                },
                timestamp=data_point.get('timestamp')
            )

            status_code, result = self.maskhub_service.upload_measurement(measurement_data, self.current_run_id)

            if status_code == 200:
                return True
            else:
                print(f"Upload failed: {result}")
                return False

        except Exception as e:
            print(f"Upload error: {e}")
            return False

    def upload_plot(self, fig: plt.Figure, plot_name: str = "test_results_plot.png") -> bool:
        """Upload plot to MaskHub as attachment"""
        if not self.upload_enabled_var.get() or not self.maskhub_service or not self.current_run_id:
            return False

        try:
            # Save plot to temporary file
            temp_dir = Path("laser_data") / self.run_name_var.get()
            temp_dir.mkdir(parents=True, exist_ok=True)

            plot_file = temp_dir / plot_name
            fig.savefig(plot_file, dpi=150, bbox_inches='tight')

            # Upload as attachment
            success = self.maskhub_service.post_attachment(
                self.current_run_id,
                plot_file,
                plot_name
            )

            if success:
                self.status_var.set(f"✓ Plot uploaded: {plot_name}")

            return success

        except Exception as e:
            print(f"Plot upload error: {e}")
            return False

    def finish_run(self):
        """Finish the current run"""
        if self.current_run_id and self.maskhub_service:
            try:
                # You can trigger analysis here if needed
                # self.maskhub_service.trigger_die_analysis(self.run_name_var.get())
                self.status_var.set(f"✓ Run finished")
                self.current_run_id = None
            except Exception as e:
                print(f"Finish run error: {e}")


# Import original classes from main.py
from main import (
    InstrumentPanel,
    PowerMeterDisplay,
    LaserCurrentDisplay,
    SignalLaserPowerDisplay,
    PairedPumpLaserPanel,
    SignalLaserPanel
)


class ComprehensiveTestGUIWithMaskHub:
    """Enhanced GUI with MaskHub integration"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Comprehensive Multi-Instrument Laser Test System + MaskHub")
        self.root.geometry("1500x1000")

        # Instruments
        self.pump1 = None
        self.pump2 = None
        self.signal = None
        self.meter1 = None
        self.meter2 = None

        # Track last commanded values
        self.last_signal_power_set = None

        # Test state
        self.test_running = False
        self.test_data = []
        self.stop_requested = False

        # MaskHub upload tracking
        self.upload_success_count = 0
        self.upload_fail_count = 0

        # Create UI
        self.setup_ui()

        # Start real-time meter updates
        self.start_meter_updates()

        # Register cleanup
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Auto-trigger connection test
        self.root.after(500, self.test_all_connections)

    def setup_ui(self):
        """Create main GUI layout with MaskHub panel"""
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

        # Right top: Real-time displays
        displays_frame = ttk.Frame(top_frame)
        displays_frame.pack(side='left', fill='y')

        # Pump laser displays
        pump_displays_frame = ttk.Frame(displays_frame)
        pump_displays_frame.pack(fill='x', pady=(0, 5))

        self.pump1_display = LaserCurrentDisplay(pump_displays_frame, "Pump Laser 1 Current", "darkorange")
        self.pump1_display.pack(side='left', padx=5)

        self.pump2_display = LaserCurrentDisplay(pump_displays_frame, "Pump Laser 2 Current", "orangered")
        self.pump2_display.pack(side='left', padx=5)

        # Signal laser display
        signal_display_frame = ttk.Frame(displays_frame)
        signal_display_frame.pack(fill='x', pady=(0, 5))

        self.signal_display = SignalLaserPowerDisplay(signal_display_frame, "Signal Laser Power", "purple")
        self.signal_display.pack(side='left', padx=5)

        # Power meter displays
        meters_frame = ttk.Frame(displays_frame)
        meters_frame.pack(fill='x')

        self.meter1_display = PowerMeterDisplay(meters_frame, "Meter 1 (N7748C Ch1)", "blue")
        self.meter1_display.pack(side='left', padx=5)

        self.meter2_display = PowerMeterDisplay(meters_frame, "Meter 2 (PM100USB)", "green")
        self.meter2_display.pack(side='left', padx=5)

        # NEW: MaskHub Panel
        self.maskhub_panel = MaskHubPanel(self.root)
        self.maskhub_panel.pack(fill='x', padx=10, pady=(0, 10))

        # Middle section: Test parameter selection
        matrix_frame = ttk.LabelFrame(self.root, text="Test Parameter Selection", padding=10)
        matrix_frame.pack(fill='both', expand=True, padx=10, pady=10)

        # File upload button
        upload_frame = ttk.Frame(matrix_frame)
        upload_frame.pack(fill='x', pady=(0, 10))

        ttk.Button(upload_frame, text="📁 Load Configuration from File", command=self.load_config_file).pack(side='left', padx=5)
        ttk.Label(upload_frame, text="Test iterations = Pump pairs × Signal currents", foreground="gray", font=('Arial', 9, 'italic')).pack(side='left', padx=10)

        # 2 panels: Paired pumps + Signal
        panels_frame = ttk.Frame(matrix_frame)
        panels_frame.pack(fill='both', expand=True)

        self.pump_panel = PairedPumpLaserPanel(panels_frame)
        self.pump_panel.pack(side='left', fill='both', expand=True, padx=5)

        self.signal_panel = SignalLaserPanel(panels_frame)
        self.signal_panel.pack(side='left', fill='both', expand=True, padx=5)

        # Bottom section: Control buttons
        control_frame = ttk.Frame(self.root, padding=10)
        control_frame.pack(fill='x', padx=10, pady=(0, 10))

        # Buttons
        btn_row = ttk.Frame(control_frame)
        btn_row.pack(fill='x')

        ttk.Button(btn_row, text="▶ RUN", command=self.start_test, width=15, style="Accent.TButton").pack(side='left', padx=5)
        ttk.Button(btn_row, text="■ STOP", command=self.stop_test, width=15).pack(side='left', padx=5)
        ttk.Button(btn_row, text="💾 Save Results", command=self.save_results, width=15).pack(side='left', padx=5)
        ttk.Button(btn_row, text="📊 View & Upload Plot", command=self.plot_results, width=18).pack(side='left', padx=5)

        # Progress section
        progress_frame = ttk.Frame(control_frame)
        progress_frame.pack(fill='x', pady=(10, 0))

        progress_info_frame = ttk.Frame(progress_frame)
        progress_info_frame.pack(fill='x', pady=(0, 5))

        ttk.Label(progress_info_frame, text="Progress:", font=('Arial', 9, 'bold')).pack(side='left', padx=(0, 10))

        self.iteration_var = tk.StringVar(value="0/0")
        ttk.Label(progress_info_frame, textvariable=self.iteration_var, font=('Arial', 11, 'bold'), foreground='blue').pack(side='left', padx=(0, 10))

        self.progress_percent_var = tk.StringVar(value="0%")
        ttk.Label(progress_info_frame, textvariable=self.progress_percent_var, font=('Arial', 10), foreground='gray').pack(side='left')

        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(progress_frame, variable=self.progress_var, maximum=100)
        self.progress_bar.pack(fill='x', pady=(0, 5))

        self.status_var = tk.StringVar(value="Ready. Select test parameters and click RUN to start sweep.")
        status_label = ttk.Label(control_frame, textvariable=self.status_var, font=('Arial', 10))
        status_label.pack(fill='x')

    # Import methods from main.py
    from main import (
        load_config_file,
        test_all_connections,
        start_meter_updates,
        stop_test,
        save_results,
        disconnect_all_instruments,
        on_closing
    )

    def start_test(self):
        """Start automated test sweep with MaskHub upload"""
        if self.test_running:
            messagebox.showwarning("Test Running", "Test is already running")
            return

        pump_pairs = self.pump_panel.get_selected_pairs()
        signal_powers_dbm = self.signal_panel.get_selected_powers()

        if not pump_pairs or not signal_powers_dbm:
            messagebox.showwarning("No Selection", "Please select at least one pump pair and one signal power")
            return

        total_points = len(pump_pairs) * len(signal_powers_dbm)

        # Create MaskHub run if enabled
        maskhub_run_created = False
        if self.maskhub_panel.upload_enabled_var.get():
            run_id = self.maskhub_panel.create_run()
            if run_id:
                maskhub_run_created = True
            else:
                response = messagebox.askyesno(
                    "MaskHub Warning",
                    "Failed to create MaskHub run. Continue test without upload?"
                )
                if not response:
                    return

        msg = f"Start test sweep?\n\n"
        msg += f"Pump pairs: {len(pump_pairs)}\n"
        msg += f"Signal powers: {len(signal_powers_dbm)} (dBm)\n"
        msg += f"\nTotal measurements: {total_points}\n"
        if maskhub_run_created:
            msg += f"\n✓ MaskHub run created: {self.maskhub_panel.run_name_var.get()}"

        if not messagebox.askyesno("Confirm Test", msg):
            return

        self.test_running = True
        self.stop_requested = False
        self.test_data = []
        self.upload_success_count = 0
        self.upload_fail_count = 0

        threading.Thread(target=self._run_test_sweep, args=(pump_pairs, signal_powers_dbm), daemon=True).start()

    def _run_test_sweep(self, pump_pairs, signal_powers_dbm):
        """Run test sweep with MaskHub upload"""
        total_points = len(pump_pairs) * len(signal_powers_dbm)
        current_point = 0

        try:
            # Enable laser outputs
            self.root.after(0, lambda: self.status_var.set("Enabling laser outputs..."))
            if self.pump1 and self.pump1.is_connected:
                self.pump1.set_output(True)
            if self.pump2 and self.pump2.is_connected:
                self.pump2.set_output(True)
            if self.signal and self.signal.is_connected:
                self.signal.set_output(True)
            time.sleep(1.0)

            # Nested loop: pump_pairs × signal_powers
            for pump1_ma, pump2_ma in pump_pairs:
                if self.stop_requested:
                    break

                # Set pump currents
                if self.pump1 and self.pump1.is_connected:
                    self.pump1.set_current(pump1_ma)
                if self.pump2 and self.pump2.is_connected:
                    self.pump2.set_current(pump2_ma)

                # Update GUI
                try:
                    if self.pump1 and self.pump1.is_connected:
                        actual1 = self.pump1.get_current_actual()
                        setpoint1 = self.pump1.get_current_setpoint()
                        self.root.after(0, lambda a=actual1, s=setpoint1: self.pump1_display.update_reading(a, s))
                    if self.pump2 and self.pump2.is_connected:
                        actual2 = self.pump2.get_current_actual()
                        setpoint2 = self.pump2.get_current_setpoint()
                        self.root.after(0, lambda a=actual2, s=setpoint2: self.pump2_display.update_reading(a, s))
                    self.root.update_idletasks()
                except Exception as e:
                    print(f"GUI update error: {e}")

                time.sleep(2)  # Stabilization

                for signal_dbm in signal_powers_dbm:
                    if self.stop_requested:
                        break

                    current_point += 1
                    progress = (current_point / total_points) * 100

                    # Set signal power
                    if self.signal and self.signal.is_connected:
                        self.signal.set_power_dbm(signal_dbm)
                        self.last_signal_power_set = signal_dbm

                    time.sleep(2)  # Stabilization

                    # Update progress
                    self.root.after(0, lambda p=progress: self.progress_var.set(p))
                    self.root.after(0, lambda c=current_point, t=total_points: self.iteration_var.set(f"{c}/{t}"))
                    self.root.after(0, lambda p=progress: self.progress_percent_var.set(f"{p:.1f}%"))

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

                    # Upload to MaskHub
                    if self.maskhub_panel.upload_enabled_var.get():
                        upload_success = self.maskhub_panel.upload_measurement_point(data_point, current_point)
                        if upload_success:
                            self.upload_success_count += 1
                        else:
                            self.upload_fail_count += 1

                        # Update upload counter
                        upload_text = f"{self.upload_success_count}/{current_point}"
                        if self.upload_fail_count > 0:
                            upload_text += f" ({self.upload_fail_count} failed)"
                        self.root.after(0, lambda t=upload_text: self.maskhub_panel.upload_count_var.set(t))

            # Test complete
            if self.stop_requested:
                self.root.after(0, lambda: self.status_var.set(f"Test stopped. {len(self.test_data)} points collected."))
            else:
                self.root.after(0, lambda: self.status_var.set(f"Test complete! {len(self.test_data)} points collected."))
                self.root.after(0, lambda: self.progress_var.set(100))

                # Finish MaskHub run
                if self.maskhub_panel.upload_enabled_var.get():
                    self.maskhub_panel.finish_run()

        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Test Error", f"Error during test: {e}"))
            self.root.after(0, lambda: self.status_var.set(f"Test error: {e}"))

        finally:
            # Disable laser outputs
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

    def plot_results(self):
        """Plot test results and upload to MaskHub"""
        if not self.test_data:
            messagebox.showwarning("No Data", "No test data to plot")
            return

        try:
            df = pd.DataFrame(self.test_data)

            # Create plot window
            plot_window = tk.Toplevel(self.root)
            plot_window.title("Test Results Plot")
            plot_window.geometry("1000x750")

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

            # Add MaskHub upload button
            btn_frame = ttk.Frame(plot_window)
            btn_frame.pack(fill='x', padx=10, pady=10)

            def upload_plot_to_maskhub():
                if self.maskhub_panel.upload_enabled_var.get():
                    success = self.maskhub_panel.upload_plot(fig, "test_results_plot.png")
                    if success:
                        messagebox.showinfo("MaskHub", "Plot uploaded successfully!")
                    else:
                        messagebox.showwarning("MaskHub", "Plot upload failed")
                else:
                    messagebox.showinfo("MaskHub", "MaskHub upload is disabled")

            ttk.Button(
                btn_frame,
                text="📤 Upload Plot to MaskHub",
                command=upload_plot_to_maskhub
            ).pack(side='left', padx=5)

            ttk.Label(
                btn_frame,
                text=f"Run: {self.maskhub_panel.run_name_var.get()}",
                foreground="gray"
            ).pack(side='left', padx=10)

        except Exception as e:
            messagebox.showerror("Plot Error", f"Failed to create plot: {e}")

    def run(self):
        """Start the GUI"""
        self.root.mainloop()


if __name__ == "__main__":
    app = ComprehensiveTestGUIWithMaskHub()
    app.run()
