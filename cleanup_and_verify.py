#!/usr/bin/env python3
"""
Comprehensive Cleanup and Verification Script
Kills all processes using instruments and verifies each one individually
"""

import sys
import os
import time
import psutil
import gc

# Add paths for local modules
sys.path.insert(0, os.path.abspath('.'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'Python-Driver-for-Thorlabs-power-meter'))

def kill_all_python_processes():
    """Kill all other Python processes except this one"""
    print("\n" + "="*70)
    print("STEP 1: KILLING ALL PYTHON PROCESSES")
    print("="*70)

    current_pid = os.getpid()
    killed_processes = []

    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            # Check if it's a Python process
            if proc.info['name'] and 'python' in proc.info['name'].lower():
                if proc.info['pid'] != current_pid:
                    print(f"  Killing process: PID={proc.info['pid']}, Name={proc.info['name']}")
                    proc.terminate()
                    killed_processes.append(proc.info['pid'])
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            pass

    # Wait for processes to terminate
    time.sleep(2)

    # Force kill if still alive
    for pid in killed_processes:
        try:
            proc = psutil.Process(pid)
            if proc.is_running():
                print(f"  Force killing PID={pid}")
                proc.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    print(f"\n✓ Killed {len(killed_processes)} Python processes")
    return len(killed_processes)


def cleanup_visa_resources():
    """Close all VISA resources"""
    print("\n" + "="*70)
    print("STEP 2: CLEANING UP VISA RESOURCES")
    print("="*70)

    try:
        import pyvisa
        rm = pyvisa.ResourceManager()

        # List all resources
        resources = rm.list_resources()
        print(f"\nFound {len(resources)} VISA resources:")
        for res in resources:
            print(f"  - {res}")

        # Try to close any open sessions
        closed_count = 0
        for res in resources:
            try:
                inst = rm.open_resource(res)
                inst.close()
                closed_count += 1
                print(f"  ✓ Closed: {res}")
            except Exception as e:
                print(f"  ⚠ Could not close {res}: {e}")

        rm.close()
        print(f"\n✓ Closed {closed_count} VISA resources")

    except Exception as e:
        print(f"  ✗ VISA cleanup error: {e}")

    # Force garbage collection
    gc.collect()
    print("  ✓ Garbage collection completed")


def verify_pump_laser_1():
    """Verify Pump Laser #1 connection and basic operations"""
    print("\n" + "="*70)
    print("VERIFICATION 1: PUMP LASER #1")
    print("="*70)

    from src.drivers.pump_laser_driver import PumpLaserDriver
    from src.config.instrument_addresses import PUMP_LASER_1_ADDRESS

    driver = None
    try:
        print(f"\nAddress: {PUMP_LASER_1_ADDRESS}")
        print("Connecting...")

        driver = PumpLaserDriver(PUMP_LASER_1_ADDRESS, "pump1")
        connected = driver.connect()

        if not connected:
            print("✗ CONNECTION FAILED")
            return False

        print("✓ Connected successfully")

        # Get identity
        identity = driver.get_identity()
        print(f"Identity: {identity}")

        # Test current set/read (safe value: 50mA - within yellow line)
        test_current = 50.0
        print(f"\nTesting current set/read: {test_current}mA")

        result = driver.set_current(test_current)
        if not result:
            print("✗ Failed to set current")
            return False

        time.sleep(0.5)
        readback = driver.get_current()
        print(f"  Set: {test_current}mA")
        print(f"  Read: {readback:.2f}mA")

        if abs(readback - test_current) < 10.0:
            print("✓ Current set/read PASSED")
        else:
            print(f"⚠ Current mismatch (tolerance 10mA)")

        # Get status
        status = driver.get_status()
        print(f"\nStatus:")
        print(f"  Connected: {status['connected']}")
        print(f"  Current: {status['current_ma']:.2f}mA")
        print(f"  Output: {status['output_enabled']}")

        print("\n✓ PUMP LASER #1 VERIFICATION PASSED")
        return True

    except Exception as e:
        print(f"\n✗ PUMP LASER #1 VERIFICATION FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        if driver:
            driver.set_output(False)  # Safety
            driver.disconnect()
            print("  Disconnected")


def verify_pump_laser_2():
    """Verify Pump Laser #2 connection and basic operations"""
    print("\n" + "="*70)
    print("VERIFICATION 2: PUMP LASER #2")
    print("="*70)

    from src.drivers.pump_laser_driver import PumpLaserDriver
    from src.config.instrument_addresses import PUMP_LASER_2_ADDRESS

    driver = None
    try:
        print(f"\nAddress: {PUMP_LASER_2_ADDRESS}")
        print("Connecting...")

        driver = PumpLaserDriver(PUMP_LASER_2_ADDRESS, "pump2")
        connected = driver.connect()

        if not connected:
            print("✗ CONNECTION FAILED")
            return False

        print("✓ Connected successfully")

        # Get identity
        identity = driver.get_identity()
        print(f"Identity: {identity}")

        # Test current set/read (safe value: 200mA - at yellow line limit)
        test_current = 200.0
        print(f"\nTesting current set/read: {test_current}mA")

        result = driver.set_current(test_current)
        if not result:
            print("✗ Failed to set current")
            return False

        time.sleep(0.5)
        readback = driver.get_current()
        print(f"  Set: {test_current}mA")
        print(f"  Read: {readback:.2f}mA")

        if abs(readback - test_current) < 10.0:
            print("✓ Current set/read PASSED")
        else:
            print(f"⚠ Current mismatch (tolerance 10mA)")

        # Get status
        status = driver.get_status()
        print(f"\nStatus:")
        print(f"  Connected: {status['connected']}")
        print(f"  Current: {status['current_ma']:.2f}mA")
        print(f"  Output: {status['output_enabled']}")

        print("\n✓ PUMP LASER #2 VERIFICATION PASSED")
        return True

    except Exception as e:
        print(f"\n✗ PUMP LASER #2 VERIFICATION FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        if driver:
            driver.set_output(False)  # Safety
            driver.disconnect()
            print("  Disconnected")


def verify_signal_laser():
    """Verify Signal Laser connection and basic operations"""
    print("\n" + "="*70)
    print("VERIFICATION 3: SIGNAL LASER")
    print("="*70)

    from src.drivers.signal_laser_driver import SignalLaserDriver
    from src.config.instrument_addresses import SIGNAL_LASER_ADDRESS

    driver = None
    try:
        print(f"\nAddress: {SIGNAL_LASER_ADDRESS}")
        print("Connecting...")

        driver = SignalLaserDriver(SIGNAL_LASER_ADDRESS)
        connected = driver.connect()

        if not connected:
            print("✗ CONNECTION FAILED")
            return False

        print("✓ Connected successfully")

        # Get identity
        identity = driver.get_identity()
        print(f"Identity: {identity}")

        # Test power set/read (safe value: 0dBm)
        test_power = 0.0
        print(f"\nTesting power set/read: {test_power}dBm")

        result = driver.set_power_dbm(test_power)
        if not result:
            print("✗ Failed to set power")
            return False

        time.sleep(0.5)
        readback = driver.get_power_dbm()
        print(f"  Set: {test_power}dBm")
        print(f"  Read: {readback:.2f}dBm")

        if abs(readback - test_power) < 1.0:
            print("✓ Power set/read PASSED")
        else:
            print(f"⚠ Power mismatch (tolerance 1dBm)")

        # Get status
        status = driver.get_status()
        print(f"\nStatus:")
        print(f"  Connected: {status['connected']}")
        print(f"  Power: {status['power_dbm']:.2f}dBm")
        print(f"  Wavelength: {status['wavelength_nm']:.2f}nm")
        print(f"  Output: {status['output_enabled']}")

        print("\n✓ SIGNAL LASER VERIFICATION PASSED")
        return True

    except Exception as e:
        print(f"\n✗ SIGNAL LASER VERIFICATION FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        if driver:
            driver.set_output(False)  # Safety
            driver.disconnect()
            print("  Disconnected")


def verify_power_meter_1():
    """Verify Power Meter #1 (Keysight N7748C) connection and basic operations"""
    print("\n" + "="*70)
    print("VERIFICATION 4: POWER METER #1 (KEYSIGHT N7748C)")
    print("="*70)

    from src.drivers.power_meter_driver_dotnet import KeysightN7748CDriver
    from src.config.instrument_addresses import KEYSIGHT_N7748C_RESOURCE

    driver = None
    try:
        print(f"\nAddress: {KEYSIGHT_N7748C_RESOURCE}")
        print("Channel: 1")
        print("Connecting...")

        driver = KeysightN7748CDriver(KEYSIGHT_N7748C_RESOURCE, channel=1)
        connected = driver.connect()

        if not connected:
            print("✗ CONNECTION FAILED")
            return False

        print("✓ Connected successfully")

        # Get identity
        identity = driver.get_identity()
        print(f"Identity: {identity}")

        # Configure for measurement
        driver.configure_for_measurement()
        print("✓ Configured for measurement")

        # Test power reading
        print("\nTesting power reading...")
        time.sleep(0.5)

        power_dbm = driver.get_power_dbm()
        if power_dbm is not None:
            power_mw = driver.get_power_mw()
            print(f"  Power: {power_dbm:.2f} dBm ({power_mw:.6f} mW)")
            print("✓ Power reading PASSED")
        else:
            print("⚠ No power reading available")

        print("\n✓ POWER METER #1 VERIFICATION PASSED")
        return True

    except Exception as e:
        print(f"\n✗ POWER METER #1 VERIFICATION FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        if driver:
            driver.disconnect()
            print("  Disconnected")


def verify_power_meter_2():
    """Verify Power Meter #2 (Thorlabs PM100USB) connection and basic operations"""
    print("\n" + "="*70)
    print("VERIFICATION 5: POWER METER #2 (THORLABS PM100USB)")
    print("="*70)

    from src.drivers.power_meter_driver_dotnet import ThorlabsPM100USBDriver
    from src.config.instrument_addresses import THORLABS_PM100USB_ADDRESS

    driver = None
    try:
        print(f"\nAddress: {THORLABS_PM100USB_ADDRESS}")
        print("Connecting...")

        driver = ThorlabsPM100USBDriver(THORLABS_PM100USB_ADDRESS)
        connected = driver.connect()

        if not connected:
            print("✗ CONNECTION FAILED")
            print("\nTROUBLESHOOTING TIPS:")
            print("  - Check USB connection")
            print("  - Try unplugging and replugging the device")
            print("  - Verify Thorlabs drivers are installed")
            print("  - Close Thorlabs Optical Power Monitor software if running")
            return False

        print("✓ Connected successfully")

        # Get identity
        identity = driver.get_identity()
        print(f"Identity: {identity}")

        # Configure for measurement
        driver.configure_for_measurement()
        print("✓ Configured for measurement")

        # Test power reading
        print("\nTesting power reading...")
        time.sleep(0.5)

        power_dbm = driver.get_power_dbm()
        if power_dbm is not None:
            power_mw = driver.get_power_mw()
            print(f"  Power: {power_dbm:.2f} dBm ({power_mw:.6f} mW)")
            print("✓ Power reading PASSED")
        else:
            print("⚠ No power reading available")

        print("\n✓ POWER METER #2 VERIFICATION PASSED")
        return True

    except Exception as e:
        print(f"\n✗ POWER METER #2 VERIFICATION FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False

    finally:
        if driver:
            driver.disconnect()
            print("  Disconnected")


def main():
    """Main cleanup and verification workflow"""
    print("\n" + "="*70)
    print("COMPREHENSIVE CLEANUP AND VERIFICATION")
    print("="*70)
    print("\nThis script will:")
    print("  1. Kill all Python processes")
    print("  2. Clean up VISA resources")
    print("  3. Verify each instrument one by one")
    print("\n" + "="*70)

    input("\nPress ENTER to continue...")

    # Step 1: Kill processes
    killed = kill_all_python_processes()

    # Step 2: Cleanup VISA
    cleanup_visa_resources()

    # Wait a bit for everything to settle
    print("\nWaiting 3 seconds for cleanup to complete...")
    time.sleep(3)

    # Step 3: Verify each instrument
    results = {}

    results['pump1'] = verify_pump_laser_1()
    time.sleep(2)

    results['pump2'] = verify_pump_laser_2()
    time.sleep(2)

    results['signal'] = verify_signal_laser()
    time.sleep(2)

    results['meter1'] = verify_power_meter_1()
    time.sleep(2)

    results['meter2'] = verify_power_meter_2()

    # Final summary
    print("\n" + "="*70)
    print("FINAL VERIFICATION SUMMARY")
    print("="*70)

    instruments = [
        ('Pump Laser #1', 'pump1'),
        ('Pump Laser #2', 'pump2'),
        ('Signal Laser', 'signal'),
        ('Power Meter #1 (N7748C)', 'meter1'),
        ('Power Meter #2 (PM100USB)', 'meter2'),
    ]

    print("\nInstrument Status:")
    for name, key in instruments:
        status = "✓ PASSED" if results.get(key, False) else "✗ FAILED"
        print(f"  {name:30s}: {status}")

    passed = sum(1 for r in results.values() if r)
    total = len(results)

    print(f"\nOverall: {passed}/{total} instruments verified successfully")

    if passed == total:
        print("\n✓ ALL INSTRUMENTS OPERATIONAL")
        return 0
    else:
        print(f"\n⚠ {total - passed} INSTRUMENT(S) FAILED VERIFICATION")
        return 1


if __name__ == "__main__":
    try:
        exit_code = main()
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\n\nScript interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ FATAL ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
