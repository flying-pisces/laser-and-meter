# SCPI Set/Get Mismatch Diagnostics & Solutions

## Common Root Causes for Set/Get Mismatches

### 1. **Current Limiting / Compliance**
- **Problem**: Laser diode driver hits current limit or compliance voltage
- **Symptom**: Actual current is lower than setpoint
- **Solution**:
  - Check current limit setting: `SOUR:CURR:LIM:AMPL?`
  - Verify compliance voltage is sufficient
  - Check laser diode forward voltage drop

### 2. **Remote/Local Mode Lockout**
- **Problem**: Instrument is in LOCAL mode or LOCAL LOCKOUT state
- **Symptom**: SCPI commands accepted but not executed
- **GPIB Commands**:
  - `LLO` (Local Lockout) - Disables front panel, remote control only
  - `GTL` (Go To Local) - Returns to local operation
  - `REN` line control - Remote Enable line state
- **Solution**:
  ```python
  # Force remote mode
  instrument.write("SYST:COMM:RLST REM")  # Remote state
  # Or use GPIB REN line assertion
  ```

### 3. **Display Resolution vs SCPI Resolution**
- **Problem**: Front panel display has lower resolution than SCPI
- **Thorlabs Specific**: Front panel limited by display resolution
- **Symptom**: Value appears correct on display but SCPI returns different value
- **Solution**: Use full SCPI resolution, ignore front panel display

### 4. **Setpoint vs Actual Measurement**
- **Problem**: Reading setpoint instead of actual measured value
- **Commands to distinguish**:
  - Setpoint: `SOUR:CURR:LEV:IMM:AMPL?` or `:SOURCE:CURRENT?`
  - Actual: `SENS3:CURR:DATA?` (actual measured current)
- **Solution**: Always read actual measured value for verification

### 5. **Output Enable State**
- **Problem**: Output is disabled
- **Symptom**: Setpoint changes but actual current is 0
- **Solution**:
  ```python
  # Check output state
  state = instrument.query(":OUTPUT?")
  # Enable if needed
  instrument.write(":OUTPUT ON")
  ```

### 6. **Stabilization Time**
- **Problem**: Reading value before it stabilizes
- **Symptom**: Get value doesn't match set immediately
- **Solution**: Add delay after set command (100-200ms minimum)

### 7. **Unit Mismatch**
- **Problem**: SCPI uses Amperes, but application expects mA
- **Solution**: Always convert units explicitly
  ```python
  current_a = current_ma / 1000.0  # mA to A
  current_ma = current_a * 1000.0  # A to mA
  ```

### 8. **Query Timing Issues**
- **Problem**: Previous command not finished before query
- **Symptom**: Stale data returned
- **Solution**: Use `*OPC?` (Operation Complete query)
  ```python
  instrument.write(":SOURCE:CURRENT 0.050")
  instrument.query("*OPC?")  # Wait for completion
  actual = instrument.query(":SOURCE:CURRENT?")
  ```

## Diagnostic Commands for Troubleshooting

### For Thorlabs CLD1015:
```python
# 1. Check remote/local state
state = instrument.query("SYST:COMM:RLST?")  # Should return "REM" or "LOC"

# 2. Force remote mode
instrument.write("SYST:COMM:RLST REM")

# 3. Check output state
output = instrument.query(":OUTPUT?")

# 4. Check current limit
limit = instrument.query("SOUR:CURR:LIM:AMPL?")

# 5. Read setpoint
setpoint = instrument.query(":SOURCE:CURRENT?")

# 6. Read actual measured current
actual = instrument.query("SENS3:CURR:DATA?")

# 7. Check for errors
errors = instrument.query("SYST:ERR?")
```

### For HP/Agilent 8164A:
```python
# 1. Check remote/local state
state = instrument.query("SYST:COMM:RLST?")

# 2. Force remote mode
instrument.write("SYST:COMM:RLST REM")

# 3. Check output state
output = instrument.query(f":OUTPUT{slot}?")

# 4. Read power setpoint
setpoint = instrument.query(f":SOURCE{slot}:POWER?")

# 5. Check for errors
errors = instrument.query("SYST:ERR?")
```

## Implementation in Python Driver

### Enhanced Set/Get with Diagnostics
```python
def set_current_with_verify(self, current_ma: float, tolerance_ma: float = 0.5) -> bool:
    """Set current and verify it was applied correctly"""

    # 1. Force remote mode
    try:
        self.instrument.write("SYST:COMM:RLST REM")
    except:
        pass  # Not all instruments support this

    # 2. Check output is enabled
    output_state = self.instrument.query(":OUTPUT?").strip()
    if output_state not in ["1", "ON"]:
        logger.warning("Output is disabled, enabling...")
        self.instrument.write(":OUTPUT ON")
        time.sleep(0.2)

    # 3. Set current
    current_a = current_ma / 1000.0
    self.instrument.write(f":SOURCE:CURRENT {current_a}")

    # 4. Wait for operation complete
    self.instrument.query("*OPC?")
    time.sleep(0.2)  # Additional stabilization

    # 5. Read back actual measured current
    try:
        actual_a = float(self.instrument.query("SENS3:CURR:DATA?"))
        actual_ma = actual_a * 1000.0
    except:
        # Fall back to setpoint if actual measurement not available
        actual_a = float(self.instrument.query(":SOURCE:CURRENT?"))
        actual_ma = actual_a * 1000.0
        logger.warning("Using setpoint instead of actual measurement")

    # 6. Verify within tolerance
    diff = abs(actual_ma - current_ma)
    if diff > tolerance_ma:
        logger.error(f"Set/Get mismatch: Set={current_ma:.2f}mA, Got={actual_ma:.2f}mA, Diff={diff:.2f}mA")

        # 7. Check for error messages
        error = self.instrument.query("SYST:ERR?").strip()
        if not error.startswith("0,"):
            logger.error(f"Instrument error: {error}")

        return False

    logger.info(f"Current set successfully: {actual_ma:.2f}mA (target: {current_ma:.2f}mA)")
    return True
```

## Quick Fixes to Try

### Fix 1: Force Remote Mode at Connection
```python
def connect(self):
    # ... existing connection code ...

    # Force remote mode immediately after connection
    try:
        self.instrument.write("SYST:COMM:RLST REM")
        logger.info("Forced remote mode")
    except:
        logger.warning("Could not set remote mode (command may not be supported)")

    return True
```

### Fix 2: Always Use Actual Measurement
```python
def get_current(self) -> float:
    """Get actual measured current (not setpoint)"""
    if not self.is_connected:
        return 0.0

    # Try actual measurement first
    try:
        current_a = float(self.instrument.query("SENS3:CURR:DATA?"))
        return current_a * 1000.0
    except:
        pass

    # Fallback to setpoint
    try:
        current_a = float(self.instrument.query(":SOURCE:CURRENT?"))
        return current_a * 1000.0
    except Exception as e:
        logger.error(f"Failed to get current: {e}")
        return 0.0
```

### Fix 3: Check Current Limit
```python
def check_current_limit(self) -> float:
    """Check if current limit is restricting output"""
    try:
        limit_a = float(self.instrument.query("SOUR:CURR:LIM:AMPL?"))
        limit_ma = limit_a * 1000.0
        logger.info(f"Current limit: {limit_ma:.2f} mA")
        return limit_ma
    except Exception as e:
        logger.error(f"Failed to read current limit: {e}")
        return 0.0

def set_current_limit(self, limit_ma: float) -> bool:
    """Set current limit (safety feature)"""
    try:
        limit_a = limit_ma / 1000.0
        self.instrument.write(f"SOUR:CURR:LIM:AMPL {limit_a}")
        logger.info(f"Current limit set to {limit_ma:.2f} mA")
        return True
    except Exception as e:
        logger.error(f"Failed to set current limit: {e}")
        return False
```

## Testing Procedure

1. **Test Remote Mode**:
   ```python
   # Check if instrument responds to remote commands
   state = driver.instrument.query("SYST:COMM:RLST?")
   print(f"Remote/Local state: {state}")
   ```

2. **Test Current Limit**:
   ```python
   limit = driver.check_current_limit()
   print(f"Current limit: {limit} mA")
   ```

3. **Test Set/Get with Stabilization**:
   ```python
   driver.set_current(50.0)
   time.sleep(0.3)  # Wait for stabilization
   setpoint = driver.get_current_setpoint()
   actual = driver.get_current_actual()
   print(f"Set: 50.0 mA, Setpoint: {setpoint:.2f} mA, Actual: {actual:.2f} mA")
   ```

4. **Check for Errors**:
   ```python
   error = driver.instrument.query("SYST:ERR?")
   print(f"Instrument error: {error}")
   ```

## References

- SCPI Standard Commands for Programmable Instruments
- Thorlabs CLD1015 SCPI Programming Manual
- Agilent 8164A/B Programming Guide
- IEEE 488.2 GPIB Standard
- Laser Diode Driver Current Compliance and Limiting

---

**Last Updated**: 2025-10-01
