"""
Limited System Integration Test
Tests first 2 steps only for safety (avoid high current)
Validates complete workflow: Signal laser -> Pump lasers -> Power meters
"""

import unittest
import sys
import time
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from drivers.pump_laser_driver import PumpLaserDriver
from drivers.signal_laser_driver import SignalLaserDriver
from drivers.power_meter_driver import KeysightN7748CDriver, ThorlabsPM100USBDriver
from config.instrument_addresses import INSTRUMENT_ADDRESSES


class TestSystemIntegrationLimited(unittest.TestCase):
    """
    Limited system integration test - 2 steps only for safety
    Tests: 2 signal power levels × 2 pump current steps = 4 iterations
    """

    @classmethod
    def setUpClass(cls):
        """Set up connections to all instruments"""
        print("\n" + "="*70)
        print("SYSTEM INTEGRATION TEST - LIMITED (2 STEPS ONLY)")
        print("="*70)
        print("\nSafety: Testing only first 2 current steps (100mA, 200mA)")
        print("This validates functionality without engaging high currents\n")

        cls.instruments_available = True
        cls.pump1 = None
        cls.pump2 = None
        cls.signal = None
        cls.meter1 = None
        cls.meter2 = None

        # Try to connect to all instruments
        try:
            # Connect Pump Laser #1
            print("Connecting to Pump Laser #1...")
            cls.pump1 = PumpLaserDriver(
                INSTRUMENT_ADDRESSES["pump_laser_1"],
                "pump1"
            )
            if not cls.pump1.connect():
                print("  WARNING: Pump Laser #1 not available")
                cls.instruments_available = False

            # Connect Pump Laser #2
            print("Connecting to Pump Laser #2...")
            cls.pump2 = PumpLaserDriver(
                INSTRUMENT_ADDRESSES["pump_laser_2"],
                "pump2"
            )
            if not cls.pump2.connect():
                print("  WARNING: Pump Laser #2 not available")
                cls.instruments_available = False

            # Connect Signal Laser
            print("Connecting to Signal Laser...")
            cls.signal = SignalLaserDriver(
                INSTRUMENT_ADDRESSES["signal_laser"]
            )
            if not cls.signal.connect():
                print("  WARNING: Signal Laser not available")
                cls.instruments_available = False

            # Connect Meter #1 (N7748C)
            print("Connecting to Power Meter #1 (N7748C)...")
            cls.meter1 = KeysightN7748CDriver(
                INSTRUMENT_ADDRESSES["power_meter_1"],
                channel=1
            )
            if not cls.meter1.connect():
                print("  WARNING: Power Meter #1 not available")
                cls.instruments_available = False

            # Connect Meter #2 (PM100USB)
            print("Connecting to Power Meter #2 (PM100USB)...")
            cls.meter2 = ThorlabsPM100USBDriver(
                INSTRUMENT_ADDRESSES["power_meter_2"]
            )
            if not cls.meter2.connect():
                print("  WARNING: Power Meter #2 not available")
                cls.instruments_available = False

        except Exception as e:
            print(f"ERROR during setup: {e}")
            cls.instruments_available = False

        if not cls.instruments_available:
            print("\n" + "!"*70)
            print("WARNING: Not all instruments available - tests will be skipped")
            print("!"*70 + "\n")

    @classmethod
    def tearDownClass(cls):
        """Disconnect all instruments"""
        print("\nDisconnecting instruments...")

        if cls.pump1:
            cls.pump1.set_output(False)  # Safety: turn off
            cls.pump1.disconnect()

        if cls.pump2:
            cls.pump2.set_output(False)  # Safety: turn off
            cls.pump2.disconnect()

        if cls.signal:
            cls.signal.set_output(False)  # Safety: turn off
            cls.signal.disconnect()

        if cls.meter1:
            cls.meter1.disconnect()

        if cls.meter2:
            cls.meter2.disconnect()

        print("All instruments disconnected\n")

    def test_01_instrument_connections(self):
        """Test that all instruments are connected"""
        if not self.instruments_available:
            self.skipTest("Instruments not available")

        self.assertTrue(self.pump1.is_connected, "Pump Laser #1 not connected")
        self.assertTrue(self.pump2.is_connected, "Pump Laser #2 not connected")
        self.assertTrue(self.signal.is_connected, "Signal Laser not connected")
        self.assertTrue(self.meter1.is_connected, "Power Meter #1 not connected")
        self.assertTrue(self.meter2.is_connected, "Power Meter #2 not connected")
        print("✓ All instruments connected")

    def test_02_instrument_identities(self):
        """Test that all instruments report correct identities"""
        if not self.instruments_available:
            self.skipTest("Instruments not available")

        pump1_idn = self.pump1.get_identity()
        pump2_idn = self.pump2.get_identity()
        signal_idn = self.signal.get_identity()
        meter1_idn = self.meter1.get_identity()
        meter2_idn = self.meter2.get_identity()

        print(f"\nInstrument Identities:")
        print(f"  Pump #1: {pump1_idn}")
        print(f"  Pump #2: {pump2_idn}")
        print(f"  Signal:  {signal_idn}")
        print(f"  Meter #1: {meter1_idn}")
        print(f"  Meter #2: {meter2_idn}")

        self.assertIn("Thorlabs", pump1_idn)
        self.assertIn("Thorlabs", pump2_idn)
        self.assertTrue("8164" in signal_idn or "HP" in signal_idn or "Agilent" in signal_idn)
        self.assertIn("N7748C", meter1_idn)
        self.assertIn("PM100USB", meter2_idn)

    def test_03_limited_sweep_first_2_steps(self):
        """
        Test limited sweep: 2 signal powers × 2 pump currents = 4 iterations
        SAFETY: Only uses first 2 current steps (100mA, 200mA)
        """
        if not self.instruments_available:
            self.skipTest("Instruments not available")

        print("\n" + "-"*70)
        print("STARTING LIMITED SWEEP TEST (4 iterations)")
        print("-"*70)

        # Limited test parameters (SAFETY: first 2 steps only)
        signal_powers = [0, 1]  # First 2 signal power levels (dBm)
        pump_currents = [
            (13, 100, 100),  # Step 13: 100mA for both pumps (LOWEST, SAFEST)
            (12, 200, 200),  # Step 12: 200mA for both pumps
        ]

        stabilization_time = 1.0  # seconds
        results = []
        iteration = 0

        try:
            # Turn on all lasers with minimal settings
            print("\nInitializing lasers...")
            self.signal.set_power_dbm(signal_powers[0])
            self.signal.set_output(True)

            self.pump1.set_current(pump_currents[0][1])  # Set to 100mA (safest)
            self.pump1.set_output(True)

            self.pump2.set_current(pump_currents[0][2])  # Set to 100mA (safest)
            self.pump2.set_output(True)

            time.sleep(2.0)  # Initial stabilization

            # Nested loop test: signal power (outer) × pump currents (inner)
            for signal_power in signal_powers:
                print(f"\n--- Signal Power: {signal_power} dBm ---")

                # Set signal power
                self.signal.set_power_dbm(signal_power)
                time.sleep(stabilization_time)

                # Sweep pump currents
                for step, pump1_ma, pump2_ma in pump_currents:
                    iteration += 1
                    print(f"\n  Iteration {iteration}/4 - Step {step}: "
                          f"Pump1={pump1_ma}mA, Pump2={pump2_ma}mA")

                    # Set pump currents
                    self.pump1.set_current(pump1_ma)
                    self.pump2.set_current(pump2_ma)
                    time.sleep(stabilization_time)

                    # Read power meters
                    meter1_dbm = self.meter1.get_power_dbm()
                    meter2_dbm = self.meter2.get_power_dbm()

                    print(f"    Meter #1: {meter1_dbm:.2f} dBm" if meter1_dbm else "    Meter #1: N/A")
                    print(f"    Meter #2: {meter2_dbm:.2f} dBm" if meter2_dbm else "    Meter #2: N/A")

                    # Store result
                    results.append({
                        "iteration": iteration,
                        "signal_dbm": signal_power,
                        "step": step,
                        "pump1_ma": pump1_ma,
                        "pump2_ma": pump2_ma,
                        "meter1_dbm": meter1_dbm,
                        "meter2_dbm": meter2_dbm
                    })

            print("\n" + "-"*70)
            print("LIMITED SWEEP COMPLETED SUCCESSFULLY")
            print("-"*70)

            # Validate results
            self.assertEqual(len(results), 4, "Should have 4 iterations")

            # Check that we got readings from both meters
            meter1_readings = [r for r in results if r["meter1_dbm"] is not None]
            meter2_readings = [r for r in results if r["meter2_dbm"] is not None]

            print(f"\nResults Summary:")
            print(f"  Total iterations: {len(results)}")
            print(f"  Meter #1 successful readings: {len(meter1_readings)}/4")
            print(f"  Meter #2 successful readings: {len(meter2_readings)}/4")

            # Verify we got at least some readings
            self.assertGreater(len(meter1_readings), 0, "Should get readings from Meter #1")
            self.assertGreater(len(meter2_readings), 0, "Should get readings from Meter #2")

            print("\n✓ Limited sweep test PASSED")

        finally:
            # SAFETY: Turn off all lasers
            print("\nSAFETY: Turning off all lasers...")
            self.pump1.set_output(False)
            self.pump2.set_output(False)
            self.signal.set_output(False)
            print("All lasers turned off\n")

    def test_04_pump_laser_current_setting(self):
        """Test that pump lasers can set currents accurately (first 2 steps only)"""
        if not self.instruments_available:
            self.skipTest("Instruments not available")

        print("\nTesting pump laser current setting (SAFE: 100mA, 200mA only)...")

        # Test Pump #1
        self.pump1.set_current(100.0)
        time.sleep(0.5)
        actual1 = self.pump1.get_current()
        print(f"  Pump #1: Set 100mA, Read {actual1:.1f}mA")
        self.assertAlmostEqual(actual1, 100.0, delta=10.0)

        self.pump1.set_current(200.0)
        time.sleep(0.5)
        actual1 = self.pump1.get_current()
        print(f"  Pump #1: Set 200mA, Read {actual1:.1f}mA")
        self.assertAlmostEqual(actual1, 200.0, delta=10.0)

        # Test Pump #2
        self.pump2.set_current(100.0)
        time.sleep(0.5)
        actual2 = self.pump2.get_current()
        print(f"  Pump #2: Set 100mA, Read {actual2:.1f}mA")
        self.assertAlmostEqual(actual2, 100.0, delta=10.0)

        self.pump2.set_current(200.0)
        time.sleep(0.5)
        actual2 = self.pump2.get_current()
        print(f"  Pump #2: Set 200mA, Read {actual2:.1f}mA")
        self.assertAlmostEqual(actual2, 200.0, delta=10.0)

        print("✓ Pump current setting test PASSED")

    def test_05_signal_laser_power_setting(self):
        """Test that signal laser can set powers accurately (first 2 steps only)"""
        if not self.instruments_available:
            self.skipTest("Instruments not available")

        print("\nTesting signal laser power setting (0dBm, 1dBm)...")

        # Test 0 dBm
        self.signal.set_power_dbm(0.0)
        time.sleep(0.5)
        actual = self.signal.get_power_dbm()
        print(f"  Set 0dBm, Read {actual:.1f}dBm")
        self.assertAlmostEqual(actual, 0.0, delta=1.0)

        # Test 1 dBm
        self.signal.set_power_dbm(1.0)
        time.sleep(0.5)
        actual = self.signal.get_power_dbm()
        print(f"  Set 1dBm, Read {actual:.1f}dBm")
        self.assertAlmostEqual(actual, 1.0, delta=1.0)

        print("✓ Signal power setting test PASSED")

    def test_06_power_meter_readings(self):
        """Test that power meters can read power"""
        if not self.instruments_available:
            self.skipTest("Instruments not available")

        print("\nTesting power meter readings...")

        # Enable signal laser at low power for testing
        self.signal.set_power_dbm(0.0)
        self.signal.set_output(True)
        time.sleep(1.0)

        # Test Meter #1
        power1 = self.meter1.get_power_dbm()
        if power1 is not None:
            print(f"  Meter #1: {power1:.2f} dBm")
            self.assertIsInstance(power1, float)
        else:
            print("  Meter #1: No reading")

        # Test Meter #2
        power2 = self.meter2.get_power_dbm()
        if power2 is not None:
            print(f"  Meter #2: {power2:.2f} dBm")
            self.assertIsInstance(power2, float)
        else:
            print("  Meter #2: No reading")

        # Turn off signal
        self.signal.set_output(False)

        print("✓ Power meter reading test PASSED")


if __name__ == '__main__':
    # Run tests with verbose output
    unittest.main(verbosity=2)
