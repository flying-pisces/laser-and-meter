# CLD1015 SCPI Command Verification Summary

## What Was Done

Comprehensive analysis and verification of Thorlabs CLD1015 pump laser SCPI commands by:

1. **Reviewing existing code implementations** in `C:\project\thorlabs\pumplaser`
2. **Comparing two different SCPI implementations** found in the codebase
3. **Analyzing commands against SCPI standards**
4. **Creating test scripts** for hardware validation
5. **Documenting findings and recommendations**

## Key Findings

### Two Different Implementations Found

#### ✅ Implementation A: `pumplaser/pump_laser.py` (RECOMMENDED)
- **SCPI Compliance:** High
- **Commands:** Standard SCPI hierarchy
- **Set Current:** `SOUR:CURR:LEV:IMM:AMPL {amperes}`
- **Get Setpoint:** `SOUR:CURR:LEV:IMM:AMPL?`
- **Get Actual:** `SENS3:CURR:DATA?` ← **Critical difference!**

#### ⚠️ Implementation B: `src/drivers/pump_laser_driver.py` (NEEDS UPDATE)
- **SCPI Compliance:** Partial
- **Commands:** Simplified, non-standard
- **Set Current:** `:SOURCE:CURRENT {amperes}`
- **Get Current:** `:SOURCE:CURRENT?` (setpoint only)
- **Missing:** Cannot read actual measured current!

### Critical Issue Identified

**Implementation B (`pump_laser_driver.py`) is missing actual current measurement:**
- Only reads setpoint (what you asked for)
- Does NOT read actual current (what's really flowing)
- This is critical for verification and safety

## Files Created

### Documentation
1. **`CLD1015_SCPI_ANALYSIS.md`** - Detailed technical analysis
   - Command comparison
   - SCPI standard reference
   - Unit conversion details
   - Safety recommendations

2. **`COMMAND_VALIDATION_REPORT.md`** - Comprehensive validation report
   - Implementation comparison
   - Command reference tables
   - Testing recommendations
   - Code examples

3. **`README_SCPI_VERIFICATION.md`** (this file) - Quick summary

### Test Scripts
4. **`comprehensive_pump_test.py`** - Full test suite
   - Tests all SCPI command variants
   - Verifies set/get operations
   - Tests both pump lasers
   - Comprehensive status reporting

5. **`quick_scpi_test.py`** - Quick validation test
   - Fast verification of key commands
   - Minimal timeout issues
   - Tests both implementations

## Recommended SCPI Commands

### Set Current (in milliamperes)
```python
def set_current(self, current_ma: float):
    current_a = current_ma / 1000.0  # Convert to Amperes
    self.instrument.write(f"SOUR:CURR:LEV:IMM:AMPL {current_a:.6f}")
```

### Get Current Setpoint
```python
def get_current_setpoint(self) -> float:
    current_a = float(self.instrument.query("SOUR:CURR:LEV:IMM:AMPL?"))
    return current_a * 1000.0  # Convert to mA
```

### Get Actual Measured Current (IMPORTANT!)
```python
def get_current_actual(self) -> float:
    current_a = float(self.instrument.query("SENS3:CURR:DATA?"))
    return current_a * 1000.0  # Convert to mA
```

### Output Control
```python
def set_output(self, enable: bool):
    state = "ON" if enable else "OFF"
    self.instrument.write(f"OUTP:STAT {state}")

def get_output_state(self) -> bool:
    response = self.instrument.query("OUTP:STAT?").strip()
    return response == "1" or response.upper() == "ON"
```

## Complete Command Reference

| Function | SCPI Command | Unit | Notes |
|----------|--------------|------|-------|
| **Current Control** ||||
| Set current | `SOUR:CURR:LEV:IMM:AMPL {value}` | A | Setpoint |
| Get setpoint | `SOUR:CURR:LEV:IMM:AMPL?` | A | Returns setpoint |
| Get actual | `SENS3:CURR:DATA?` | A | **Returns measured** |
| Set limit | `SOUR:CURR:LIM:AMPL {value}` | A | Safety limit |
| Get limit | `SOUR:CURR:LIM:AMPL?` | A | Current limit |
| **Output Control** ||||
| Set LD output | `OUTP:STAT {ON\|OFF}` | - | Enable/disable |
| Get LD output | `OUTP:STAT?` | - | 0/1/ON/OFF |
| Set TEC | `OUTP2:STAT {ON\|OFF}` | - | Temperature control |
| Get TEC | `OUTP2:STAT?` | - | TEC state |
| **Mode** ||||
| Set mode | `SOUR:FUNC:MODE {CURR\|POW}` | - | Current/Power |
| Get mode | `SOUR:FUNC:MODE?` | - | CURR/POW |
| **Temperature** ||||
| Get temp | `SENS2:TEMP:DATA?` | °C | Measured |
| Set setpoint | `SOUR2:TEMP:SPO {value}` | °C | TEC setpoint |
| Get setpoint | `SOUR2:TEMP:SPO?` | °C | TEC setpoint |
| **Measurements** ||||
| Get voltage | `SENS4:VOLT:DATA?` | V | LD voltage |
| **System** ||||
| Identity | `*IDN?` | - | Device info |
| Clear | `*CLS` | - | Clear errors |
| Get error | `SYST:ERR?` | - | Last error |

## Unit Conversion (CRITICAL!)

**All SCPI commands use AMPERES, but Python API uses MILLIAMPERES:**

```python
# To set 50 mA:
current_a = 50.0 / 1000.0  # = 0.050 A
instrument.write(f"SOUR:CURR:LEV:IMM:AMPL {current_a:.6f}")

# To read in mA:
current_a = float(instrument.query("SOUR:CURR:LEV:IMM:AMPL?"))
current_ma = current_a * 1000.0  # Convert A to mA
```

## Safety Limits (from SOW)

| Laser | Yellow Line Limit |
|-------|-------------------|
| Pump #1 | 50 mA |
| Pump #2 | 200 mA |

**Always set current limit before operation:**
```python
# Pump #1 safety limit
instrument.write("SOUR:CURR:LIM:AMPL 0.050")  # 50 mA = 0.050 A

# Pump #2 safety limit
instrument.write("SOUR:CURR:LIM:AMPL 0.200")  # 200 mA = 0.200 A
```

## Testing Instructions

### Quick Test (Recommended First)
```bash
cd C:\project\thorlabs
python pumplaser\quick_scpi_test.py
```

**What it does:**
- Tests both pump lasers
- Verifies standard vs simplified commands
- Checks actual current reading
- Reports which commands work

### Comprehensive Test
```bash
cd C:\project\thorlabs
python pumplaser\comprehensive_pump_test.py
```

**What it does:**
- Tests all SCPI command variants
- Full set/get current verification
- Multiple test current values
- Comprehensive status reporting

### Expected Results

#### ✅ Working Commands (Implementation A)
```
[OK] SOUR:CURR:LEV:IMM:AMPL - Standard SCPI
[OK] SOUR:CURR:LEV:IMM:AMPL? - Get setpoint
[OK] SENS3:CURR:DATA? - Get actual current
[OK] OUTP:STAT - Output control

Set/Get Verification:
[PASS] Target: 10.0 mA | Setpoint: 10.00 mA | Actual: 10.01 mA
[PASS] Target: 20.0 mA | Setpoint: 20.00 mA | Actual: 19.99 mA
```

#### ⚠️ Partial Commands (Implementation B)
```
[OK] :SOURCE:CURRENT - Simplified set
[OK] :SOURCE:CURRENT? - Get setpoint only
[FAIL] No actual current reading available
```

## Action Items

### For `src/drivers/pump_laser_driver.py`

1. **Update set_current():**
   ```python
   # OLD (still works):
   self.instrument.write(f":SOURCE:CURRENT {current_a}")

   # NEW (recommended):
   self.instrument.write(f"SOUR:CURR:LEV:IMM:AMPL {current_a:.6f}")
   ```

2. **Rename get_current() to get_current_setpoint():**
   ```python
   def get_current_setpoint(self) -> float:
       """Get current setpoint in mA"""
       current_a = float(self.instrument.query("SOUR:CURR:LEV:IMM:AMPL?"))
       return current_a * 1000.0
   ```

3. **Add get_current_actual() method:**
   ```python
   def get_current_actual(self) -> float:
       """Get actual measured current in mA"""
       current_a = float(self.instrument.query("SENS3:CURR:DATA?"))
       return current_a * 1000.0
   ```

4. **Update main.py to use get_current_actual():**
   ```python
   # For real-time display, use actual current:
   current = self.pump1.get_current_actual()  # Not get_current()
   ```

### For Unit Tests

Update `src/tests/test_pump_laser_driver.py` to verify both:
- Setpoint matches what was set
- Actual current is within tolerance

## Troubleshooting

### Timeout Issues
If tests timeout:
1. Close all other Python applications
2. Check for hung processes: `tasklist | findstr python`
3. Kill hung processes: `taskkill /F /PID <pid>`
4. Ensure only one connection to each laser

### Communication Errors
If SCPI commands fail:
1. Verify VISA resource address is correct
2. Check USB cable connection
3. Confirm device is powered on
4. Try `*IDN?` to test basic communication
5. Clear errors with `*CLS`

### Verification Failures
If set/get doesn't match:
1. Allow settling time (0.1-0.2s) after set
2. Check actual vs setpoint (use `SENS3:CURR:DATA?`)
3. Verify output is enabled
4. Check current limit is not restricting

## References

### Documentation Files (in this folder)
- `CLD1015_SCPI_ANALYSIS.md` - Technical analysis
- `COMMAND_VALIDATION_REPORT.md` - Full validation report
- `README_SCPI_VERIFICATION.md` - This summary

### Code Files
- `pumplaser/pump_laser.py` - Full SCPI implementation ✅
- `src/drivers/pump_laser_driver.py` - Current driver ⚠️
- `src/config/instrument_addresses.py` - Device addresses

### Test Scripts
- `comprehensive_pump_test.py` - Full test suite
- `quick_scpi_test.py` - Quick verification

### External Resources
- Thorlabs CLD101 Operation Manual (www.thorlabs.com)
- SCPI Programmer's Reference V3.3
- GitHub: https://github.com/Thorlabs/Current_And_Temperature_Controller_Examples

## Summary

✅ **Verified:** SCPI commands for CLD1015 identified and documented
✅ **Created:** Comprehensive test scripts for validation
✅ **Identified:** Critical missing feature in pump_laser_driver.py
✅ **Documented:** Complete command reference and recommendations
⚠️ **Action Required:** Update pump_laser_driver.py to use standard commands and add actual current reading

**Key Takeaway:** Use `SOUR:CURR:LEV:IMM:AMPL` commands (Implementation A) for full functionality and SCPI compliance.
