#!/usr/bin/env python3
"""
Unit Test GUI for Pump Laser #2
Set current in mA and read back actual value via API
"""

import sys
import os
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import time

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.drivers.pump_laser_driver import PumpLaserDriver
from src.config.instrument_addresses import PUMP_LASER_2_ADDRESS


class PumpLaser2TestGUI:
    """Unit test GUI for Pump Laser #2"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Pump Laser #2 Unit Test - Current Set/Read")
        self.root.geometry("600x500")

        # Driver
        self.driver = PumpLaserDriver(PUMP_LASER_2_ADDRESS, "pump2")
        self.is_connected = False
        self.auto_update_running = False

        # Variables
        self.status_var = tk.StringVar(value="Not Connected")
        self.set_current_var = tk.StringVar(value="200.0")  # Default safe value
        self.read_current_var = tk.StringVar(value="---")

        self.setup_ui()
        self.root.after(100, self.connect_laser)

    def setup_ui(self):
        """Create GUI layout"""
        # Title
        title = ttk.Label(
            self.root,
            text="Pump Laser #2 Current Test",
            font=('Arial', 16, 'bold')
        )
        title.pack(pady=10)

        # Address info
        addr_frame = ttk.LabelFrame(self.root, text="Instrument Info", padding=10)
        addr_frame.pack(fill='x', padx=10, pady=5)

        ttk.Label(addr_frame, text=f"Address: {PUMP_LASER_2_ADDRESS}").pack(anchor='w')
        ttk.Label(addr_frame, text="Type: Thorlabs CLD1015").pack(anchor='w')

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

        # Current control
        control_frame = ttk.LabelFrame(self.root, text="Current Control", padding=10)
        control_frame.pack(fill='both', expand=True, padx=10, pady=10)

        # Set current
        set_frame = ttk.Frame(control_frame)
        set_frame.pack(fill='x', pady=10)

        ttk.Label(set_frame, text="Set Current (mA):", font=('Arial', 12)).pack(side='left')
        ttk.Entry(set_frame, textvariable=self.set_current_var, width=10, font=('Arial', 12)).pack(side='left', padx=10)
        ttk.Button(set_frame, text="Set Current", command=self.set_current, width=15).pack(side='left', padx=5)

        # Quick set buttons
        quick_frame = ttk.Frame(control_frame)
        quick_frame.pack(fill='x', pady=5)

        ttk.Label(quick_frame, text="Quick Set:").pack(side='left', padx=(0, 10))
        for current in [50, 100, 150, 200]:
            ttk.Button(
                quick_frame,
                text=f"{current} mA",
                command=lambda c=current: self.quick_set(c),
                width=8
            ).pack(side='left', padx=2)

        # Read current display
        read_frame = ttk.Frame(control_frame)
        read_frame.pack(fill='x', pady=20)

        ttk.Label(read_frame, text="Actual Current (API Read):", font=('Arial', 12)).pack(anchor='w')

        ttk.Label(
            read_frame,
            textvariable=self.read_current_var,
            font=('Arial', 32, 'bold'),
            foreground='orangered'
        ).pack(pady=10)

        ttk.Button(read_frame, text="Read Current Once", command=self.read_current, width=20).pack(pady=5)

        # Output control
        output_frame = ttk.LabelFrame(self.root, text="Output Control", padding=10)
        output_frame.pack(fill='x', padx=10, pady=5)

        ttk.Button(output_frame, text="Output ON", command=self.output_on, width=15).pack(side='left', padx=5)
        ttk.Button(output_frame, text="Output OFF", command=self.output_off, width=15).pack(side='left', padx=5)

        # Safety warning
        warning_frame = ttk.Frame(self.root)
        warning_frame.pack(fill='x', padx=10, pady=5)

        warning_text = "⚠️ SAFETY: Pump Laser #2 limit ≤ 200mA (yellow line from SOW)"
        ttk.Label(warning_frame, text=warning_text, foreground='red', font=('Arial', 9, 'bold')).pack()

    def connect_laser(self):
        """Connect to pump laser"""
        try:
            if self.driver.connect():
                self.is_connected = True
                self.status_var.set("Connected")
                self.auto_update_running = True
                threading.Thread(target=self.auto_update_loop, daemon=True).start()
            else:
                self.is_connected = False
                self.status_var.set("Connection Failed")
                messagebox.showerror("Error", "Failed to connect to pump laser")
        except Exception as e:
            self.is_connected = False
            self.status_var.set("Connection Error")
            messagebox.showerror("Error", f"Connection error: {e}")

    def disconnect_laser(self):
        """Disconnect from pump laser"""
        try:
            self.auto_update_running = False
            time.sleep(0.6)
            self.driver.set_output(False)
            self.driver.disconnect()
            self.is_connected = False
            self.status_var.set("Disconnected")
            self.read_current_var.set("---")
        except Exception as e:
            messagebox.showerror("Error", f"Disconnect error: {e}")

    def set_current(self):
        """Set laser current"""
        if not self.is_connected:
            messagebox.showwarning("Not Connected", "Please connect first")
            return

        try:
            current_ma = float(self.set_current_var.get())

            if current_ma > 200:
                if not messagebox.askyesno("Safety Warning",
                                          f"Current {current_ma}mA exceeds 200mA limit.\nContinue anyway?"):
                    return

            if self.driver.set_current(current_ma):
                messagebox.showinfo("Success", f"Current set to {current_ma} mA")
                time.sleep(0.1)
                self.read_current()
            else:
                messagebox.showerror("Error", "Failed to set current")
        except Exception as e:
            messagebox.showerror("Error", f"Set current error: {e}")

    def quick_set(self, current_ma):
        """Quick set current"""
        self.set_current_var.set(str(current_ma))
        self.set_current()

    def read_current(self):
        """Read current from laser API"""
        if not self.is_connected:
            self.read_current_var.set("--- mA")
            return

        try:
            current = self.driver.get_current()
            if current is not None:
                self.read_current_var.set(f"{current:.2f} mA")
            else:
                self.read_current_var.set("Error")
        except Exception as e:
            print(f"Read error: {e}")
            self.read_current_var.set("Error")

    def auto_update_loop(self):
        """Background thread for auto-updating current"""
        while self.auto_update_running and self.is_connected:
            try:
                self.read_current()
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
    app = PumpLaser2TestGUI()
    app.run()
