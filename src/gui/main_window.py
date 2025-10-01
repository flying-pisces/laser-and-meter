"""
Main GUI Window for Multi-Instrument Laser Test System
Supports dual pump lasers, signal laser, and dual power meters
"""

import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox, filedialog
import threading
import queue
import logging
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class InstrumentStatus(ttk.Frame):
    """Widget displaying connection status for all instruments"""

    def __init__(self, parent):
        super().__init__(parent, relief=tk.RIDGE, borderwidth=2)
        self.setup_ui()

    def setup_ui(self):
        """Setup the status display UI"""
        title = ttk.Label(self, text="Instrument Connection Status",
                         font=("Arial", 12, "bold"))
        title.grid(row=0, column=0, columnspan=4, pady=5)

        # Headers
        headers = ["Instrument", "Status", "Address", "Details"]
        for col, header in enumerate(headers):
            lbl = ttk.Label(self, text=header, font=("Arial", 9, "bold"))
            lbl.grid(row=1, column=col, padx=5, pady=2, sticky=tk.W)

        # Instrument rows
        self.status_widgets = {}
        instruments = [
            ("Pump Laser #1", "pump1"),
            ("Pump Laser #2", "pump2"),
            ("Signal Laser", "signal"),
            ("Power Meter #1 (N7748C)", "meter1"),
            ("Power Meter #2 (PM100USB)", "meter2")
        ]

        for idx, (name, key) in enumerate(instruments, start=2):
            row = idx

            # Instrument name
            name_lbl = ttk.Label(self, text=name)
            name_lbl.grid(row=row, column=0, padx=5, pady=2, sticky=tk.W)

            # Status indicator
            status_frame = ttk.Frame(self)
            status_frame.grid(row=row, column=1, padx=5, pady=2)
            status_lbl = ttk.Label(status_frame, text="●", foreground="gray", font=("Arial", 14))
            status_lbl.pack(side=tk.LEFT)
            status_text = ttk.Label(status_frame, text="Unknown")
            status_text.pack(side=tk.LEFT, padx=5)

            # Address
            addr_lbl = ttk.Label(self, text="N/A", foreground="gray")
            addr_lbl.grid(row=row, column=2, padx=5, pady=2, sticky=tk.W)

            # Details
            detail_lbl = ttk.Label(self, text="", foreground="gray")
            detail_lbl.grid(row=row, column=3, padx=5, pady=2, sticky=tk.W)

            self.status_widgets[key] = {
                "indicator": status_lbl,
                "text": status_text,
                "address": addr_lbl,
                "details": detail_lbl
            }

        # Test connections button
        self.test_btn = ttk.Button(self, text="Test All Connections",
                                   command=self.on_test_connections)
        self.test_btn.grid(row=len(instruments)+2, column=0, columnspan=4, pady=10)

        self.test_callback = None

    def set_status(self, instrument: str, connected: bool, address: str = "",
                   details: str = ""):
        """
        Update status for an instrument

        Args:
            instrument: Instrument key (pump1, pump2, signal, meter1, meter2)
            connected: Connection status
            address: Resource address
            details: Additional details (e.g., IDN string, model)
        """
        if instrument not in self.status_widgets:
            return

        widgets = self.status_widgets[instrument]

        if connected:
            widgets["indicator"].config(foreground="green")
            widgets["text"].config(text="Connected")
            widgets["address"].config(text=address, foreground="black")
            widgets["details"].config(text=details, foreground="black")
        else:
            widgets["indicator"].config(foreground="red")
            widgets["text"].config(text="Disconnected")
            widgets["address"].config(text=address if address else "N/A", foreground="gray")
            widgets["details"].config(text=details if details else "Not Found", foreground="gray")

    def on_test_connections(self):
        """Handle test connections button"""
        if self.test_callback:
            self.test_callback()

    def set_test_callback(self, callback):
        """Set callback for test connections button"""
        self.test_callback = callback


class TestConfigFrame(ttk.Frame):
    """Frame for test configuration"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setup_ui()

    def setup_ui(self):
        """Setup test configuration UI"""
        # Test sequence overview
        overview_frame = ttk.LabelFrame(self, text="Test Sequence Overview", padding=10)
        overview_frame.pack(fill=tk.X, padx=5, pady=5)

        overview_text = (
            "Total iterations: 130 (10 signal power levels × 13 pump current steps)\n"
            "For each signal power level, both pump lasers sweep through 13 current steps\n"
            "Power readings taken from both Meter #1 (N7748C) and Meter #2 (PM100USB)"
        )
        ttk.Label(overview_frame, text=overview_text, justify=tk.LEFT).pack(anchor=tk.W)

        # Pump laser current settings (from SOW0)
        current_frame = ttk.LabelFrame(self, text="Pump Laser Current Settings (13 Steps)", padding=10)
        current_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # SOW0 current values
        ttk.Label(current_frame, text="Current sequence for each signal power level:").pack(anchor=tk.W)

        self.current_table_frame = ttk.Frame(current_frame)
        self.current_table_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        # Create table with headers
        headers = ["Item#", "Pump Laser#1 (mA)", "Pump Laser#2 (mA)"]
        for col, header in enumerate(headers):
            lbl = ttk.Label(self.current_table_frame, text=header,
                           font=("Arial", 9, "bold"))
            lbl.grid(row=0, column=col, padx=5, pady=2, sticky=tk.W)

        # Current values from SOW0
        self.current_values = [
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
            (13, 100, 100)
        ]

        for idx, (item, laser1, laser2) in enumerate(self.current_values, start=1):
            ttk.Label(self.current_table_frame, text=str(item)).grid(
                row=idx, column=0, padx=5, pady=2)
            ttk.Label(self.current_table_frame, text=str(laser1)).grid(
                row=idx, column=1, padx=5, pady=2)
            ttk.Label(self.current_table_frame, text=str(laser2)).grid(
                row=idx, column=2, padx=5, pady=2)

        # Signal laser settings (from SOW1)
        signal_frame = ttk.LabelFrame(self, text="Signal Laser Power Levels (10 Steps)", padding=10)
        signal_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        ttk.Label(signal_frame, text="Signal power sweep (outer loop - 10 values):").pack(anchor=tk.W)

        self.signal_powers = [0, 1, 3, 5, 7, 9, 11, 13, 15, 17]

        power_display = ttk.Label(signal_frame,
                                 text=", ".join(str(p) for p in self.signal_powers) + " dBm",
                                 font=("Arial", 9, "bold"))
        power_display.pack(anchor=tk.W, padx=20, pady=5)

        ttk.Label(signal_frame,
                 text="At each signal level, pump lasers sweep through all 13 current steps",
                 foreground="blue").pack(anchor=tk.W, padx=20)

        # Test parameters
        param_frame = ttk.LabelFrame(self, text="Test Parameters", padding=10)
        param_frame.pack(fill=tk.X, padx=5, pady=5)

        ttk.Label(param_frame, text="Stabilization time (s):").grid(row=0, column=0, sticky=tk.W)
        self.stab_time_var = tk.DoubleVar(value=2.0)
        ttk.Entry(param_frame, textvariable=self.stab_time_var, width=10).grid(
            row=0, column=1, padx=5)

        ttk.Label(param_frame, text="Readings per point:").grid(row=1, column=0, sticky=tk.W)
        self.readings_var = tk.IntVar(value=5)
        ttk.Entry(param_frame, textvariable=self.readings_var, width=10).grid(
            row=1, column=1, padx=5)

    def get_configuration(self) -> Dict:
        """Get current test configuration"""
        return {
            "pump_currents": self.current_values,
            "signal_powers": self.signal_powers,
            "stabilization_time": self.stab_time_var.get(),
            "readings_per_point": self.readings_var.get()
        }


class ResultsFrame(ttk.Frame):
    """Frame for displaying test results"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setup_ui()

    def setup_ui(self):
        """Setup results display UI"""
        # Progress
        progress_frame = ttk.Frame(self)
        progress_frame.pack(fill=tk.X, padx=5, pady=5)

        ttk.Label(progress_frame, text="Progress:").pack(side=tk.LEFT)
        self.progress_var = tk.StringVar(value="Ready")
        ttk.Label(progress_frame, textvariable=self.progress_var).pack(side=tk.LEFT, padx=10)

        self.progress_bar = ttk.Progressbar(progress_frame, mode='determinate')
        self.progress_bar.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

        # Results table
        table_frame = ttk.Frame(self)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Create treeview with scrollbars
        self.tree = ttk.Treeview(table_frame, columns=(
            "iteration", "signal_dbm", "item", "pump1_ma", "pump2_ma", "meter1_dbm", "meter2_dbm", "timestamp"
        ), show='headings', height=15)

        # Define headings
        self.tree.heading("iteration", text="Iteration")
        self.tree.heading("signal_dbm", text="Signal (dBm)")
        self.tree.heading("item", text="Step#")
        self.tree.heading("pump1_ma", text="Pump#1 (mA)")
        self.tree.heading("pump2_ma", text="Pump#2 (mA)")
        self.tree.heading("meter1_dbm", text="Meter#1 (dBm)")
        self.tree.heading("meter2_dbm", text="Meter#2 (dBm)")
        self.tree.heading("timestamp", text="Timestamp")

        # Column widths
        for col in self.tree["columns"]:
            self.tree.column(col, width=100)

        # Scrollbars
        vsb = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky=tk.NSEW)
        vsb.grid(row=0, column=1, sticky=tk.NS)
        hsb.grid(row=1, column=0, sticky=tk.EW)

        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)

        # Control buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill=tk.X, padx=5, pady=5)

        self.start_btn = ttk.Button(btn_frame, text="Start Test", command=self.on_start)
        self.start_btn.pack(side=tk.LEFT, padx=5)

        self.stop_btn = ttk.Button(btn_frame, text="Stop Test", command=self.on_stop,
                                   state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=5)

        self.export_btn = ttk.Button(btn_frame, text="Export Data", command=self.on_export)
        self.export_btn.pack(side=tk.LEFT, padx=5)

        self.clear_btn = ttk.Button(btn_frame, text="Clear Results", command=self.on_clear)
        self.clear_btn.pack(side=tk.LEFT, padx=5)

        # Callbacks
        self.start_callback = None
        self.stop_callback = None

    def add_result(self, iteration, signal_dbm, item, pump1_ma, pump2_ma, meter1_dbm, meter2_dbm):
        """
        Add a result to the table

        Args:
            iteration: Overall iteration number (1-130)
            signal_dbm: Signal laser power in dBm
            item: Current step number (1-13)
            pump1_ma: Pump laser #1 current in mA
            pump2_ma: Pump laser #2 current in mA
            meter1_dbm: Meter #1 reading in dBm
            meter2_dbm: Meter #2 reading in dBm
        """
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.tree.insert("", tk.END, values=(
            iteration,
            f"{signal_dbm:.1f}",
            item,
            f"{pump1_ma:.1f}",
            f"{pump2_ma:.1f}",
            f"{meter1_dbm:.2f}" if meter1_dbm else "N/A",
            f"{meter2_dbm:.2f}" if meter2_dbm else "N/A",
            timestamp
        ))
        # Scroll to bottom
        children = self.tree.get_children()
        if children:
            self.tree.see(children[-1])

    def set_progress(self, current, total, message=""):
        """Update progress bar and message"""
        self.progress_bar["maximum"] = total
        self.progress_bar["value"] = current
        if message:
            self.progress_var.set(message)
        else:
            # Show progress as iteration/total (e.g., "Iteration 45/130")
            self.progress_var.set(f"Iteration {current}/{total}")

    def on_start(self):
        if self.start_callback:
            self.start_callback()
            self.start_btn.config(state=tk.DISABLED)
            self.stop_btn.config(state=tk.NORMAL)

    def on_stop(self):
        if self.stop_callback:
            self.stop_callback()
            self.start_btn.config(state=tk.NORMAL)
            self.stop_btn.config(state=tk.DISABLED)

    def on_export(self):
        """Export results to CSV"""
        if not self.tree.get_children():
            messagebox.showwarning("No Data", "No results to export")
            return

        filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            initialfile=f"laser_test_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        )

        if filename:
            with open(filename, 'w', newline='') as f:
                # Write header
                f.write("Iteration,Signal_dBm,Step,Pump1_mA,Pump2_mA,Meter1_dBm,Meter2_dBm,Timestamp\n")

                # Write data
                for item in self.tree.get_children():
                    values = self.tree.item(item)['values']
                    f.write(",".join(str(v) for v in values) + "\n")

            messagebox.showinfo("Export Complete", f"Data exported to:\n{filename}")

    def on_clear(self):
        """Clear all results"""
        if messagebox.askyesno("Clear Results", "Clear all test results?"):
            for item in self.tree.get_children():
                self.tree.delete(item)
            self.progress_bar["value"] = 0
            self.progress_var.set("Ready")

    def set_start_callback(self, callback):
        self.start_callback = callback

    def set_stop_callback(self, callback):
        self.stop_callback = callback


class LogFrame(ttk.Frame):
    """Frame for displaying log messages"""

    def __init__(self, parent):
        super().__init__(parent)
        self.setup_ui()

    def setup_ui(self):
        """Setup log display UI"""
        ttk.Label(self, text="System Log", font=("Arial", 10, "bold")).pack(anchor=tk.W)

        self.log_text = scrolledtext.ScrolledText(self, height=10, state=tk.DISABLED,
                                                  wrap=tk.WORD)
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Clear button
        ttk.Button(self, text="Clear Log", command=self.clear_log).pack(pady=5)

    def append_log(self, message: str, level: str = "INFO"):
        """Append a log message"""
        self.log_text.config(state=tk.NORMAL)
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.insert(tk.END, f"[{timestamp}] {level}: {message}\n")
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    def clear_log(self):
        """Clear all log messages"""
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state=tk.DISABLED)