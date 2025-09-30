# Quick Start Guide

## 🚀 Getting Started in 5 Minutes

### Step 1: Install Dependencies

```bash
pip install pyvisa pyvisa-py requests pandas
```

### Step 2: Connect Your Instruments

Ensure the following are connected and powered on:

| Instrument | Type | Expected Address |
|------------|------|------------------|
| Pump Laser #1 | CLD1015 | USB0::0x1313::0x804F::M01093719::INSTR |
| Pump Laser #2 | CLD1015 | USB0::0x1313::0x804F::M00859480::INSTR |
| Signal Laser | HP8164A | GPIB0::20::INSTR |
| Power Meter #1 | N7748C | 169.254.229.215 (TCP/IP) |
| Power Meter #2 | PM100USB | USB0::0x1313::0x8072::1905573::0::INSTR |

### Step 3: Launch the Application

```bash
python main.py
```

### Step 4: Test Connections

1. The GUI will open with 5 tabs
2. At the top, you'll see the **Instrument Connection Status** panel
3. Click **"Test All Connections"**
4. Wait for all instruments to show **green indicators**

**Status Indicators:**
- 🟢 **Green** = Connected successfully
- 🔴 **Red** = Not connected or not found

### Step 5: Review Test Configuration

1. Click the **"Test Configuration"** tab
2. Review the test parameters:
   - **13 pump laser current settings** (100-1411 mA)
   - **10 signal laser power levels** (0-17 dBm)
   - **Total: 130 measurement points**
3. Adjust settings if needed:
   - Stabilization time (default: 2.0 s)
   - Readings per point (default: 5)

### Step 6: Run Your First Test

1. Click the **"Test Results"** tab
2. Click **"Start Test"**
3. Confirm the test parameters when prompted
4. Monitor progress in real-time:
   - Progress bar shows completion
   - Table fills with measurements as they complete
   - Log panel shows detailed operation info

**During the test:**
- ✅ Safe to watch - all operations are automatic
- ⏸️ Can stop early using "Stop Test" button
- 📊 Results update in real-time

### Step 7: Export Your Data

When the test completes:

1. Click **"Export Data"** button
2. Choose save location and filename
3. Data is saved as CSV format:
   ```
   Item,Pump1_mA,Pump2_mA,Signal_dBm,Meter1_dBm,Meter2_dBm,Timestamp
   1,1411.0,1335.0,0.0,-12.34,-12.35,14:23:45
   ...
   ```

## 🎯 What You Get

After a complete test run:
- **130 data points** combining all pump and signal settings
- **Averaged measurements** for improved accuracy (5 readings per point by default)
- **Timestamped data** for traceability
- **CSV export** ready for analysis in Excel, Python, MATLAB, etc.

## ⏱️ Test Duration

- **Typical runtime:** 15-30 minutes
- Depends on:
  - Stabilization time setting
  - Readings per point
  - Instrument response times

## 🛡️ Safety Features

The system automatically:
- ✅ Verifies connections before starting
- ✅ Disables lasers on completion
- ✅ Shuts down safely on errors
- ✅ Provides emergency stop button
- ✅ Asks for confirmation before major operations

## 📊 Using Your Data

### In Python (pandas):
```python
import pandas as pd
import matplotlib.pyplot as plt

df = pd.read_csv('laser_test_results_20250929_142345.csv')

# Plot Pump 1 current vs Meter 1 power
plt.plot(df['Pump1_mA'], df['Meter1_dBm'])
plt.xlabel('Pump Current (mA)')
plt.ylabel('Output Power (dBm)')
plt.show()
```

### In Excel:
1. Open CSV file
2. Select columns
3. Insert → Chart → Scatter Plot
4. Analyze your laser characterization data

## 🔧 Troubleshooting

### Red Status Indicator?

**For USB instruments (Pump lasers, PM100USB):**
- Try different USB port
- Restart the instrument
- Check device manager for USB issues

**For GPIB instrument (Signal laser):**
- Verify GPIB address (usually 20)
- Check GPIB cable connection
- Ensure NI-VISA is installed

**For Network instrument (N7748C):**
- Ping 169.254.229.215 from command line
- Check network adapter settings
- Verify meter is on same subnet

### Can't Start Test?

The system requires:
- ✅ At least Pump Laser #1 connected
- ✅ Signal Laser connected
- ✅ At least one power meter connected

Pump Laser #2 is optional - test will proceed with Laser #1 only if needed.

### Test Stops Mid-Run?

Check the log panel (bottom of GUI) for error messages. Common causes:
- Instrument disconnected
- Power/current out of range
- Communication timeout

## 📁 Project Structure

```
main.py                    ← Start here!
│
src/
├── main_application.py    ← Application logic
├── drivers/               ← Instrument drivers
│   ├── pump_laser_driver.py
│   ├── signal_laser_driver.py
│   └── power_meter_driver.py
├── gui/                   ← GUI components
│   └── main_window.py
└── config/                ← Configuration
    └── instrument_addresses.py

```

## 🎓 Next Steps

1. **Read PROJECT_README.md** for comprehensive documentation
2. **Customize test sequence** in `src/config/instrument_addresses.py`
3. **Modify instrument addresses** if your hardware differs
4. **Analyze your data** using Python, Excel, or MATLAB

## 💡 Pro Tips

- **Run test connection** before each test session
- **Monitor the log panel** for detailed operation info
- **Export data frequently** to avoid data loss
- **Use "Clear Results"** to start fresh measurements
- **Check SOW images** (sow0.png, sow1.png) for reference test parameters

## ⚠️ Important Note

**Meter Model Correction:** The SOW1 document listed "N7745C" but the correct meter model is **N7748C** (Keysight Technologies). This has been corrected in the software configuration.

---

**Need Help?** Check PROJECT_README.md for detailed troubleshooting and configuration options.