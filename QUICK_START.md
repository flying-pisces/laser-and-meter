# Comprehensive Test GUI - Quick Start Guide

## Launch Application

```bash
cd C:\project\thorlabs
python comprehensive_test_gui.py
```

## GUI Layout

```
┌─────────────────────────────────────────────────────────────────┐
│        Multi-Instrument Laser Characterization System           │
├──────────────────────────┬──────────────────────────────────────┤
│  INSTRUMENT STATUS       │   REAL-TIME POWER METERS             │
│                          │                                      │
│  ☑ Pump Laser 1          │   Meter 1 (N7748C)   Meter 2 (PM100)│
│  ☑ Pump Laser 2          │    -200.00 dBm        -200.00 dBm   │
│  ☑ Signal Laser          │   (No Signal)         (No Signal)   │
│  ☑ Power Meter 1         │                                      │
│  ☑ Power Meter 2         │   [Updates every 0.5s]              │
│                          │                                      │
│  [Test All Connections]  │                                      │
├──────────────────────────┴──────────────────────────────────────┤
│  TEST MATRIX CONFIGURATION                                      │
│                                                                 │
│  ☑ │ Item # │ Pump 1 (mA) │ Pump 2 (mA) │ ◄── 13 rows (SOW0)  │
│  ☑ │   1    │    1411     │    1335     │                      │
│  ☑ │   2    │    1200     │    1200     │                      │
│  ☑ │   3    │    1100     │    1100     │                      │
│  ... (scrollable)                                               │
│                                                                 │
│  Signal Powers: 0, 1, 3, 5, 7, 9, 11, 13, 15, 17 dBm (SOW1)   │
│                                                                 │
│  [Select All] [Deselect All] [Invert Selection]                │
├─────────────────────────────────────────────────────────────────┤
│  ▶ Start Test  ■ Stop  💾 Save Results  📊 View Plot          │
├─────────────────────────────────────────────────────────────────┤
│  Progress: Point 0/130                              [=====] 0% │
├─────────────────────────────────────────────────────────────────┤
│  Status: System initialized                                     │
└─────────────────────────────────────────────────────────────────┘
```

## Step 1: Test Connections ✅

1. Click **"Test All Connections"** button
2. Wait 5-10 seconds
3. Verify all 5 instruments show **green "Connected"**

**Expected:**
```
Pump Laser 1        Connected  Thorlabs, CLD1015, M01093719
Pump Laser 2        Connected  Thorlabs, CLD1015, M00859480
Signal Laser        Connected  Agilent Technologies, 8164B
Power Meter 1       Connected  Keysight N7748C, DE61F00152
Power Meter 2       Connected  PM100USB, S/N: 1905573
```

## Step 2: Check Real-Time Meters ✅

**Observe the right panel:**
```
Meter 1 (N7748C)          Meter 2 (PM100USB)
  -200.00 dBm               -200.00 dBm
  < 0.000001 mW (No Signal) < 0.000001 mW (No Signal)
```

**This is normal** - shows no light detected
Values will change to positive numbers during test

## Step 3: Select Test Configuration 📋

### Option A: Full Test (All 13 Rows)
- Leave all checkboxes checked (default)
- Total: 13 × 10 = **130 measurements**
- Time: ~11 minutes

### Option B: Quick Test (First 2 Rows)
1. Click **"Deselect All"**
2. Check **Item #1** ☑
3. Check **Item #2** ☑
4. Total: 2 × 10 = **20 measurements**
5. Time: ~2 minutes

### Option C: Custom Selection
- Check/uncheck specific rows as needed
- Selection controls available

## Step 4: Run Test 🚀

1. Click **"▶ Start Test Sweep"**

2. Confirmation dialog appears:
   ```
   Start test sweep?

   Pump current pairs: 2
   Signal power levels: 10
   Total measurements: 20

   Estimated time: 1.7 minutes

   [Yes] [No]
   ```

3. Click **"Yes"**

4. **Watch the test run:**
   - Progress bar advances
   - Status shows current operation
   - **Real-time meters update with actual readings**
   - Point counter increases (e.g., "Point 5/20")

**During Test - Meters Show Real Values:**
```
Meter 1 (N7748C)          Meter 2 (PM100USB)
  -12.34 dBm                -12.28 dBm
  0.058365 mW               0.059112 mW
```

## Step 5: Save Results 💾

1. Wait for **"Test Complete"** dialog
2. Click **"💾 Save Results"**
3. Choose filename (auto-suggested with timestamp):
   ```
   laser_test_results_20250930_151530.csv
   ```
4. Click **"Save"**

**Saved Data Format:**
```csv
point,item_num,pump1_ma,pump2_ma,signal_dbm,meter1_dbm,meter2_dbm,timestamp
1,1,1411,1335,0,-15.234,-15.189,2025-09-30 15:15:30
2,1,1411,1335,1,-14.123,-14.098,2025-09-30 15:15:35
3,1,1411,1335,3,-12.456,-12.434,2025-09-30 15:15:40
...
```

## Step 6: View Results 📊

1. Click **"📊 View Plot"**
2. New window opens with **two plots:**

**Plot 1 - Meter 1:**
```
Measured Power (dBm) vs Signal Laser Power (dBm)
Multiple lines for each pump current pair
Legend: P1=1411mA, P2=1335mA, etc.
```

**Plot 2 - Meter 2:**
```
Measured Power (dBm) vs Signal Laser Power (dBm)
Same format as Meter 1
Compare the two meters
```

## Data Structure 📐

### 3 X-Axes (Independent Variables)
1. **Signal Laser Power** (0-17 dBm, 10 levels)
2. **Pump Laser 1 Current** (100-1411 mA, 13 levels)
3. **Pump Laser 2 Current** (100-1335 mA, 13 levels)

### 2 Y-Axes (Measured Variables)
1. **Meter 1 Reading** (dBm)
2. **Meter 2 Reading** (dBm)

**Total Data Points:** 13 × 10 = 130 combinations

## Quick Troubleshooting 🔧

### Problem: Meter 2 Shows "Failed"
**Solution:**
1. Close Thorlabs Optical Power Monitor software
2. Click "Test All Connections" again
3. Should connect within 2-3 seconds

### Problem: Meters Show "---"
**Solution:**
1. Click "Test All Connections"
2. Wait for connection to complete
3. Check VISA resources available

### Problem: Test Stops
**Solution:**
1. Check logs/status for error
2. Verify lasers not thermally limited
3. Restart GUI if needed

### Problem: Values Stay at -200 dBm
**Solution:**
1. Check fiber connections
2. Verify lasers enabled
3. Check meter range settings

## Safety Notes ⚠️

- Lasers **automatically disable** when test completes
- **Stop button** available for emergency stop
- Never look into active fiber ends
- System handles thermal protection

## Key Features ⭐

✅ **5 Instruments**: All connected and monitored
✅ **Real-Time Display**: Both meters update every 0.5s
✅ **SOW Compliance**: Exact test matrix from SOW0/SOW1
✅ **Flexible Testing**: Select any combination of rows
✅ **Data Export**: CSV/Excel with all parameters
✅ **Visualization**: Dual plots for comparison
✅ **Safe Operation**: Automatic shutdown, progress tracking

## File Outputs 📁

All results saved in:
```
C:\project\thorlabs\
├── laser_test_results_YYYYMMDD_HHMMSS.csv
└── laser_test_results_YYYYMMDD_HHMMSS.xlsx
```

Open in Excel for analysis!

## For More Information 📚

- **User Manual**: `COMPREHENSIVE_GUI_USAGE.md`
- **Fix Details**: `METER2_FIX_SUMMARY.md`
- **Full Status**: `FINAL_GUI_STATUS.md`
- **Project Info**: `CLAUDE.md`

---

**That's it! You're ready to run comprehensive laser characterization tests.**

🚀 **Launch, Connect, Configure, Run, Save, Analyze!**
