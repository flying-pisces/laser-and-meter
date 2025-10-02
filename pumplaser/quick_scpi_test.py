#!/usr/bin/env python3
"""
Quick SCPI Test for CLD1015 Pump Lasers
Fast test to verify which SCPI commands work
"""

import sys
import os
import pyvisa
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.config.instrument_addresses import PUMP_LASER_1_ADDRESS, PUMP_LASER_2_ADDRESS


def test_laser(resource_name: str, laser_name: str):
    """Quick test of a single laser"""
    print(f"\n{'='*60}")
    print(f"Testing {laser_name}")
    print(f"Address: {resource_name}")
    print(f"{'='*60}")

    try:
        rm = pyvisa.ResourceManager()
        inst = rm.open_resource(resource_name)
        inst.timeout = 3000  # 3 second timeout
        inst.write_termination = '\n'
        inst.read_termination = '\n'

        # Test connection
        idn = inst.query("*IDN?")
        print(f"\n[OK] Connected: {idn.strip()}")

        # Clear errors
        inst.write("*CLS")

        # Test current commands
        print(f"\n1. Testing Current Commands:")

        # Test standard SCPI set current
        test_ma = 10.0
        test_a = test_ma / 1000.0

        commands_to_test = [
            ("SOUR:CURR:LEV:IMM:AMPL", "SOUR:CURR:LEV:IMM:AMPL?", "Standard SCPI"),
            (":SOURCE:CURRENT", ":SOURCE:CURRENT?", "Simplified (driver)"),
        ]

        for set_cmd, get_cmd, desc in commands_to_test:
            try:
                # Set
                inst.write(f"{set_cmd} {test_a:.6f}")
                time.sleep(0.1)

                # Get
                response = inst.query(get_cmd)
                read_a = float(response.strip())
                read_ma = read_a * 1000.0

                match = abs(read_ma - test_ma) < 0.5
                status = "OK" if match else "MISMATCH"
                print(f"   [{status}] {desc:20} | Set: {test_ma:.1f} mA | Read: {read_ma:.2f} mA")

            except Exception as e:
                print(f"   [FAIL] {desc:20} | Error: {str(e)[:40]}")

        # Test actual current reading
        print(f"\n2. Testing Actual Current Reading:")
        try:
            actual_a = float(inst.query("SENS3:CURR:DATA?"))
            actual_ma = actual_a * 1000.0
            print(f"   [OK] SENS3:CURR:DATA? | Actual: {actual_ma:.2f} mA")
        except Exception as e:
            print(f"   [FAIL] SENS3:CURR:DATA? | Error: {str(e)[:40]}")

        # Test output control
        print(f"\n3. Testing Output Control:")
        output_commands = [
            ("OUTP:STAT", "OUTP:STAT?", "Standard SCPI"),
            (":OUTPUT", ":OUTPUT?", "Simplified"),
        ]

        for set_cmd, get_cmd, desc in output_commands:
            try:
                inst.write(f"{set_cmd} OFF")
                time.sleep(0.1)
                state = inst.query(get_cmd).strip()
                print(f"   [OK] {desc:20} | State: {state}")
            except Exception as e:
                print(f"   [FAIL] {desc:20} | Error: {str(e)[:40]}")

        # Get comprehensive status
        print(f"\n4. Device Status:")

        status_queries = [
            ("SOUR:FUNC:MODE?", "Operating Mode"),
            ("SOUR:CURR:LIM:AMPL?", "Current Limit (A)"),
            ("SENS2:TEMP:DATA?", "Temperature (C)"),
            ("SENS4:VOLT:DATA?", "Voltage (V)"),
            ("SYST:ERR?", "Last Error"),
        ]

        for cmd, desc in status_queries:
            try:
                response = inst.query(cmd).strip()
                print(f"   {desc:20}: {response}")
            except Exception as e:
                print(f"   {desc:20}: Error - {str(e)[:30]}")

        # Safety: Turn off output
        inst.write("OUTP:STAT OFF")
        inst.close()
        print(f"\n[OK] Test complete, output disabled")
        return True

    except Exception as e:
        print(f"\n[ERROR] Test failed: {e}")
        return False


def main():
    print("="*60)
    print("  Thorlabs CLD1015 Quick SCPI Test")
    print("="*60)

    # Test Pump Laser #1
    success1 = test_laser(PUMP_LASER_1_ADDRESS, "Pump Laser #1")

    time.sleep(0.5)

    # Test Pump Laser #2
    success2 = test_laser(PUMP_LASER_2_ADDRESS, "Pump Laser #2")

    print(f"\n{'='*60}")
    print("Summary:")
    print(f"  Pump Laser #1: {'PASS' if success1 else 'FAIL'}")
    print(f"  Pump Laser #2: {'PASS' if success2 else 'FAIL'}")
    print(f"{'='*60}")

    return 0 if (success1 and success2) else 1


if __name__ == "__main__":
    exit(main())
