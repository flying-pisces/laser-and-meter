# Multi-Instrument Laser Test System

## Overview

Comprehensive Python-based GUI application for automated laser characterization using multiple instruments:

- **Dual Pump Lasers**: Thorlabs CLD1015 controllers (USB)
- **Signal Laser**: HP/Agilent 8164A Lightwave Measurement System (GPIB)
- **Dual Power Meters**:
  - Keysight N7748C (HTTP/TCP at 169.254.229.215)
  - Thorlabs PM100USB (USB)

## Features

### 🔌 Connection Management
- Real-time connection status monitoring for all 5 instruments
- Visual status indicators (green = connected, red = disconnected)
- Auto-detection and connection testing
- Detailed instrument identification display

### 🧪 Test Automation
- **130 automated measurement points**:
  - 13 pump laser current settings (from 100-1411 mA)
  - 10 signal laser power levels (0-17 dBm)
- Configurable stabilization time and averaging
- Real-time progress tracking
- Emergency stop functionality

### 📊 Data Management
- Live results display in tabbed interface
- Export to CSV format with timestamps
- Comprehensive logging of all operations
- Measurement averaging for improved accuracy

### 🛡️ Safety Features
- Automatic laser shutdown on exit or error
- User confirmation before starting tests
- Connection verification before test start
- Graceful error handling and recovery

## Project Structure

```
thorlabs/
├── main.py                          # Main entry point
├── src/
│   ├── main_application.py          # Application controller
│   ├── drivers/                     # Instrument drivers
│   │   ├── pump_laser_driver.py     # CLD1015 dual laser driver
│   │   ├── signal_laser_driver.py   # HP8164A driver
│   │   └── power_meter_driver.py    # N7748C & PM100USB drivers
│   ├── gui/                         # GUI components
│   │   └── main_window.py           # Main window with tabs
│   └── config/                      # Configuration
│       └── instrument_addresses.py  # Hardware addresses
├── archive/                         # Archived old files
├── pumplaser/                       # Legacy pump laser code (reference)
├── Python-Driver-for-Thorlabs-power-meter/  # Legacy PM driver (reference)
└── docs/                            # Documentation

```

## Installation

### Prerequisites

1. **Python 3.10+**
2. **Required Software**:
   - NI-VISA (for VISA instrument communication)
   - Keysight Connection Expert (optional, for device discovery)

### Dependencies

```bash
pip install -r requirements.txt
```

Required packages:
- `pyvisa` - VISA instrument communication
- `pyvisa-py` - Pure Python VISA backend
- `requests` - HTTP communication for N7748C
- `tkinter` - GUI (usually included with Python)

## Quick Start

### 1. Verify Instrument Connections

Check that all instruments are:
- Powered on
- Connected via USB/GPIB/Network
- Visible in your system's device manager or Keysight Connection Expert

**Expected Addresses:**
- Pump Laser #1: `USB0::0x1313::0x804F::M01093719::INSTR`
- Pump Laser #2: `USB0::0x1313::0x804F::M00859480::INSTR`
- Signal Laser: `GPIB0::20::INSTR`
- Power Meter #1: `169.254.229.215` (TCP/IP)
- Power Meter #2: `USB0::0x1313::0x8072::1905573::0::INSTR`

### 2. Launch Application

```bash
python main.py
```

### 3. Test Connections

1. Click **"Test All Connections"** in the status panel
2. Verify all instruments show green status indicators
3. Check details column for instrument identification

### 4. Configure Test

Go to **"Test Configuration"** tab:
- Review pump laser current settings (13 points from SOW0)
- Review signal laser power levels (10 levels from SOW1)
- Adjust stabilization time if needed (default: 2.0 s)
- Set readings per point for averaging (default: 5)

### 5. Run Test

1. Switch to **"Test Results"** tab
2. Click **"Start Test"**
3. Confirm the test parameters
4. Monitor progress in real-time
5. Stop early if needed using **"Stop Test"**

### 6. Export Data

After test completion:
1. Click **"Export Data"**
2. Choose save location and filename
3. Data exported as CSV with columns:
   - Item, Pump1_mA, Pump2_mA, Signal_dBm, Meter1_dBm, Meter2_dBm, Timestamp

## Test Sequence Details

### Pump Laser Settings (SOW0)

| Item# | Pump Laser#1 (mA) | Pump Laser#2 (mA) |
|-------|-------------------|-------------------|
| 1     | 1411              | 1335              |
| 2     | 1200              | 1200              |
| 3     | 1100              | 1100              |
| 4     | 1000              | 1020              |
| 5     | 900               | 900               |
| 6     | 800               | 800               |
| 7     | 700               | 700               |
| 8     | 600               | 600               |
| 9     | 512               | 509               |
| 10    | 400               | 400               |
| 11    | 300               | 300               |
| 12    | 200               | 200               |
| 13    | 100               | 100               |

### Signal Laser Settings (SOW1)

Power levels tested at each pump current setting:
- 0, 1, 3, 5, 7, 9, 11, 13, 15, 17 dBm

**Note:** SOW1 had a typo listing "N7745C" - the correct meter is **N7748C** (Keysight).

### Total Measurements

- 13 pump current settings × 10 signal power levels = **130 measurement points**
- Estimated test duration: ~15-30 minutes (depending on configuration)

## Configuration

### Updating Instrument Addresses

Edit `src/config/instrument_addresses.py` to match your hardware:

```python
PUMP_LASER_1_ADDRESS = "USB0::0x1313::0x804F::M01093719::INSTR"
PUMP_LASER_2_ADDRESS = "USB0::0x1313::0x804F::M00859480::INSTR"
SIGNAL_LASER_ADDRESS = "GPIB0::20::INSTR"
KEYSIGHT_N7748C_IP = "169.254.229.215"
```

### Customizing Test Sequence

Modify current/power arrays in `src/config/instrument_addresses.py`:

```python
PUMP_LASER_CURRENTS = [
    # (Item#, Laser1_mA, Laser2_mA)
    (1, 1411, 1335),
    # ... add more
]

SIGNAL_LASER_POWERS_DBM = [0, 1, 3, 5, 7, 9, 11, 13, 15, 17]
```

## Troubleshooting

### Instrument Not Detected

1. **Check physical connection** - USB/GPIB cables secure
2. **Verify power** - All instruments powered on
3. **Check drivers** - NI-VISA installed correctly
4. **Test with vendor software** - Use Keysight Connection Expert or Thorlabs software
5. **Review addresses** - Match your hardware configuration

### Connection Fails

- **USB Instruments**: Try different USB port, restart instrument
- **GPIB**: Verify GPIB address, check GPIB interface card
- **Network (N7748C)**: Ping 169.254.229.215, check network adapter settings

### Test Stops Unexpectedly

- Check log panel for error messages
- Verify instruments didn't disconnect
- Ensure sufficient stabilization time
- Review instrument power/current limits

### Power Meter Readings Invalid

- **N7748C**: Verify HTTP endpoints (driver tries multiple URLs)
- **PM100USB**: Check sensor connection, wavelength calibration
- Ensure adequate light levels (not saturated or below noise floor)

## Data Analysis

### CSV Output Format

```csv
Item,Pump1_mA,Pump2_mA,Signal_dBm,Meter1_dBm,Meter2_dBm,Timestamp
1,1411.0,1335.0,0.0,-12.34,-12.35,14:23:45
2,1411.0,1335.0,1.0,-11.25,-11.26,14:23:52
...
```

### Importing to Analysis Tools

**Python (pandas):**
```python
import pandas as pd
df = pd.read_csv('laser_test_results_20250929_142345.csv')
df.plot(x='Pump1_mA', y='Meter1_dBm')
```

**Excel:**
- Open CSV directly
- Create pivot tables for analysis
- Plot charts for visualization

**MATLAB:**
```matlab
data = readtable('laser_test_results_20250929_142345.csv');
plot(data.Pump1_mA, data.Meter1_dBm)
```

## Safety Guidelines

⚠️ **LASER SAFETY WARNING** ⚠️

- Wear appropriate laser safety glasses
- Ensure proper beam termination
- Follow your lab's laser safety protocols
- Never look directly at laser output or reflections

### Software Safety Features

- All lasers disabled on application exit
- Emergency stop button available during tests
- Automatic shutdown on errors
- User confirmation required to start tests

## Development

### Adding New Instruments

1. Create driver in `src/drivers/`
2. Add to `src/drivers/__init__.py`
3. Update `src/main_application.py` to initialize driver
4. Add status widget in `InstrumentStatus`
5. Update test sequence as needed

### Modifying GUI

GUI components in `src/gui/main_window.py`:
- `InstrumentStatus` - Connection status display
- `TestConfigFrame` - Test configuration tab
- `ResultsFrame` - Results display and controls
- `LogFrame` - System logging display

## Archive

Old test files and previous GUI versions have been moved to `archive/` directory:
- `end_to_end_test_gui.py` - Previous end-to-end test GUI
- `laser_power_gui.py` - Single laser GUI
- `enhanced_end_to_end_test_gui.py` - Dual laser with HTTP meter
- Test logs, results, and other historical files

These are kept for reference but the new `main.py` system is recommended.

## Credits

- Built for multi-instrument laser characterization
- Integrates Thorlabs, Keysight, and HP equipment
- Based on requirements from SOW0 and SOW1
- Corrects typo: Keysight meter is N7748C (not N7745C)

## License

See repository LICENSE file for details.

## Support

For issues or questions:
1. Check the troubleshooting section above
2. Review log panel in GUI for error details
3. Verify instrument connections and addresses
4. Consult instrument manuals for SCPI commands

---

**Last Updated:** 2025-09-29
**System Version:** 1.0
**Supported Instruments:** CLD1015, HP8164A, N7748C, PM100USB