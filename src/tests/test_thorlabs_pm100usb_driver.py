"""
Unit tests for ThorlabsPM100USBDriver (Meter #2)
Tests power reading and measurement compliance for SOW1 requirements
"""

import unittest
from unittest.mock import Mock, MagicMock, patch
import sys
import math
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from drivers.power_meter_driver import ThorlabsPM100USBDriver


class TestThorlabsPM100USBDriver(unittest.TestCase):
    """Unit tests for Thorlabs PM100USB Power Meter Driver (Meter #2)"""

    def setUp(self):
        """Set up test fixtures"""
        self.resource_name = "USB0::0x1313::0x8072::1905573::0::INSTR"

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_connect_success(self, mock_rm_class):
        """Test successful connection to PM100USB"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Thorlabs,PM100USB,P1905573,1.5.0"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)
        result = driver.connect()

        # Verify
        self.assertTrue(result)
        self.assertTrue(driver.is_connected)
        mock_rm.open_resource.assert_called_once_with(self.resource_name)
        mock_inst.query.assert_called_with("*IDN?")
        mock_inst.write.assert_called_with("*CLS")

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_connect_failure(self, mock_rm_class):
        """Test connection failure handling"""
        # Setup mock to raise exception
        mock_rm = Mock()
        mock_rm.open_resource.side_effect = Exception("Connection failed")
        mock_rm_class.return_value = mock_rm

        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)
        result = driver.connect()

        # Verify
        self.assertFalse(result)
        self.assertFalse(driver.is_connected)

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_get_power_w(self, mock_rm_class):
        """Test reading power in watts"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Thorlabs,PM100USB,P1905573,1.5.0",  # IDN
            "0.001"  # Power in Watts (1 mW)
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)
        driver.connect()
        power_w = driver.get_power_w()

        # Verify
        self.assertIsNotNone(power_w)
        self.assertAlmostEqual(power_w, 0.001, places=6)
        mock_inst.query.assert_any_call(":MEASURE:POWER?")

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_get_power_mw(self, mock_rm_class):
        """Test reading power in milliwatts"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Thorlabs,PM100USB,P1905573,1.5.0",  # IDN
            "0.001"  # Power in Watts (1 mW)
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)
        driver.connect()
        power_mw = driver.get_power_mw()

        # Verify
        self.assertIsNotNone(power_mw)
        self.assertAlmostEqual(power_mw, 1.0, places=3)

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_get_power_dbm(self, mock_rm_class):
        """Test reading power in dBm"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Thorlabs,PM100USB,P1905573,1.5.0",  # IDN
            "0.001"  # Power in Watts (1 mW = 0 dBm)
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)
        driver.connect()
        power_dbm = driver.get_power_dbm()

        # Verify
        self.assertIsNotNone(power_dbm)
        self.assertAlmostEqual(power_dbm, 0.0, places=1)  # 1 mW = 0 dBm

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_get_power_dbm_various_levels(self, mock_rm_class):
        """Test reading various power levels in dBm"""
        test_cases = [
            (0.001, 0.0),      # 1 mW = 0 dBm
            (0.010, 10.0),     # 10 mW = 10 dBm
            (0.0001, -10.0),   # 0.1 mW = -10 dBm
            (0.100, 20.0),     # 100 mW = 20 dBm
        ]

        for power_w, expected_dbm in test_cases:
            # Setup mock
            mock_rm = Mock()
            mock_inst = Mock()
            mock_inst.query.side_effect = [
                "Thorlabs,PM100USB,P1905573,1.5.0",  # IDN
                str(power_w)  # Power in Watts
            ]
            mock_rm.open_resource.return_value = mock_inst
            mock_rm_class.return_value = mock_rm

            # Test
            driver = ThorlabsPM100USBDriver(self.resource_name)
            driver.connect()
            power_dbm = driver.get_power_dbm()

            # Verify
            self.assertIsNotNone(power_dbm)
            self.assertAlmostEqual(power_dbm, expected_dbm, places=1)

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_get_power_dbm_zero_power(self, mock_rm_class):
        """Test reading zero or negative power"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Thorlabs,PM100USB,P1905573,1.5.0",  # IDN
            "0.0"  # Zero power
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)
        driver.connect()
        power_dbm = driver.get_power_dbm()

        # Verify - should return None for invalid power
        self.assertIsNone(power_dbm)

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_set_wavelength(self, mock_rm_class):
        """Test setting wavelength for power correction"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Thorlabs,PM100USB,P1905573,1.5.0"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)
        driver.connect()
        result = driver.set_wavelength(1550.0)

        # Verify
        self.assertTrue(result)
        mock_inst.write.assert_any_call(":SENSE:CORRECTION:WAVELENGTH 1550.0")

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_get_status(self, mock_rm_class):
        """Test getting comprehensive status"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Thorlabs,PM100USB,P1905573,1.5.0",  # IDN (connect)
            "0.001",  # Power for get_power_dbm
            "0.001",  # Power for get_power_mw
            "Thorlabs,PM100USB,P1905573,1.5.0"  # IDN (status)
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)
        driver.connect()
        status = driver.get_status()

        # Verify
        self.assertTrue(status["connected"])
        self.assertEqual(status["type"], "PM100USB")
        self.assertIsNotNone(status["power_dbm"])
        self.assertIsNotNone(status["power_mw"])
        self.assertIn("Thorlabs", status["identity"])

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_get_identity(self, mock_rm_class):
        """Test getting instrument identity"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        idn_string = "Thorlabs,PM100USB,P1905573,1.5.0"
        mock_inst.query.side_effect = [idn_string, idn_string]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)
        driver.connect()
        identity = driver.get_identity()

        # Verify
        self.assertEqual(identity, idn_string)

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_disconnect(self, mock_rm_class):
        """Test disconnecting from power meter"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Thorlabs,PM100USB,P1905573,1.5.0"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)
        driver.connect()
        driver.disconnect()

        # Verify
        self.assertFalse(driver.is_connected)
        self.assertIsNone(driver.instrument)
        mock_inst.close.assert_called_once()

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_operations_when_not_connected(self, mock_rm_class):
        """Test that operations fail gracefully when not connected"""
        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)

        # Verify all operations return appropriate failure values
        self.assertIsNone(driver.get_power_w())
        self.assertIsNone(driver.get_power_mw())
        self.assertIsNone(driver.get_power_dbm())
        self.assertFalse(driver.set_wavelength(1550.0))
        self.assertEqual(driver.get_identity(), "Not Connected")

        status = driver.get_status()
        self.assertFalse(status["connected"])
        self.assertIsNone(status["power_dbm"])

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_read_error_handling(self, mock_rm_class):
        """Test error handling during power reading"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Thorlabs,PM100USB,P1905573,1.5.0",  # IDN
            Exception("Read error")  # Power read fails
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)
        driver.connect()
        power_w = driver.get_power_w()

        # Verify - should return None on error
        self.assertIsNone(power_w)

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_find_pm100usb(self, mock_rm_class):
        """Test finding PM100USB power meter"""
        # Setup mock
        mock_rm = Mock()
        mock_rm.list_resources.return_value = [
            "USB0::0x1313::0x8072::1905573::0::INSTR",  # PM100USB
            "USB0::0x1313::0x804F::M01093719::INSTR",   # Not PM100USB
            "GPIB0::20::INSTR"                          # Not USB
        ]
        mock_rm_class.return_value = mock_rm

        # Test
        address = ThorlabsPM100USBDriver.find_pm100usb()

        # Verify - should find the PM100USB (0x8072 product ID)
        self.assertEqual(address, "USB0::0x1313::0x8072::1905573::0::INSTR")

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_multiple_readings(self, mock_rm_class):
        """Test taking multiple sequential readings (as in 130-iteration test)"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()

        # Generate responses for multiple readings
        responses = ["Thorlabs,PM100USB,P1905573,1.5.0"]  # IDN
        num_readings = 10
        for i in range(num_readings):
            responses.append(str(0.001 * (i + 1)))  # Varying power values

        mock_inst.query.side_effect = responses
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)
        driver.connect()

        # Take multiple readings
        readings = []
        for i in range(num_readings):
            power_dbm = driver.get_power_dbm()
            self.assertIsNotNone(power_dbm)
            readings.append(power_dbm)

        # Verify all readings were successful
        self.assertEqual(len(readings), num_readings)
        # Verify readings are increasing (as power increased)
        for i in range(1, num_readings):
            self.assertGreater(readings[i], readings[i-1])

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_wavelength_setting_error_handling(self, mock_rm_class):
        """Test error handling when setting wavelength"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Thorlabs,PM100USB,P1905573,1.5.0"
        mock_inst.write.side_effect = [None, Exception("Write error")]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = ThorlabsPM100USBDriver(self.resource_name)
        driver.connect()
        result = driver.set_wavelength(1550.0)

        # Verify - should return False on error
        self.assertFalse(result)


if __name__ == '__main__':
    unittest.main()
