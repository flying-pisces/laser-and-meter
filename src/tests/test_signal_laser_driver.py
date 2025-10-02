"""
Unit tests for SignalLaserDriver
Tests power setting, wavelength control, and SOW1 compliance
"""

import unittest
from unittest.mock import Mock, MagicMock, patch
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from drivers.signal_laser_driver import SignalLaserDriver


class TestSignalLaserDriver(unittest.TestCase):
    """Unit tests for Signal Laser Driver (HP8164A)"""

    def setUp(self):
        """Set up test fixtures"""
        self.resource_name = "GPIB0::20::INSTR"

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_connect_success(self, mock_rm_class):
        """Test successful connection to signal laser"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Hewlett-Packard,8164A,US12345678,A.01.00"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        result = driver.connect()

        # Verify
        self.assertTrue(result)
        self.assertTrue(driver.is_connected)
        mock_rm.open_resource.assert_called_once_with(self.resource_name)
        mock_inst.query.assert_called_with("*IDN?")
        mock_inst.write.assert_called_with("*CLS")

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_connect_failure(self, mock_rm_class):
        """Test connection failure handling"""
        # Setup mock to raise exception
        mock_rm = Mock()
        mock_rm.open_resource.side_effect = Exception("Connection failed")
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        result = driver.connect()

        # Verify
        self.assertFalse(result)
        self.assertFalse(driver.is_connected)

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_set_power_sow1_values(self, mock_rm_class):
        """Test setting all SOW1 power values (0, 1, 3, 5, 7, 9, 11, 13, 15, 17 dBm)"""
        # SOW1 power values
        sow1_powers = [0, 1, 3, 5, 7, 9, 11, 13, 15, 17]

        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Hewlett-Packard,8164A,US12345678,A.01.00",  # IDN
            *[str(power) for power in sow1_powers]  # Power readbacks
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        driver.connect()

        # Test each SOW1 power value
        for power_dbm in sow1_powers:
            result = driver.set_power_dbm(power_dbm)
            self.assertTrue(result)

            # Verify SCPI command was called correctly
            expected_cmd = f":SOURCE0:POWER {power_dbm}DBM"
            mock_inst.write.assert_any_call(expected_cmd)

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_set_power_with_slot(self, mock_rm_class):
        """Test setting power with specific slot number"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Hewlett-Packard,8164A,US12345678,A.01.00",  # IDN
            "7.0"  # Power readback
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        driver.connect()
        result = driver.set_power_dbm(7.0, slot=1)

        # Verify
        self.assertTrue(result)
        mock_inst.write.assert_any_call(":SOURCE1:POWER 7.0DBM")

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_get_power_dbm(self, mock_rm_class):
        """Test reading power setting"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Hewlett-Packard,8164A,US12345678,A.01.00",  # IDN
            "9.0"  # Power in dBm
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        driver.connect()
        power = driver.get_power_dbm()

        # Verify
        self.assertAlmostEqual(power, 9.0, places=1)
        mock_inst.query.assert_any_call(":SOURCE0:POWER?")

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_set_wavelength(self, mock_rm_class):
        """Test setting wavelength"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Hewlett-Packard,8164A,US12345678,A.01.00"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        driver.connect()
        result = driver.set_wavelength_nm(1550.0)

        # Verify
        self.assertTrue(result)
        # Wavelength should be converted from nm to m
        expected_cmd = f":SOURCE0:WAVELENGTH {1550.0 * 1e-9}"
        mock_inst.write.assert_any_call(expected_cmd)

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_get_wavelength(self, mock_rm_class):
        """Test reading wavelength"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Hewlett-Packard,8164A,US12345678,A.01.00",  # IDN
            str(1550.0 * 1e-9)  # Wavelength in meters
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        driver.connect()
        wavelength = driver.get_wavelength_nm()

        # Verify
        self.assertAlmostEqual(wavelength, 1550.0, places=1)
        mock_inst.query.assert_any_call(":SOURCE0:WAVELENGTH?")

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_set_output_on(self, mock_rm_class):
        """Test enabling laser output"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Hewlett-Packard,8164A,US12345678,A.01.00"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        driver.connect()
        result = driver.set_output(True)

        # Verify
        self.assertTrue(result)
        mock_inst.write.assert_any_call(":OUTPUT0 1")

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_set_output_off(self, mock_rm_class):
        """Test disabling laser output"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Hewlett-Packard,8164A,US12345678,A.01.00"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        driver.connect()
        result = driver.set_output(False)

        # Verify
        self.assertTrue(result)
        mock_inst.write.assert_any_call(":OUTPUT0 0")

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_get_output_state(self, mock_rm_class):
        """Test reading output state"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Hewlett-Packard,8164A,US12345678,A.01.00",  # IDN
            "1"  # Output state ON
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        driver.connect()
        state = driver.get_output_state()

        # Verify
        self.assertTrue(state)
        mock_inst.query.assert_any_call(":OUTPUT0?")

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_get_status(self, mock_rm_class):
        """Test getting comprehensive status"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Hewlett-Packard,8164A,US12345678,A.01.00",  # IDN (connect)
            "9.0",  # Power
            str(1550.0 * 1e-9),  # Wavelength
            "1",  # Output state
            "Hewlett-Packard,8164A,US12345678,A.01.00"  # IDN (status)
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        driver.connect()
        status = driver.get_status()

        # Verify
        self.assertTrue(status["connected"])
        self.assertAlmostEqual(status["power_dbm"], 9.0, places=1)
        self.assertAlmostEqual(status["wavelength_nm"], 1550.0, places=1)
        self.assertTrue(status["output_enabled"])
        self.assertIn("8164", status["identity"])

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_disconnect(self, mock_rm_class):
        """Test disconnecting from laser"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Hewlett-Packard,8164A,US12345678,A.01.00"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        driver.connect()
        driver.disconnect()

        # Verify
        self.assertFalse(driver.is_connected)
        self.assertIsNone(driver.instrument)
        mock_inst.write.assert_any_call(":OUTPUT0 0")  # Should turn off before disconnect
        mock_inst.close.assert_called_once()

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_operations_when_not_connected(self, mock_rm_class):
        """Test that operations fail gracefully when not connected"""
        # Test
        driver = SignalLaserDriver(self.resource_name)

        # Verify all operations return appropriate failure values
        self.assertFalse(driver.set_power_dbm(9.0))
        self.assertEqual(driver.get_power_dbm(), 0.0)
        self.assertFalse(driver.set_wavelength_nm(1550.0))
        self.assertEqual(driver.get_wavelength_nm(), 0.0)
        self.assertFalse(driver.set_output(True))
        self.assertFalse(driver.get_output_state())

        status = driver.get_status()
        self.assertFalse(status["connected"])
        self.assertEqual(status["power_dbm"], 0.0)

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_find_hp8164a(self, mock_rm_class):
        """Test finding HP8164A on available interfaces"""
        # Setup mock
        mock_rm = Mock()
        mock_rm.list_resources.return_value = [
            "GPIB0::20::INSTR",
            "GPIB0::21::INSTR",
            "USB0::0x1313::0x804F::M01093719::INSTR"
        ]

        # Mock opening resources
        def open_resource_side_effect(resource):
            mock_inst = Mock()
            if resource == "GPIB0::20::INSTR":
                mock_inst.query.return_value = "Hewlett-Packard,8164A,US12345678,A.01.00"
            else:
                mock_inst.query.side_effect = Exception("Not found")
            return mock_inst

        mock_rm.open_resource.side_effect = open_resource_side_effect
        mock_rm_class.return_value = mock_rm

        # Test
        address = SignalLaserDriver.find_hp8164a()

        # Verify
        self.assertEqual(address, "GPIB0::20::INSTR")

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_full_sow1_sequence(self, mock_rm_class):
        """Test complete SOW1 power sweep sequence"""
        sow1_powers = [0, 1, 3, 5, 7, 9, 11, 13, 15, 17]

        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()

        # Generate query responses - need two responses per power (set + get)
        query_responses = ["Hewlett-Packard,8164A,US12345678,A.01.00"]
        for power in sow1_powers:
            query_responses.append(str(power))  # Power readback after set
            query_responses.append(str(power))  # Power readback from get_power_dbm

        mock_inst.query.side_effect = query_responses
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        driver.connect()

        # Perform complete sweep
        for power_dbm in sow1_powers:
            result = driver.set_power_dbm(power_dbm)
            self.assertTrue(result)
            actual_power = driver.get_power_dbm()
            self.assertAlmostEqual(actual_power, power_dbm, places=1)

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_set_and_read_power_dbm_all_sow_values(self, mock_rm_class):
        """Test set power dBm and read back for all SOW1 values"""
        # SOW1: Signal laser power settings in dBm
        sow1_powers_dbm = [0, 1, 3, 5, 7, 9, 11, 13, 15, 17]

        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()

        # Create query side effects for connect + set/get operations
        query_responses = ["Hewlett-Packard,8164A,US12345678,A.01.00"]  # IDN
        for power_dbm in sow1_powers_dbm:
            query_responses.append(str(power_dbm))  # Readback after set
            query_responses.append(str(power_dbm))  # Readback from get_power_dbm

        mock_inst.query.side_effect = query_responses
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        driver.connect()

        # Test each power value: set and verify readback
        for power_dbm in sow1_powers_dbm:
            # Set power
            result = driver.set_power_dbm(power_dbm)
            self.assertTrue(result, f"Failed to set {power_dbm}dBm")

            # Read back power
            readback_dbm = driver.get_power_dbm()
            self.assertAlmostEqual(readback_dbm, power_dbm, places=1,
                                 msg=f"Readback mismatch: set {power_dbm}dBm, got {readback_dbm}dBm")

    @patch('drivers.signal_laser_driver.pyvisa.ResourceManager')
    def test_set_and_read_power_dbm_edge_cases(self, mock_rm_class):
        """Test set power dBm and read back for edge cases"""
        # Test edge cases: negative, zero, fractional values
        test_powers = [-10.0, -5.5, 0.0, 0.5, 10.5, 17.0]

        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()

        # Create query side effects for connect + set/get operations
        query_responses = ["Hewlett-Packard,8164A,US12345678,A.01.00"]  # IDN
        for power_dbm in test_powers:
            query_responses.append(str(power_dbm))  # Readback after set
            query_responses.append(str(power_dbm))  # Readback from get_power_dbm

        mock_inst.query.side_effect = query_responses
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = SignalLaserDriver(self.resource_name)
        driver.connect()

        # Test each power value: set and verify readback
        for power_dbm in test_powers:
            # Set power
            result = driver.set_power_dbm(power_dbm)
            self.assertTrue(result, f"Failed to set {power_dbm}dBm")

            # Read back power
            readback_dbm = driver.get_power_dbm()
            self.assertAlmostEqual(readback_dbm, power_dbm, places=1,
                                 msg=f"Readback mismatch: set {power_dbm}dBm, got {readback_dbm}dBm")


if __name__ == '__main__':
    unittest.main()
