"""
Unit tests for PumpLaserDriver
Tests current setting, output control, and SOW0 compliance
"""

import unittest
from unittest.mock import Mock, MagicMock, patch
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from drivers.pump_laser_driver import PumpLaserDriver


class TestPumpLaserDriver(unittest.TestCase):
    """Unit tests for Pump Laser Driver"""

    def setUp(self):
        """Set up test fixtures"""
        self.resource_name = "USB0::0x1313::0x804F::M01093719::INSTR"
        self.laser_id = "laser1"

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_connect_success(self, mock_rm_class):
        """Test successful connection to pump laser"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Thorlabs,CLD1015,M01093719,1.0.0"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = PumpLaserDriver(self.resource_name, self.laser_id)
        result = driver.connect()

        # Verify
        self.assertTrue(result)
        self.assertTrue(driver.is_connected)
        mock_rm.open_resource.assert_called_once_with(self.resource_name)
        mock_inst.query.assert_called_with("*IDN?")
        mock_inst.write.assert_called_with("*CLS")

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_connect_failure(self, mock_rm_class):
        """Test connection failure handling"""
        # Setup mock to raise exception
        mock_rm = Mock()
        mock_rm.open_resource.side_effect = Exception("Connection failed")
        mock_rm_class.return_value = mock_rm

        # Test
        driver = PumpLaserDriver(self.resource_name, self.laser_id)
        result = driver.connect()

        # Verify
        self.assertFalse(result)
        self.assertFalse(driver.is_connected)

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_set_current_sow0_values(self, mock_rm_class):
        """Test setting all SOW0 current values for Pump Laser #1"""
        # SOW0 current values for Pump Laser #1
        sow0_currents_laser1 = [
            1411, 1200, 1100, 1000, 900, 800, 700,
            600, 512, 400, 300, 200, 100
        ]

        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Thorlabs,CLD1015,M01093719,1.0.0",  # IDN
            *[str(current / 1000.0) for current in sow0_currents_laser1]  # Current readbacks
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = PumpLaserDriver(self.resource_name, self.laser_id)
        driver.connect()

        # Test each SOW0 current value
        for current_ma in sow0_currents_laser1:
            result = driver.set_current(current_ma)
            self.assertTrue(result)

            # Verify SCPI command was called with correct value in Amperes
            expected_cmd = f":SOURCE:CURRENT {current_ma / 1000.0}"
            mock_inst.write.assert_any_call(expected_cmd)

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_set_current_sow0_laser2(self, mock_rm_class):
        """Test setting all SOW0 current values for Pump Laser #2"""
        # SOW0 current values for Pump Laser #2
        sow0_currents_laser2 = [
            1335, 1200, 1100, 1020, 900, 800, 700,
            600, 509, 400, 300, 200, 100
        ]

        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Thorlabs,CLD1015,M00859480,1.0.0",  # IDN
            *[str(current / 1000.0) for current in sow0_currents_laser2]  # Current readbacks
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = PumpLaserDriver("USB0::0x1313::0x804F::M00859480::INSTR", "laser2")
        driver.connect()

        # Test each SOW0 current value
        for current_ma in sow0_currents_laser2:
            result = driver.set_current(current_ma)
            self.assertTrue(result)

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_get_current(self, mock_rm_class):
        """Test reading current setting"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Thorlabs,CLD1015,M01093719,1.0.0",  # IDN
            "0.512"  # Current in A (512 mA)
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = PumpLaserDriver(self.resource_name, self.laser_id)
        driver.connect()
        current = driver.get_current()

        # Verify
        self.assertAlmostEqual(current, 512.0, places=1)
        mock_inst.query.assert_any_call(":SOURCE:CURRENT?")

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_set_output_on(self, mock_rm_class):
        """Test enabling laser output"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Thorlabs,CLD1015,M01093719,1.0.0"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = PumpLaserDriver(self.resource_name, self.laser_id)
        driver.connect()
        result = driver.set_output(True)

        # Verify
        self.assertTrue(result)
        mock_inst.write.assert_any_call(":OUTPUT ON")

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_set_output_off(self, mock_rm_class):
        """Test disabling laser output"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Thorlabs,CLD1015,M01093719,1.0.0"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = PumpLaserDriver(self.resource_name, self.laser_id)
        driver.connect()
        result = driver.set_output(False)

        # Verify
        self.assertTrue(result)
        mock_inst.write.assert_any_call(":OUTPUT OFF")

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_get_output_state(self, mock_rm_class):
        """Test reading output state"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Thorlabs,CLD1015,M01093719,1.0.0",  # IDN
            "1"  # Output state ON
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = PumpLaserDriver(self.resource_name, self.laser_id)
        driver.connect()
        state = driver.get_output_state()

        # Verify
        self.assertTrue(state)
        mock_inst.query.assert_any_call(":OUTPUT?")

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_get_status(self, mock_rm_class):
        """Test getting comprehensive status"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.side_effect = [
            "Thorlabs,CLD1015,M01093719,1.0.0",  # IDN (connect)
            "0.512",  # Current
            "1",  # Output state
            "Thorlabs,CLD1015,M01093719,1.0.0"  # IDN (status)
        ]
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = PumpLaserDriver(self.resource_name, self.laser_id)
        driver.connect()
        status = driver.get_status()

        # Verify
        self.assertTrue(status["connected"])
        self.assertAlmostEqual(status["current_ma"], 512.0, places=1)
        self.assertTrue(status["output_enabled"])
        self.assertIn("Thorlabs", status["identity"])

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_disconnect(self, mock_rm_class):
        """Test disconnecting from laser"""
        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()
        mock_inst.query.return_value = "Thorlabs,CLD1015,M01093719,1.0.0"
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = PumpLaserDriver(self.resource_name, self.laser_id)
        driver.connect()
        driver.disconnect()

        # Verify
        self.assertFalse(driver.is_connected)
        self.assertIsNone(driver.instrument)
        mock_inst.write.assert_any_call(":OUTPUT OFF")  # Should turn off before disconnect
        mock_inst.close.assert_called_once()

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_operations_when_not_connected(self, mock_rm_class):
        """Test that operations fail gracefully when not connected"""
        # Test
        driver = PumpLaserDriver(self.resource_name, self.laser_id)

        # Verify all operations return appropriate failure values
        self.assertFalse(driver.set_current(512))
        self.assertEqual(driver.get_current(), 0.0)
        self.assertFalse(driver.set_output(True))
        self.assertFalse(driver.get_output_state())

        status = driver.get_status()
        self.assertFalse(status["connected"])
        self.assertEqual(status["current_ma"], 0.0)

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_list_available_lasers(self, mock_rm_class):
        """Test listing available pump lasers"""
        # Setup mock
        mock_rm = Mock()
        mock_rm.list_resources.return_value = [
            "USB0::0x1313::0x804F::M01093719::INSTR",
            "USB0::0x1313::0x804F::M00859480::INSTR",
            "GPIB0::20::INSTR"  # Not a laser
        ]
        mock_rm_class.return_value = mock_rm

        # Test
        lasers = PumpLaserDriver.list_available_lasers()

        # Verify - should only return resources with 0x804F (CLD1015)
        self.assertEqual(len(lasers), 2)
        self.assertTrue(all("0x804F" in laser for laser in lasers))

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_set_and_read_current_pump1_limits(self, mock_rm_class):
        """Test set current and read back for Pump Laser #1 within limits (≤50mA)"""
        # SOW limit for Pump Laser #1: 50mA maximum for safe testing
        test_currents = [50, 40, 30, 20, 10, 5]  # Within yellow line limit

        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()

        # Create query side effects for connect + set/get operations
        query_responses = ["Thorlabs,CLD1015,M01093719,1.0.0"]  # IDN
        for current_ma in test_currents:
            query_responses.append(str(current_ma / 1000.0))  # Readback after set
            query_responses.append(str(current_ma / 1000.0))  # Readback from get_current

        mock_inst.query.side_effect = query_responses
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = PumpLaserDriver(self.resource_name, self.laser_id)
        driver.connect()

        # Test each current value: set and verify readback
        for current_ma in test_currents:
            # Set current
            result = driver.set_current(current_ma)
            self.assertTrue(result, f"Failed to set {current_ma}mA")

            # Read back current
            readback_ma = driver.get_current()
            self.assertAlmostEqual(readback_ma, current_ma, places=1,
                                 msg=f"Readback mismatch: set {current_ma}mA, got {readback_ma}mA")

    @patch('drivers.pump_laser_driver.pyvisa.ResourceManager')
    def test_set_and_read_current_pump2_limits(self, mock_rm_class):
        """Test set current and read back for Pump Laser #2 within limits (≤200mA)"""
        # SOW limit for Pump Laser #2: 200mA maximum for safe testing
        test_currents = [200, 150, 100, 50]  # Within yellow line limit

        # Setup mock
        mock_rm = Mock()
        mock_inst = Mock()

        # Create query side effects for connect + set/get operations
        query_responses = ["Thorlabs,CLD1015,M00859480,1.0.0"]  # IDN
        for current_ma in test_currents:
            query_responses.append(str(current_ma / 1000.0))  # Readback after set
            query_responses.append(str(current_ma / 1000.0))  # Readback from get_current

        mock_inst.query.side_effect = query_responses
        mock_rm.open_resource.return_value = mock_inst
        mock_rm_class.return_value = mock_rm

        # Test
        driver = PumpLaserDriver("USB0::0x1313::0x804F::M00859480::INSTR", "laser2")
        driver.connect()

        # Test each current value: set and verify readback
        for current_ma in test_currents:
            # Set current
            result = driver.set_current(current_ma)
            self.assertTrue(result, f"Failed to set {current_ma}mA")

            # Read back current
            readback_ma = driver.get_current()
            self.assertAlmostEqual(readback_ma, current_ma, places=1,
                                 msg=f"Readback mismatch: set {current_ma}mA, got {readback_ma}mA")


if __name__ == '__main__':
    unittest.main()
