#!/usr/bin/env python3
"""
Test GUI fixes for meter display and pump laser methods
"""

import sys
import os

sys.path.insert(0, os.path.abspath('.'))

def test_pump_laser_methods():
    """Test that pump laser has correct method names"""
    print("="*70)
    print("TEST 1: Pump Laser Method Names")
    print("="*70)

    from src.drivers.pump_laser_driver import PumpLaserDriver

    driver = PumpLaserDriver("USB0::0x1313::0x804F::M01093719::INSTR", "pump1")

    # Check methods exist
    assert hasattr(driver, 'set_current'), "Missing set_current method"
    assert hasattr(driver, 'get_current'), "Missing get_current method"

    # Check incorrect names don't exist
    assert not hasattr(driver, 'set_current_ma'), "Old set_current_ma method still exists!"
    assert not hasattr(driver, 'get_current_ma'), "Old get_current_ma method still exists!"

    print("✓ Pump laser methods correct: set_current(), get_current()")
    return True


def test_meter_display_update():
    """Test that meter display accepts -200 dBm"""
    print("\n" + "="*70)
    print("TEST 2: Meter Display Update Logic")
    print("="*70)

    import tkinter as tk
    from tkinter import ttk

    # Import the PowerMeterDisplay class
    import importlib.util
    spec = importlib.util.spec_from_file_location("main", "main.py")
    main_module = importlib.util.module_from_spec(spec)

    # Create a temporary root window
    root = tk.Tk()
    root.withdraw()  # Hide the window

    # Create meter display
    PowerMeterDisplay = main_module.PowerMeterDisplay
    display = PowerMeterDisplay(root, "Test Meter")

    # Test updating with -200 dBm
    display.update_reading(-200.0)
    dbm_text = display.dbm_var.get()

    print(f"Update with -200.0 dBm")
    print(f"Display shows: '{dbm_text}'")

    assert dbm_text == "-200.00 dBm", f"Expected '-200.00 dBm', got '{dbm_text}'"

    # Test with positive value
    display.update_reading(5.0)
    dbm_text = display.dbm_var.get()

    print(f"\nUpdate with 5.0 dBm")
    print(f"Display shows: '{dbm_text}'")

    assert dbm_text == "5.00 dBm", f"Expected '5.00 dBm', got '{dbm_text}'"

    # Test with None
    display.update_reading(None)
    dbm_text = display.dbm_var.get()

    print(f"\nUpdate with None")
    print(f"Display shows: '{dbm_text}'")

    assert dbm_text == "--- dBm", f"Expected '--- dBm', got '{dbm_text}'"

    root.destroy()

    print("\n✓ Meter display correctly shows all values including -200 dBm")
    return True


def test_signal_laser_method():
    """Test that signal laser uses dBm"""
    print("\n" + "="*70)
    print("TEST 3: Signal Laser Power Method (dBm)")
    print("="*70)

    from src.drivers.signal_laser_driver import SignalLaserDriver

    driver = SignalLaserDriver("GPIB0::20::INSTR")

    # Check methods exist
    assert hasattr(driver, 'set_power_dbm'), "Missing set_power_dbm method"
    assert hasattr(driver, 'get_power_dbm'), "Missing get_power_dbm method"

    print("✓ Signal laser methods correct: set_power_dbm(), get_power_dbm()")
    return True


def main():
    print("\nGUI FIXES VERIFICATION")
    print("="*70)

    try:
        test_pump_laser_methods()
        test_meter_display_update()
        test_signal_laser_method()

        print("\n" + "="*70)
        print("ALL TESTS PASSED")
        print("="*70)
        print("\nFixed issues:")
        print("1. ✓ Pump laser method: set_current() not set_current_ma()")
        print("2. ✓ Meter display: Shows -200 dBm (not filtered out)")
        print("3. ✓ Signal laser: Uses dBm methods")
        print("\nThe GUI should now work correctly!")

        return 0

    except Exception as e:
        print(f"\n✗ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
