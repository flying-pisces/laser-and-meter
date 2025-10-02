#!/usr/bin/env python3
"""
EMERGENCY DIAGNOSTIC - Why is actual current 0.00 mA?
"""

import sys
import os
import time

sys.path.insert(0, os.path.abspath('.'))

from src.drivers.pump_laser_driver import PumpLaserDriver
from src.config.instrument_addresses import PUMP_LASER_1_ADDRESS, PUMP_LASER_2_ADDRESS

def emergency_check(driver, name):
    print(f"\n{'='*70}")
    print(f"  EMERGENCY CHECK: {name}")
    print(f"{'='*70}")

    if not driver.is_connected:
        print("[ERROR] Not connected!")
        return

    print(f"\nDevice: {driver.get_identity()}")

    # 1. CHECK OUTPUT STATE - CRITICAL!
    print(f"\n--- OUTPUT STATE CHECK ---")
    try:
        state = driver.instrument.query("output1?").strip()
        print(f"  output1? = '{state}'")

        if state == "0" or state.upper() == "OFF":
            print(f"  [CRITICAL] OUTPUT IS OFF! This is why actual = 0.00 mA")
            print(f"  [ACTION] Enabling output...")
            driver.instrument.write("output1 1")
            time.sleep(0.5)
            state_after = driver.instrument.query("output1?").strip()
            print(f"  output1? after enable = '{state_after}'")
        else:
            print(f"  [OK] Output is ON")
    except Exception as e:
        print(f"  [ERROR] Failed to check output: {e}")

    # 2. CHECK CURRENT COMMANDS
    print(f"\n--- CURRENT COMMANDS CHECK ---")

    # Set a test current
    test_ma = 20.0
    test_a = test_ma / 1000.0

    print(f"  Setting current to {test_ma} mA using official command...")
    try:
        driver.instrument.write(f"source1:current:level:amplitude {test_a}")
        time.sleep(0.3)
        print(f"  [OK] Command sent")
    except Exception as e:
        print(f"  [ERROR] Set failed: {e}")

    # Read back with different commands
    print(f"\n--- READING BACK WITH MULTIPLE COMMANDS ---")

    commands = [
        ("source1:current:level:amplitude?", "Official setpoint"),
        (":SOURCE:CURRENT?", "Old setpoint"),
        ("sense3:current:data?", "Actual measurement"),
        ("SENS3:CURR:DATA?", "Actual (uppercase)"),
    ]

    for cmd, desc in commands:
        try:
            result = driver.instrument.query(cmd).strip()
            result_ma = float(result) * 1000.0
            print(f"  {desc:30} [{cmd:35}] = {result_ma:.3f} mA")
        except Exception as e:
            print(f"  {desc:30} [{cmd:35}] = ERROR: {e}")

    # 3. CHECK ERRORS
    print(f"\n--- SCPI ERRORS ---")
    for i in range(5):
        error = driver.instrument.query("SYST:ERR?").strip()
        if error.startswith("0,"):
            print(f"  [OK] No errors")
            break
        else:
            print(f"  ERROR: {error}")

def main():
    print("="*70)
    print("  EMERGENCY DIAGNOSTIC - Actual Current = 0.00 mA")
    print("="*70)

    # Check Pump 1
    pump1 = PumpLaserDriver(PUMP_LASER_1_ADDRESS, "Pump#1")
    if pump1.connect():
        emergency_check(pump1, "Pump Laser 1")
        pump1.disconnect()
    else:
        print("[ERROR] Could not connect to Pump Laser 1")

    # Check Pump 2
    pump2 = PumpLaserDriver(PUMP_LASER_2_ADDRESS, "Pump#2")
    if pump2.connect():
        emergency_check(pump2, "Pump Laser 2")
        pump2.disconnect()
    else:
        print("[ERROR] Could not connect to Pump Laser 2")

    print(f"\n{'='*70}")
    print("  MOST LIKELY CAUSE: OUTPUT IS OFF")
    print("="*70)
    print("\nThe sense3:current:data? command only works when output is ON.")
    print("If output is OFF, actual current will always be 0.00 mA")
    print("\nCheck if main.py enables output before starting sweep!")

if __name__ == "__main__":
    main()
