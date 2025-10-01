# Quick Start Guide - New 3-Column GUI

## Launch the GUI

```bash
python main.py
```

## What Happens Automatically

1. **Window opens** (1400x900 pixels)
2. **Connection test starts automatically** after 500ms
3. **All 5 instruments** attempt connection
4. **Real-time meters** start updating (if connected)

## GUI Overview

```
┌─────────────────────────────────────────────────────────┐
│ TOP: Instrument Status + 2 Real-Time Meter Displays    │
├─────────────────────────────────────────────────────────┤
│ MIDDLE: 3 Independent Columns                          │
│  - Pump Laser 1 (13 values)                            │
│  - Pump Laser 2 (13 values)                            │
│  - Signal Power (10 values)                            │
│  Each with checkboxes + editable values                │
├─────────────────────────────────────────────────────────┤
│ BOTTOM: [▶ RUN] [■ STOP] [💾 Save] [📊 Plot]          │
│         Progress Bar + Status                           │
└─────────────────────────────────────────────────────────┘
```

## Using the 3 Columns

### Select Test Points

Each column has:
- **Checkboxes** to enable/disable values
- **Entry fields** to modify values
- **Select All** button
- **Deselect All** button

**Example Workflow:**
1. Pump1: Check 3 values (1411, 1200, 1100)
2. Pump2: Check 2 values (1335, 1200)
3. Signal: Check 5 values (0, 3, 5, 7, 9)
4. Click **RUN**
5. Test runs: 3 × 2 × 5 = **30 measurements**

### Edit Values

1. Click any value in the Entry field
2. Type new value (e.g., change "1411" to "1450")
3. Modified value is used in test

### Load Configuration File

1. Click **"📁 Load Configuration from File"**
2. Select a .txt or .csv file
3. Format:
   ```
   PUMP1: 1411,1200,1100
   PUMP2: 1335,1200
   SIGNAL: 0,3,5,7,9
   ```
4. Example provided: `example_test_config.txt`

## Running a Test

### Quick Test (Small)
1. Deselect all in each column
2. Check 2 values in Pump1
3. Check 2 values in Pump2
4. Check 3 values in Signal
5. Click **▶ RUN**
6. Confirm: 2×2×3 = 12 measurements

### Full Test (Large)
1. All 13 Pump1 values checked
2. All 13 Pump2 values checked
3. All 10 Signal values checked
4. Click **▶ RUN**
5. Confirm: 13×13×10 = 1690 measurements
6. **Warning:** This will take ~2-3 hours!

## Understanding Test Results

### During Test
- **Progress bar** shows completion %
- **Status text** shows current point:
  ```
  Point 45/130: Pump1=1200mA, Pump2=1200mA, Signal=5dBm
  ```
- **Meter displays** update in real-time
- Click **■ STOP** to abort

### After Test
- **Status** shows: "Test complete! X points collected."
- **Progress bar** at 100%

### Save Results
1. Click **💾 Save Results**
2. Choose CSV or Excel format
3. File contains columns:
   - timestamp
   - pump1_current_ma
   - pump2_current_ma
   - signal_power_dbm
   - meter1_power_dbm
   - meter2_power_dbm

### View Plot
1. Click **📊 View Plot**
2. New window opens with 2 graphs:
   - Top: Meter 1 (N7748C) readings
   - Bottom: Meter 2 (PM100USB) readings

## Key Differences from Old GUI

### Old Design
- 13 **paired** pump currents (couldn't mix)
- Signal was display-only (no checkboxes)
- Values not editable
- Manual connection test

### New Design
- 13 **independent** Pump1 + 13 **independent** Pump2
- Signal has checkboxes (selectable)
- All values editable
- Auto-connection on startup
- File upload for quick config

## Common Scenarios

### Scenario 1: Quick Hardware Test
**Goal:** Verify all instruments work

1. Launch GUI
2. Wait for auto-connection
3. Check all 5 show "Connected" (green)
4. Deselect all columns
5. Check 1 value in each column
6. Click RUN → 1×1×1 = 1 measurement
7. Verify meters read correctly

### Scenario 2: SOW0 Paired Test (Old Behavior)
**Goal:** Test the 13 original pump pairs

1. Load `example_test_config.txt` (or use defaults)
2. All 13 Pump1 values checked
3. All 13 Pump2 values checked
4. All 10 Signal values checked
5. Click RUN → 13×13×10 = 1690 tests
6. **Note:** This includes all original pairs plus new combinations

### Scenario 3: Custom Subset
**Goal:** Test specific operating points

1. Deselect all columns
2. Pump1: Check 1411, 1200 (high power)
3. Pump2: Check 1335, 1200 (high power)
4. Signal: Check 0, 5, 10, 15 (low to mid)
5. Click RUN → 2×2×4 = 16 tests

### Scenario 4: Single Pump Laser Test
**Goal:** Test only Pump1 with varying signal

1. Pump1: Check multiple values
2. Pump2: Check only 1 value (e.g., 1200)
3. Signal: Check multiple values
4. Result: Tests Pump1 variations with Pump2 fixed

## Troubleshooting

### Connection Issues
- **Problem:** Instruments show "Failed" (red)
- **Solution:**
  - Check instrument addresses in `src/config/instrument_addresses.py`
  - Verify USB/GPIB/TCPIP connections
  - Try manual connection test

### GUI Not Opening
- **Problem:** Window doesn't appear
- **Solution:**
  - Check Python version (3.8+)
  - Install dependencies: `pip install pandas matplotlib`
  - Check taskbar for hidden window

### File Upload Error
- **Problem:** "Failed to load configuration"
- **Solution:**
  - Check file format (PUMP1:, PUMP2:, SIGNAL:)
  - Verify values are comma-separated numbers
  - See `example_test_config.txt` for reference

### Test Stops Unexpectedly
- **Problem:** Test aborts before completion
- **Solution:**
  - Check instrument connections
  - Review console for error messages
  - Verify value ranges are valid

## Advanced Usage

### Creating Custom Test Sequences

Create a text file with your test points:

**example_custom.txt:**
```
PUMP1: 1411,1000,600,300
PUMP2: 1335,1000,600,300
SIGNAL: 0,5,10,15
```

Load and run → 4×4×4 = 64 tests

### Editing During Test Setup

1. Load default or file configuration
2. Click any value to modify
3. Example: Change Pump1 "1411" to "1450"
4. Run test with modified value

### Analyzing Results

After saving CSV:
```python
import pandas as pd
df = pd.read_csv('results.csv')

# Plot Pump1 current vs Meter1 power
df.plot(x='pump1_current_ma', y='meter1_power_dbm', kind='scatter')
```

## Quick Reference

| Action | Button/Location |
|--------|----------------|
| Launch GUI | `python main.py` |
| Auto-connect | Automatic after 500ms |
| Select values | Check boxes in 3 columns |
| Edit values | Click Entry field, type new value |
| Load config | "📁 Load Configuration from File" |
| Start test | "▶ RUN" button |
| Stop test | "■ STOP" button |
| Save data | "💾 Save Results" button |
| View plot | "📊 View Plot" button |
| Select all in column | "Select All" button in column |
| Deselect all in column | "Deselect All" button in column |

## Test Duration Estimates

| Configuration | Tests | Duration (est.) |
|--------------|-------|-----------------|
| 1×1×1 | 1 | ~5 seconds |
| 2×2×3 | 12 | ~2 minutes |
| 5×5×5 | 125 | ~15 minutes |
| 13×13×10 | 1690 | ~2-3 hours |

*Assumes 2s stabilization per signal change + 2s per pump change*

## Files

- `main.py` - Production GUI
- `comprehensive_test_gui.py` - Same as main.py
- `example_test_config.txt` - Sample configuration
- `GUI_REDESIGN_COMPLETE.md` - Full documentation

## Support

If you encounter issues:
1. Check console for error messages
2. Review `GUI_REDESIGN_COMPLETE.md` for details
3. Verify instrument connections
4. Test with small configuration first

**Ready to test? Run: `python main.py`**
