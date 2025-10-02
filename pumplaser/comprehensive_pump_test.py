#!/usr/bin/env python3
"""
Comprehensive Self-Test for Thorlabs CLD1015 Pump Lasers
Tests both pump lasers with set/get current verification

Verifies SCPI commands against CLD1015 specifications:
- Set current commands
- Get current setpoint commands
- Get actual measured current commands
- Current unit conversion (mA <-> A)
"""

import sys
import os
import time
import pyvisa
from typing import Optional, Dict, List, Tuple

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config.instrument_addresses import PUMP_LASER_1_ADDRESS, PUMP_LASER_2_ADDRESS


class CLD1015Tester:
    """Comprehensive tester for CLD1015 pump lasers"""

    def __init__(self, resource_name: str, laser_name: str):
        self.resource_name = resource_name
        self.laser_name = laser_name
        self.instrument = None
        self.is_connected = False

    def connect(self) -> bool:
        """Connect to laser"""
        try:
            rm = pyvisa.ResourceManager()
            self.instrument = rm.open_resource(self.resource_name)

            # Configure communication
            self.instrument.timeout = 5000
            self.instrument.write_termination = '\n'
            self.instrument.read_termination = '\n'

            # Test connection
            idn = self.instrument.query("*IDN?")
            print(f"[OK] {self.laser_name} connected: {idn.strip()}")

            # Clear errors
            self.instrument.write("*CLS")

            self.is_connected = True
            return True

        except Exception as e:
            print(f"[ERROR] Failed to connect {self.laser_name}: {e}")
            self.is_connected = False
            return False

    def disconnect(self) -> None:
        """Disconnect from laser"""
        if self.instrument:
            try:
                # Turn off output before disconnect
                self.instrument.write("OUTP:STAT OFF")
                self.instrument.close()
                print(f"[OK] {self.laser_name} disconnected")
            except Exception as e:
                print(f"[ERROR] Disconnect error: {e}")
            finally:
                self.instrument = None
                self.is_connected = False

    def test_scpi_command_variants(self) -> Dict[str, bool]:
        """Test different SCPI command variants to find which work"""
        if not self.is_connected:
            return {}

        print(f"\n{'-'*60}")
        print(f"Testing SCPI Command Variants for {self.laser_name}")
        print(f"{'-'*60}")

        results = {}
        test_current_ma = 10.0  # Safe test value
        test_current_a = test_current_ma / 1000.0

        # Test different SET current commands
        set_commands = [
            ("SOUR:CURR:LEV:IMM:AMPL", "Standard SCPI long form"),
            ("SOURCE:CURRENT:LEVEL:IMMEDIATE:AMPLITUDE", "Full SCPI form"),
            ("SOURCE:CURRENT", "Short form"),
            (":SOURCE:CURRENT", "Colon-prefixed short form"),
            ("SOUR:CURR", "Abbreviated form"),
        ]

        print("\n1. Testing SET CURRENT commands:")
        for cmd, desc in set_commands:
            try:
                self.instrument.write(f"{cmd} {test_current_a:.6f}")
                time.sleep(0.1)
                print(f"   [OK] {cmd:<45} - {desc}")
                results[f"SET_{cmd}"] = True
            except Exception as e:
                print(f"   [FAIL] {cmd:<45} - {str(e)[:40]}")
                results[f"SET_{cmd}"] = False

        # Test different GET current commands
        get_commands = [
            ("SOUR:CURR:LEV:IMM:AMPL?", "Get setpoint (long form)"),
            ("SOURCE:CURRENT?", "Get setpoint (short form)"),
            (":SOURCE:CURRENT?", "Get setpoint (colon-prefixed)"),
            ("SENS3:CURR:DATA?", "Get actual measured current"),
            ("SENS:CURR?", "Get sensor current (abbreviated)"),
            ("MEAS:CURR?", "Measure current"),
        ]

        print("\n2. Testing GET CURRENT commands:")
        for cmd, desc in get_commands:
            try:
                response = self.instrument.query(cmd)
                current_a = float(response.strip())
                current_ma = current_a * 1000.0
                print(f"   [OK] {cmd:<45} - {desc}")
                print(f"        Response: {current_a:.6f} A = {current_ma:.3f} mA")
                results[f"GET_{cmd}"] = True
            except Exception as e:
                print(f"   [FAIL] {cmd:<45} - {str(e)[:40]}")
                results[f"GET_{cmd}"] = False

        # Test output control commands
        output_commands = [
            ("OUTP:STAT", "Output state (standard)"),
            ("OUTPUT:STATE", "Output state (full)"),
            ("OUTPUT", "Output (short)"),
            (":OUTPUT", "Output (colon-prefixed)"),
        ]

        print("\n3. Testing OUTPUT CONTROL commands:")
        for cmd, desc in output_commands:
            try:
                # Test OFF
                self.instrument.write(f"{cmd} OFF")
                time.sleep(0.1)
                state = self.instrument.query(f"{cmd}?").strip()
                print(f"   [OK] {cmd:<45} - {desc}")
                print(f"        State query response: {state}")
                results[f"OUTPUT_{cmd}"] = True
            except Exception as e:
                print(f"   [FAIL] {cmd:<45} - {str(e)[:40]}")
                results[f"OUTPUT_{cmd}"] = False

        return results

    def test_set_get_current(self, test_currents_ma: List[float]) -> bool:
        """Test set and get current for multiple values"""
        if not self.is_connected:
            return False

        print(f"\n{'-'*60}")
        print(f"Set/Get Current Verification for {self.laser_name}")
        print(f"{'-'*60}")

        # Determine which commands work from previous test
        # Using the most standard SCPI commands
        set_cmd = "SOUR:CURR:LEV:IMM:AMPL"
        get_setpoint_cmd = "SOUR:CURR:LEV:IMM:AMPL?"
        get_actual_cmd = "SENS3:CURR:DATA?"

        all_passed = True
        results = []

        print(f"\nTest currents: {test_currents_ma} mA")
        print(f"Set command: {set_cmd}")
        print(f"Get setpoint: {get_setpoint_cmd}")
        print(f"Get actual: {get_actual_cmd}")
        print()

        for target_ma in test_currents_ma:
            target_a = target_ma / 1000.0

            try:
                # Set current
                self.instrument.write(f"{set_cmd} {target_a:.6f}")
                time.sleep(0.2)  # Allow stabilization

                # Read setpoint
                setpoint_a = float(self.instrument.query(get_setpoint_cmd))
                setpoint_ma = setpoint_a * 1000.0

                # Read actual measured current
                actual_a = float(self.instrument.query(get_actual_cmd))
                actual_ma = actual_a * 1000.0

                # Verify
                setpoint_match = abs(setpoint_ma - target_ma) < 0.1
                actual_match = abs(actual_ma - target_ma) < 1.0  # More tolerance for actual

                status = "PASS" if (setpoint_match and actual_match) else "FAIL"
                if not (setpoint_match and actual_match):
                    all_passed = False

                print(f"[{status}] Target: {target_ma:6.1f} mA | "
                      f"Setpoint: {setpoint_ma:6.2f} mA | "
                      f"Actual: {actual_ma:6.2f} mA")

                results.append({
                    'target_ma': target_ma,
                    'setpoint_ma': setpoint_ma,
                    'actual_ma': actual_ma,
                    'passed': setpoint_match and actual_match
                })

            except Exception as e:
                print(f"[ERROR] Failed at {target_ma} mA: {e}")
                all_passed = False
                results.append({
                    'target_ma': target_ma,
                    'error': str(e),
                    'passed': False
                })

        print(f"\n{'='*60}")
        print(f"Result: {'ALL TESTS PASSED' if all_passed else 'SOME TESTS FAILED'}")
        print(f"{'='*60}")

        return all_passed

    def test_alternative_commands(self) -> Dict[str, bool]:
        """Test alternative command syntax used in pump_laser_driver.py"""
        if not self.is_connected:
            return {}

        print(f"\n{'-'*60}")
        print(f"Testing Alternative Commands (pump_laser_driver.py style)")
        print(f"{'-'*60}")

        results = {}
        test_current_ma = 15.0
        test_current_a = test_current_ma / 1000.0

        # Test simplified commands from pump_laser_driver.py
        print("\n1. Testing :SOURCE:CURRENT syntax:")
        try:
            self.instrument.write(f":SOURCE:CURRENT {test_current_a}")
            time.sleep(0.1)
            response = self.instrument.query(":SOURCE:CURRENT?")
            current_a = float(response.strip())
            current_ma = current_a * 1000.0
            print(f"   [OK] :SOURCE:CURRENT set and read successful")
            print(f"        Set: {test_current_ma} mA, Read: {current_ma:.3f} mA")
            results['alt_source_current'] = True
        except Exception as e:
            print(f"   [FAIL] :SOURCE:CURRENT failed: {e}")
            results['alt_source_current'] = False

        print("\n2. Testing :OUTPUT syntax:")
        try:
            self.instrument.write(":OUTPUT OFF")
            time.sleep(0.1)
            state = self.instrument.query(":OUTPUT?").strip()
            print(f"   [OK] :OUTPUT set and read successful")
            print(f"        State: {state}")
            results['alt_output'] = True
        except Exception as e:
            print(f"   [FAIL] :OUTPUT failed: {e}")
            results['alt_output'] = False

        return results

    def get_comprehensive_status(self) -> Dict:
        """Get all available status information"""
        if not self.is_connected:
            return {}

        status = {
            'laser_name': self.laser_name,
            'resource': self.resource_name,
            'connected': True
        }

        # Try to get identity
        try:
            status['identity'] = self.instrument.query("*IDN?").strip()
        except:
            status['identity'] = "Unknown"

        # Try different current readings
        try:
            status['current_setpoint_a'] = float(self.instrument.query("SOUR:CURR:LEV:IMM:AMPL?"))
            status['current_setpoint_ma'] = status['current_setpoint_a'] * 1000.0
        except:
            status['current_setpoint_ma'] = None

        try:
            status['current_actual_a'] = float(self.instrument.query("SENS3:CURR:DATA?"))
            status['current_actual_ma'] = status['current_actual_a'] * 1000.0
        except:
            status['current_actual_ma'] = None

        # Try to get output state
        try:
            state = self.instrument.query("OUTP:STAT?").strip()
            status['output_enabled'] = (state == "1" or state.upper() == "ON")
        except:
            status['output_enabled'] = None

        # Try to get operating mode
        try:
            status['operating_mode'] = self.instrument.query("SOUR:FUNC:MODE?").strip()
        except:
            status['operating_mode'] = None

        # Try to get current limit
        try:
            limit_a = float(self.instrument.query("SOUR:CURR:LIM:AMPL?"))
            status['current_limit_ma'] = limit_a * 1000.0
        except:
            status['current_limit_ma'] = None

        # Try to get temperature
        try:
            status['temperature_c'] = float(self.instrument.query("SENS2:TEMP:DATA?"))
        except:
            status['temperature_c'] = None

        # Try to get voltage
        try:
            status['voltage_v'] = float(self.instrument.query("SENS4:VOLT:DATA?"))
        except:
            status['voltage_v'] = None

        # Check for errors
        try:
            status['last_error'] = self.instrument.query("SYST:ERR?").strip()
        except:
            status['last_error'] = None

        return status


def print_header(title: str):
    """Print a formatted header"""
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}")


def print_status(status: Dict):
    """Print formatted status"""
    print(f"\nComprehensive Status for {status.get('laser_name', 'Unknown')}:")
    print(f"{'-'*70}")
    for key, value in status.items():
        if key not in ['laser_name', 'resource']:
            print(f"  {key:<30}: {value}")
    print(f"{'-'*70}")


def main():
    print_header("Thorlabs CLD1015 Comprehensive Self-Test")
    print("\nThis test will:")
    print("  1. Test SCPI command variants")
    print("  2. Verify set/get current operations")
    print("  3. Compare different command syntaxes")
    print("  4. Get comprehensive status from both lasers")

    # Test configurations
    pump1_test_currents = [10, 20, 30, 40, 50]  # Safe range for Pump #1
    pump2_test_currents = [50, 100, 150, 200]   # Safe range for Pump #2

    # Test Pump Laser #1
    print_header("Testing Pump Laser #1")
    pump1 = CLD1015Tester(PUMP_LASER_1_ADDRESS, "Pump Laser #1")

    if pump1.connect():
        # Test SCPI variants
        pump1.test_scpi_command_variants()

        # Test alternative commands
        pump1.test_alternative_commands()

        # Test set/get current
        pump1.test_set_get_current(pump1_test_currents)

        # Get status
        status1 = pump1.get_comprehensive_status()
        print_status(status1)

        pump1.disconnect()
    else:
        print("[ERROR] Could not connect to Pump Laser #1")

    # Wait between tests
    time.sleep(1)

    # Test Pump Laser #2
    print_header("Testing Pump Laser #2")
    pump2 = CLD1015Tester(PUMP_LASER_2_ADDRESS, "Pump Laser #2")

    if pump2.connect():
        # Test SCPI variants
        pump2.test_scpi_command_variants()

        # Test alternative commands
        pump2.test_alternative_commands()

        # Test set/get current
        pump2.test_set_get_current(pump2_test_currents)

        # Get status
        status2 = pump2.get_comprehensive_status()
        print_status(status2)

        pump2.disconnect()
    else:
        print("[ERROR] Could not connect to Pump Laser #2")

    print_header("Test Complete")
    print("\nSummary:")
    print("  - Verified SCPI command compatibility")
    print("  - Tested set/get current operations")
    print("  - Compared command syntax variants")
    print("\nRecommendation:")
    print("  Use the SCPI commands that showed [OK] in the tests above")
    print("  for reliable laser control in your application.")


if __name__ == "__main__":
    main()
