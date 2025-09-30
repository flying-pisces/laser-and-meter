"""
Power Meter Drivers for Keysight N7748C and Thorlabs PM100USB
"""

import logging
import requests
import pyvisa
import time
from typing import Optional, Dict
from enum import Enum

logger = logging.getLogger(__name__)


class PowerMeterType(Enum):
    """Power meter types"""
    KEYSIGHT_N7748C = "N7748C"
    THORLABS_PM100USB = "PM100USB"


class KeysightN7748CDriver:
    """
    Driver for Keysight N7748C Power Meter
    Connected via HTTP/TCP at 169.254.229.215
    """

    def __init__(self, ip_address: str = "169.254.229.215", channel: int = 1):
        """
        Initialize Keysight N7748C driver

        Args:
            ip_address: IP address of the power meter
            channel: Channel number (1-4, typically 1)
        """
        self.ip_address = ip_address
        self.channel = channel
        self.base_url = f"http://{ip_address}"
        self.session = requests.Session()
        self.session.timeout = 5
        self.is_connected = False

    def connect(self) -> bool:
        """Test connection to power meter"""
        try:
            response = self.session.get(f"{self.base_url}/", timeout=3)
            self.is_connected = response.status_code == 200
            if self.is_connected:
                logger.info(f"Keysight N7748C connected at {self.ip_address}")
            return self.is_connected
        except Exception as e:
            logger.error(f"Failed to connect to N7748C: {e}")
            self.is_connected = False
            return False

    def disconnect(self) -> None:
        """Close connection"""
        self.session.close()
        self.is_connected = False
        logger.info("Keysight N7748C disconnected")

    def get_power_dbm(self) -> Optional[float]:
        """
        Get power reading from specified channel in dBm

        Returns:
            float: Power in dBm, or None if error
        """
        if not self.is_connected:
            return None

        # Try multiple possible API endpoints
        endpoints = [
            f"/api/power/channel{self.channel}",
            f"/api/v1/power/{self.channel}",
            f"/power/{self.channel}",
            f"/channel{self.channel}/power",
            f"/api/measurement/channel{self.channel}"
        ]

        for endpoint in endpoints:
            try:
                response = self.session.get(f"{self.base_url}{endpoint}", timeout=2)
                if response.status_code == 200:
                    # Try JSON parsing
                    try:
                        data = response.json()
                        if isinstance(data, dict):
                            # Look for power value in various keys
                            for key in ['power', 'power_dbm', 'value', 'reading', 'measurement']:
                                if key in data:
                                    return float(data[key])
                        elif isinstance(data, (int, float)):
                            return float(data)
                    except:
                        # Try plain text parsing
                        try:
                            return float(response.text.strip())
                        except:
                            pass
            except:
                continue

        logger.warning(f"Could not read power from channel {self.channel}")
        return None

    def get_power_mw(self) -> Optional[float]:
        """Get power reading in milliwatts"""
        power_dbm = self.get_power_dbm()
        if power_dbm is not None:
            # Convert dBm to mW: mW = 10^(dBm/10)
            return 10 ** (power_dbm / 10.0)
        return None

    def get_status(self) -> Dict[str, any]:
        """Get power meter status"""
        if not self.is_connected:
            return {
                "connected": False,
                "type": "N7748C",
                "channel": self.channel,
                "power_dbm": None,
                "power_mw": None
            }

        return {
            "connected": True,
            "type": "N7748C",
            "channel": self.channel,
            "power_dbm": self.get_power_dbm(),
            "power_mw": self.get_power_mw()
        }


class ThorlabsPM100USBDriver:
    """
    Driver for Thorlabs PM100USB Power Meter
    Connected via USB
    """

    DEFAULT_ADDRESS = "USB0::0x1313::0x8072::1905573::0::INSTR"

    def __init__(self, resource_name: str = DEFAULT_ADDRESS):
        """
        Initialize Thorlabs PM100USB driver

        Args:
            resource_name: VISA resource string
        """
        self.resource_name = resource_name
        self.instrument = None
        self.is_connected = False
        self.rm = None

    def connect(self) -> bool:
        """Connect to PM100USB"""
        try:
            self.rm = pyvisa.ResourceManager()
            self.instrument = self.rm.open_resource(self.resource_name)

            # Configure communication
            self.instrument.timeout = 5000
            self.instrument.write_termination = '\n'
            self.instrument.read_termination = '\n'

            # Test connection
            idn = self.instrument.query("*IDN?")
            logger.info(f"PM100USB connected: {idn.strip()}")

            self.instrument.write("*CLS")
            self.is_connected = True
            return True

        except Exception as e:
            logger.error(f"Failed to connect to PM100USB: {e}")
            self.is_connected = False
            return False

    def disconnect(self) -> None:
        """Disconnect from PM100USB"""
        if self.instrument:
            try:
                self.instrument.close()
                logger.info("PM100USB disconnected")
            except Exception as e:
                logger.error(f"Error disconnecting PM100USB: {e}")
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

    def get_power_w(self) -> Optional[float]:
        """Get power reading in watts"""
        if not self.is_connected:
            return None
        try:
            power = float(self.instrument.query(":MEASURE:POWER?"))
            return power
        except Exception as e:
            logger.error(f"Failed to read power: {e}")
            return None

    def get_power_mw(self) -> Optional[float]:
        """Get power reading in milliwatts"""
        power_w = self.get_power_w()
        if power_w is not None:
            return power_w * 1000.0
        return None

    def get_power_dbm(self) -> Optional[float]:
        """Get power reading in dBm"""
        power_mw = self.get_power_mw()
        if power_mw is not None and power_mw > 0:
            # Convert mW to dBm: dBm = 10*log10(mW)
            import math
            return 10 * math.log10(power_mw)
        return None

    def set_wavelength(self, wavelength_nm: float) -> bool:
        """Set wavelength for power correction"""
        if not self.is_connected:
            return False
        try:
            self.instrument.write(f":SENSE:CORRECTION:WAVELENGTH {wavelength_nm}")
            time.sleep(0.1)
            logger.info(f"PM100USB wavelength set to {wavelength_nm} nm")
            return True
        except Exception as e:
            logger.error(f"Failed to set wavelength: {e}")
            return False

    def get_status(self) -> Dict[str, any]:
        """Get power meter status"""
        if not self.is_connected:
            return {
                "connected": False,
                "type": "PM100USB",
                "power_dbm": None,
                "power_mw": None,
                "identity": "Not Connected"
            }

        return {
            "connected": True,
            "type": "PM100USB",
            "power_dbm": self.get_power_dbm(),
            "power_mw": self.get_power_mw(),
            "identity": self.get_identity()
        }

    @staticmethod
    def find_pm100usb() -> Optional[str]:
        """Find PM100USB power meter"""
        try:
            rm = pyvisa.ResourceManager()
            resources = rm.list_resources()

            for resource in resources:
                if "0x1313" in resource and "0x8072" in resource:
                    return resource

            return None

        except Exception as e:
            logger.error(f"Failed to find PM100USB: {e}")
            return None