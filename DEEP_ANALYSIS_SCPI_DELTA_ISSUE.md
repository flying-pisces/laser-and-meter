# Deep Analysis: Why Pump Laser Set/Get Still Shows Delta

## Your Observation
After updating to official Thorlabs SCPI commands (`source1:current:level:amplitude`), the GUI **still shows a delta** between Set and Actual values.

## Potential Root Causes (Deep Thinking)

### 1. **Setpoint vs Actual Measurement - This is NORMAL**

**Key Insight**: A small delta between setpoint and actual is **expected and normal** in laser diode drivers!

**Why?**
- **Setpoint** = What you commanded (`source1:current:level:amplitude?`)
- **Actual** = What the current sensor measures (`sense3:current:data?`)
- **Physical Reality**: There's always a small difference due to:
  - Current sensor accuracy (±0.1-1% typical)
  - Driver regulation loop error
  - Temperature drift
  - Cable resistance
  - Measurement noise

**Acceptable Delta**: ±0.1 to ±1.0 mA is normal for laser diode drivers

**Example**:
```
Set: 50.00 mA (commanded)
Actual: 50.12 mA (measured)
Delta: +0.12 mA ✓ NORMAL
```

If delta > 2 mA, then there's a problem. If delta < 1 mA, it's working correctly!

### 2. **Output Must Be ON for Actual Measurement**

**Critical Issue**: `sense3:current:data?` only returns valid data when OUTPUT is ON!

**Test**:
```python
# Check if output is enabled
state = instr.query("output1?").strip()
if state != "1":
    print("WARNING: Output is OFF - actual current will be 0!")
```

**Symptoms**:
- Set: 50.00 mA
- Actual: 0.00 mA
- Delta: -50.00 mA ← This means output is OFF!

**Solution**: Ensure output is enabled:
```python
instr.write("output1 1")  # Enable LD output
time.sleep(0.5)  # Wait for stabilization
```

### 3. **Command Timing / Synchronization**

**Problem**: Reading back immediately after setting doesn't give hardware time to stabilize

**Current Code**:
```python
instr.write(f"source1:current:level:amplitude {current_a}")
time.sleep(0.1)  # Only 100ms!
actual = get_current()  # May not be stable yet
```

**Solution**: Use `*OPC?` (Operation Complete) query:
```python
instr.write(f"source1:current:level:amplitude {current_a}")
instr.query("*OPC?")  # Blocks until complete
time.sleep(0.2)  # Additional settling time
actual = get_current()
```

**Recommended Delays**:
- After setting current: 200-300 ms
- After enabling output: 500-1000 ms
- After changing from high to low current: 1000 ms

### 4. **Current Limiting**

**Problem**: Hardware current limit is lower than setpoint

**Check**:
```python
limit = instr.query("source1:current:limit:amplitude?")
print(f"Current limit: {float(limit) * 1000:.1f} mA")
```

**Symptom**:
- Set: 100.00 mA
- Actual: 50.00 mA
- Limit: 50.00 mA ← This is the problem!

**Solution**: Set limit higher than setpoint:
```python
instr.write(f"source1:current:limit:amplitude {limit_a}")
```

### 5. **SCPI Command Not Actually Working**

**Hypothesis**: Commands accepted but not executed (backward compatibility mode?)

**Test**: Run `test_scpi_commands_detailed.py` to verify:
- Which commands are accepted
- Which commands actually change hardware
- What error messages appear

**Commands to test**:
```python
# Test if OLD command still works
instr.write(":SOURCE:CURRENT 0.020")
old_result = instr.query(":SOURCE:CURRENT?")

# Test if NEW command works
instr.write("source1:current:level:amplitude 0.020")
new_result = instr.query("source1:current:level:amplitude?")

# Compare
print(f"Old: {old_result}, New: {new_result}")
```

### 6. **Case Sensitivity Issue**

**Potential Issue**: Some instruments are case-sensitive

**Test**:
```python
commands = [
    "source1:current:level:amplitude?",  # lowercase
    "SOURCE1:CURRENT:LEVEL:AMPLITUDE?",  # uppercase
    "Source1:Current:Level:Amplitude?",  # mixed
]

for cmd in commands:
    try:
        result = instr.query(cmd)
        print(f"{cmd}: {result} [OK]")
    except Exception as e:
        print(f"{cmd}: [FAIL] {e}")
```

### 7. **Firmware Version Differences**

**Issue**: Different CLD1015 firmware versions support different commands

**Check**:
```python
idn = instr.query("*IDN?")
print(f"Device: {idn}")
# Look for firmware version in output
```

**Possible Scenarios**:
- Older firmware: Only supports `:SOURCE:CURRENT`
- Newer firmware: Supports both old and new commands
- Latest firmware: Official `source1:current:level:amplitude`

### 8. **Reading Cached vs Live Values**

**Problem**: Query returns cached value, not fresh measurement

**Test**:
```python
# Set current
instr.write("source1:current:level:amplitude 0.020")
time.sleep(1.0)

# Read multiple times
for i in range(5):
    result = instr.query("source1:current:level:amplitude?")
    print(f"Read {i+1}: {result}")
    time.sleep(0.1)
```

If all reads are identical to many decimal places, it may be a cached value.

**Solution**: Force fresh measurement:
```python
instr.write("*TRG")  # Trigger new measurement
result = instr.query("source1:current:level:amplitude?")
```

## Diagnostic Plan

### Step 1: Run Detailed Test Script
```bash
python test_scpi_commands_detailed.py
```

This will reveal:
- ✓ Which commands work
- ✓ Whether set commands actually change values
- ✓ If old vs new commands differ
- ✓ Any SCPI errors

### Step 2: Check Output Enable State
```python
state = driver.get_output_state()
print(f"Output enabled: {state}")

if not state:
    driver.set_output(True)
    time.sleep(0.5)
```

### Step 3: Verify Delta Magnitude
```python
setpoint = driver.get_current_setpoint()
actual = driver.get_current_actual()
delta = abs(actual - setpoint)

if delta < 1.0:
    print(f"✓ Delta {delta:.2f} mA is NORMAL")
elif delta < 5.0:
    print(f"⚠ Delta {delta:.2f} mA is acceptable but high")
else:
    print(f"✗ Delta {delta:.2f} mA indicates a problem")
```

### Step 4: Check Current Limit
```python
# Add to pump_laser_driver.py
def get_current_limit(self) -> float:
    """Get current limit in mA"""
    if not self.is_connected:
        return 0.0
    try:
        limit_a = float(self.instrument.query("source1:current:limit:amplitude?"))
        return limit_a * 1000.0
    except Exception as e:
        logger.error(f"Failed to get current limit: {e}")
        return 0.0
```

### Step 5: Increase Settling Time
```python
# In set_current()
self.instrument.write(f"source1:current:level:amplitude {current_a}")
self.instrument.query("*OPC?")  # Wait for complete
time.sleep(0.3)  # Increase from 0.1s to 0.3s
```

## Expected Behavior vs Problem

### ✓ Normal (Working Correctly)
```
Set:    50.00 mA
Actual: 50.12 mA
Delta:  +0.12 mA ✓
```

### ⚠ Marginal (May Need Tuning)
```
Set:    50.00 mA
Actual: 50.85 mA
Delta:  +0.85 mA ⚠
```

### ✗ Problem (Needs Investigation)
```
Set:    50.00 mA
Actual: 45.23 mA
Delta:  -4.77 mA ✗
```

### ✗ Critical Problem (Output Off or Wrong Command)
```
Set:    50.00 mA
Actual:  0.00 mA
Delta: -50.00 mA ✗✗
```

## GUI Progress Bar Enhancement

The progress bar has been updated to show:
```
Progress: 3/15  (20.0%)
█████████████████░░░░░░░░░░░░░░░░░░░░░
Testing: Pump1=50mA, Pump2=200mA, Signal=5.0dBm
```

**Features**:
- **Bold blue iteration count**: "3/15"
- **Gray percentage**: "20.0%"
- **Visual progress bar**
- **Clear status line**

## Next Actions

1. **Run test script**: `python test_scpi_commands_detailed.py`
2. **Check output state**: Verify LD output is ON
3. **Measure delta magnitude**: Is it < 1 mA? Then it's normal!
4. **Check current limit**: Ensure limit > setpoint
5. **Review firmware**: Check `*IDN?` for firmware version

## Conclusion

**Most Likely Cause**: The delta you're seeing is **normal behavior**!

Laser diode drivers always have a small difference between commanded and measured current due to:
- Sensor accuracy
- Regulation loop error
- Physical measurement limitations

**Acceptable**: Delta < 1 mA
**Investigate**: Delta > 2 mA
**Problem**: Delta > 5 mA or actual = 0

Run the test script to confirm the commands are working, then check if the delta is within acceptable limits.

---

**Created**: 2025-10-02
**Purpose**: Deep analysis of Set/Get delta issue after SCPI command update
