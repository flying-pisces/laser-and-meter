#!/usr/bin/env python3
"""
Test if GUI displays update correctly during sweep
Simulates the sweep loop and checks if values update
"""

import sys
import os
import time

sys.path.insert(0, os.path.abspath('.'))

from src.drivers.pump_laser_driver import PumpLaserDriver
from src.config.instrument_addresses import PUMP_LASER_1_ADDRESS, PUMP_LASER_2_ADDRESS


def test_sweep_updates():
    """Simulate a sweep and check if values update"""

    print("="*70)
    print("  Test: GUI Update During Sweep Simulation")
    print("="*70)

    # Connect to pump lasers
    pump1 = PumpLaserDriver(PUMP_LASER_1_ADDRESS, "Pump#1")
    pump2 = PumpLaserDriver(PUMP_LASER_2_ADDRESS, "Pump#2")

    if not pump1.connect():
        print("[ERROR] Could not connect to Pump Laser 1")
        return

    if not pump2.connect():
        print("[ERROR] Could not connect to Pump Laser 2")
        return

    # Enable outputs
    print("\nEnabling outputs...")
    pump1.set_output(True)
    pump2.set_output(True)
    time.sleep(0.5)

    # Simulate sweep with 3 pump pairs
    pump_pairs = [
        (10.0, 50.0),
        (25.0, 100.0),
        (45.0, 150.0),
    ]

    print(f"\nSimulating sweep with {len(pump_pairs)} pump pairs...")
    print("Monitoring: Set (commanded) vs Actual (measured)")

    for iteration, (pump1_ma, pump2_ma) in enumerate(pump_pairs, 1):
        print(f"\n{'='*70}")
        print(f"  Iteration {iteration}/{len(pump_pairs)}")
        print(f"{'='*70}")

        print(f"\nCommanding:")
        print(f"  Pump 1: {pump1_ma:.1f} mA")
        print(f"  Pump 2: {pump2_ma:.1f} mA")

        # Set currents (what test sweep does)
        pump1.set_current(pump1_ma)
        pump2.set_current(pump2_ma)

        # Stabilization time (what test sweep does)
        print(f"\nWaiting for stabilization (2.0s)...")
        time.sleep(2.0)

        # Now simulate what GUI update loop does every 0.5s
        print(f"\nReading back (what GUI does every 0.5s):")

        for check in range(1, 6):  # Check 5 times over 2.5 seconds
            print(f"\n  Check #{check}:")

            # Pump 1
            actual1 = pump1.get_current_actual()
            setpoint1 = pump1.get_current_setpoint()
            delta1 = actual1 - setpoint1
            print(f"    Pump1: Set={setpoint1:.3f} mA, Actual={actual1:.3f} mA, Delta={delta1:+.3f} mA")

            # Pump 2
            actual2 = pump2.get_current_actual()
            setpoint2 = pump2.get_current_setpoint()
            delta2 = actual2 - setpoint2
            print(f"    Pump2: Set={setpoint2:.3f} mA, Actual={actual2:.3f} mA, Delta={delta2:+.3f} mA")

            # Check if setpoint matches what we commanded
            set1_correct = abs(setpoint1 - pump1_ma) < 0.1
            set2_correct = abs(setpoint2 - pump2_ma) < 0.1

            if set1_correct and set2_correct:
                print(f"    [OK] Setpoints match commanded values")
            else:
                print(f"    [ERROR] Setpoints don't match!")
                print(f"      Commanded: Pump1={pump1_ma}, Pump2={pump2_ma}")
                print(f"      Setpoints: Pump1={setpoint1}, Pump2={setpoint2}")

            time.sleep(0.5)  # Same as GUI update frequency

    # Cleanup
    print(f"\n{'='*70}")
    print(f"  Cleanup")
    print(f"{'='*70}")

    pump1.set_output(False)
    pump2.set_output(False)
    pump1.disconnect()
    pump2.disconnect()

    print("\n[OK] Test complete")

    print(f"\n{'='*70}")
    print(f"  Analysis")
    print(f"{'='*70}")
    print(f"\nIf you see:")
    print(f"  1. Setpoints match commanded values → Control working ✓")
    print(f"  2. Actual close to setpoint (<1mA) → Measurement working ✓")
    print(f"  3. Values update each iteration → GUI should update ✓")
    print(f"\nIf GUI doesn't update in main.py:")
    print(f"  - Lambda capture issue in update_reading() calls")
    print(f"  - Thread synchronization problem")
    print(f"  - Display widget not refreshing")


if __name__ == "__main__":
    test_sweep_updates()
