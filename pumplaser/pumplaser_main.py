#!/usr/bin/env python3
"""
Pump Laser Set/Get Current Test
Tests three levels of current and analyzes delta
"""

import sys
import os
import time

# Add parent directory to path
parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, parent_dir)

from src.drivers.pump_laser_driver import PumpLaserDriver
from src.config.instrument_addresses import PUMP_LASER_1_ADDRESS, PUMP_LASER_2_ADDRESS


def test_pump_laser_set_get(driver: PumpLaserDriver, name: str, test_currents: list):
    """Test set/get current at multiple levels"""

    print(f"\n{'='*70}")
    print(f"  Testing {name}")
    print(f"{'='*70}")

    if not driver.is_connected:
        print(f"[ERROR] {name} not connected!")
        return

    # Get device info
    identity = driver.get_identity()
    print(f"\nDevice: {identity}")

    # Check current limit
    try:
        limit = driver.instrument.query("source1:current:limit:amplitude?").strip()
        limit_ma = float(limit) * 1000.0
        print(f"Current Limit: {limit_ma:.2f} mA")
    except Exception as e:
        print(f"Current Limit: [Unable to read] {e}")

    # Check output state
    output_on = driver.get_output_state()
    print(f"Output State: {'ON' if output_on else 'OFF'}")

    if not output_on:
        print(f"\n[WARNING] Output is OFF! Actual current measurement will be 0.")
        print(f"[INFO] Enabling output...")
        driver.set_output(True)
        time.sleep(1.0)  # Wait for output to stabilize
        output_on = driver.get_output_state()
        print(f"Output State: {'ON' if output_on else 'OFF (failed to enable)'}")

    # Test each current level
    print(f"\n{'='*70}")
    print(f"  Set/Get Current Test - {len(test_currents)} Levels")
    print(f"{'='*70}")

    results = []

    for i, target_ma in enumerate(test_currents, 1):
        print(f"\n--- Level {i}/{len(test_currents)}: {target_ma:.1f} mA ---")

        # Set current
        print(f"Setting current to {target_ma:.1f} mA...")
        success = driver.set_current(target_ma)

        if not success:
            print(f"  [ERROR] Failed to set current!")
            continue

        # Wait for stabilization
        print(f"  Waiting for stabilization (0.5s)...")
        time.sleep(0.5)

        # Get current via all methods
        print(f"\nReading current via all methods:")

        # Method 1: get_current_setpoint (what was commanded)
        setpoint_ma = driver.get_current_setpoint()
        print(f"  1. Setpoint (commanded):      {setpoint_ma:.3f} mA")

        # Method 2: get_current_actual (measured from sensor)
        actual_ma = driver.get_current_actual()
        print(f"  2. Actual (measured):         {actual_ma:.3f} mA")

        # Method 3: get_current (smart method - tries actual first)
        smart_ma = driver.get_current()
        print(f"  3. Smart (actual or setpoint): {smart_ma:.3f} mA")

        # Calculate deltas
        delta_setpoint = setpoint_ma - target_ma
        delta_actual = actual_ma - target_ma
        delta_set_vs_actual = actual_ma - setpoint_ma

        print(f"\nDelta Analysis:")
        print(f"  Target:   {target_ma:.3f} mA")
        print(f"  Setpoint: {setpoint_ma:.3f} mA  (Delta {delta_setpoint:+.3f} mA)")
        print(f"  Actual:   {actual_ma:.3f} mA  (Delta {delta_actual:+.3f} mA)")
        print(f"  Set vs Actual: Delta {delta_set_vs_actual:+.3f} mA")

        # Analyze delta
        abs_delta = abs(delta_set_vs_actual)
        if abs_delta < 0.5:
            status = "[OK] EXCELLENT"
            color = "green"
        elif abs_delta < 1.0:
            status = "[OK] NORMAL"
            color = "green"
        elif abs_delta < 2.0:
            status = "[WARN] ACCEPTABLE"
            color = "yellow"
        elif abs_delta < 5.0:
            status = "[WARN] HIGH"
            color = "orange"
        else:
            status = "[ERROR] PROBLEM"
            color = "red"

        print(f"\nStatus: {status} (|Delta| = {abs_delta:.3f} mA)")

        # Store result
        results.append({
            'target': target_ma,
            'setpoint': setpoint_ma,
            'actual': actual_ma,
            'delta': delta_set_vs_actual,
            'abs_delta': abs_delta,
            'status': status
        })

    # Summary
    print(f"\n{'='*70}")
    print(f"  Summary for {name}")
    print(f"{'='*70}")

    print(f"\n{'Target':>10} {'Setpoint':>10} {'Actual':>10} {'Delta':>10} {'Status':>15}")
    print(f"{'-'*70}")

    for r in results:
        print(f"{r['target']:>10.1f} {r['setpoint']:>10.3f} {r['actual']:>10.3f} "
              f"{r['delta']:>+10.3f} {r['status']:>15}")

    # Overall assessment
    print(f"\n{'='*70}")
    print(f"  Overall Assessment")
    print(f"{'='*70}")

    avg_delta = sum(abs(r['delta']) for r in results) / len(results)
    max_delta = max(abs(r['delta']) for r in results)

    print(f"\nAverage |Delta|: {avg_delta:.3f} mA")
    print(f"Maximum |Delta|: {max_delta:.3f} mA")

    if max_delta < 1.0:
        print(f"\n[OK] RESULT: Working correctly! Deltas are within normal range.")
        print(f"  Small differences between setpoint and actual are expected due to:")
        print(f"  - Current sensor accuracy (±0.1-1%)")
        print(f"  - Driver regulation loop error")
        print(f"  - Temperature drift and measurement noise")
    elif max_delta < 2.0:
        print(f"\n[WARN] RESULT: Acceptable but monitor. Delta is slightly high.")
        print(f"  Recommendations:")
        print(f"  - Check current limit setting")
        print(f"  - Ensure adequate stabilization time")
        print(f"  - Verify cable connections")
    else:
        print(f"\n[ERROR] RESULT: Problem detected! Delta is too high.")
        print(f"  Possible causes:")
        print(f"  1. Output not enabled (check output1?)")
        print(f"  2. Current limit too low")
        print(f"  3. SCPI commands not working correctly")
        print(f"  4. Hardware issue")
        print(f"\nTroubleshooting steps:")
        print(f"  - Run: python test_scpi_commands_detailed.py")
        print(f"  - Check: src/drivers/pump_laser_driver.py uses correct commands")
        print(f"  - Verify: source1:current:level:amplitude (not :SOURCE:CURRENT)")

    # Check for errors
    print(f"\n{'='*70}")
    print(f"  SCPI Error Check")
    print(f"{'='*70}")

    try:
        for i in range(5):
            error = driver.instrument.query("SYST:ERR?").strip()
            if error.startswith("0,"):
                print(f"[OK] No SCPI errors")
                break
            else:
                print(f"[ERROR] {error}")
    except Exception as e:
        print(f"[ERROR] Could not check errors: {e}")

    return results


def main():
    print("="*70)
    print("  Pump Laser Set/Get Current Test")
    print("  Three Current Levels: Low, Medium, High")
    print("="*70)

    # Define three test levels
    test_currents = [20.0, 50.0, 100.0]  # mA

    print(f"\nTest Levels: {test_currents}")
    print(f"Note: Adjust levels based on your yellow line limits")
    print(f"  - Pump #1 limit: 50 mA (per SOW)")
    print(f"  - Pump #2 limit: 200 mA (per SOW)")

    # Test Pump Laser 1
    print(f"\n\n{'#'*70}")
    print(f"  PUMP LASER #1 TEST")
    print(f"{'#'*70}")

    pump1 = PumpLaserDriver(PUMP_LASER_1_ADDRESS, "Pump Laser #1")
    if pump1.connect():
        # Use safe levels for Pump #1 (limit = 50 mA)
        test_levels_pump1 = [10.0, 25.0, 45.0]
        results1 = test_pump_laser_set_get(pump1, "Pump Laser #1", test_levels_pump1)
        pump1.disconnect()
    else:
        print("[ERROR] Could not connect to Pump Laser #1")

    # Test Pump Laser 2
    print(f"\n\n{'#'*70}")
    print(f"  PUMP LASER #2 TEST")
    print(f"{'#'*70}")

    pump2 = PumpLaserDriver(PUMP_LASER_2_ADDRESS, "Pump Laser #2")
    if pump2.connect():
        # Use safe levels for Pump #2 (limit = 200 mA)
        test_levels_pump2 = [50.0, 100.0, 150.0]
        results2 = test_pump_laser_set_get(pump2, "Pump Laser #2", test_levels_pump2)
        pump2.disconnect()
    else:
        print("[ERROR] Could not connect to Pump Laser #2")

    print(f"\n\n{'='*70}")
    print(f"  TEST COMPLETE")
    print(f"{'='*70}")
    print(f"\nFor detailed SCPI command testing, run:")
    print(f"  python test_scpi_commands_detailed.py")
    print(f"\nFor diagnostic analysis, see:")
    print(f"  DEEP_ANALYSIS_SCPI_DELTA_ISSUE.md")


if __name__ == "__main__":
    main()
