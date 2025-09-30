"""
Main Application Controller
Manages all instruments and coordinates test execution
"""

import tkinter as tk
from tkinter import ttk, messagebox
import sys
import os
import logging
import threading
import time
from typing import Dict, Optional
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from drivers.pump_laser_driver import PumpLaserDriver
from drivers.signal_laser_driver import SignalLaserDriver
from drivers.power_meter_driver import KeysightN7748CDriver, ThorlabsPM100USBDriver
from gui.main_window import (
    InstrumentStatus, TestConfigFrame, ResultsFrame, LogFrame
)

logger = logging.getLogger(__name__)


class TestApplication:
    """Main application controller for multi-instrument laser testing"""

    def __init__(self, root):
        self.root = root
        self.root.title("Thorlabs Multi-Instrument Laser Test System")
        self.root.geometry("1200x900")

        # Instrument drivers
        self.pump1 = None
        self.pump2 = None
        self.signal_laser = None
        self.meter1 = None
        self.meter2 = None

        # Test control
        self.test_running = False
        self.test_stop_requested = False

        self.setup_logging()
        self.setup_ui()
        self.initialize_instruments()

    def setup_logging(self):
        """Configure logging"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )

    def setup_ui(self):
        """Setup the main user interface"""
        # Main container
        main_container = ttk.Frame(self.root, padding=10)
        main_container.pack(fill=tk.BOTH, expand=True)

        # Title
        title = ttk.Label(main_container,
                         text="Multi-Instrument Laser Test System",
                         font=("Arial", 16, "bold"))
        title.pack(pady=10)

        # Instrument Status Section
        self.status_frame = InstrumentStatus(main_container)
        self.status_frame.pack(fill=tk.X, padx=5, pady=5)
        self.status_frame.set_test_callback(self.test_all_connections)

        # Notebook for tabs
        notebook = ttk.Notebook(main_container)
        notebook.pack(fill=tk.BOTH, expand=True, pady=10)

        # Tab 1: Test Configuration
        self.config_frame = TestConfigFrame(notebook)
        notebook.add(self.config_frame, text="Test Configuration")

        # Tab 2: Results
        self.results_frame = ResultsFrame(notebook)
        notebook.add(self.results_frame, text="Test Results")
        self.results_frame.set_start_callback(self.start_test)
        self.results_frame.set_stop_callback(self.stop_test)

        # Log Frame (bottom)
        self.log_frame = LogFrame(main_container)
        self.log_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        # Setup log handler
        self.setup_log_handler()

    def setup_log_handler(self):
        """Setup logging to GUI"""
        class GUILogHandler(logging.Handler):
            def __init__(self, log_frame):
                super().__init__()
                self.log_frame = log_frame

            def emit(self, record):
                msg = self.format(record)
                level = record.levelname
                # Schedule GUI update in main thread
                self.log_frame.after(0, lambda: self.log_frame.append_log(msg, level))

        handler = GUILogHandler(self.log_frame)
        handler.setFormatter(logging.Formatter('%(name)s - %(message)s'))
        logging.getLogger().addHandler(handler)

    def initialize_instruments(self):
        """Initialize instrument drivers"""
        logger.info("Initializing instrument drivers...")

        # Pump Lasers
        self.pump1 = PumpLaserDriver(
            PumpLaserDriver.LASER_ADDRESSES["laser1"],
            "Pump Laser #1"
        )
        self.pump2 = PumpLaserDriver(
            PumpLaserDriver.LASER_ADDRESSES["laser2"],
            "Pump Laser #2"
        )

        # Signal Laser
        self.signal_laser = SignalLaserDriver()

        # Power Meters
        self.meter1 = KeysightN7748CDriver(resource_name="TCPIP0::K-N7748C-00152::inst0::INSTR", channel=1)
        self.meter2 = ThorlabsPM100USBDriver()

        logger.info("Instrument drivers initialized")

        # Initial connection test
        self.root.after(1000, self.test_all_connections)

    def test_all_connections(self):
        """Test connections to all instruments"""
        logger.info("Testing instrument connections...")

        def test_in_thread():
            # Test Pump Laser 1
            pump1_connected = self.pump1.connect()
            pump1_status = self.pump1.get_status() if pump1_connected else {}
            self.root.after(0, lambda: self.status_frame.set_status(
                "pump1", pump1_connected,
                self.pump1.resource_name,
                pump1_status.get("identity", "") if pump1_connected else "Not Found"
            ))

            # Test Pump Laser 2
            pump2_connected = self.pump2.connect()
            pump2_status = self.pump2.get_status() if pump2_connected else {}
            self.root.after(0, lambda: self.status_frame.set_status(
                "pump2", pump2_connected,
                self.pump2.resource_name,
                pump2_status.get("identity", "") if pump2_connected else "Not Found"
            ))

            # Test Signal Laser
            signal_connected = self.signal_laser.connect()
            signal_status = self.signal_laser.get_status() if signal_connected else {}
            self.root.after(0, lambda: self.status_frame.set_status(
                "signal", signal_connected,
                self.signal_laser.resource_name,
                signal_status.get("identity", "") if signal_connected else "Not Found"
            ))

            # Test Power Meter 1 (N7748C)
            meter1_connected = self.meter1.connect()
            meter1_identity = self.meter1.get_identity() if meter1_connected else "Not Found"
            self.root.after(0, lambda: self.status_frame.set_status(
                "meter1", meter1_connected,
                f"{self.meter1.display_name} (Ch{self.meter1.channel})",
                meter1_identity
            ))

            # Test Power Meter 2 (PM100USB)
            meter2_connected = self.meter2.connect()
            meter2_status = self.meter2.get_status() if meter2_connected else {}
            self.root.after(0, lambda: self.status_frame.set_status(
                "meter2", meter2_connected,
                self.meter2.resource_name,
                meter2_status.get("identity", "") if meter2_connected else "Not Found"
            ))

            logger.info("Connection test complete")

        thread = threading.Thread(target=test_in_thread, daemon=True)
        thread.start()

    def start_test(self):
        """Start the automated test sequence"""
        # Verify connections
        if not self.pump1.is_connected:
            messagebox.showerror("Error", "Pump Laser #1 not connected")
            return
        if not self.pump2.is_connected:
            messagebox.showwarning("Warning", "Pump Laser #2 not connected. Proceeding with Laser #1 only.")

        if not self.signal_laser.is_connected:
            messagebox.showerror("Error", "Signal Laser not connected")
            return

        if not self.meter1.is_connected and not self.meter2.is_connected:
            messagebox.showerror("Error", "No power meters connected")
            return

        # Get configuration
        config = self.config_frame.get_configuration()

        # Confirm start
        total_tests = len(config["pump_currents"]) * len(config["signal_powers"])
        if not messagebox.askyesno("Start Test",
                                   f"Start test with {total_tests} measurement points?\n\n"
                                   f"This will take approximately "
                                   f"{total_tests * config['stabilization_time'] / 60:.1f} minutes."):
            return

        # Start test in separate thread
        self.test_running = True
        self.test_stop_requested = False
        thread = threading.Thread(target=self.run_test_sequence, args=(config,), daemon=True)
        thread.start()

        logger.info("Test sequence started")

    def stop_test(self):
        """Stop the running test"""
        if self.test_running:
            self.test_stop_requested = True
            logger.info("Stop requested - will halt after current measurement")

    def run_test_sequence(self, config: Dict):
        """Execute the full test sequence"""
        try:
            pump_currents = config["pump_currents"]
            signal_powers = config["signal_powers"]
            stab_time = config["stabilization_time"]
            readings_per_point = config["readings_per_point"]

            total_points = len(pump_currents) * len(signal_powers)
            current_point = 0

            logger.info(f"Starting test sequence: {len(pump_currents)} current points x "
                       f"{len(signal_powers)} signal powers = {total_points} measurements")

            # Iterate through pump current settings
            for item_num, (item, pump1_ma, pump2_ma) in enumerate(pump_currents, start=1):

                if self.test_stop_requested:
                    logger.warning("Test stopped by user")
                    break

                logger.info(f"Setting pump currents: Laser#1={pump1_ma}mA, Laser#2={pump2_ma}mA")

                # Set pump laser currents
                self.pump1.set_current(pump1_ma)
                if self.pump2.is_connected:
                    self.pump2.set_current(pump2_ma)

                # Enable pump laser outputs
                self.pump1.set_output(True)
                if self.pump2.is_connected:
                    self.pump2.set_output(True)

                # Wait for stabilization
                time.sleep(stab_time)

                # Iterate through signal laser power settings
                for signal_dbm in signal_powers:

                    if self.test_stop_requested:
                        break

                    current_point += 1

                    logger.info(f"Point {current_point}/{total_points}: "
                               f"Signal laser = {signal_dbm} dBm")

                    # Set signal laser power
                    self.signal_laser.set_power_dbm(signal_dbm)
                    self.signal_laser.set_output(True)

                    # Wait for stabilization
                    time.sleep(stab_time)

                    # Take multiple readings and average
                    meter1_readings = []
                    meter2_readings = []

                    for reading_num in range(readings_per_point):
                        if self.meter1.is_connected:
                            power = self.meter1.get_power_dbm()
                            if power is not None:
                                meter1_readings.append(power)

                        if self.meter2.is_connected:
                            power = self.meter2.get_power_dbm()
                            if power is not None:
                                meter2_readings.append(power)

                        time.sleep(0.2)

                    # Calculate averages
                    meter1_avg = sum(meter1_readings) / len(meter1_readings) if meter1_readings else None
                    meter2_avg = sum(meter2_readings) / len(meter2_readings) if meter2_readings else None

                    # Add result to GUI
                    self.root.after(0, lambda p1=pump1_ma, p2=pump2_ma, sig=signal_dbm,
                                   m1=meter1_avg, m2=meter2_avg:
                                   self.results_frame.add_result(
                                       current_point, p1, p2, sig, m1, m2))

                    # Update progress
                    self.root.after(0, lambda cp=current_point, tp=total_points:
                                   self.results_frame.set_progress(
                                       cp, tp, f"Measuring point {cp}/{tp}"))

                    logger.info(f"Measurement complete: Meter1={meter1_avg:.2f}dBm, "
                               f"Meter2={meter2_avg:.2f}dBm" if meter1_avg and meter2_avg
                               else "Measurement complete")

            # Test complete
            logger.info("Test sequence complete")
            self.root.after(0, lambda: messagebox.showinfo("Test Complete",
                                                          "Test sequence finished successfully!"))

        except Exception as e:
            logger.error(f"Test sequence error: {e}", exc_info=True)
            self.root.after(0, lambda: messagebox.showerror("Test Error",
                                                           f"An error occurred:\n{str(e)}"))

        finally:
            # Disable all outputs
            try:
                self.pump1.set_output(False)
                if self.pump2.is_connected:
                    self.pump2.set_output(False)
                self.signal_laser.set_output(False)
                logger.info("All laser outputs disabled")
            except Exception as e:
                logger.error(f"Error disabling outputs: {e}")

            self.test_running = False
            self.root.after(0, lambda: self.results_frame.on_stop())

    def cleanup(self):
        """Cleanup on application exit"""
        logger.info("Shutting down application...")

        # Disconnect all instruments
        if self.pump1:
            self.pump1.disconnect()
        if self.pump2:
            self.pump2.disconnect()
        if self.signal_laser:
            self.signal_laser.disconnect()
        if self.meter1:
            self.meter1.disconnect()
        if self.meter2:
            self.meter2.disconnect()

        logger.info("Application shutdown complete")


def main():
    """Main application entry point"""
    root = tk.Tk()
    app = TestApplication(root)

    # Handle window close
    def on_closing():
        if app.test_running:
            if not messagebox.askyesno("Test Running",
                                      "A test is currently running. Exit anyway?"):
                return
        app.cleanup()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()


if __name__ == "__main__":
    main()