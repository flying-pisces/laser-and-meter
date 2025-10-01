# Comprehensive Test GUI - Usage Guide

## Quick Start

```bash
cd C:\project\thorlabs
python comprehensive_test_gui.py
```

## GUI Overview

### 1. Instrument Status Panel (Top Left)

Shows all 5 instruments with real-time connection status:

| Instrument | Address | Status | Identity |
|------------|---------|--------|----------|
| Pump Laser 1 | USB0::...M01093719 | Connected | Thorlabs CLD1015 |
| Pump Laser 2 | USB0::...M00859480 | Connected | Thorlabs CLD1015 |
| Signal Laser | GPIB0::20::INSTR | Connected | Agilent 8164A |
| Power Meter 1 | TCPIP0::K-N7748C... | Connected | Keysight N7748C |
| Power Meter 2 | USB0::...1905573 | Connected | PM100USB |

**Button:** "Test All Connections" - Click to verify all instruments

---

### 2. Real-Time Power Meter Readings (Top Right)

Live displays updating every 0.5 seconds:

**Meter 1 (N7748C)**
- Large blue display showing dBm
- Small display showing mW conversion

**Meter 2 (PM100USB)**
- Large green display showing dBm
- Small display showing mW conversion

*Updates continuously, even when not testing!*

---

### 3. Test Matrix Configuration (Center)

#### Pump Current Pairs (SOW0 Format)

Scrollable table with 13 rows (Item #1 to #13):

```
✓ | Item # | Pump Laser 1 (mA) | Pump Laser 2 (mA)
☑ |   1    |      1411         |      1335
☑ |   2    |      1200         |      1200
☑ |   3    |      1100         |      1100
...
☑ |  13    |       100         |       100
```

- **All checked by default**
- **Uncheck any row** to skip that current pair
- **Selection Buttons:**
  - Select All
  - Deselect All
  - Invert Selection

#### Signal Laser Powers (SOW1)

```
0, 1, 3, 5, 7, 9, 11, 13, 15, 17 dBm (all 10 values)
```

---

### 4. Control Panel

**▶ Start Test Sweep**
- Begins automated test sequence
- Shows confirmation dialog with test details
- Disables during test

**■ Stop Test**
- Stops current test safely
- Completes current measurement
- Disables all laser outputs

**💾 Save Results**
- Exports data to CSV or Excel
- Includes all measurements with timestamps
- Auto-generates filename

**📊 View Plot**
- Opens visualization window
- Two plots: Meter 1 and Meter 2 vs Signal Power
- Color-coded by pump current pairs

---

### 5. Progress Bar

Shows:
- Current point number / Total points
- Percentage complete
- Current operation status

---

### 6. Status Bar (Bottom)

Displays current operation or last status message

---

## Step-by-Step Test Procedure

### Step 1: Start GUI
```bash
python comprehensive_test_gui.py
```

### Step 2: Test Connections
1. Click **"Test All Connections"** button
2. Wait for all 5 instruments to connect
3. Verify all show green "Connected" status

**Expected Results:**
- ✅ Pump Laser 1: Connected - Thorlabs, CLD1015...
- ✅ Pump Laser 2: Connected - Thorlabs, CLD1015...
- ✅ Signal Laser: Connected - Agilent Technologies...
- ✅ Power Meter 1: Connected - Keysight N7748C...
- ✅ Power Meter 2: Connected - PM100USB, S/N: 1905573

### Step 3: Check Real-Time Meters
Watch the real-time displays:
- Should show current ambient light readings
- Values update every 0.5 seconds
- Verify both meters are responsive

### Step 4: Configure Test Matrix
**Option A: Use All Rows (Default)**
- All 13 pump current pairs already selected
- Total: 13 × 10 = 130 measurements

**Option B: Select Specific Rows**
1. Click "Deselect All"
2. Check only desired rows (e.g., first 2 rows)
3. Total: 2 × 10 = 20 measurements

**Example for Limited Test:**
- Check Item #1 (1411/1335 mA)
- Check Item #2 (1200/1200 mA)
- Total: 2 × 10 = 20 points

### Step 5: Start Test
1. Click **"▶ Start Test Sweep"**
2. Review confirmation dialog:
   - Number of pump current pairs
   - Number of signal power levels
   - Total measurements
   - Estimated time
3. Click "Yes" to start

### Step 6: Monitor Progress
Watch the GUI during test:
- **Progress Bar:** Updates with each point
- **Real-Time Meters:** Show live readings
- **Status Bar:** Shows current operation
- **Percentage:** Displays % complete

**Example Status Messages:**
```
Setting pumps: L1=1411mA, L2=1335mA
Point 1/20: Signal=0dBm
Measuring point 1/20
```

### Step 7: Save Results
After test completes:
1. Click **"💾 Save Results"**
2. Choose filename (auto-suggested with timestamp)
3. Select format: CSV or Excel
4. Click "Save"

**Saved Data Includes:**
- Point number
- Item number
- Pump1 current (mA)
- Pump2 current (mA)
- Signal power (dBm)
- **Meter1 reading (dBm)**
- **Meter2 reading (dBm)**
- Timestamp

### Step 8: View Results
1. Click **"📊 View Plot"**
2. Review two plots:
   - Top: Meter 1 Power (dBm) vs Signal Power
   - Bottom: Meter 2 Power (dBm) vs Signal Power
3. Each pump current pair shown as separate line
4. Legend shows: P1=XXXXmA, P2=XXXXmA

---

## Test Sequence Details

For each **checked pump current pair**:

1. **Set Pump Currents**
   - Pump Laser 1 → specified current
   - Pump Laser 2 → specified current
   - Enable outputs
   - Stabilize 2 seconds

2. **For each Signal Power (0-17 dBm)**
   - Set signal laser power
   - Enable output
   - Stabilize 2 seconds

   3. **Take Measurements**
      - Read Meter 1: 5 times (0.2s interval)
      - Read Meter 2: 5 times (0.2s interval)
      - Calculate averages
      - Store result
      - Update displays

3. **Move to next signal power**

4. **After all signal powers**
   - Move to next pump current pair

5. **Test Complete**
   - Disable all laser outputs
   - Show completion dialog
   - Results ready to save

---

## Data Export Format

### CSV File Structure

```csv
point,item_num,pump1_ma,pump2_ma,signal_dbm,meter1_dbm,meter2_dbm,timestamp
1,1,1411,1335,0,-15.234,-15.189,2025-09-30 22:15:30.123456
2,1,1411,1335,1,-14.567,-14.523,2025-09-30 22:15:35.234567
3,1,1411,1335,3,-13.123,-13.098,2025-09-30 22:15:40.345678
...
```

### Excel File Structure

Same columns, formatted as Excel table with:
- Header row in bold
- Auto-fitted columns
- Timestamp formatted as datetime

---

## Typical Test Scenarios

### Scenario 1: Full SOW Characterization
**Config:** All 13 rows selected
**Result:** 13 × 10 = 130 measurements
**Time:** ~11 minutes (5s per point)

### Scenario 2: Quick Verification (2 Current Pairs)
**Config:** Select Items #1 and #2
**Result:** 2 × 10 = 20 measurements
**Time:** ~2 minutes

### Scenario 3: High-Power Only (Top 5)
**Config:** Select Items #1-#5
**Result:** 5 × 10 = 50 measurements
**Time:** ~4 minutes

### Scenario 4: Low-Power Only (Bottom 5)
**Config:** Select Items #9-#13
**Result:** 5 × 10 = 50 measurements
**Time:** ~4 minutes

---

## Troubleshooting

### Problem: Meter 2 Shows "Failed"

**Solution:**
1. Close Thorlabs Optical Power Monitor software
2. Click "Test All Connections" again
3. If still fails, restart comprehensive_test_gui.py
4. Check USB connection to PM100USB

### Problem: Signal Laser Not Connecting

**Solution:**
1. Check GPIB connection
2. Verify GPIB address is 20
3. Restart Agilent 8164A
4. Check GPIB cable

### Problem: Test Stops Unexpectedly

**Solution:**
1. Check log/status for error message
2. Verify all instruments still connected
3. Check if laser thermal limit reached
4. Review meter readings for anomalies

### Problem: Meters Show "---" During Test

**Solution:**
1. Check signal is reaching meters
2. Verify meter range settings
3. Check fiber connections
4. Ensure meters not saturated

---

## Safety Notes

⚠️ **Laser Safety**
- System automatically disables all lasers on completion
- Emergency stop button available
- Never look into active fiber ends

⚠️ **Thermal Protection**
- Pump lasers have built-in thermal limits
- Allow cooldown between long tests
- Monitor laser temperatures

⚠️ **Connection Management**
- PM100USB requires exclusive access
- Close other applications using meters
- GUI handles connection cleanup automatically

---

## Tips for Best Results

✅ **Before Testing:**
- Warm up lasers for 10 minutes
- Check all fiber connections
- Verify meters are clean
- Close other instrument software

✅ **During Testing:**
- Monitor real-time meter readings
- Watch for anomalies in progress
- Don't disturb fiber connections
- Let test complete uninterrupted

✅ **After Testing:**
- Save results immediately
- Review plots for sanity check
- Backup data files
- Disable all laser outputs (automatic)

---

## Advanced Features

### Custom Test Selection
Combine any pump current pairs:
- Check high and low only
- Skip middle range
- Test specific problematic points
- Repeat failed configurations

### Real-Time Monitoring Value
- Verify meters before test
- Catch connection issues early
- Monitor for saturation
- Validate fiber alignment

### Plot Interpretation
- **Increasing lines:** Normal gain/power response
- **Flat lines:** Saturation or limiting
- **Decreasing lines:** Problem (thermal, connection)
- **Gaps:** Skipped measurements or errors

### Excel Analysis
Open saved CSV in Excel for:
- Pivot tables by current pairs
- Charts with trendlines
- Statistical analysis
- Data filtering

---

## File Locations

**Application:**
```
C:\project\thorlabs\comprehensive_test_gui.py
```

**Drivers:**
```
C:\project\thorlabs\src\drivers\power_meter_driver_dotnet.py
C:\project\thorlabs\src\drivers\pump_laser_driver.py
C:\project\thorlabs\src\drivers\signal_laser_driver.py
```

**Configuration:**
```
C:\project\thorlabs\src\config\instrument_addresses.py
```

**Results (auto-saved):**
```
C:\project\thorlabs\laser_test_results_YYYYMMDD_HHMMSS.csv
```

---

**For issues, see:** `METER2_FIX_SUMMARY.md`
**For architecture:** `CLAUDE.md`
