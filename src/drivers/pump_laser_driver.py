"""
Pump Laser Driver for Thorlabs CLD1015
Supports dual laser control with individual configuration
"""

import pyvisa
import time
import logging
from typing import Optional, Dict, List

logger = logging.getLogger(__name__)


class PumpLaserDriver:
    """Driver for Thorlabs CLD1015 Pump Laser Controllers"""

    # Known laser addresses from Keysight connection expert
    LASER_ADDRESSES = {
        "laser1": "USB0::0x1313::0x804F::M01093719::INSTR",  # USBInstrument2
        "laser2": "USB0::0x1313::0x804F::M00859480::INSTR"   # USBInstrument3
    }

    def __init__(self, resource_name: str, laser_id: str = ""):
        """
        Initialize pump laser driver

        Args:
            resource_name: VISA resource string
            laser_id: Identifier for this laser (laser1, laser2, etc.)
        """
        self.resource_name = resource_name
        self.laser_id = laser_id
        self.instrument = None
        self.is_connected = False
        self.rm = None

    def connect(self) -> bool:
        """Connect to the laser controller"""
        try:
            self.rm = pyvisa.ResourceManager()
            self.instrument = self.rm.open_resource(self.resource_name)

            # Configure communication
            self.instrument.timeout = 5000
            self.instrument.write_termination = '\n'
            self.instrument.read_termination = '\n'

            # Test connection
            idn = self.instrument.query("*IDN?")
            logger.info(f"{self.laser_id} connected: {idn.strip()}")

            self.instrument.write("*CLS")
            self.is_connected = True
            return True

        except Exception as e:
            logger.error(f"Failed to connect {self.laser_id}: {e}")
            self.is_connected = False
            return False

    def disconnect(self) -> None:
        """Disconnect from laser controller"""
        if self.instrument:
            try:
                self.set_output(False)  # Turn off before disconnect
                self.instrument.close()
                logger.info(f"{self.laser_id} disconnected")
            except Exception as e:
                logger.error(f"Error disconnecting {self.laser_id}: {e}")
            finally:
                self.instrument = None
                self.is_connected = False

        # Close resource manager to release resources
        if self.rm:
            try:
                self.rm.close()
            except:
                pass
            finally:
                self.rm = None

    def get_identity(self) -> str:
        """Get instrument identification"""
        if not self.is_connected:
            return "Not Connected"
        try:
            return self.instrument.query("*IDN?").strip()
        except Exception as e:
            logger.error(f"Failed to get identity: {e}")
            return "Error"

    def set_current(self, current_ma: float) -> bool:
        """
        Set laser current in milliamperes

        Args:
            current_ma: Target current in mA

        Returns:
            bool: Success status
        """
        if not self.is_connected:
            logger.error(f"{self.laser_id}: Not connected")
            return False

        try:
            # Convert mA to A
            current_a = current_ma / 1000.0

            # Use official Thorlabs SCPI command (source1 = LD channel)
            self.instrument.write(f"source1:current:level:amplitude {current_a}")

            # Wait for operation complete
            try:
                self.instrument.query("*OPC?")
            except:
                time.sleep(0.2)  # Fallback delay if *OPC? not supported

            # Verify setpoint was actually set
            actual = self.get_current_setpoint()
            logger.info(f"{self.laser_id} current set to {actual:.1f} mA (target: {current_ma:.1f} mA)")
            return True

        except Exception as e:
            logger.error(f"Failed to set current on {self.laser_id}: {e}")
            return False

    def get_current(self) -> float:
        """
        Get current in mA (tries actual measured first, falls back to setpoint)

        Returns actual measured current if available, otherwise returns setpoint.
        This provides the most accurate reading for real-time display.
        """
        if not self.is_connected:
            return 0.0

        # Try to get actual measured current first (more accurate)
        try:
            current_a = float(self.instrument.query("sense3:current:data?"))
            return current_a * 1000.0  # Convert A to mA
        except Exception as e:
            logger.debug(f"Could not read actual current, trying setpoint: {e}")

        # Fall back to setpoint if actual measurement not available
        try:
            # Use official Thorlabs SCPI command
            current_a = float(self.instrument.query("source1:current:level:amplitude?"))
            return current_a * 1000.0  # Convert A to mA
        except Exception as e:
            logger.error(f"Failed to get current: {e}")
            return 0.0

    def get_current_setpoint(self) -> float:
        """Get current setpoint in mA (what was commanded)"""
        if not self.is_connected:
            return 0.0
        try:
            # Use official Thorlabs SCPI command
            current_a = float(self.instrument.query("source1:current:level:amplitude?"))
            return current_a * 1000.0  # Convert A to mA
        except Exception as e:
            logger.error(f"Failed to get current setpoint: {e}")
            return 0.0

    def get_current_actual(self) -> float:
        """Get actual measured current in mA (real-time measurement)"""
        if not self.is_connected:
            return 0.0
        try:
            current_a = float(self.instrument.query("sense3:current:data?"))
            return current_a * 1000.0  # Convert A to mA
        except Exception as e:
            logger.error(f"Failed to get actual current: {e}")
            return 0.0

    def set_output(self, enable: bool) -> bool:
        """Enable or disable laser output"""
        if not self.is_connected:
            return False
        try:
            # Use official Thorlabs SCPI command (output1 = LD output)
            state = "1" if enable else "0"
            self.instrument.write(f"output1 {state}")
            time.sleep(0.2)
            logger.info(f"{self.laser_id} output: {'ON' if enable else 'OFF'}")
            return True
        except Exception as e:
            logger.error(f"Failed to set output: {e}")
            return False

    def get_output_state(self) -> bool:
        """Check if laser output is enabled"""
        if not self.is_connected:
            return False
        try:
            # Use official Thorlabs SCPI command
            state = self.instrument.query("output1?").strip()
            return state == "1" or state.upper() == "ON"
        except Exception as e:
            logger.error(f"Failed to get output state: {e}")
            return False

    def get_status(self) -> Dict[str, any]:
        """Get comprehensive laser status"""
        if not self.is_connected:
            return {
                "connected": False,
                "current_ma": 0.0,
                "current_setpoint_ma": 0.0,
                "current_actual_ma": 0.0,
                "output_enabled": False,
                "identity": "Not Connected"
            }

        return {
            "connected": True,
            "current_ma": self.get_current(),  # Best available (actual or setpoint)
            "current_setpoint_ma": self.get_current_setpoint(),
            "current_actual_ma": self.get_current_actual(),
            "output_enabled": self.get_output_state(),
            "identity": self.get_identity()
        }

    @staticmethod
    def list_available_lasers() -> List[str]:
        """List all available laser resources"""
        try:
            rm = pyvisa.ResourceManager()
            resources = rm.list_resources()
            # Filter for CLD1015 lasers (0x804F product ID)
            lasers = [r for r in resources if "0x804F" in r]
            return lasers
        except Exception as e:
            logger.error(f"Failed to list resources: {e}")
            return []