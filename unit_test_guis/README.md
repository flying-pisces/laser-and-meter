# Unit Test GUIs for Individual Lasers

This folder contains standalone GUI applications for testing each laser individually with **real API readings** (not mockup values).

## Available Test GUIs

### 1. Pump Laser #1 Test (`pump_laser1_test.py`)
**Purpose:** Set current in mA and read actual value via API

**Features:**
- Set current manually or use quick-set buttons (10, 20, 30, 40, 50 mA)
- Real-time current reading from laser API (auto-updates every 0.5s)
- Output control (ON/OFF)
- Safety warning for currents > 50mA (SOW yellow line limit)

**Run:**
```bash
python unit_test_guis/pump_laser1_test.py
```

---

### 2. Pump Laser #2 Test (`pump_laser2_test.py`)
**Purpose:** Set current in mA and read actual value via API

**Features:**
- Set current manually or use quick-set buttons (50, 100, 150, 200 mA)
- Real-time current reading from laser API (auto-updates every 0.5s)
- Output control (ON/OFF)
- Safety warning for currents > 200mA (SOW yellow line limit)

**Run:**
```bash
python unit_test_guis/pump_laser2_test.py
```

---

### 3. Signal Laser Test (`signal_laser_test.py`)
**Purpose:** Set power in dBm and read actual value via API

**Features:**
- Set power manually or use SOW1 quick-set buttons (0-17 dBm)
- Real-time power reading from laser API (auto-updates every 0.5s)
- Wavelength control (set wavelength in nm)
- Output control (ON/OFF)
- SOW1 compliant values: 0, 1, 3, 5, 7, 9, 11, 13, 15, 17 dBm

**Run:**
```bash
python unit_test_guis/signal_laser_test.py
```

---

## Key Features

### ✅ Real API Values
All readings are obtained through actual instrument API calls:
- Pump lasers: `get_current()` via VISA
- Signal laser: `get_power_dbm()` via VISA/GPIB

### ✅ Set/Read Verification
Each GUI allows you to:
1. Set a value (current in mA or power in dBm)
2. Read the actual value back from the instrument
3. Verify they match

### ✅ Auto-Update Display
Large, highlighted displays show real-time readings:
- **Orange** for Pump Laser #1 current
- **Red** for Pump Laser #2 current
- **Purple** for Signal Laser power

### ✅ Safety Features
- Yellow line limits enforced (Pump1 ≤ 50mA, Pump2 ≤ 200mA)
- Confirmation dialogs for values exceeding limits
- Automatic output OFF on disconnect

---

## Screenshots

### Pump Laser Test GUI
```
┌─────────────────────────────────────────────┐
│  Pump Laser #1 Current Test                │
├─────────────────────────────────────────────┤
│  Status: Connected                          │
│                                             │
│  Set Current: [50.0] mA    [Set Current]    │
│  Quick Set: [10] [20] [30] [40] [50]        │
│                                             │
│      Actual Current (API Read):             │
│           50.00 mA                          │
│      [Read Current Once]                    │
│                                             │
│  [Output ON]  [Output OFF]                  │
│  ⚠️ SAFETY: Pump #1 limit ≤ 50mA            │
└─────────────────────────────────────────────┘
```

### Signal Laser Test GUI
```
┌─────────────────────────────────────────────┐
│  Signal Laser Power Test (dBm)              │
├─────────────────────────────────────────────┤
│  Status: Connected                          │
│                                             │
│  Set Power: [0.0] dBm    [Set Power]        │
│  SOW1: [0] [1] [3] [5] [7]                  │
│        [9] [11] [13] [15] [17]              │
│                                             │
│      Actual Power (API Read):               │
│           0.00 dBm                          │
│      [Read Power Once]                      │
│                                             │
│  Wavelength: [1550.0] nm  [Set Wavelength]  │
│  [Output ON]  [Output OFF]                  │
│  ℹ️ SOW1 values: 0, 1, 3, 5, 7, 9, 11, ...  │
└─────────────────────────────────────────────┘
```

---

## Technical Details

### API Calls Used

**Pump Lasers (CLD1015):**
```python
# Set current
driver.set_current(current_ma: float) -> bool

# Read current
driver.get_current() -> float  # Returns actual current in mA
```

**Signal Laser (8164A/B):**
```python
# Set power
driver.set_power_dbm(power_dbm: float) -> bool

# Read power
driver.get_power_dbm() -> float  # Returns actual power in dBm

# Set wavelength
driver.set_wavelength_nm(wavelength_nm: float) -> bool
```

### Connection Details

| Laser | Address | Type |
|-------|---------|------|
| Pump #1 | USB0::0x1313::0x804F::M01093719::INSTR | VISA USB |
| Pump #2 | USB0::0x1313::0x804F::M00859480::0::INSTR | VISA USB |
| Signal | GPIB0::20::INSTR | VISA GPIB |

---

## Testing Workflow

### For Each Laser:

1. **Launch GUI** - Auto-connects on startup
2. **Set Value** - Enter value or use quick-set buttons
3. **Verify Reading** - Large display shows actual value from API
4. **Compare** - Verify set value matches read value
5. **Repeat** - Test multiple values to ensure accuracy

### Example Test Sequence (Pump #1):

```
Set: 10mA  → Read: 10.00mA ✓
Set: 20mA  → Read: 20.00mA ✓
Set: 30mA  → Read: 30.00mA ✓
Set: 40mA  → Read: 40.00mA ✓
Set: 50mA  → Read: 50.00mA ✓
```

---

## Safety Notes

### Pump Laser #1
- **Yellow line limit:** 50mA
- Values > 50mA trigger safety confirmation
- Default: 50mA (at limit, safe for testing)

### Pump Laser #2
- **Yellow line limit:** 200mA
- Values > 200mA trigger safety confirmation
- Default: 200mA (at limit, safe for testing)

### Signal Laser
- **SOW1 range:** 0-17 dBm
- Values > 17dBm trigger safety confirmation
- Default: 0dBm (minimum, safest)

---

## Troubleshooting

### "Connection Failed"
- Check instrument is powered on
- Verify VISA drivers are installed
- Check USB/GPIB cables connected
- Try running main.py first to test connections

### "Error" Reading
- Check instrument is still connected
- Verify output is enabled
- Try disconnecting and reconnecting

### Values Don't Match
- Allow 0.5s for laser to stabilize
- Check instrument hasn't been disconnected
- Verify no other application is controlling the laser

---

## Integration with Main GUI

These unit test GUIs use the **same drivers** as the main application (`main.py`), ensuring consistency between:
- Unit testing (individual laser control)
- System testing (full sweep with all instruments)

The main GUI now includes **real-time displays** for all lasers:
- Pump Laser #1 current
- Pump Laser #2 current
- Signal Laser power
- Meter #1 power
- Meter #2 power

All values are read from APIs, not mock data.
