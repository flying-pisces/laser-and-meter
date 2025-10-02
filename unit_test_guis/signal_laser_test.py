#!/usr/bin/env python3
"""
Unit Test GUI for Signal Laser
Set power in dBm and read back actual value via API
"""

import sys
import os
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import time

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.drivers.signal_laser_driver import SignalLaserDriver
from src.config.instrument_addresses import SIGNAL_LASER_ADDRESS


class SignalLaserTestGUI:
    """Unit test GUI for Signal Laser"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Signal Laser Unit Test - Power Set/Read (dBm)")
        self.root.geometry("600x550")

        # Driver
        self.driver = SignalLaserDriver(SIGNAL_LASER_ADDRESS)
        self.is_connected = False
        self.auto_update_running = False

        # Variables
        self.status_var = tk.StringVar(value="Not Connected")
        self.set_power_var = tk.StringVar(value="0.0")  # Default safe value
        self.read_power_var = tk.StringVar(value="---")
        self.wavelength_var = tk.StringVar(value="1550.0")

        self.setup_ui()
        self.root.after(100, self.connect_laser)

    def setup_ui(self):
        """Create GUI layout"""
        # Title
        title = ttk.Label(
            self.root,
            text="Signal Laser Power Test (dBm)",
            font=('Arial', 16, 'bold')
        )
        title.pack(pady=10)

        # Address info
        addr_frame = ttk.LabelFrame(self.root, text="Instrument Info", padding=10)
        addr_frame.pack(fill='x', padx=10, pady=5)

        ttk.Label(addr_frame, text=f"Address: {SIGNAL_LASER_ADDRESS}").pack(anchor='w')
        ttk.Label(addr_frame, text="Type: HP/Agilent 8164A/B").pack(anchor='w')

        # Status
        status_frame = ttk.Frame(self.root)
        status_frame.pack(fill='x', padx=10, pady=5)

        ttk.Label(status_frame, text="Status:").pack(side='left')
        status_label = ttk.Label(
            status_frame,
            textvariable=self.status_var,
            font=('Arial', 10, 'bold'),
            foreground='red'
        )
        status_label.pack(side='left', padx=10)

        # Connection buttons
        conn_frame = ttk.Frame(self.root)
        conn_frame.pack(fill='x', padx=10, pady=5)

        ttk.Button(conn_frame, text="Connect", command=self.connect_laser, width=15).pack(side='left', padx=5)
        ttk.Button(conn_frame, text="Disconnect", command=self.disconnect_laser, width=15).pack(side='left', padx=5)

        # Power control
        control_frame = ttk.LabelFrame(self.root, text="Power Control (dBm)", padding=10)
        control_frame.pack(fill='both', expand=True, padx=10, pady=10)

        # Set power
        set_frame = ttk.Frame(control_frame)
        set_frame.pack(fill='x', pady=10)

        ttk.Label(set_frame, text="Set Power (dBm):", font=('Arial', 12)).pack(side='left')
        ttk.Entry(set_frame, textvariable=self.set_power_var, width=10, font=('Arial', 12)).pack(side='left', padx=10)
        ttk.Button(set_frame, text="Set Power", command=self.set_power, width=15).pack(side='left', padx=5)

        # Quick set buttons (SOW1 values)
        quick_frame1 = ttk.Frame(control_frame)
        quick_frame1.pack(fill='x', pady=5)

        ttk.Label(quick_frame1, text="SOW1 Values:").pack(side='left', padx=(0, 10))
        for power in [0, 1, 3, 5, 7]:
            ttk.Button(
                quick_frame1,
                text=f"{power} dBm",
                command=lambda p=power: self.quick_set(p),
                width=8
            ).pack(side='left', padx=2)

        quick_frame2 = ttk.Frame(control_frame)
        quick_frame2.pack(fill='x', pady=5)

        ttk.Label(quick_frame2, text=" " * 12).pack(side='left')  # Spacing
        for power in [9, 11, 13, 15, 17]:
            ttk.Button(
                quick_frame2,
                text=f"{power} dBm",
                command=lambda p=power: self.quick_set(p),
                width=8
            ).pack(side='left', padx=2)

        # Read power display
        read_frame = ttk.Frame(control_frame)
        read_frame.pack(fill='x', pady=20)

        ttk.Label(read_frame, text="Actual Power (API Read):", font=('Arial', 12)).pack(anchor='w')

        ttk.Label(
            read_frame,
            textvariable=self.read_power_var,
            font=('Arial', 32, 'bold'),
            foreground='purple'
        ).pack(pady=10)

        ttk.Button(read_frame, text="Read Power Once", command=self.read_power, width=20).pack(pady=5)

        # Wavelength control
        wl_frame = ttk.LabelFrame(self.root, text="Wavelength Control", padding=10)
        wl_frame.pack(fill='x', padx=10, pady=5)

        wl_control_frame = ttk.Frame(wl_frame)
        wl_control_frame.pack(fill='x')

        ttk.Label(wl_control_frame, text="Wavelength (nm):").pack(side='left')
        ttk.Entry(wl_control_frame, textvariable=self.wavelength_var, width=10).pack(side='left', padx=10)
        ttk.Button(wl_control_frame, text="Set Wavelength", command=self.set_wavelength, width=15).pack(side='left', padx=5)

        # Output control
        output_frame = ttk.LabelFrame(self.root, text="Output Control", padding=10)
        output_frame.pack(fill='x', padx=10, pady=5)

        ttk.Button(output_frame, text="Output ON", command=self.output_on, width=15).pack(side='left', padx=5)
        ttk.Button(output_frame, text="Output OFF", command=self.output_off, width=15).pack(side='left', padx=5)

        # Info
        info_frame = ttk.Frame(self.root)
        info_frame.pack(fill='x', padx=10, pady=5)

        info_text = "ℹ️ SOW1 values: 0, 1, 3, 5, 7, 9, 11, 13, 15, 17 dBm"
        ttk.Label(info_frame, text=info_text, foreground='blue', font=('Arial', 9)).pack()

    def connect_laser(self):
        """Connect to signal laser"""
        try:
            if self.driver.connect():
                self.is_connected = True
                self.status_var.set("Connected")
                identity = self.driver.get_identity()
                messagebox.showinfo("Connected", f"Successfully connected\n{identity}")
                self.auto_update_running = True
                threading.Thread(target=self.auto_update_loop, daemon=True).start()
            else:
                self.is_connected = False
                self.status_var.set("Connection Failed")
                messagebox.showerror("Error", "Failed to connect to signal laser")
        except Exception as e:
            self.is_connected = False
            self.status_var.set("Connection Error")
            messagebox.showerror("Error", f"Connection error: {e}")

    def disconnect_laser(self):
        """Disconnect from signal laser"""
        try:
            self.auto_update_running = False
            time.sleep(0.6)
            self.driver.set_output(False)
            self.driver.disconnect()
            self.is_connected = False
            self.status_var.set("Disconnected")
            self.read_power_var.set("---")
        except Exception as e:
            messagebox.showerror("Error", f"Disconnect error: {e}")

    def set_power(self):
        """Set laser power in dBm"""
        if not self.is_connected:
            messagebox.showwarning("Not Connected", "Please connect first")
            return

        try:
            power_dbm = float(self.set_power_var.get())

            if power_dbm > 17:
                if not messagebox.askyesno("Safety Warning",
                                          f"Power {power_dbm}dBm exceeds SOW1 max (17dBm).\nContinue anyway?"):
                    return

            if self.driver.set_power_dbm(power_dbm):
                messagebox.showinfo("Success", f"Power set to {power_dbm} dBm")
                time.sleep(0.1)
                self.read_power()
            else:
                messagebox.showerror("Error", "Failed to set power")
        except Exception as e:
            messagebox.showerror("Error", f"Set power error: {e}")

    def quick_set(self, power_dbm):
        """Quick set power"""
        self.set_power_var.set(str(power_dbm))
        self.set_power()

    def read_power(self):
        """Read power from laser API"""
        if not self.is_connected:
            self.read_power_var.set("--- dBm")
            return

        try:
            power = self.driver.get_power_dbm()
            if power is not None:
                self.read_power_var.set(f"{power:.2f} dBm")
            else:
                self.read_power_var.set("Error")
        except Exception as e:
            print(f"Read error: {e}")
            self.read_power_var.set("Error")

    def set_wavelength(self):
        """Set wavelength"""
        if not self.is_connected:
            messagebox.showwarning("Not Connected", "Please connect first")
            return

        try:
            wavelength_nm = float(self.wavelength_var.get())
            if self.driver.set_wavelength_nm(wavelength_nm):
                messagebox.showinfo("Success", f"Wavelength set to {wavelength_nm} nm")
            else:
                messagebox.showerror("Error", "Failed to set wavelength")
        except Exception as e:
            messagebox.showerror("Error", f"Set wavelength error: {e}")

    def auto_update_loop(self):
        """Background thread for auto-updating power"""
        while self.auto_update_running and self.is_connected:
            try:
                self.read_power()
            except:
                pass
            time.sleep(0.5)

    def output_on(self):
        """Turn output on"""
        if not self.is_connected:
            messagebox.showwarning("Not Connected", "Please connect first")
            return
        try:
            if self.driver.set_output(True):
                messagebox.showinfo("Output", "Output turned ON")
        except Exception as e:
            messagebox.showerror("Error", f"Output error: {e}")

    def output_off(self):
        """Turn output off"""
        if not self.is_connected:
            return
        try:
            if self.driver.set_output(False):
                messagebox.showinfo("Output", "Output turned OFF")
        except Exception as e:
            messagebox.showerror("Error", f"Output error: {e}")

    def run(self):
        """Run the GUI"""
        self.root.mainloop()
        if self.is_connected:
            self.auto_update_running = False
            self.driver.set_output(False)
            self.driver.disconnect()


if __name__ == "__main__":
    app = SignalLaserTestGUI()
    app.run()
