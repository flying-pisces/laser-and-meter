#!/usr/bin/env python3
"""
Detailed SCPI Command Test for Pump Lasers
Tests both old and new command formats to identify which actually works
"""

import sys
import os
import time

sys.path.insert(0, os.path.abspath('.'))

from src.config.instrument_addresses import PUMP_LASER_1_ADDRESS
import pyvisa

def test_raw_scpi_commands():
    """Test SCPI commands directly without driver wrapper"""
    print("="*70)
    print("  Direct SCPI Command Test (No Driver Wrapper)")
    print("="*70)

    rm = pyvisa.ResourceManager()
    print(f"\n[INFO] Available resources: {rm.list_resources()}")

    try:
        # Connect directly
        instr = rm.open_resource(PUMP_LASER_1_ADDRESS)
        instr.timeout = 5000
        instr.write_termination = '\n'
        instr.read_termination = '\n'

        print(f"\n[OK] Connected to: {instr.query('*IDN?').strip()}")

        # Clear errors
        instr.write("*CLS")
        time.sleep(0.1)

        # Test 1: Check current output state
        print("\n" + "="*70)
        print("TEST 1: Check Output State")
        print("="*70)

        try:
            state1 = instr.query("output1?").strip()
            print(f"  output1? = {state1}")
        except Exception as e:
            print(f"  [ERROR] output1? failed: {e}")

        try:
            state2 = instr.query(":OUTPUT?").strip()
            print(f"  :OUTPUT? = {state2}")
        except Exception as e:
            print(f"  [ERROR] :OUTPUT? failed: {e}")

        # Test 2: Old vs New Set Current Commands
        print("\n" + "="*70)
        print("TEST 2: Set Current Commands (Target: 20 mA)")
        print("="*70)

        test_current_a = 0.020  # 20 mA

        # Try OLD command
        print("\n  Testing OLD command: :SOURCE:CURRENT")
        try:
            instr.write(f":SOURCE:CURRENT {test_current_a}")
            time.sleep(0.2)
            print(f"    [OK] Command sent")
        except Exception as e:
            print(f"    [ERROR] Failed: {e}")

        # Try NEW command
        print("\n  Testing NEW command: source1:current:level:amplitude")
        try:
            instr.write(f"source1:current:level:amplitude {test_current_a}")
            time.sleep(0.2)
            print(f"    [OK] Command sent")
        except Exception as e:
            print(f"    [ERROR] Failed: {e}")

        # Test 3: Old vs New Get Current Commands
        print("\n" + "="*70)
        print("TEST 3: Get Current Commands")
        print("="*70)

        # Try OLD get command
        print("\n  Testing OLD command: :SOURCE:CURRENT?")
        try:
            result = instr.query(":SOURCE:CURRENT?").strip()
            current_ma = float(result) * 1000.0
            print(f"    Result: {result} A = {current_ma:.3f} mA")
        except Exception as e:
            print(f"    [ERROR] Failed: {e}")

        # Try NEW get command
        print("\n  Testing NEW command: source1:current:level:amplitude?")
        try:
            result = instr.query("source1:current:level:amplitude?").strip()
            current_ma = float(result) * 1000.0
            print(f"    Result: {result} A = {current_ma:.3f} mA")
        except Exception as e:
            print(f"    [ERROR] Failed: {e}")

        # Try actual measurement
        print("\n  Testing ACTUAL measurement: sense3:current:data?")
        try:
            result = instr.query("sense3:current:data?").strip()
            current_ma = float(result) * 1000.0
            print(f"    Result: {result} A = {current_ma:.3f} mA")
        except Exception as e:
            print(f"    [ERROR] Failed: {e}")

        # Test 4: Full Set-Wait-Get cycle with NEW commands
        print("\n" + "="*70)
        print("TEST 4: Full Set-Wait-Get Cycle (NEW commands only)")
        print("="*70)

        test_values = [10.0, 20.0, 30.0]  # mA

        for target_ma in test_values:
            target_a = target_ma / 1000.0

            print(f"\n  Setting to {target_ma:.1f} mA...")
            instr.write(f"source1:current:level:amplitude {target_a}")

            # Wait for operation complete
            try:
                instr.query("*OPC?")
                print(f"    *OPC? confirmed")
            except:
                time.sleep(0.3)
                print(f"    Using time delay (0.3s)")

            # Read back setpoint
            try:
                setpoint = float(instr.query("source1:current:level:amplitude?"))
                setpoint_ma = setpoint * 1000.0
                print(f"    Setpoint: {setpoint_ma:.3f} mA")

                # Read actual (if output is on)
                try:
                    actual = float(instr.query("sense3:current:data?"))
                    actual_ma = actual * 1000.0
                    print(f"    Actual:   {actual_ma:.3f} mA")
                    diff = actual_ma - target_ma
                    print(f"    Delta:    {diff:+.3f} mA")
                except:
                    print(f"    Actual:   [Not available - output may be off]")

            except Exception as e:
                print(f"    [ERROR] Read failed: {e}")

        # Test 5: Check for errors
        print("\n" + "="*70)
        print("TEST 5: Check for SCPI Errors")
        print("="*70)

        for i in range(5):
            error = instr.query("SYST:ERR?").strip()
            print(f"  Error {i+1}: {error}")
            if error.startswith("0,"):
                print(f"  [OK] No more errors")
                break

        # Test 6: Case sensitivity test
        print("\n" + "="*70)
        print("TEST 6: Case Sensitivity Test")
        print("="*70)

        test_commands = [
            ("source1:current:level:amplitude?", "lowercase"),
            ("SOURCE1:CURRENT:LEVEL:AMPLITUDE?", "uppercase"),
            ("Source1:Current:Level:Amplitude?", "mixed case"),
        ]

        for cmd, desc in test_commands:
            print(f"\n  Testing {desc}: {cmd}")
            try:
                result = instr.query(cmd).strip()
                current_ma = float(result) * 1000.0
                print(f"    Result: {current_ma:.3f} mA [OK]")
            except Exception as e:
                print(f"    [ERROR] {e}")

        # Clean up
        instr.close()
        rm.close()

    except Exception as e:
        print(f"\n[ERROR] Test failed: {e}")
        import traceback
        traceback.print_exc()

    print("\n" + "="*70)
    print("Test Complete")
    print("="*70)


if __name__ == "__main__":
    test_raw_scpi_commands()
