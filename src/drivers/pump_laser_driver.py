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
            self.instrument.write(f":SOURCE:CURRENT {current_a}")
            time.sleep(0.1)

            # Verify
            actual = self.get_current()
            logger.info(f"{self.laser_id} current set to {actual:.1f} mA (target: {current_ma:.1f} mA)")
            return True

        except Exception as e:
            logger.error(f"Failed to set current on {self.laser_id}: {e}")
            return False

    def get_current(self) -> float:
        """Get current setting in mA"""
        if not self.is_connected:
            return 0.0
        try:
            current_a = float(self.instrument.query(":SOURCE:CURRENT?"))
            return current_a * 1000.0  # Convert A to mA
        except Exception as e:
            logger.error(f"Failed to get current: {e}")
            return 0.0

    def set_output(self, enable: bool) -> bool:
        """Enable or disable laser output"""
        if not self.is_connected:
            return False
        try:
            state = "ON" if enable else "OFF"
            self.instrument.write(f":OUTPUT {state}")
            time.sleep(0.2)
            logger.info(f"{self.laser_id} output: {state}")
            return True
        except Exception as e:
            logger.error(f"Failed to set output: {e}")
            return False

    def get_output_state(self) -> bool:
        """Check if laser output is enabled"""
        if not self.is_connected:
            return False
        try:
            state = self.instrument.query(":OUTPUT?").strip()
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
                "output_enabled": False,
                "identity": "Not Connected"
            }

        return {
            "connected": True,
            "current_ma": self.get_current(),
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