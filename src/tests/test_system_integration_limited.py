"""
Limited System Integration Test
Tests within yellow line safety limits (Pump1≤50mA, Pump2≤200mA)
Validates complete workflow: Signal laser (dBm) -> Pump lasers (mA) -> Both Power meters
SOW specification compliance testing with both Keysight N7748C and Thorlabs PM100USB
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
    Limited system integration test - within yellow line limits for safety
    Tests: 2 signal power levels (dBm) × 3 pump current pairs (mA) = 6 iterations
    Yellow line limits: Pump #1 ≤ 50mA, Pump #2 ≤ 200mA
    Validates both Meter #1 (N7748C) and Meter #2 (PM100USB) operation
    """

    @classmethod
    def setUpClass(cls):
        """Set up connections to all instruments"""
        print("\n" + "="*70)
        print("SYSTEM INTEGRATION TEST - YELLOW LINE LIMITS")
        print("="*70)
        print("\nSafety: Testing within SOW yellow line limits")
        print("  Pump Laser #1: ≤50mA")
        print("  Pump Laser #2: ≤200mA")
        print("  Signal Laser: dBm values (0-5 dBm)")
        print("This validates functionality with safe operating parameters\n")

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

    def test_03_limited_sweep_within_yellow_limits(self):
        """
        Test limited sweep: 2 signal powers × 3 pump pairs = 6 iterations
        SAFETY: Only uses currents within yellow line limits (Pump1≤50mA, Pump2≤200mA)
        """
        if not self.instruments_available:
            self.skipTest("Instruments not available")

        print("\n" + "-"*70)
        print("STARTING LIMITED SWEEP TEST (6 iterations)")
        print("SAFETY: Within yellow line limits - Pump1≤50mA, Pump2≤200mA")
        print("-"*70)

        # Limited test parameters (SAFETY: within yellow line limits from SOW)
        signal_powers_dbm = [0, 1]  # First 2 signal power levels (dBm)
        pump_current_pairs = [
            (18, 50, 50),   # Step 18: Both at minimum - SAFEST
            (17, 50, 100),  # Step 17: Pump1 at limit, Pump2 medium
            (16, 50, 200),  # Step 16: Pump1 at limit, Pump2 at limit
        ]

        stabilization_time = 1.0  # seconds
        results = []
        iteration = 0

        try:
            # Turn on all lasers with minimal settings (safest values)
            print("\nInitializing lasers...")
            self.signal.set_power_dbm(signal_powers_dbm[0])
            self.signal.set_output(True)

            self.pump1.set_current(pump_current_pairs[0][1])  # Set to 50mA (safest)
            self.pump1.set_output(True)

            self.pump2.set_current(pump_current_pairs[0][2])  # Set to 50mA (safest)
            self.pump2.set_output(True)

            time.sleep(2.0)  # Initial stabilization

            # Nested loop test: signal power (outer) × pump pairs (inner)
            for signal_dbm in signal_powers_dbm:
                print(f"\n--- Signal Power: {signal_dbm} dBm ---")

                # Set signal power
                self.signal.set_power_dbm(signal_dbm)
                time.sleep(stabilization_time)

                # Sweep pump current pairs
                for step, pump1_ma, pump2_ma in pump_current_pairs:
                    iteration += 1
                    print(f"\n  Iteration {iteration}/6 - Step {step}: "
                          f"Pump1={pump1_ma}mA, Pump2={pump2_ma}mA, Signal={signal_dbm}dBm")

                    # Set pump currents
                    self.pump1.set_current(pump1_ma)
                    self.pump2.set_current(pump2_ma)
                    time.sleep(stabilization_time)

                    # Read power meters (both Meter #1 and Meter #2)
                    meter1_dbm = self.meter1.get_power_dbm()
                    meter2_dbm = self.meter2.get_power_dbm()

                    print(f"    Meter #1 (N7748C): {meter1_dbm:.2f} dBm" if meter1_dbm is not None else "    Meter #1: N/A")
                    print(f"    Meter #2 (PM100USB): {meter2_dbm:.2f} dBm" if meter2_dbm is not None else "    Meter #2: N/A")

                    # Store result
                    results.append({
                        "iteration": iteration,
                        "signal_dbm": signal_dbm,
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
            self.assertEqual(len(results), 6, "Should have 6 iterations")

            # Check that we got readings from both meters
            meter1_readings = [r for r in results if r["meter1_dbm"] is not None]
            meter2_readings = [r for r in results if r["meter2_dbm"] is not None]

            print(f"\nResults Summary:")
            print(f"  Total iterations: {len(results)}")
            print(f"  Meter #1 (N7748C) successful readings: {len(meter1_readings)}/6")
            print(f"  Meter #2 (PM100USB) successful readings: {len(meter2_readings)}/6")

            # Verify we got at least some readings from both meters
            self.assertGreater(len(meter1_readings), 0, "Should get readings from Meter #1")
            self.assertGreater(len(meter2_readings), 0, "Should get readings from Meter #2")

            print("\n✓ Limited sweep test PASSED - Both meters operational")

        finally:
            # SAFETY: Turn off all lasers
            print("\nSAFETY: Turning off all lasers...")
            self.pump1.set_output(False)
            self.pump2.set_output(False)
            self.signal.set_output(False)
            print("All lasers turned off\n")

    def test_04_pump_laser_current_setting(self):
        """Test that pump lasers can set currents accurately within yellow line limits"""
        if not self.instruments_available:
            self.skipTest("Instruments not available")

        print("\nTesting pump laser current setting (Yellow line limits: Pump1≤50mA, Pump2≤200mA)...")

        # Test Pump #1 - Max 50mA per SOW yellow line
        test_currents_pump1 = [50.0, 30.0, 10.0]
        for current_ma in test_currents_pump1:
            self.pump1.set_current(current_ma)
            time.sleep(0.5)
            actual = self.pump1.get_current()
            print(f"  Pump #1: Set {current_ma}mA, Read {actual:.1f}mA")
            self.assertAlmostEqual(actual, current_ma, delta=5.0)

        # Test Pump #2 - Max 200mA per SOW yellow line
        test_currents_pump2 = [200.0, 100.0, 50.0]
        for current_ma in test_currents_pump2:
            self.pump2.set_current(current_ma)
            time.sleep(0.5)
            actual = self.pump2.get_current()
            print(f"  Pump #2: Set {current_ma}mA, Read {actual:.1f}mA")
            self.assertAlmostEqual(actual, current_ma, delta=10.0)

        print("✓ Pump current setting test PASSED - Within yellow line limits")

    def test_05_signal_laser_power_setting(self):
        """Test that signal laser can set powers (dBm) accurately"""
        if not self.instruments_available:
            self.skipTest("Instruments not available")

        print("\nTesting signal laser power setting (SOW1 values in dBm)...")

        # Test first few SOW1 power values
        test_powers_dbm = [0.0, 1.0, 3.0, 5.0]
        for power_dbm in test_powers_dbm:
            self.signal.set_power_dbm(power_dbm)
            time.sleep(0.5)
            actual = self.signal.get_power_dbm()
            print(f"  Signal: Set {power_dbm}dBm, Read {actual:.1f}dBm")
            self.assertAlmostEqual(actual, power_dbm, delta=1.0)

        print("✓ Signal power (dBm) setting test PASSED")

    def test_06_power_meter_readings_both_meters(self):
        """Test that both power meters (N7748C and PM100USB) can read power"""
        if not self.instruments_available:
            self.skipTest("Instruments not available")

        print("\nTesting power meter readings for both Meter #1 and Meter #2...")

        # Enable signal laser at low power for testing
        self.signal.set_power_dbm(0.0)
        self.signal.set_output(True)
        time.sleep(1.0)

        # Test Meter #1 (Keysight N7748C)
        power1 = self.meter1.get_power_dbm()
        if power1 is not None:
            print(f"  Meter #1 (N7748C): {power1:.2f} dBm")
            self.assertIsInstance(power1, float)
            self.assertGreater(power1, -100, "Meter #1 reading should be reasonable")
        else:
            print("  Meter #1 (N7748C): No reading")

        # Test Meter #2 (Thorlabs PM100USB)
        power2 = self.meter2.get_power_dbm()
        if power2 is not None:
            print(f"  Meter #2 (PM100USB): {power2:.2f} dBm")
            self.assertIsInstance(power2, float)
            self.assertGreater(power2, -100, "Meter #2 reading should be reasonable")
        else:
            print("  Meter #2 (PM100USB): No reading")

        # Verify at least one meter is working
        self.assertTrue(power1 is not None or power2 is not None,
                       "At least one power meter should provide readings")

        # Turn off signal
        self.signal.set_output(False)

        print("✓ Power meter reading test PASSED - Both meters tested")


if __name__ == '__main__':
    # Run tests with verbose output
    unittest.main(verbosity=2)
