"""
Signal Laser Driver for HP/Agilent 8164A Lightwave Measurement System
"""

import pyvisa
import time
import logging
from typing import Optional, Dict

logger = logging.getLogger(__name__)


class SignalLaserDriver:
    """Driver for HP8164A Signal Laser (Lightwave Measurement System)"""

    DEFAULT_ADDRESS = "GPIB0::20::INSTR"

    def __init__(self, resource_name: str = DEFAULT_ADDRESS):
        """
        Initialize signal laser driver

        Args:
            resource_name: VISA resource string (typically GPIB address)
        """
        self.resource_name = resource_name
        self.instrument = None
        self.is_connected = False
        self.rm = None

    def connect(self) -> bool:
        """Connect to the HP8164A"""
        try:
            self.rm = pyvisa.ResourceManager()
            self.instrument = self.rm.open_resource(self.resource_name)

            # Configure communication
            self.instrument.timeout = 10000  # 10 second timeout
            self.instrument.write_termination = '\n'
            self.instrument.read_termination = '\n'

            # Test connection
            idn = self.instrument.query("*IDN?")
            logger.info(f"Signal laser connected: {idn.strip()}")

            # Reset and clear
            self.instrument.write("*CLS")

            self.is_connected = True
            return True

        except Exception as e:
            logger.error(f"Failed to connect to signal laser: {e}")
            self.is_connected = False
            return False

    def disconnect(self) -> None:
        """Disconnect from signal laser"""
        if self.instrument:
            try:
                self.set_output(False)  # Turn off before disconnect
                self.instrument.close()
                logger.info("Signal laser disconnected")
            except Exception as e:
                logger.error(f"Error disconnecting signal laser: {e}")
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

    def set_power_dbm(self, power_dbm: float, slot: int = 0) -> bool:
        """
        Set output power in dBm

        Args:
            power_dbm: Target power in dBm
            slot: Slot number for laser module (usually 0 or 1)

        Returns:
            bool: Success status
        """
        if not self.is_connected:
            logger.error("Signal laser not connected")
            return False

        try:
            self.instrument.write(f":SOURCE{slot}:POWER {power_dbm}DBM")
            time.sleep(0.1)

            # Verify
            actual = self.get_power_dbm(slot)
            logger.info(f"Signal laser power set to {actual:.2f} dBm (target: {power_dbm:.2f} dBm)")
            return True

        except Exception as e:
            logger.error(f"Failed to set power: {e}")
            return False

    def get_power_dbm(self, slot: int = 0) -> float:
        """Get current power setting in dBm"""
        if not self.is_connected:
            return 0.0
        try:
            power = float(self.instrument.query(f":SOURCE{slot}:POWER?"))
            return power
        except Exception as e:
            logger.error(f"Failed to get power: {e}")
            return 0.0

    def set_wavelength_nm(self, wavelength_nm: float, slot: int = 0) -> bool:
        """
        Set wavelength in nanometers

        Args:
            wavelength_nm: Target wavelength in nm
            slot: Slot number for laser module

        Returns:
            bool: Success status
        """
        if not self.is_connected:
            return False

        try:
            # Convert nm to meters for SCPI
            wavelength_m = wavelength_nm * 1e-9
            self.instrument.write(f":SOURCE{slot}:WAVELENGTH {wavelength_m}")
            time.sleep(0.1)

            logger.info(f"Signal laser wavelength set to {wavelength_nm:.2f} nm")
            return True

        except Exception as e:
            logger.error(f"Failed to set wavelength: {e}")
            return False

    def get_wavelength_nm(self, slot: int = 0) -> float:
        """Get current wavelength in nm"""
        if not self.is_connected:
            return 0.0
        try:
            wavelength_m = float(self.instrument.query(f":SOURCE{slot}:WAVELENGTH?"))
            return wavelength_m * 1e9  # Convert m to nm
        except Exception as e:
            logger.error(f"Failed to get wavelength: {e}")
            return 0.0

    def set_output(self, enable: bool, slot: int = 0) -> bool:
        """Enable or disable laser output"""
        if not self.is_connected:
            return False
        try:
            state = "1" if enable else "0"
            self.instrument.write(f":OUTPUT{slot} {state}")
            time.sleep(0.2)
            logger.info(f"Signal laser output: {'ON' if enable else 'OFF'}")
            return True
        except Exception as e:
            logger.error(f"Failed to set output: {e}")
            return False

    def get_output_state(self, slot: int = 0) -> bool:
        """Check if laser output is enabled"""
        if not self.is_connected:
            return False
        try:
            state = self.instrument.query(f":OUTPUT{slot}?").strip()
            return state == "1"
        except Exception as e:
            logger.error(f"Failed to get output state: {e}")
            return False

    def get_status(self, slot: int = 0) -> Dict[str, any]:
        """Get comprehensive laser status"""
        if not self.is_connected:
            return {
                "connected": False,
                "power_dbm": 0.0,
                "wavelength_nm": 0.0,
                "output_enabled": False,
                "identity": "Not Connected"
            }

        return {
            "connected": True,
            "power_dbm": self.get_power_dbm(slot),
            "wavelength_nm": self.get_wavelength_nm(slot),
            "output_enabled": self.get_output_state(slot),
            "identity": self.get_identity()
        }

    @staticmethod
    def find_hp8164a() -> Optional[str]:
        """Find HP8164A on available interfaces"""
        try:
            rm = pyvisa.ResourceManager()
            resources = rm.list_resources()

            # Look for GPIB devices
            for resource in resources:
                if "GPIB" in resource:
                    try:
                        inst = rm.open_resource(resource)
                        inst.timeout = 2000
                        idn = inst.query("*IDN?")
                        if "8164" in idn or "HP" in idn or "HEWLETT" in idn:
                            inst.close()
                            return resource
                        inst.close()
                    except:
                        pass

            return None

        except Exception as e:
            logger.error(f"Failed to find HP8164A: {e}")
            return None