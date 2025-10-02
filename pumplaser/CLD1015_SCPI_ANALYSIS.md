# Thorlabs CLD1015 SCPI Command Analysis

## Overview

This document analyzes the SCPI commands used for Thorlabs CLD1015 laser diode controllers based on code review and comparison of two implementations.

## Command Comparison

### Implementation 1: `pump_laser.py` (CLD1015 class)

**Set Current:**
```python
# Command: SOUR:CURR:LEV:IMM:AMPL {value}
current_a = current_ma / 1000.0
self.instrument.write(f"SOUR:CURR:LEV:IMM:AMPL {current_a:.6f}")
```

**Get Current Setpoint:**
```python
# Command: SOUR:CURR:LEV:IMM:AMPL?
current_a = float(self.instrument.query("SOUR:CURR:LEV:IMM:AMPL?"))
return current_a * 1000.0  # Convert A to mA
```

**Get Actual Measured Current:**
```python
# Command: SENS3:CURR:DATA?
current_a = float(self.instrument.query("SENS3:CURR:DATA?"))
return current_a * 1000.0  # Convert A to mA
```

**Output Control:**
```python
# Command: OUTP:STAT {ON|OFF}
self.instrument.write(f"OUTP:STAT {state}")
# Query: OUTP:STAT?
response = self.instrument.query("OUTP:STAT?").strip()
```

---

### Implementation 2: `pump_laser_driver.py` (PumpLaserDriver class)

**Set Current:**
```python
# Command: :SOURCE:CURRENT {value}
current_a = current_ma / 1000.0
self.instrument.write(f":SOURCE:CURRENT {current_a}")
```

**Get Current:**
```python
# Command: :SOURCE:CURRENT?
current_a = float(self.instrument.query(":SOURCE:CURRENT?"))
return current_a * 1000.0  # Convert A to mA
```

**Output Control:**
```python
# Command: :OUTPUT {ON|OFF}
self.instrument.write(f":OUTPUT {state}")
# Query: :OUTPUT?
state = self.instrument.query(":OUTPUT?").strip()
```

---

## Key Differences

### 1. Command Format
- **pump_laser.py**: Uses standard SCPI abbreviated form without leading colon
  - `SOUR:CURR:LEV:IMM:AMPL` (SOURce:CURRent:LEVel:IMMediate:AMPLitude)
- **pump_laser_driver.py**: Uses simplified form with leading colon
  - `:SOURCE:CURRENT` (shorter, non-standard abbreviation)

### 2. Current Reading
- **pump_laser.py**: Distinguishes between:
  - **Setpoint**: `SOUR:CURR:LEV:IMM:AMPL?` (what you set)
  - **Actual**: `SENS3:CURR:DATA?` (what's measured)
- **pump_laser_driver.py**: Only reads setpoint
  - `:SOURCE:CURRENT?` (returns setpoint only)

### 3. SCPI Compliance
- **pump_laser.py**: More SCPI-compliant with full command hierarchy
- **pump_laser_driver.py**: Uses simplified commands (may be device-specific)

---

## Standard SCPI Commands (Based on Analysis)

### Current Control
| Function | Command | Units | Notes |
|----------|---------|-------|-------|
| Set current | `SOUR:CURR:LEV:IMM:AMPL {value}` | Amperes | Standard SCPI |
| Get setpoint | `SOUR:CURR:LEV:IMM:AMPL?` | Amperes | Returns set value |
| Get actual | `SENS3:CURR:DATA?` | Amperes | Returns measured value |
| Set limit | `SOUR:CURR:LIM:AMPL {value}` | Amperes | Safety limit |
| Get limit | `SOUR:CURR:LIM:AMPL?` | Amperes | Current limit |

### Output Control
| Function | Command | Response | Notes |
|----------|---------|----------|-------|
| Set output | `OUTP:STAT {ON\|OFF}` | - | Enable/disable LD |
| Get output | `OUTP:STAT?` | `0\|1\|ON\|OFF` | Output state |
| Set TEC | `OUTP2:STAT {ON\|OFF}` | - | Temperature controller |
| Get TEC | `OUTP2:STAT?` | `0\|1\|ON\|OFF` | TEC state |

### Operating Mode
| Function | Command | Values | Notes |
|----------|---------|--------|-------|
| Set mode | `SOUR:FUNC:MODE {CURR\|POW}` | CURR/POW | Current or Power mode |
| Get mode | `SOUR:FUNC:MODE?` | CURR/POW | Current mode |

### Temperature
| Function | Command | Units | Notes |
|----------|---------|-------|-------|
| Set setpoint | `SOUR2:TEMP:SPO {value}` | Celsius | TEC setpoint |
| Get setpoint | `SOUR2:TEMP:SPO?` | Celsius | TEC setpoint |
| Get actual | `SENS2:TEMP:DATA?` | Celsius | Measured temp |

### Measurements
| Function | Command | Units | Notes |
|----------|---------|-------|-------|
| Get voltage | `SENS4:VOLT:DATA?` | Volts | LD voltage |
| Get current | `SENS3:CURR:DATA?` | Amperes | LD current (actual) |
| Get temp | `SENS2:TEMP:DATA?` | Celsius | Temperature |

### System Commands
| Function | Command | Response | Notes |
|----------|---------|----------|-------|
| Identity | `*IDN?` | String | Mfr, Model, S/N, FW |
| Clear | `*CLS` | - | Clear status |
| Get error | `SYST:ERR?` | Error string | Last error |

---

## Unit Conversion

**All SCPI commands use AMPERES, not milliamperes!**

```python
# To set 50 mA:
current_a = 50.0 / 1000.0  # = 0.050 A
instrument.write(f"SOUR:CURR:LEV:IMM:AMPL {current_a:.6f}")

# To read current in mA:
current_a = float(instrument.query("SOUR:CURR:LEV:IMM:AMPL?"))
current_ma = current_a * 1000.0  # Convert A to mA
```

---

## Recommended Commands

Based on SCPI standard and code analysis, **use the full SCPI hierarchy** from `pump_laser.py`:

### ✅ Recommended (Standard SCPI)
```python
# Set current (in Amperes)
instrument.write(f"SOUR:CURR:LEV:IMM:AMPL {current_a:.6f}")

# Get setpoint (returns Amperes)
setpoint_a = float(instrument.query("SOUR:CURR:LEV:IMM:AMPL?"))

# Get actual measured current (returns Amperes)
actual_a = float(instrument.query("SENS3:CURR:DATA?"))

# Output control
instrument.write("OUTP:STAT ON")   # Enable
instrument.write("OUTP:STAT OFF")  # Disable
state = instrument.query("OUTP:STAT?")
```

### ⚠️ Alternative (May work but less standard)
```python
# Simplified commands from pump_laser_driver.py
instrument.write(f":SOURCE:CURRENT {current_a}")
current_a = float(instrument.query(":SOURCE:CURRENT?"))
instrument.write(":OUTPUT ON")
```

---

## Verification Strategy

The comprehensive test script `comprehensive_pump_test.py` will:

1. **Test all command variants** to determine which work
2. **Verify set/get operations** with known current values
3. **Compare setpoint vs actual** current readings
4. **Check unit conversion** (mA ↔ A)
5. **Validate output control** commands

### Test Current Values
- **Pump Laser #1**: 10, 20, 30, 40, 50 mA (max 50 mA per SOW)
- **Pump Laser #2**: 50, 100, 150, 200 mA (max 200 mA per SOW)

---

## Safety Limits (from SOW)

| Laser | Yellow Line Limit | Unit |
|-------|-------------------|------|
| Pump #1 | 50 mA | milliamperes |
| Pump #2 | 200 mA | milliamperes |

**Important:** Always set current limit using `SOUR:CURR:LIM:AMPL` before operation!

```python
# Set safety limit for Pump #1
limit_a = 0.050  # 50 mA
instrument.write(f"SOUR:CURR:LIM:AMPL {limit_a:.6f}")
```

---

## References

1. **Code Files Analyzed:**
   - `pumplaser/pump_laser.py` - CLD1015 class (full SCPI)
   - `src/drivers/pump_laser_driver.py` - PumpLaserDriver class (simplified)

2. **Expected Documentation** (not yet retrieved):
   - Thorlabs CLD101 Series Operation Manual
   - SCPI Programmer's Reference Manual V3.3
   - Available from: www.thorlabs.com (Software tab)

3. **GitHub Examples:**
   - https://github.com/Thorlabs/Current_And_Temperature_Controller_Examples

---

## Testing Instructions

### Run Comprehensive Test
```bash
cd C:\project\thorlabs
python pumplaser\comprehensive_pump_test.py
```

This will:
- Test both pump lasers sequentially
- Verify all SCPI command variants
- Test set/get current with multiple values
- Output detailed results showing which commands work

### Expected Output
```
Testing Pump Laser #1
  [OK] SOUR:CURR:LEV:IMM:AMPL - Standard SCPI long form
  [OK] SOUR:CURR:LEV:IMM:AMPL? - Get setpoint
  [OK] SENS3:CURR:DATA? - Get actual measured current

Set/Get Current Verification
  [PASS] Target:   10.0 mA | Setpoint:  10.00 mA | Actual:  10.01 mA
  [PASS] Target:   20.0 mA | Setpoint:  20.00 mA | Actual:  19.99 mA
  ...
```

---

## Conclusion

**Use the SCPI commands from `pump_laser.py`** as they follow the standard SCPI hierarchy and distinguish between setpoint and actual current measurements. This provides better control and monitoring capabilities.

The comprehensive test will verify which commands work on your specific hardware and provide definitive results.
