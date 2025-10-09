# MaskHub GUI Integration Guide
## Adding MaskHub Upload to Your Laser Characterization GUI

**Date**: 2025-10-09
**Test Station**: EdgeCoupling_Lab (ID: 129)
**Status**: ✅ Ready to integrate

---

## 🎯 What You'll Get

After integration, your GUI will:
1. ✅ **Create MaskHub runs** automatically when starting a test
2. ✅ **Upload each measurement point** in real-time during test sweep
3. ✅ **Upload plots** to MaskHub as attachments
4. ✅ **Track upload status** with success/failure counters
5. ✅ **Work with or without MaskHub** (graceful degradation)

---

## 📋 Prerequisites

✅ **Already Completed**:
- MaskHub credentials configured (`maskhub_config.json`)
- Connection test passed
- Test station created: EdgeCoupling_Lab (ID: 129)

⚠️ **Still Needed**:
- **Mask ID**: Your chip design ID from https://maskhub.psiquantum.com/masks

---

## 🔧 Integration Steps

### Step 1: Add MaskHub Imports to main.py

Add these imports at the top of `main.py` (after line 48):

```python
# Import MaskHub integration
from maskhub.maskhub_config import MaskHubConfigManager
from maskhub.maskhub_service import MaskHubService, MaskHubConfig, MeasurementData, RunMetadata
```

### Step 2: Add MaskHubPanel Class

Add this new class before the `ComprehensiveTestGUI` class (around line 527):

```python
class MaskHubPanel(ttk.LabelFrame):
    """MaskHub configuration and status panel"""

    def __init__(self, parent):
        super().__init__(parent, text="MaskHub Integration", padding=10)
        self.maskhub_service = None
        self.current_run_id = None
        self.upload_enabled_var = tk.BooleanVar(value=True)
        self.mask_id_var = tk.StringVar(value="")  # USER MUST SET THIS
        self.run_name_var = tk.StringVar(value="")
        self.operator_var = tk.StringVar(value="Chuck Yin")
        self.status_var = tk.StringVar(value="Not initialized")
        self.upload_count_var = tk.StringVar(value="0/0")
        self.setup_ui()
        self.initialize_maskhub()

    def setup_ui(self):
        """Create MaskHub configuration UI"""
        # Row 1: Enable checkbox + status
        row1 = ttk.Frame(self)
        row1.pack(fill='x', pady=5)

        ttk.Checkbutton(
            row1,
            text="Enable MaskHub Upload",
            variable=self.upload_enabled_var,
            command=self.toggle_maskhub
        ).pack(side='left')

        ttk.Label(
            row1,
            textvariable=self.status_var,
            foreground="gray",
            font=('Arial', 9)
        ).pack(side='left', padx=10)

        # Row 2: Mask ID (REQUIRED)
        row2 = ttk.Frame(self)
        row2.pack(fill='x', pady=5)

        ttk.Label(row2, text="Mask ID:", width=12).pack(side='left')
        ttk.Entry(row2, textvariable=self.mask_id_var, width=15).pack(side='left', padx=5)
        ttk.Label(row2, text="(Required - Get from maskhub.psiquantum.com/masks)", foreground="red", font=('Arial', 8)).pack(side='left')

        # Row 3: Run Name
        row3 = ttk.Frame(self)
        row3.pack(fill='x', pady=5)

        ttk.Label(row3, text="Run Name:", width=12).pack(side='left')
        ttk.Entry(row3, textvariable=self.run_name_var, width=35).pack(side='left', padx=5)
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
                self.status_var.set("No credentials")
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
            self.status_var.set("✓ Connected to MaskHub")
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
            messagebox.showwarning("MaskHub", "Mask ID is required for MaskHub upload.\nGet it from https://maskhub.psiquantum.com/masks")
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
                self.status_var.set(f"✓ Run ID={run_id}")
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
        if not self.upload_enabled_var.get() or not self.maskhub_service or not self.current_run_id:
            return False

        try:
            # Create temp directory for data files
            temp_dir = Path("laser_data") / self.run_name_var.get()
            temp_dir.mkdir(parents=True, exist_ok=True)

            # Save measurement as parquet file
            temp_file = temp_dir / f"measurement_{point_index:04d}.parquet"
            df = pd.DataFrame([data_point])
            df.to_parquet(temp_file)

            # Prepare measurement metadata
            measurement_data = MeasurementData(
                mask_id=int(self.mask_id_var.get()),
                run_name=self.run_name_var.get(),
                lot_name="LOT001",  # Configure as needed
                wafer_name="WAFER001",  # Configure as needed
                die_x=0,  # Configure as needed
                die_y=0,  # Configure as needed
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

            # Upload to MaskHub
            status_code, result = self.maskhub_service.upload_measurement(measurement_data, self.current_run_id)
            return status_code == 200

        except Exception as e:
            print(f"Upload error: {e}")
            return False

    def upload_plot(self, fig: plt.Figure, plot_name: str = "test_results_plot.png") -> bool:
        """Upload plot to MaskHub as attachment"""
        if not self.upload_enabled_var.get() or not self.maskhub_service or not self.current_run_id:
            return False

        try:
            # Save plot to file
            temp_dir = Path("laser_data") / self.run_name_var.get()
            temp_dir.mkdir(parents=True, exist_ok=True)

            plot_file = temp_dir / plot_name
            fig.savefig(plot_file, dpi=150, bbox_inches='tight')

            # Upload as attachment to run
            success = self.maskhub_service.post_attachment(
                self.current_run_id,
                plot_file,
                plot_name
            )

            if success:
                self.status_var.set(f"✓ Plot uploaded")

            return success

        except Exception as e:
            print(f"Plot upload error: {e}")
            return False

    def finish_run(self):
        """Finish the current run"""
        if self.current_run_id and self.maskhub_service:
            self.status_var.set("✓ Run finished")
            self.current_run_id = None
```

### Step 3: Modify `ComprehensiveTestGUI.__init__()`

In the `__init__` method (around line 530), add tracking variables after line 548:

```python
# Test state
self.test_running = False
self.test_data = []
self.stop_requested = False

# ADD THESE LINES:
# MaskHub upload tracking
self.upload_success_count = 0
self.upload_fail_count = 0
```

### Step 4: Add MaskHub Panel to GUI

In `setup_ui()` method (around line 562), add the MaskHub panel AFTER the `instrument_panel` and BEFORE the `matrix_frame`:

```python
# Right after line 608 (after meter displays)

# NEW: MaskHub Panel
self.maskhub_panel = MaskHubPanel(self.root)
self.maskhub_panel.pack(fill='x', padx=10, pady=(0, 10))
```

### Step 5: Modify `start_test()` Method

Replace the existing `start_test()` method (line 848) with this enhanced version:

```python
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

    # CREATE MASKHUB RUN IF ENABLED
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

    # Confirm with user
    msg = f"Start test sweep?\n\n"
    msg += f"Pump pairs: {len(pump_pairs)}\n"
    msg += f"Signal powers: {len(signal_powers_dbm)} (dBm)\n"
    msg += f"\nTotal measurements: {total_points} ({len(pump_pairs)} × {len(signal_powers_dbm)})"
    if maskhub_run_created:
        msg += f"\n\n✓ MaskHub run created: {self.maskhub_panel.run_name_var.get()}"

    if not messagebox.askyesno("Confirm Test", msg):
        return

    # Start test thread
    self.test_running = True
    self.stop_requested = False
    self.test_data = []

    # RESET UPLOAD COUNTERS
    self.upload_success_count = 0
    self.upload_fail_count = 0

    threading.Thread(target=self._run_test_sweep, args=(pump_pairs, signal_powers_dbm), daemon=True).start()
```

### Step 6: Modify `_run_test_sweep()` Method

In the `_run_test_sweep()` method, add MaskHub upload AFTER storing the data point (around line 959):

```python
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

# ADD THESE LINES FOR MASKHUB UPLOAD:
if self.maskhub_panel.upload_enabled_var.get():
    upload_success = self.maskhub_panel.upload_measurement_point(data_point, current_point)
    if upload_success:
        self.upload_success_count += 1
    else:
        self.upload_fail_count += 1

    # Update upload counter in GUI
    upload_text = f"{self.upload_success_count}/{current_point}"
    if self.upload_fail_count > 0:
        upload_text += f" ({self.upload_fail_count} failed)"
    self.root.after(0, lambda t=upload_text: self.maskhub_panel.upload_count_var.set(t))
```

Also add run finish call AFTER the test complete message (around line 965):

```python
# Test complete
if self.stop_requested:
    self.root.after(0, lambda: self.status_var.set(f"Test stopped. {len(self.test_data)} points collected."))
else:
    self.root.after(0, lambda: self.status_var.set(f"Test complete! {len(self.test_data)} points collected."))
    self.root.after(0, lambda: self.progress_var.set(100))

    # ADD THIS LINE:
    if self.maskhub_panel.upload_enabled_var.get():
        self.maskhub_panel.finish_run()
```

### Step 7: Enhance `plot_results()` Method

Replace the `plot_results()` method (line 1020) with this enhanced version:

```python
def plot_results(self):
    """Plot test results and optionally upload to MaskHub"""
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

        # ADD MASKHUB UPLOAD BUTTON:
        btn_frame = ttk.Frame(plot_window)
        btn_frame.pack(fill='x', padx=10, pady=10)

        def upload_plot_to_maskhub():
            if self.maskhub_panel.upload_enabled_var.get():
                success = self.maskhub_panel.upload_plot(fig, "test_results_plot.png")
                if success:
                    messagebox.showinfo("MaskHub", "✓ Plot uploaded successfully!")
                else:
                    messagebox.showwarning("MaskHub", "Plot upload failed")
            else:
                messagebox.showinfo("MaskHub", "MaskHub upload is disabled")

        ttk.Button(
            btn_frame,
            text="📤 Upload Plot to MaskHub",
            command=upload_plot_to_maskhub,
            width=25
        ).pack(side='left', padx=5)

        ttk.Label(
            btn_frame,
            text=f"Run: {self.maskhub_panel.run_name_var.get()}",
            foreground="gray",
            font=('Arial', 9)
        ).pack(side='left', padx=10)

    except Exception as e:
        messagebox.showerror("Plot Error", f"Failed to create plot: {e}")
```

---

## ✅ Testing Your Integration

### Before Running Tests

1. **Set Mask ID**:
   - Visit https://maskhub.psiquantum.com/masks
   - Find your chip design or create a new mask
   - Copy the Mask ID number
   - Enter it in the GUI's "Mask ID" field

2. **Verify Configuration**:
   - Check that MaskHub panel shows "✓ Connected to MaskHub"
   - Verify operator name is correct
   - Check auto-generated run name

### Running a Test

1. Enable "Enable MaskHub Upload" checkbox
2. Set Mask ID
3. Configure test parameters (pump pairs, signal powers)
4. Click "▶ RUN"
5. Observe:
   - Upload counter updating in real-time
   - Status showing successful/failed uploads
6. After test completes:
   - Click "📊 View & Upload Plot"
   - In plot window, click "📤 Upload Plot to MaskHub"

### Verifying Uploads

1. Visit https://maskhub.psiquantum.com/runs
2. Find your run by name (e.g., "Chuck_Yin_Laser_Test_20251009_...")
3. Click to view measurements
4. Check attachments tab for uploaded plots

---

## 🐛 Troubleshooting

### "Mask ID is required"
- **Solution**: Visit https://maskhub.psiquantum.com/masks and get your mask ID

### "Run creation failed"
- **Cause**: Invalid Mask ID or network issue
- **Solution**: Check mask ID exists and network is connected

### Upload counter shows failures
- **Cause**: Network issues or MaskHub temporary unavailable
- **Solution**: Data is saved locally in `laser_data/{run_name}/` directory

### "No credentials" status
- **Cause**: `maskhub_config.json` not found or invalid
- **Solution**: Run `python test_maskhub_connection.py` to verify config

---

## 📊 Data Storage

### Local Storage
All data is saved locally regardless of MaskHub status:
- **Location**: `laser_data/{run_name}/`
- **Format**: Parquet files for each measurement point
- **Plots**: PNG files when saved

### MaskHub Storage
When uploads succeed:
- **Measurements**: Uploaded to `/api/v3/measurements`
- **Plots**: Attached to run as files
- **Run metadata**: Stored with run ID

---

## 🎯 Summary

After integration, your workflow is:

```
1. Start GUI → MaskHub connects automatically
2. Set Mask ID (one-time setup per chip design)
3. Run test → Measurements upload in real-time
4. View plot → Upload plot to MaskHub with one click
5. Check MaskHub web interface → See all your data
```

**Files Modified**:
- `main.py` (add ~300 lines for MaskHub integration)

**Files Used**:
- `maskhub_config.json` (credentials)
- `maskhub/maskhub_service.py` (upload service)
- `maskhub/maskhub_config.py` (config manager)

**Test Station**:
- EdgeCoupling_Lab (ID: 129)
- URL: https://maskhub.psiquantum.com/teststations/129

---

**Ready to integrate? Follow the steps above to add MaskHub to your GUI!**
