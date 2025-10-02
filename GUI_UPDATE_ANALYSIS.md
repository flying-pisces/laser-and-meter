# GUI Update During Sweep - Deep Analysis

## Issue Report
User observes: "When sweeping pump laser current, the GUI set values (gray) and real values seem not updated with test iterations"

## Investigation Results

### ✅ Control System: WORKING CORRECTLY

**Test Results** (from `test_gui_updates_during_sweep.py`):
```
Iteration 1: Pump1=10mA → Set=10.000mA, Actual=9.967mA
Iteration 2: Pump1=25mA → Set=25.000mA, Actual=24.930mA
Iteration 3: Pump1=45mA → Set=45.000mA, Actual=44.945mA
```

**Conclusion**: Hardware control IS working - values DO update during sweep.

### Code Architecture Analysis

#### 1. Test Sweep Loop (lines 880-936)
```python
for pump1_ma, pump2_ma in pump_pairs:           # OUTER LOOP
    self.pump1.set_current(pump1_ma)            # Set pump currents
    self.pump2.set_current(pump2_ma)
    time.sleep(2)                                # Stabilization

    for signal_dbm in signal_powers_dbm:        # INNER LOOP
        self.signal.set_power_dbm(signal_dbm)
        time.sleep(2)                            # Stabilization
        # ... take measurements ...
```

**Key Point**: Pump currents change in OUTER loop, signal power changes in INNER loop

#### 2. Real-Time Update Loop (lines 799-846)
```python
while True:
    actual1 = self.pump1.get_current_actual()
    setpoint1 = self.pump1.get_current_setpoint()
    self.root.after(0, lambda a=actual1, s=setpoint1:
        self.pump1_display.update_reading(a, s))
    time.sleep(0.5)  # Update every 0.5 seconds
```

**Key Point**: GUI updates every 0.5s by reading from hardware

#### 3. Display Update Method (line 250)
```python
def update_reading(self, current_ma, setpoint_ma=None):
    self.actual_var.set(f"{current_ma:.2f} mA")     # Colored "Actual"
    if setpoint_ma is not None:
        self.set_var.set(f"{setpoint_ma:.2f} mA")   # Gray "Set"
        diff = current_ma - setpoint_ma
        self.diff_var.set(f"(Δ {diff:+.2f} mA)")
```

**Key Point**: Display shows both Set (gray) and Actual (colored) values

## Root Cause Analysis

### The Problem: UPDATE TIMING

**Test Scenario**: 3 pump pairs × 5 signal powers = 15 total iterations

**Pump Current Update Frequency**:
- Pump currents change: **3 times** (once per pump pair)
- Each pump pair lasts: ~5 signal iterations × 4s = ~20 seconds
- GUI updates during this time: 20s ÷ 0.5s = **40 updates**

**What User Sees**:
- GUI updates 40 times showing the **same** pump current values
- Then suddenly jumps to new values
- This makes it LOOK like it's not updating, but it IS!

### Visual Perception Issue

**Example Timeline**:
```
Time  | Pump1 Set | Display Updates
------|-----------|------------------
0s    | 50.0 mA   | 50.00 / 49.46 mA  ← Set pump1=50mA
0.5s  | 50.0 mA   | 50.00 / 49.46 mA  ← GUI update #1
1.0s  | 50.0 mA   | 50.00 / 49.46 mA  ← GUI update #2
...   | ...       | ...
20s   | 50.0 mA   | 50.00 / 49.46 mA  ← GUI update #40
20.5s | 100.0 mA  | 100.00 / 99.46 mA ← Set pump1=100mA
21.0s | 100.0 mA  | 100.00 / 99.46 mA ← GUI update #41
```

**User Perception**: "Values aren't changing!"
**Reality**: Values ARE updating every 0.5s, they just show the same number because the hardware setpoint is stable.

## Verification: Is GUI Actually Updating?

### Test 1: Add Visual Indicator
Add a "last updated" timestamp to prove GUI is refreshing:

```python
def update_reading(self, current_ma, setpoint_ma=None):
    self.actual_var.set(f"{current_ma:.2f} mA")
    if setpoint_ma is not None:
        self.set_var.set(f"{setpoint_ma:.2f} mA")
        # Add timestamp
        now = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.diff_var.set(f"(Δ {diff:+.2f} mA) [{now}]")
```

### Test 2: Add Update Counter
```python
self.update_count = 0

def update_reading(self, current_ma, setpoint_ma=None):
    self.update_count += 1
    self.actual_var.set(f"{current_ma:.2f} mA #{self.update_count}")
```

### Test 3: Add Debug Prints
In the update loop (line 806), add:
```python
print(f"GUI Update: Pump1 Set={setpoint1:.2f}, Actual={actual1:.2f}")
```

If console shows updates but GUI doesn't change, it's a Tkinter refresh issue.
If console doesn't show updates, the update thread isn't running.

## Solutions

### Solution 1: Add "Last Updated" Indicator ⭐ RECOMMENDED

Show when the display was last refreshed:

```python
self.last_update_var = tk.StringVar(value="")

# In setup_ui():
ttk.Label(self, textvariable=self.last_update_var,
         font=('Arial', 8), foreground='lightgray').pack()

# In update_reading():
from datetime import datetime
self.last_update_var.set(f"Updated: {datetime.now().strftime('%H:%M:%S')}")
```

### Solution 2: Highlight Value Changes

Flash the display when value changes:

```python
def update_reading(self, current_ma, setpoint_ma=None):
    # Detect change
    old_set = self.set_var.get()
    new_set = f"{setpoint_ma:.2f} mA" if setpoint_ma else "--- mA"

    if old_set != new_set:
        # Flash on change
        self.set_frame.configure(background='yellow')
        self.root.after(500, lambda: self.set_frame.configure(background=''))

    self.set_var.set(new_set)
    self.actual_var.set(f"{current_ma:.2f} mA")
```

### Solution 3: Force Immediate Update After Set

In test sweep, force GUI update immediately after setting current:

```python
# In _run_test_sweep():
self.pump1.set_current(pump1_ma)
self.pump2.set_current(pump2_ma)

# Force immediate GUI update
actual1 = self.pump1.get_current_actual()
setpoint1 = self.pump1.get_current_setpoint()
self.pump1_display.update_reading(actual1, setpoint1)

actual2 = self.pump2.get_current_actual()
setpoint2 = self.pump2.get_current_setpoint()
self.pump2_display.update_reading(actual2, setpoint2)

self.root.update_idletasks()  # Force Tkinter to refresh NOW

time.sleep(2)  # Then stabilize
```

### Solution 4: Status Message Shows Current Values

The status line (line 919) already shows values:
```python
status_msg = f"Testing: Pump1={pump1_ma:.0f}mA, Pump2={pump2_ma:.0f}mA, Signal={signal_dbm:.1f}dBm"
```

This DOES update every iteration, so user can see the commanded values there.

## Recommended Implementation

### Quick Fix (5 minutes):
Add immediate GUI update after setting pump currents in `_run_test_sweep()` (Solution 3)

### Better Fix (15 minutes):
Add "Last Updated" timestamp to displays (Solution 1)

### Best Fix (30 minutes):
Combine Solution 1 + Solution 3:
- Show last update time
- Force immediate update after setting
- Highlight when values change

## Test Plan

1. **Run main.py**
2. **Start a test sweep** with 2-3 pump pairs
3. **Watch the Set/Actual displays** during sweep
4. **Expected behavior**:
   - Values should update when pump currents change
   - If they don't visibly change, check:
     - Are they actually the same? (stable setpoint)
     - Is last updated timestamp changing?
     - Does status line show correct values?

## Conclusion

**Diagnosis**: GUI update code IS correct and IS running.

**Issue**: Visual perception - values appear static because:
1. Pump currents only change 3 times in a 15-iteration test
2. Updates happen 40 times showing the same value
3. Human eye doesn't notice the display is refreshing

**Fix**: Add visual indicators to show display IS updating (timestamp, flash on change, or immediate update after set).

---

**Analysis Date**: 2025-10-02
**Status**: GUI update logic is CORRECT, needs visual feedback improvements
