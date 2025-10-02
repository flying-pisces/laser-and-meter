#!/usr/bin/env python3
"""
Diagnostic Script for SCPI Set/Get Mismatch Issues

This script tests various conditions that can cause set/get mismatches:
1. Remote/Local mode state
2. Current limiting
3. Output enable state
4. Setpoint vs actual measurement
5. Error messages

Usage:
    python diagnose_set_get_mismatch.py
"""

import sys
import os
import time

sys.path.insert(0, os.path.abspath('.'))

from src.drivers.pump_laser_driver import PumpLaserDriver
from signallaser.hp8164a import HP8164A
from src.config.instrument_addresses import (
    PUMP_LASER_1_ADDRESS,
    PUMP_LASER_2_ADDRESS,
    SIGNAL_LASER_ADDRESS
)


def diagnose_pump_laser(driver: PumpLaserDriver, name: str):
    """Diagnose pump laser set/get issues"""
    print(f"\n{'='*70}")
    print(f"Diagnosing {name}")
    print(f"{'='*70}")

    if not driver.is_connected:
        print(f"[ERROR] {name} not connected!")
        return

    # 1. Check remote/local state
    print("\n1. Remote/Local State Check:")
    print("-" * 70)
    try:
        state = driver.instrument.query("SYST:COMM:RLST?").strip()
        print(f"   Current state: {state}")
        if state != "REM":
            print(f"   [WARNING] Not in remote mode! Forcing remote...")
            driver.instrument.write("SYST:COMM:RLST REM")
            time.sleep(0.1)
            state = driver.instrument.query("SYST:COMM:RLST?").strip()
            print(f"   New state: {state}")
    except Exception as e:
        print(f"   [INFO] Remote/Local command not supported: {e}")

    # 2. Check output state
    print("\n2. Output State Check:")
    print("-" * 70)
    try:
        output = driver.instrument.query(":OUTPUT?").strip()
        print(f"   Output state: {output}")
        if output not in ["1", "ON"]:
            print(f"   [WARNING] Output is disabled!")
    except Exception as e:
        print(f"   [ERROR] Failed to check output: {e}")

    # 3. Check current limit
    print("\n3. Current Limit Check:")
    print("-" * 70)
    try:
        limit_a = float(driver.instrument.query("SOUR:CURR:LIM:AMPL?"))
        limit_ma = limit_a * 1000.0
        print(f"   Current limit: {limit_ma:.2f} mA")
    except Exception as e:
        print(f"   [ERROR] Failed to read current limit: {e}")

    # 4. Test set/get with different methods
    print("\n4. Set/Get Current Test (20 mA):")
    print("-" * 70)

    test_current = 20.0
    print(f"   Setting current to {test_current} mA...")

    # Set current
    driver.set_current(test_current)
    time.sleep(0.3)  # Stabilization time

    # Get via different methods
    try:
        setpoint_a = float(driver.instrument.query(":SOURCE:CURRENT?"))
        setpoint_ma = setpoint_a * 1000.0
        print(f"   Setpoint (SOUR:CURR?):     {setpoint_ma:.3f} mA")
    except Exception as e:
        print(f"   [ERROR] Failed to read setpoint: {e}")

    try:
        actual_a = float(driver.instrument.query("SENS3:CURR:DATA?"))
        actual_ma = actual_a * 1000.0
        print(f"   Actual (SENS3:CURR:DATA?): {actual_ma:.3f} mA")

        diff = actual_ma - test_current
        print(f"   Difference from target:    {diff:+.3f} mA")

        if abs(diff) < 0.1:
            print(f"   [PASS] Within 0.1 mA tolerance ✓")
        else:
            print(f"   [WARNING] Outside tolerance!")
    except Exception as e:
        print(f"   [ERROR] Failed to read actual current: {e}")

    # Use driver's methods
    api_setpoint = driver.get_current_setpoint()
    api_actual = driver.get_current_actual()
    api_main = driver.get_current()

    print(f"\n   Driver API Methods:")
    print(f"   - get_current_setpoint(): {api_setpoint:.3f} mA")
    print(f"   - get_current_actual():   {api_actual:.3f} mA")
    print(f"   - get_current():          {api_main:.3f} mA")

    # 5. Check for errors
    print("\n5. Error Check:")
    print("-" * 70)
    try:
        error = driver.instrument.query("SYST:ERR?").strip()
        if error.startswith("0,"):
            print(f"   [OK] No errors: {error}")
        else:
            print(f"   [ERROR] Instrument error: {error}")
            # Clear additional errors
            for _ in range(5):
                err = driver.instrument.query("SYST:ERR?").strip()
                if err.startswith("0,"):
                    break
                print(f"   [ERROR] {err}")
    except Exception as e:
        print(f"   [ERROR] Failed to check errors: {e}")

    # 6. Status summary
    print("\n6. Full Status:")
    print("-" * 70)
    status = driver.get_status()
    for key, value in status.items():
        print(f"   {key:25}: {value}")


def diagnose_signal_laser(driver: HP8164A, name: str):
    """Diagnose signal laser set/get issues"""
    print(f"\n{'='*70}")
    print(f"Diagnosing {name}")
    print(f"{'='*70}")

    if not driver.is_connected:
        print(f"[ERROR] {name} not connected!")
        return

    # 1. Check remote/local state
    print("\n1. Remote/Local State Check:")
    print("-" * 70)
    try:
        state = driver.instrument.query("SYST:COMM:RLST?").strip()
        print(f"   Current state: {state}")
        if state != "REM":
            print(f"   [WARNING] Not in remote mode! Forcing remote...")
            driver.instrument.write("SYST:COMM:RLST REM")
            time.sleep(0.1)
            state = driver.instrument.query("SYST:COMM:RLST?").strip()
            print(f"   New state: {state}")
    except Exception as e:
        print(f"   [INFO] Remote/Local command not supported: {e}")

    # 2. Check output state
    print("\n2. Output State Check:")
    print("-" * 70)
    try:
        slot = driver.slot
        output = driver.instrument.query(f":OUTPUT{slot}?").strip()
        print(f"   Output state (slot {slot}): {output}")
        if output not in ["1", "ON"]:
            print(f"   [WARNING] Output is disabled!")
    except Exception as e:
        print(f"   [ERROR] Failed to check output: {e}")

    # 3. Test set/get power
    print("\n3. Set/Get Power Test (5.0 dBm):")
    print("-" * 70)

    test_power = 5.0
    print(f"   Setting power to {test_power} dBm...")

    # Set power
    driver.set_power_dbm(test_power)
    time.sleep(0.3)  # Stabilization time

    # Get power
    try:
        power_dbm = driver.get_power_dbm()
        print(f"   Get power:              {power_dbm:.3f} dBm")

        diff = power_dbm - test_power
        print(f"   Difference from target: {diff:+.3f} dBm")

        if abs(diff) < 0.1:
            print(f"   [PASS] Within 0.1 dBm tolerance ✓")
        else:
            print(f"   [WARNING] Outside tolerance!")
    except Exception as e:
        print(f"   [ERROR] Failed to read power: {e}")

    # 4. Check for errors
    print("\n4. Error Check:")
    print("-" * 70)
    try:
        error = driver.instrument.query("SYST:ERR?").strip()
        if error.startswith("0,"):
            print(f"   [OK] No errors: {error}")
        else:
            print(f"   [ERROR] Instrument error: {error}")
            # Clear additional errors
            for _ in range(5):
                err = driver.instrument.query("SYST:ERR?").strip()
                if err.startswith("0,"):
                    break
                print(f"   [ERROR] {err}")
    except Exception as e:
        print(f"   [ERROR] Failed to check errors: {e}")


def main():
    print("="*70)
    print("  SCPI Set/Get Mismatch Diagnostic Tool")
    print("  Tests: Remote mode, Current limits, Output state, Errors")
    print("="*70)

    # Test Pump Laser 1
    print("\n\nTesting Pump Laser 1...")
    pump1 = PumpLaserDriver(PUMP_LASER_1_ADDRESS, "Pump#1")
    if pump1.connect():
        diagnose_pump_laser(pump1, "Pump Laser 1")
        pump1.disconnect()
    else:
        print("[ERROR] Could not connect to Pump Laser 1")

    # Test Pump Laser 2
    print("\n\nTesting Pump Laser 2...")
    pump2 = PumpLaserDriver(PUMP_LASER_2_ADDRESS, "Pump#2")
    if pump2.connect():
        diagnose_pump_laser(pump2, "Pump Laser 2")
        pump2.disconnect()
    else:
        print("[ERROR] Could not connect to Pump Laser 2")

    # Test Signal Laser
    print("\n\nTesting Signal Laser (HP8164A)...")
    signal = HP8164A(SIGNAL_LASER_ADDRESS, slot=0)
    if signal.connect():
        diagnose_signal_laser(signal, "Signal Laser HP8164A")
        signal.disconnect()
    else:
        print("[ERROR] Could not connect to Signal Laser")

    print("\n" + "="*70)
    print("Diagnostic complete!")
    print("="*70)
    print("\nRecommendations:")
    print("1. Check if instruments are in REMOTE mode")
    print("2. Verify output is enabled")
    print("3. Check current/power limits are not restricting")
    print("4. Use actual measurement commands (SENS3:CURR:DATA?)")
    print("5. Review SCPI_SET_GET_MISMATCH_DIAGNOSTICS.md for solutions")


if __name__ == "__main__":
    main()
