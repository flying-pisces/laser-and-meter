# CLD1015 SCPI Command Validation Report

## Executive Summary

Based on code analysis of two different implementations (`pump_laser.py` and `pump_laser_driver.py`), this report identifies the correct SCPI commands for Thorlabs CLD1015 laser diode controllers and provides recommendations for reliable operation.

## Command Implementations Found

### Implementation A: `pumplaser/pump_laser.py` (CLD1015 class)
**Author/Source:** Original CLD1015 driver implementation
**SCPI Compliance:** High (follows standard SCPI hierarchy)

#### Set Current
```python
def set_ld_current(self, current_ma: float):
    current_a = current_ma / 1000.0
    self.instrument.write(f"SOUR:CURR:LEV:IMM:AMPL {current_a:.6f}")
```
- **Command:** `SOUR:CURR:LEV:IMM:AMPL`
- **Full Form:** `SOURce:CURRent:LEVel:IMMediate:AMPLitude`
- **Units:** Amperes (A)
- **SCPI Compliant:** ✅ Yes

#### Get Current Setpoint
```python
def get_ld_current_setpoint(self) -> float:
    current_a = float(self.instrument.query("SOUR:CURR:LEV:IMM:AMPL?"))
    return current_a * 1000.0
```
- **Command:** `SOUR:CURR:LEV:IMM:AMPL?`
- **Returns:** Setpoint in Amperes
- **SCPI Compliant:** ✅ Yes

#### Get Actual Measured Current
```python
def get_ld_current_actual(self) -> float:
    current_a = float(self.instrument.query("SENS3:CURR:DATA?"))
    return current_a * 1000.0
```
- **Command:** `SENS3:CURR:DATA?`
- **Returns:** Actual measured current in Amperes
- **SCPI Compliant:** ✅ Yes
- **Note:** This is different from setpoint - provides real measurement

#### Output Control
```python
def set_ld_output(self, enabled: bool):
    state = "ON" if enabled else "OFF"
    self.instrument.write(f"OUTP:STAT {state}")

def get_ld_output_state(self) -> bool:
    response = self.instrument.query("OUTP:STAT?").strip()
    return response == "1" or response.upper() == "ON"
```
- **Set Command:** `OUTP:STAT {ON|OFF}`
- **Query Command:** `OUTP:STAT?`
- **Response:** `0`, `1`, `ON`, or `OFF`
- **SCPI Compliant:** ✅ Yes

---

### Implementation B: `src/drivers/pump_laser_driver.py` (PumpLaserDriver class)
**Author/Source:** Main application driver
**SCPI Compliance:** Moderate (simplified commands)

#### Set Current
```python
def set_current(self, current_ma: float) -> bool:
    current_a = current_ma / 1000.0
    self.instrument.write(f":SOURCE:CURRENT {current_a}")
```
- **Command:** `:SOURCE:CURRENT`
- **Units:** Amperes (A)
- **SCPI Compliant:** ⚠️ Partial (non-standard abbreviation)

#### Get Current
```python
def get_current(self) -> float:
    current_a = float(self.instrument.query(":SOURCE:CURRENT?"))
    return current_a * 1000.0
```
- **Command:** `:SOURCE:CURRENT?`
- **Returns:** Setpoint only (not actual measured)
- **SCPI Compliant:** ⚠️ Partial
- **Issue:** Does NOT distinguish between setpoint and actual current

#### Output Control
```python
def set_output(self, enable: bool) -> bool:
    state = "ON" if enable else "OFF"
    self.instrument.write(f":OUTPUT {state}")

def get_output_state(self) -> bool:
    state = self.instrument.query(":OUTPUT?").strip()
    return state == "1" or state.upper() == "ON"
```
- **Set Command:** `:OUTPUT {ON|OFF}`
- **Query Command:** `:OUTPUT?`
- **SCPI Compliant:** ⚠️ Partial

---

## Critical Differences

### 1. Command Syntax
| Aspect | Implementation A | Implementation B |
|--------|------------------|------------------|
| Current Set | `SOUR:CURR:LEV:IMM:AMPL` | `:SOURCE:CURRENT` |
| Current Get | `SOUR:CURR:LEV:IMM:AMPL?` | `:SOURCE:CURRENT?` |
| Leading Colon | No | Yes |
| Abbreviation | Standard SCPI | Non-standard |
| SCPI Hierarchy | Full | Simplified |

### 2. Current Measurement Capability
| Implementation | Setpoint | Actual Measured |
|----------------|----------|-----------------|
| A (pump_laser.py) | ✅ `SOUR:CURR:LEV:IMM:AMPL?` | ✅ `SENS3:CURR:DATA?` |
| B (pump_laser_driver.py) | ✅ `:SOURCE:CURRENT?` | ❌ Not available |

**Critical Issue:** Implementation B cannot read actual measured current, only the setpoint!

### 3. Units
**Both implementations use the same units:**
- SCPI commands: **Amperes (A)**
- Python API: **Milliamperes (mA)**
- Conversion: `1 mA = 0.001 A`

---

## Recommended Implementation

### ✅ Use Implementation A Commands (pump_laser.py style)

**Reasons:**
1. **SCPI Standard Compliance** - Uses proper SCPI command hierarchy
2. **Actual Current Reading** - Can read both setpoint AND actual measured current
3. **Better Diagnostics** - Distinguishes between what you set and what's actually flowing
4. **Device Compatibility** - More likely to work across different firmware versions

### Recommended Command Set

```python
class PumpLaserDriverFixed:
    """Fixed pump laser driver using proper SCPI commands"""

    def set_current(self, current_ma: float) -> bool:
        """Set laser current in mA"""
        if not self.is_connected:
            return False

        # Convert mA to A
        current_a = current_ma / 1000.0

        # Use standard SCPI command
        self.instrument.write(f"SOUR:CURR:LEV:IMM:AMPL {current_a:.6f}")
        time.sleep(0.1)  # Allow settling

        return True

    def get_current_setpoint(self) -> float:
        """Get current setpoint in mA"""
        if not self.is_connected:
            return 0.0

        # Query setpoint
        current_a = float(self.instrument.query("SOUR:CURR:LEV:IMM:AMPL?"))
        return current_a * 1000.0  # Convert A to mA

    def get_current_actual(self) -> float:
        """Get actual measured current in mA"""
        if not self.is_connected:
            return 0.0

        # Query actual measurement
        current_a = float(self.instrument.query("SENS3:CURR:DATA?"))
        return current_a * 1000.0  # Convert A to mA

    def set_output(self, enable: bool) -> bool:
        """Enable or disable laser output"""
        if not self.is_connected:
            return False

        state = "ON" if enable else "OFF"
        self.instrument.write(f"OUTP:STAT {state}")
        time.sleep(0.2)  # Allow relay to switch

        return True

    def get_output_state(self) -> bool:
        """Get output enable state"""
        if not self.is_connected:
            return False

        response = self.instrument.query("OUTP:STAT?").strip()
        return response == "1" or response.upper() == "ON"
```

---

## Additional Commands from Implementation A

### Current Limit (Safety)
```python
def set_current_limit(self, limit_ma: float):
    """Set maximum current limit"""
    limit_a = limit_ma / 1000.0
    self.instrument.write(f"SOUR:CURR:LIM:AMPL {limit_a:.6f}")

def get_current_limit(self) -> float:
    """Get current limit"""
    limit_a = float(self.instrument.query("SOUR:CURR:LIM:AMPL?"))
    return limit_a * 1000.0
```

### Operating Mode
```python
def set_operating_mode(self, mode: str):
    """Set mode: 'CURRENT' or 'POWER'"""
    mode_cmd = 'CURR' if mode.upper() in ['CURRENT', 'CURR'] else 'POW'
    self.instrument.write(f"SOUR:FUNC:MODE {mode_cmd}")

def get_operating_mode(self) -> str:
    """Get operating mode"""
    return self.instrument.query("SOUR:FUNC:MODE?").strip()
```

### Temperature Control
```python
def get_temperature(self) -> float:
    """Get TEC temperature in Celsius"""
    return float(self.instrument.query("SENS2:TEMP:DATA?"))

def set_temperature_setpoint(self, temp_c: float):
    """Set TEC temperature setpoint"""
    self.instrument.write(f"SOUR2:TEMP:SPO {temp_c:.2f}")

def get_temperature_setpoint(self) -> float:
    """Get TEC setpoint"""
    return float(self.instrument.query("SOUR2:TEMP:SPO?"))

def set_tec_output(self, enabled: bool):
    """Enable/disable TEC"""
    state = "ON" if enabled else "OFF"
    self.instrument.write(f"OUTP2:STAT {state}")
```

### Voltage Measurement
```python
def get_ld_voltage(self) -> float:
    """Get laser diode voltage in V"""
    return float(self.instrument.query("SENS4:VOLT:DATA?"))
```

---

## Complete SCPI Command Reference

### Current Commands
| Function | Command | Unit | Notes |
|----------|---------|------|-------|
| Set current | `SOUR:CURR:LEV:IMM:AMPL {value}` | A | Setpoint |
| Get setpoint | `SOUR:CURR:LEV:IMM:AMPL?` | A | Returns setpoint |
| Get actual | `SENS3:CURR:DATA?` | A | Returns measured |
| Set limit | `SOUR:CURR:LIM:AMPL {value}` | A | Safety limit |
| Get limit | `SOUR:CURR:LIM:AMPL?` | A | Current limit |

### Output Commands
| Function | Command | Response |
|----------|---------|----------|
| Set LD output | `OUTP:STAT {ON\|OFF}` | - |
| Get LD output | `OUTP:STAT?` | 0/1/ON/OFF |
| Set TEC output | `OUTP2:STAT {ON\|OFF}` | - |
| Get TEC output | `OUTP2:STAT?` | 0/1/ON/OFF |

### Mode Commands
| Function | Command | Values |
|----------|---------|--------|
| Set mode | `SOUR:FUNC:MODE {CURR\|POW}` | CURR/POW |
| Get mode | `SOUR:FUNC:MODE?` | CURR/POW |

### Temperature Commands
| Function | Command | Unit |
|----------|---------|------|
| Get temp | `SENS2:TEMP:DATA?` | °C |
| Set setpoint | `SOUR2:TEMP:SPO {value}` | °C |
| Get setpoint | `SOUR2:TEMP:SPO?` | °C |

### Measurement Commands
| Function | Command | Unit |
|----------|---------|------|
| Get voltage | `SENS4:VOLT:DATA?` | V |
| Get current | `SENS3:CURR:DATA?` | A |
| Get temp | `SENS2:TEMP:DATA?` | °C |

### System Commands
| Function | Command | Response |
|----------|---------|----------|
| Identity | `*IDN?` | String |
| Clear status | `*CLS` | - |
| Get error | `SYST:ERR?` | Error string |
| Reset | `*RST` | - |

---

## Validation Checklist

### ✅ Current Control
- [x] Set current uses Amperes not mA
- [x] Get setpoint available
- [x] Get actual current available (Implementation A only)
- [x] Unit conversion mA ↔ A implemented correctly
- [x] Safety limit can be set

### ⚠️ Implementation Issues
- [ ] Implementation B lacks actual current reading
- [ ] Implementation B uses non-standard command abbreviations
- [ ] Commands may timeout if device busy

### ✅ Safety Features
- [x] Output can be disabled
- [x] Current limit can be set
- [x] TEC can be controlled
- [x] Temperature can be monitored

---

## Testing Recommendations

### 1. Command Verification Test
Test each command individually to verify it works on your hardware:

```python
# Test 1: Set current
instrument.write("SOUR:CURR:LEV:IMM:AMPL 0.010")  # 10 mA
time.sleep(0.1)

# Test 2: Read setpoint
setpoint = float(instrument.query("SOUR:CURR:LEV:IMM:AMPL?"))
print(f"Setpoint: {setpoint * 1000.0} mA")

# Test 3: Read actual
actual = float(instrument.query("SENS3:CURR:DATA?"))
print(f"Actual: {actual * 1000.0} mA")
```

### 2. Set/Read Verification
For each test current value, verify setpoint matches:

```python
test_currents = [10, 20, 30, 40, 50]  # mA
for target_ma in test_currents:
    # Set
    instrument.write(f"SOUR:CURR:LEV:IMM:AMPL {target_ma/1000.0:.6f}")
    time.sleep(0.2)

    # Read back
    setpoint_a = float(instrument.query("SOUR:CURR:LEV:IMM:AMPL?"))
    actual_a = float(instrument.query("SENS3:CURR:DATA?"))

    # Verify
    assert abs(setpoint_a * 1000.0 - target_ma) < 0.1, "Setpoint mismatch"
    assert abs(actual_a * 1000.0 - target_ma) < 1.0, "Actual mismatch"
```

### 3. Output Control Test
```python
# Turn off
instrument.write("OUTP:STAT OFF")
time.sleep(0.2)
state = instrument.query("OUTP:STAT?")
assert state.strip() in ["0", "OFF"], "Output not disabled"

# Turn on
instrument.write("OUTP:STAT ON")
time.sleep(0.2)
state = instrument.query("OUTP:STAT?")
assert state.strip() in ["1", "ON"], "Output not enabled"
```

---

## Conclusions

1. **Use Implementation A commands** (`pump_laser.py`) for proper SCPI compliance and full functionality

2. **Implementation B requires updates** to:
   - Use standard SCPI commands
   - Add actual current reading capability
   - Improve error handling

3. **Critical missing feature in Implementation B:**
   - Cannot read actual measured current
   - Only reads setpoint, not real-time measurement

4. **Unit conversion is correct** in both implementations:
   - Python API uses mA
   - SCPI uses A
   - Conversion factor: 1000

5. **Safety features available:**
   - Current limiting
   - Output control
   - TEC control
   - Temperature monitoring

---

## Recommended Actions

### Immediate
1. ✅ Update `src/drivers/pump_laser_driver.py` to use standard SCPI commands
2. ✅ Add `get_current_actual()` method for real-time measurement
3. ✅ Change `get_current()` to `get_current_setpoint()` for clarity

### Testing
1. ⚠️ Run `quick_scpi_test.py` to verify commands work on hardware
2. ⚠️ Run `comprehensive_pump_test.py` for full validation
3. ⚠️ Update unit tests to use correct SCPI commands

### Documentation
1. ✅ This report documents correct commands
2. ✅ `CLD1015_SCPI_ANALYSIS.md` provides detailed analysis
3. ✅ Code comments should reference SCPI standard

---

## References

1. **Thorlabs CLD101 Series Operation Manual**
   - Available: www.thorlabs.com (Software tab)
   - Contains SCPI command reference

2. **SCPI Standard (IEEE 488.2)**
   - Defines command hierarchy
   - SOURce, SENSe, OUTPut subsystems

3. **Code Files Analyzed:**
   - `pumplaser/pump_laser.py` - Full SCPI implementation
   - `src/drivers/pump_laser_driver.py` - Simplified implementation
   - `src/config/instrument_addresses.py` - Device addresses

4. **GitHub Repository:**
   - https://github.com/Thorlabs/Current_And_Temperature_Controller_Examples
   - Contains example code for CLD1015
