"""
Power Meter Drivers - Enhanced with .NET Support for PM100USB
Uses Thorlabs .NET driver for reliable PM100USB connection
"""

import logging
import requests
import pyvisa
import time
import os
import sys
import glob
import pathlib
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
    Connected via TCPIP/VXI-11
    """

    def __init__(self, resource_name: str = "TCPIP0::K-N7748C-00152::inst0::INSTR", channel: int = 1):
        """Initialize Keysight N7748C driver"""
        self.resource_name = resource_name
        self.channel = channel
        if "TCPIP" in resource_name:
            parts = resource_name.split("::")
            self.display_name = parts[1] if len(parts) > 1 else resource_name
        else:
            self.display_name = resource_name
        self.instrument = None
        self.rm = None
        self.is_connected = False

    def connect(self) -> bool:
        """Connect to power meter"""
        try:
            self.rm = pyvisa.ResourceManager()
            self.instrument = self.rm.open_resource(self.resource_name)
            self.instrument.timeout = 5000
            self.instrument.write_termination = '\n'
            self.instrument.read_termination = '\n'

            idn = self.instrument.query("*IDN?")
            logger.info(f"Keysight N7748C connected: {idn.strip()}")

            self.instrument.write("*CLS")
            self.is_connected = True
            return True

        except Exception as e:
            logger.error(f"Failed to connect to N7748C: {e}")
            self.is_connected = False
            return False

    def disconnect(self) -> None:
        """Close connection"""
        if self.instrument:
            try:
                self.instrument.close()
                logger.info("Keysight N7748C disconnected")
            except Exception as e:
                logger.error(f"Error disconnecting N7748C: {e}")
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

    def configure_for_measurement(self):
        """Configure meter for optimal measurements"""
        if not self.is_connected:
            return

        try:
            # Set averaging
            self.instrument.write(f":SENS{self.channel}:POW:AVER:COUN 10")
            # Set range to auto
            self.instrument.write(f":SENS{self.channel}:POW:RANG:AUTO ON")
            logger.info(f"N7748C channel {self.channel} configured for measurement")
        except Exception as e:
            logger.error(f"Failed to configure N7748C: {e}")

    def get_power_dbm(self) -> Optional[float]:
        """Get power reading in dBm"""
        if not self.is_connected:
            return None

        try:
            # N7748C can return power directly in dBm or in Watts
            # Try reading dBm first (more direct)
            try:
                # Try reading power in dBm directly
                power_dbm = float(self.instrument.query(f":FETC{self.channel}:POW?"))
                logger.debug(f"Power reading (direct): {power_dbm} dBm")
                return power_dbm
            except:
                # If that fails, try reading in Watts and convert
                try:
                    power_w = float(self.instrument.query(f":READ{self.channel}:POW?"))
                except:
                    # Last fallback
                    power_w = float(self.instrument.query(f":MEAS{self.channel}:POW?"))

                # N7748C returns very small positive values when no signal
                # e.g., 1E-200 W which is effectively -200 dBm
                if power_w > 1e-100:  # Meaningful signal
                    import math
                    power_dbm = 10 * math.log10(power_w * 1000)  # Convert W to mW, then to dBm
                    logger.debug(f"Power: {power_w} W = {power_dbm:.2f} dBm")
                    return power_dbm
                else:  # Very small value = no signal
                    logger.debug(f"No signal detected: {power_w} W")
                    return -200.0

        except Exception as e:
            logger.error(f"Failed to read power from channel {self.channel}: {e}")
            return None

    def get_power_mw(self) -> Optional[float]:
        """Get power reading in milliwatts"""
        power_dbm = self.get_power_dbm()
        if power_dbm is not None:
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
    Driver for Thorlabs PM100USB Power Meter using .NET driver
    This provides reliable connection by using Thorlabs native driver
    """

    DEFAULT_ADDRESS = "USB0::0x1313::0x8072::1905573::0::INSTR"

    def __init__(self, resource_name: str = None):
        """Initialize Thorlabs PM100USB driver"""
        self.resource_name = resource_name or self.DEFAULT_ADDRESS
        self.is_connected = False

        # .NET driver objects
        self.device_net = None
        self.device_list = None
        self.TLPM = None

        # Configuration
        self.actual_resource = None

    def _load_dotnet_driver(self) -> bool:
        """Load Thorlabs .NET driver"""
        try:
            # Add power meter driver path
            pm_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                'Python-Driver-for-Thorlabs-power-meter'
            )

            if not os.path.exists(pm_path):
                logger.error(f"Power meter driver path not found: {pm_path}")
                return False

            sys.path.insert(0, pm_path)
            sys.path.extend(glob.glob(f'{pm_path}/*/**/', recursive=True))

            from ThorlabsPowerMeter import ThorlabsPowerMeter

            # List devices
            self.device_list = ThorlabsPowerMeter.listDevices()

            if self.device_list.resourceCount == 0:
                logger.error("No PM100USB devices found")
                return False

            logger.info(f"Found {self.device_list.resourceCount} PM100USB device(s)")
            return True

        except Exception as e:
            logger.error(f"Failed to load .NET driver: {e}")
            return False

    def connect(self) -> bool:
        """Connect to PM100USB using .NET driver"""
        try:
            # Load .NET driver
            if not self._load_dotnet_driver():
                logger.error("Failed to load .NET driver")
                return False

            # Get first available device resource
            if self.device_list.resourceCount > 0:
                target_resource = self.device_list.resourceName[0]
                logger.info(f"Attempting to connect to: {target_resource}")

                # Release any existing connections first
                logger.info("Releasing any existing connections...")
                from ThorlabsPowerMeter import ThorlabsPowerMeter
                ThorlabsPowerMeter.releaseAllDevices()
                time.sleep(0.5)

                # Connect
                self.device_net = self.device_list.connect(target_resource)

                if self.device_net is None or not self.device_net.isConnected:
                    logger.error("Connection returned None or not connected")
                    return False

                self.actual_resource = target_resource
                logger.info(f"PM100USB connected successfully: {target_resource}")

                # Configure device
                self.device_net.setWaveLength(1550)
                self.device_net.setPowerAutoRange(True)
                self.device_net.setAverageTime(0.01)
                logger.info("PM100USB configured")

                # Get sensor info
                self.device_net.getSensorInfo()
                logger.info(f"Sensor: {self.device_net.sensorName}, S/N: {self.device_net.sensorSerialNumber}")

                self.is_connected = True
                return True

            else:
                logger.error("No devices available to connect")
                return False

        except Exception as e:
            logger.error(f"Failed to connect to PM100USB: {e}")
            self.is_connected = False
            return False

    def disconnect(self) -> None:
        """Disconnect from PM100USB"""
        if self.device_net and self.is_connected:
            try:
                self.device_net.disconnect()
                logger.info("PM100USB disconnected")
            except Exception as e:
                logger.error(f"Error disconnecting PM100USB: {e}")
            finally:
                self.device_net = None
                self.is_connected = False

        # Release all devices to ensure clean state
        try:
            from ThorlabsPowerMeter import ThorlabsPowerMeter
            ThorlabsPowerMeter.releaseAllDevices()
        except:
            pass

    def get_identity(self) -> str:
        """Get instrument identification"""
        if not self.is_connected or not self.device_net:
            return "Not Connected"
        try:
            return f"{self.device_net.modelName}, S/N: {self.device_net.serialNumber}"
        except Exception as e:
            logger.error(f"Failed to get identity: {e}")
            return "Error"

    def configure_for_measurement(self):
        """Configure meter for optimal measurements"""
        if not self.is_connected or not self.device_net:
            return

        try:
            self.device_net.setWaveLength(1550)
            self.device_net.setPowerAutoRange(True)
            self.device_net.setAverageTime(0.01)
            logger.info("PM100USB configured for measurement")
        except Exception as e:
            logger.error(f"Failed to configure PM100USB: {e}")

    def get_power_dbm(self) -> Optional[float]:
        """Get power reading in dBm"""
        if not self.is_connected or not self.device_net:
            return None

        try:
            # Update power reading - this sets unit to dBm internally
            self.device_net.updatePowerReading(0.05)

            power = self.device_net.meterPowerReading
            unit = self.device_net.meterPowerUnit

            # If unit is not dBm, convert
            if unit == 'W':
                if power > 0:
                    import math
                    return 10 * math.log10(power * 1000)
                else:
                    return None
            elif unit == 'mW':
                if power > 0:
                    import math
                    return 10 * math.log10(power)
                else:
                    return None
            else:  # Already in dBm
                return power

        except Exception as e:
            logger.error(f"Failed to read power from PM100USB: {e}")
            return None

    def get_power_mw(self) -> Optional[float]:
        """Get power reading in milliwatts"""
        power_dbm = self.get_power_dbm()
        if power_dbm is not None:
            return 10 ** (power_dbm / 10.0)
        return None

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


# For backward compatibility, export both drivers
__all__ = ['KeysightN7748CDriver', 'ThorlabsPM100USBDriver', 'PowerMeterType']
