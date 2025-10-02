#!/usr/bin/env python3
"""
Test GUI meter display functionality
"""

import sys
import os
import time

sys.path.insert(0, os.path.abspath('.'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'Python-Driver-for-Thorlabs-power-meter'))

from src.drivers.power_meter_driver_dotnet import KeysightN7748CDriver, ThorlabsPM100USBDriver
from src.config.instrument_addresses import (
    KEYSIGHT_N7748C_RESOURCE,
    THORLABS_PM100USB_ADDRESS,
    KEYSIGHT_N7748C_CHANNEL
)

def test_meter_readings():
    """Test both meters and print readings like GUI would"""
    print("="*70)
    print("TESTING METER READINGS (as GUI would display)")
    print("="*70)

    # Meter 1
    print("\n--- Meter #1 (Keysight N7748C) ---")
    meter1 = KeysightN7748CDriver(KEYSIGHT_N7748C_RESOURCE, channel=KEYSIGHT_N7748C_CHANNEL)

    if meter1.connect():
        print(f"Connected: {meter1.get_identity()}")
        meter1.configure_for_measurement()

        print("\nContinuous readings (10 samples):")
        for i in range(10):
            power_dbm = meter1.get_power_dbm()
            power_mw = meter1.get_power_mw()

            if power_dbm is not None:
                print(f"  Sample {i+1:2d}: {power_dbm:8.2f} dBm  ({power_mw:.9f} mW)")
            else:
                print(f"  Sample {i+1:2d}: No reading")

            time.sleep(0.5)

        meter1.disconnect()
    else:
        print("Failed to connect to Meter #1")

    # Meter 2
    print("\n--- Meter #2 (Thorlabs PM100USB) ---")
    meter2 = ThorlabsPM100USBDriver(THORLABS_PM100USB_ADDRESS)

    if meter2.connect():
        print(f"Connected: {meter2.get_identity()}")
        meter2.configure_for_measurement()

        print("\nContinuous readings (10 samples):")
        for i in range(10):
            power_dbm = meter2.get_power_dbm()
            power_mw = meter2.get_power_mw()

            if power_dbm is not None:
                print(f"  Sample {i+1:2d}: {power_dbm:8.2f} dBm  ({power_mw:.9f} mW)")
            else:
                print(f"  Sample {i+1:2d}: No reading")

            time.sleep(0.5)

        meter2.disconnect()
    else:
        print("Failed to connect to Meter #2")

    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    print("Both meters should display their current readings.")
    print("If you see -200 dBm, it means no optical signal is connected (expected).")
    print("The GUI should display these same values in the meter panels.")


if __name__ == "__main__":
    test_meter_readings()
