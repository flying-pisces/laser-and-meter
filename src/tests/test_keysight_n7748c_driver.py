"""
Unit tests for KeysightN7748CDriver (Meter #1)
Tests power reading and measurement compliance for SOW1 requirements
"""

import unittest
from unittest.mock import Mock, MagicMock, patch
import sys
import math
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from drivers.power_meter_driver import KeysightN7748CDriver


class TestKeysightN7748CDriver(unittest.TestCase):
    """Unit tests for Keysight N7748C Power Meter Driver (Meter #1)"""

    def setUp(self):
        """Set up test fixtures"""
        self.resource_name = "TCPIP0::K-N7748C-00152::inst0::INSTR"
        self.channel = 1

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_connect_success(self, mock_rm_class):
        """Test successful connection to N7748C"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Keysight Technologies,N7748C,MY12345678,A.01.00"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = KeysightN7748CDriver(self.resource_name, self.channel)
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
        driver = KeysightN7748CDriver(self.resource_name, self.channel)
        result = driver.connect()

        # Verify
        self.assertFalse(result)
        self.assertFalse(driver.is_connected)

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_get_power_dbm_positive_value(self, mock_rm_class):
        """Test reading power in dBm (positive value)"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Keysight Technologies,N7748C,MY12345678,A.01.00",  # IDN
            "0.001"  # Power in Watts (1 mW = 0 dBm)
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = KeysightN7748CDriver(self.resource_name, self.channel)
        driver.connect()
        power_dbm = driver.get_power_dbm()

        # Verify
        self.assertIsNotNone(power_dbm)
        self.assertAlmostEqual(power_dbm, 0.0, places=1)  # 1 mW = 0 dBm
        mock_inst.query.assert_any_call(f":READ:CHAN{self.channel}:POW?")

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_get_power_dbm_various_levels(self, mock_rm_class):
        """Test reading various power levels"""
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
                "Keysight Technologies,N7748C,MY12345678,A.01.00",  # IDN
                str(power_w)  # Power in Watts
            ]
            mock_rm.open_resource.return_value = mock_inst
            mock_rm_class.return_value = mock_rm

            # Test
            driver = KeysightN7748CDriver(self.resource_name, self.channel)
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
            "Keysight Technologies,N7748C,MY12345678,A.01.00",  # IDN
            "0.0"  # Zero power
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = KeysightN7748CDriver(self.resource_name, self.channel)
        driver.connect()
        power_dbm = driver.get_power_dbm()

        # Verify - should return None for invalid power
        self.assertIsNone(power_dbm)

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_get_power_mw(self, mock_rm_class):
        """Test reading power in milliwatts"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Keysight Technologies,N7748C,MY12345678,A.01.00",  # IDN
            "0.010"  # 10 mW
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = KeysightN7748CDriver(self.resource_name, self.channel)
        driver.connect()
        power_mw = driver.get_power_mw()

        # Verify
        self.assertIsNotNone(power_mw)
        self.assertAlmostEqual(power_mw, 10.0, places=1)

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_channel_selection(self, mock_rm_class):
        """Test that different channels are properly addressed"""
        for channel in [1, 2, 3, 4]:
            # Setup mock
            mock_rm = Mock()
            mock_inst = Mock()
            mock_inst.query.side_effect = [
                "Keysight Technologies,N7748C,MY12345678,A.01.00",  # IDN
                "0.001"  # Power
            ]
            mock_rm.open_resource.return_value = mock_inst
            mock_rm_class.return_value = mock_rm

            # Test
            driver = KeysightN7748CDriver(self.resource_name, channel)
            driver.connect()
            power_dbm = driver.get_power_dbm()

            # Verify correct channel was queried
            mock_inst.query.assert_any_call(f":READ:CHAN{channel}:POW?")

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_get_status(self, mock_rm_class):
        """Test getting comprehensive status"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Keysight Technologies,N7748C,MY12345678,A.01.00",  # IDN (connect)
            "0.001",  # Power for get_power_dbm
            "0.001"   # Power for get_power_mw
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = KeysightN7748CDriver(self.resource_name, self.channel)
        driver.connect()
        status = driver.get_status()

        # Verify
        self.assertTrue(status["connected"])
        self.assertEqual(status["type"], "N7748C")
        self.assertEqual(status["channel"], self.channel)
        self.assertIsNotNone(status["power_dbm"])
        self.assertIsNotNone(status["power_mw"])

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_get_identity(self, mock_rm_class):
        """Test getting instrument identity"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        idn_string = "Keysight Technologies,N7748C,MY12345678,A.01.00"
        mock_inst.query.side_effect = [idn_string, idn_string]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = KeysightN7748CDriver(self.resource_name, self.channel)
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
        mock_inst.query.return_value = "Keysight Technologies,N7748C,MY12345678,A.01.00"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = KeysightN7748CDriver(self.resource_name, self.channel)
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
        driver = KeysightN7748CDriver(self.resource_name, self.channel)

        # Verify all operations return appropriate failure values
        self.assertIsNone(driver.get_power_dbm())
        self.assertIsNone(driver.get_power_mw())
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
            "Keysight Technologies,N7748C,MY12345678,A.01.00",  # IDN
            Exception("Read error")  # Power read fails
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = KeysightN7748CDriver(self.resource_name, self.channel)
        driver.connect()
        power_dbm = driver.get_power_dbm()

        # Verify - should return None on error
        self.assertIsNone(power_dbm)

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_display_name_parsing(self, mock_rm_class):
        """Test that display name is properly parsed from resource string"""
        # Test
        driver = KeysightN7748CDriver(self.resource_name, self.channel)

        # Verify
        self.assertEqual(driver.display_name, "K-N7748C-00152")

    @patch('drivers.power_meter_driver.pyvisa.ResourceManager')
    def test_multiple_readings(self, mock_rm_class):
        """Test taking multiple sequential readings (as in 130-iteration test)"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()

        # Generate responses for multiple readings
        responses = ["Keysight Technologies,N7748C,MY12345678,A.01.00"]  # IDN
        num_readings = 10
        for i in range(num_readings):
            responses.append(str(0.001 * (i + 1)))  # Varying power values

        mock_inst.query.side_effect = responses
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = KeysightN7748CDriver(self.resource_name, self.channel)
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


if __name__ == '__main__':
    unittest.main()
