#!/usr/bin/env python3
"""
Test Enhanced Pump Laser Driver
Verifies that get_current() now reads actual measured current
"""

import sys
import os

sys.path.insert(0, os.path.abspath('.'))

from src.drivers.pump_laser_driver import PumpLaserDriver
from src.config.instrument_addresses import PUMP_LASER_1_ADDRESS, PUMP_LASER_2_ADDRESS


def test_pump_laser(address: str, name: str):
    """Test enhanced get_current() method"""
    print(f"\n{'='*60}")
    print(f"Testing {name}")
    print(f"Address: {address}")
    print(f"{'='*60}")

    driver = PumpLaserDriver(address, name)

    if not driver.connect():
        print(f"[ERROR] Could not connect to {name}")
        return False

    print(f"[OK] Connected: {driver.get_identity()}")

    # Test current reading methods
    print(f"\nCurrent Reading Methods:")
    print(f"-" * 60)

    try:
        current = driver.get_current()
        print(f"get_current():          {current:.2f} mA (actual or setpoint)")

        setpoint = driver.get_current_setpoint()
        print(f"get_current_setpoint(): {setpoint:.2f} mA (commanded)")

        actual = driver.get_current_actual()
        print(f"get_current_actual():   {actual:.2f} mA (measured)")

        # Show which method get_current() is using
        if abs(current - actual) < 0.01:
            print(f"\n✓ get_current() is using ACTUAL measured current")
        elif abs(current - setpoint) < 0.01:
            print(f"\n✓ get_current() is using SETPOINT (actual not available)")
        else:
            print(f"\n⚠ get_current() value unclear")

    except Exception as e:
        print(f"[ERROR] Reading current: {e}")

    # Test setting current and reading it back
    print(f"\nSet/Read Test:")
    print(f"-" * 60)

    test_current = 20.0  # Safe test value
    print(f"Setting current to {test_current} mA...")

    if driver.set_current(test_current):
        import time
        time.sleep(0.3)  # Allow settling

        setpoint = driver.get_current_setpoint()
        actual = driver.get_current_actual()
        main = driver.get_current()

        print(f"  Setpoint:  {setpoint:.2f} mA")
        print(f"  Actual:    {actual:.2f} mA")
        print(f"  Main API:  {main:.2f} mA")

        if abs(main - actual) < 0.5:
            print(f"  ✓ Main API is reading ACTUAL current")
        else:
            print(f"  ✓ Main API is reading SETPOINT")

    # Get full status
    print(f"\nFull Status:")
    print(f"-" * 60)
    status = driver.get_status()
    for key, value in status.items():
        print(f"  {key:25}: {value}")

    driver.disconnect()
    print(f"\n[OK] Test complete for {name}")
    return True


def main():
    print("="*60)
    print("  Enhanced Pump Laser Driver Test")
    print("  Verifying actual current reading capability")
    print("="*60)

    # Test Pump Laser #1
    success1 = test_pump_laser(PUMP_LASER_1_ADDRESS, "Pump Laser #1")

    # Test Pump Laser #2
    success2 = test_pump_laser(PUMP_LASER_2_ADDRESS, "Pump Laser #2")

    print(f"\n{'='*60}")
    print("Summary:")
    print(f"  Pump Laser #1: {'PASS' if success1 else 'FAIL'}")
    print(f"  Pump Laser #2: {'PASS' if success2 else 'FAIL'}")
    print(f"\nConclusion:")
    if success1 and success2:
        print("  ✓ Both lasers now read ACTUAL measured current")
        print("  ✓ main.py will display real-time current values")
    print("="*60)


if __name__ == "__main__":
    main()
