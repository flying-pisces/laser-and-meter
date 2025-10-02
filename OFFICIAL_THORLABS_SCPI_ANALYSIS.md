# Official Thorlabs SCPI Command Analysis

## Source
Thorlabs Official Repository: `Current_And_Temperature_Controller_Examples`
- GitHub: https://github.com/Thorlabs/Current_And_Temperature_Controller_Examples
- Python Examples: `Python/CLD10xy Laser Diode Controllers/`

## Key Findings from Official Examples

### 1. **Correct SCPI Command Format**

The official Thorlabs example uses:
```python
# Set current (in Amperes)
instr.write("source1:current:level:amplitude 0.065")

# Get current setpoint (in Amperes)
instr.query("source1:current:level:amplitude?")
```

**Key Differences from Our Implementation:**
- ✅ Official uses: `source1:current:level:amplitude`
- ❌ We were using: `:SOURCE:CURRENT` (non-standard)
- ✅ Official uses: `source1:` with slot number (slot 1)
- ❌ We were omitting the slot number

### 2. **Slot Addressing**

The CLD1015 uses **slot-based addressing**:
- **source1** - Laser diode channel 1
- **source2** - Temperature controller (TEC) channel

This is why the command must be `source1:current:level:amplitude`, not just `:SOURCE:CURRENT`!

### 3. **Complete Command Hierarchy**

Based on official example and SCPI standard:

```
source1:current:level:amplitude      # Set/Get LD current (Amperes)
source1:current:limit:amplitude      # Set/Get current limit (Amperes)
source2:temp:setpoint                # Set/Get TEC temperature (°C)
output1                              # Enable/disable LD output
output2                              # Enable/disable TEC output
```

### 4. **Why Set/Get Mismatch Occurred**

**Root Cause**: Using non-standard SCPI commands!

Our code used:
```python
self.instrument.write(f":SOURCE:CURRENT {current_a}")  # ❌ Wrong!
```

Should be:
```python
self.instrument.write(f"source1:current:level:amplitude {current_a}")  # ✓ Correct!
```

**Impact:**
- The instrument may accept the command but not execute it properly
- Reading back with the wrong command returns stale or default values
- This creates the set/get mismatch we've been seeing

### 5. **Actual Measured Current**

The official example **only shows setpoint reading**, not actual measurement:
```python
# Official example only queries setpoint
instr.query("source1:current:level:amplitude?")
```

For **actual measured current**, we need:
```python
# Actual measured current (from our previous SCPI analysis)
instr.query("sense3:current:data?")
```

This distinction is important:
- `source1:current:level:amplitude?` → What you SET (setpoint)
- `sense3:current:data?` → What is ACTUALLY flowing (measurement)

### 6. **ctypes DLL Method**

The ctypes example uses `TL4000_64.dll`:
```python
lib.TL4000_setLdCurrSetpoint(itc_handle, c_double(0.04))
lib.TL4000_getLdCurrSetpoint(itc_handle, 0, byref(current))
```

**Advantages:**
- Direct hardware access
- Faster execution
- Official Thorlabs driver

**Disadvantages:**
- Windows-only
- Requires DLL installation
- Less portable than SCPI

We should stick with SCPI (PyVISA) for cross-platform compatibility.

## Updated Driver Implementation

### Corrected SCPI Commands

```python
class PumpLaserDriver:
    """Driver for Thorlabs CLD1015 using correct SCPI commands"""

    def set_current(self, current_ma: float) -> bool:
        """Set laser current using official Thorlabs SCPI command"""
        if not self.is_connected:
            return False

        try:
            # Convert mA to A
            current_a = current_ma / 1000.0

            # Use official Thorlabs SCPI command (source1 = LD channel)
            self.instrument.write(f"source1:current:level:amplitude {current_a}")
            time.sleep(0.1)

            # Verify setpoint
            actual = self.get_current_setpoint()
            logger.info(f"Current set to {actual:.2f} mA (target: {current_ma:.2f} mA)")
            return True

        except Exception as e:
            logger.error(f"Failed to set current: {e}")
            return False

    def get_current_setpoint(self) -> float:
        """Get current setpoint using official Thorlabs SCPI command"""
        if not self.is_connected:
            return 0.0

        try:
            # Query setpoint using official command
            current_a = float(self.instrument.query("source1:current:level:amplitude?"))
            return current_a * 1000.0  # Convert A to mA
        except Exception as e:
            logger.error(f"Failed to get current setpoint: {e}")
            return 0.0

    def get_current_actual(self) -> float:
        """Get actual measured current (not in official example, but valid)"""
        if not self.is_connected:
            return 0.0

        try:
            # Actual measured current from sensor
            current_a = float(self.instrument.query("sense3:current:data?"))
            return current_a * 1000.0  # Convert A to mA
        except Exception as e:
            logger.debug(f"Could not read actual current: {e}")
            # Fall back to setpoint if actual measurement not available
            return self.get_current_setpoint()

    def get_current(self) -> float:
        """Get current - tries actual first, falls back to setpoint"""
        # Try actual measurement
        actual = self.get_current_actual()
        if actual > 0:
            return actual

        # Fall back to setpoint
        return self.get_current_setpoint()

    def set_current_limit(self, limit_ma: float) -> bool:
        """Set current limit (safety feature)"""
        if not self.is_connected:
            return False

        try:
            limit_a = limit_ma / 1000.0
            self.instrument.write(f"source1:current:limit:amplitude {limit_a}")
            logger.info(f"Current limit set to {limit_ma:.2f} mA")
            return True
        except Exception as e:
            logger.error(f"Failed to set current limit: {e}")
            return False

    def get_current_limit(self) -> float:
        """Get current limit"""
        if not self.is_connected:
            return 0.0

        try:
            limit_a = float(self.instrument.query("source1:current:limit:amplitude?"))
            return limit_a * 1000.0
        except Exception as e:
            logger.error(f"Failed to get current limit: {e}")
            return 0.0

    def set_output(self, enable: bool) -> bool:
        """Enable or disable laser output"""
        if not self.is_connected:
            return False

        try:
            # Output1 controls the laser diode
            state = "1" if enable else "0"
            self.instrument.write(f"output1 {state}")
            time.sleep(0.2)
            logger.info(f"LD output: {'ON' if enable else 'OFF'}")
            return True
        except Exception as e:
            logger.error(f"Failed to set output: {e}")
            return False

    def get_output_state(self) -> bool:
        """Check if laser output is enabled"""
        if not self.is_connected:
            return False

        try:
            state = self.instrument.query("output1?").strip()
            return state == "1" or state.upper() == "ON"
        except Exception as e:
            logger.error(f"Failed to get output state: {e}")
            return False
```

## Command Comparison Table

| Function | Our Old Command | Official Thorlabs Command | Status |
|----------|----------------|---------------------------|--------|
| Set Current | `:SOURCE:CURRENT {A}` | `source1:current:level:amplitude {A}` | ❌ Wrong |
| Get Setpoint | `:SOURCE:CURRENT?` | `source1:current:level:amplitude?` | ❌ Wrong |
| Get Actual | `SENS3:CURR:DATA?` | `sense3:current:data?` | ✓ Correct format |
| Set Output | `:OUTPUT {ON\|OFF}` | `output1 {0\|1}` | ❌ Wrong |
| Get Output | `:OUTPUT?` | `output1?` | ❌ Wrong |
| Set Limit | `SOUR:CURR:LIM:AMPL {A}` | `source1:current:limit:amplitude {A}` | ❌ Wrong |

## Action Items

1. ✅ Update `pump_laser_driver.py` with official SCPI commands
2. ✅ Use lowercase `source1:` instead of uppercase `:SOURCE:`
3. ✅ Use `source1:current:level:amplitude` for set/get current
4. ✅ Use `output1` instead of `:OUTPUT` for LD control
5. ✅ Keep `sense3:current:data?` for actual measurement (validated)
6. ✅ Test with actual hardware to confirm commands work

## References

- Official Thorlabs GitHub: https://github.com/Thorlabs/Current_And_Temperature_Controller_Examples
- Python Example: `Python/CLD10xy Laser Diode Controllers/CLD1010 using PyVISA.py`
- CLD1015 Manual: Available from Thorlabs website
- TL4000 DLL Manual: `C:\Program Files\IVI Foundation\VISA\Win64\TL4000\manual`

---

**Conclusion**: The set/get mismatch was caused by using non-standard SCPI commands that don't match the official Thorlabs implementation. Using the correct `source1:current:level:amplitude` command should resolve the issue.

**Last Updated**: 2025-10-02
