#!/usr/bin/env python3
"""
Quick Instrument Verification - Tests each instrument individually
"""

import sys
import os

# Add paths
sys.path.insert(0, os.path.abspath('.'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'Python-Driver-for-Thorlabs-power-meter'))

def test_instrument(name, test_func):
    """Test a single instrument"""
    print(f"\n{'='*70}")
    print(f"Testing: {name}")
    print(f"{'='*70}")
    try:
        result = test_func()
        status = "PASSED" if result else "FAILED"
        print(f"\nResult: {status}")
        return result
    except Exception as e:
        print(f"\nResult: FAILED - {e}")
        import traceback
        traceback.print_exc()
        return False


def test_pump1():
    from src.drivers.pump_laser_driver import PumpLaserDriver
    from src.config.instrument_addresses import PUMP_LASER_1_ADDRESS

    driver = PumpLaserDriver(PUMP_LASER_1_ADDRESS, "pump1")
    if not driver.connect():
        return False

    print(f"Identity: {driver.get_identity()}")
    driver.set_current(50.0)
    readback = driver.get_current()
    print(f"Set 50mA, Read {readback:.2f}mA")

    driver.set_output(False)
    driver.disconnect()
    return True


def test_pump2():
    from src.drivers.pump_laser_driver import PumpLaserDriver
    from src.config.instrument_addresses import PUMP_LASER_2_ADDRESS

    driver = PumpLaserDriver(PUMP_LASER_2_ADDRESS, "pump2")
    if not driver.connect():
        return False

    print(f"Identity: {driver.get_identity()}")
    driver.set_current(200.0)
    readback = driver.get_current()
    print(f"Set 200mA, Read {readback:.2f}mA")

    driver.set_output(False)
    driver.disconnect()
    return True


def test_signal():
    from src.drivers.signal_laser_driver import SignalLaserDriver
    from src.config.instrument_addresses import SIGNAL_LASER_ADDRESS

    driver = SignalLaserDriver(SIGNAL_LASER_ADDRESS)
    if not driver.connect():
        return False

    print(f"Identity: {driver.get_identity()}")
    driver.set_power_dbm(0.0)
    readback = driver.get_power_dbm()
    print(f"Set 0dBm, Read {readback:.2f}dBm")

    driver.set_output(False)
    driver.disconnect()
    return True


def test_meter1():
    from src.drivers.power_meter_driver_dotnet import KeysightN7748CDriver
    from src.config.instrument_addresses import KEYSIGHT_N7748C_RESOURCE

    driver = KeysightN7748CDriver(KEYSIGHT_N7748C_RESOURCE, channel=1)
    if not driver.connect():
        return False

    print(f"Identity: {driver.get_identity()}")
    driver.configure_for_measurement()
    power = driver.get_power_dbm()
    if power:
        print(f"Power: {power:.2f}dBm")

    driver.disconnect()
    return True


def test_meter2():
    from src.drivers.power_meter_driver_dotnet import ThorlabsPM100USBDriver
    from src.config.instrument_addresses import THORLABS_PM100USB_ADDRESS

    driver = ThorlabsPM100USBDriver(THORLABS_PM100USB_ADDRESS)
    if not driver.connect():
        return False

    print(f"Identity: {driver.get_identity()}")
    driver.configure_for_measurement()
    power = driver.get_power_dbm()
    if power:
        print(f"Power: {power:.2f}dBm")

    driver.disconnect()
    return True


if __name__ == "__main__":
    if len(sys.argv) > 1:
        # Test specific instrument
        tests = {
            '1': ('Pump Laser #1', test_pump1),
            '2': ('Pump Laser #2', test_pump2),
            '3': ('Signal Laser', test_signal),
            '4': ('Power Meter #1 (N7748C)', test_meter1),
            '5': ('Power Meter #2 (PM100USB)', test_meter2),
        }

        choice = sys.argv[1]
        if choice in tests:
            name, func = tests[choice]
            result = test_instrument(name, func)
            sys.exit(0 if result else 1)
        else:
            print("Usage: python quick_verify.py [1-5]")
            print("  1 - Pump Laser #1")
            print("  2 - Pump Laser #2")
            print("  3 - Signal Laser")
            print("  4 - Power Meter #1")
            print("  5 - Power Meter #2")
            sys.exit(1)
    else:
        # Test all
        results = {}
        results['pump1'] = test_instrument('Pump Laser #1', test_pump1)
        results['pump2'] = test_instrument('Pump Laser #2', test_pump2)
        results['signal'] = test_instrument('Signal Laser', test_signal)
        results['meter1'] = test_instrument('Power Meter #1', test_meter1)
        results['meter2'] = test_instrument('Power Meter #2', test_meter2)

        print(f"\n{'='*70}")
        print("SUMMARY")
        print(f"{'='*70}")
        for name, result in results.items():
            print(f"{name}: {'PASSED' if result else 'FAILED'}")

        passed = sum(1 for r in results.values() if r)
        print(f"\nTotal: {passed}/5 passed")
        sys.exit(0 if passed == 5 else 1)
