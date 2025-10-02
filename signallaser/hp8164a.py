#!/usr/bin/env python3
"""
HP/Agilent 8164A Lightwave Measurement System - Laser Source Driver

This module provides a Python driver for the HP/Agilent 8164A/8164B Lightwave
Measurement System with tunable laser source modules (81600B series, 8160xA series).

Supported Models:
- HP 8164A Lightwave Measurement System
- Agilent 8164A/8164B Lightwave Measurement System
- Keysight 8164B Lightwave Measurement System

Tunable Laser Modules Supported:
- 81606A (Top-Line): 1240-1650 nm, ±1.5 pm accuracy, high power, low SSE
- 81607A (Value Line): 1490-1640 nm, ±3 pm accuracy, low SSE
- 81608A (Value Line): 1240-1650 nm, ±5 pm accuracy, high power, low SSE
- 81609A (Basic Line): 1240-1650 nm, ±10 pm accuracy, step-tunable
- 81600B Series: 1260-1640 nm (various options), low SSE

Communication: GPIB (IEEE-488) via VISA

SCPI Commands Reference:
Based on Keysight 8163A/B, 8164A/B, 8166A/B Programming Guide
"""

import pyvisa
import time
import logging
from typing import Optional, Dict, Tuple
from enum import Enum

logger = logging.getLogger(__name__)


class PowerUnit(Enum):
    """Power unit enumeration"""
    DBM = "DBM"
    WATT = "W"
    MW = "MW"


class HP8164A:
    """
    Driver for HP/Agilent/Keysight 8164A/8164B Lightwave Measurement System
    Tunable Laser Source Control

    This driver controls tunable laser source modules installed in the
    8164A/8164B mainframe via SCPI commands over GPIB interface.
    """

    # Default GPIB address
    DEFAULT_ADDRESS = "GPIB0::20::INSTR"

    def __init__(self, resource_name: str = DEFAULT_ADDRESS, slot: int = 0):
        """
        Initialize HP8164A laser driver

        Args:
            resource_name: VISA resource string (typically GPIB address)
            slot: Slot number for laser module (usually 0 for bottom slot)
        """
        self.resource_name = resource_name
        self.slot = slot
        self.instrument = None
        self.is_connected = False
        self.rm = None
        self._power_unit = PowerUnit.DBM

    def connect(self) -> bool:
        """
        Connect to the HP8164A mainframe

        Returns:
            bool: True if connection successful, False otherwise
        """
        try:
            self.rm = pyvisa.ResourceManager()
            self.instrument = self.rm.open_resource(self.resource_name)

            # Configure communication
            self.instrument.timeout = 10000  # 10 second timeout
            self.instrument.write_termination = '\n'
            self.instrument.read_termination = '\n'

            # Test connection
            idn = self.instrument.query("*IDN?")
            logger.info(f"Connected to: {idn.strip()}")

            # Clear status and errors
            self.instrument.write("*CLS")

            self.is_connected = True
            return True

        except Exception as e:
            logger.error(f"Failed to connect to HP8164A: {e}")
            self.is_connected = False
            return False

    def disconnect(self) -> None:
        """Disconnect from HP8164A"""
        if self.instrument:
            try:
                self.set_output(False)  # Turn off laser before disconnect
                self.instrument.close()
                logger.info("Disconnected from HP8164A")
            except Exception as e:
                logger.error(f"Error disconnecting: {e}")
            finally:
                self.instrument = None
                self.is_connected = False

        if self.rm:
            try:
                self.rm.close()
            except:
                pass
            finally:
                self.rm = None

    def get_identity(self) -> str:
        """
        Get instrument identification

        Returns:
            str: Instrument ID string (Manufacturer, Model, Serial, Firmware)
        """
        if not self.is_connected:
            return "Not Connected"
        try:
            return self.instrument.query("*IDN?").strip()
        except Exception as e:
            logger.error(f"Failed to get identity: {e}")
            return "Error"

    def set_power_dbm(self, power_dbm: float) -> bool:
        """
        Set laser output power in dBm

        SCPI Command: :SOURce[slot]:POWer {value}DBM

        Args:
            power_dbm: Target power in dBm

        Returns:
            bool: Success status

        Example:
            >>> laser.set_power_dbm(5.0)  # Set to 5 dBm
        """
        if not self.is_connected:
            logger.error("HP8164A not connected")
            return False

        try:
            # Set power with DBM unit
            self.instrument.write(f":SOURCE{self.slot}:POWER {power_dbm}DBM")
            time.sleep(0.1)

            # Verify
            actual = self.get_power_dbm()
            logger.info(f"Laser power set to {actual:.2f} dBm (target: {power_dbm:.2f} dBm)")
            return True

        except Exception as e:
            logger.error(f"Failed to set power: {e}")
            return False

    def get_power_dbm(self) -> float:
        """
        Get current laser power setting in dBm

        SCPI Command: :SOURce[slot]:POWer?

        Returns:
            float: Current power in dBm

        Note:
            This returns the setpoint, not measured power.
            For actual output power measurement, use a power meter.
        """
        if not self.is_connected:
            return 0.0
        try:
            # Query power (returns value in current unit)
            power = float(self.instrument.query(f":SOURCE{self.slot}:POWER?"))
            return power
        except Exception as e:
            logger.error(f"Failed to get power: {e}")
            return 0.0

    def set_power_watt(self, power_w: float) -> bool:
        """
        Set laser output power in Watts

        SCPI Command: :SOURce[slot]:POWer {value}W

        Args:
            power_w: Target power in Watts

        Returns:
            bool: Success status
        """
        if not self.is_connected:
            return False

        try:
            self.instrument.write(f":SOURCE{self.slot}:POWER {power_w}W")
            time.sleep(0.1)
            logger.info(f"Laser power set to {power_w} W")
            return True
        except Exception as e:
            logger.error(f"Failed to set power: {e}")
            return False

    def get_power_watt(self) -> float:
        """
        Get current laser power setting in Watts

        Returns:
            float: Current power in Watts
        """
        if not self.is_connected:
            return 0.0
        try:
            # Set unit to Watts temporarily
            self.instrument.write(f":SOURCE{self.slot}:POWER:UNIT W")
            power = float(self.instrument.query(f":SOURCE{self.slot}:POWER?"))
            # Restore to dBm
            self.instrument.write(f":SOURCE{self.slot}:POWER:UNIT DBM")
            return power
        except Exception as e:
            logger.error(f"Failed to get power: {e}")
            return 0.0

    def set_wavelength_nm(self, wavelength_nm: float) -> bool:
        """
        Set laser wavelength in nanometers

        SCPI Command: :SOURce[slot]:WAVelength {value_in_meters}

        Args:
            wavelength_nm: Target wavelength in nm (e.g., 1550.0)

        Returns:
            bool: Success status

        Note:
            SCPI uses meters, so nm value is converted automatically.

        Example:
            >>> laser.set_wavelength_nm(1550.0)  # Set to 1550 nm
        """
        if not self.is_connected:
            return False

        try:
            # Convert nm to meters for SCPI
            wavelength_m = wavelength_nm * 1e-9
            self.instrument.write(f":SOURCE{self.slot}:WAVELENGTH {wavelength_m}")
            time.sleep(0.1)

            logger.info(f"Laser wavelength set to {wavelength_nm:.2f} nm")
            return True

        except Exception as e:
            logger.error(f"Failed to set wavelength: {e}")
            return False

    def get_wavelength_nm(self) -> float:
        """
        Get current laser wavelength in nanometers

        SCPI Command: :SOURce[slot]:WAVelength?

        Returns:
            float: Current wavelength in nm
        """
        if not self.is_connected:
            return 0.0
        try:
            wavelength_m = float(self.instrument.query(f":SOURCE{self.slot}:WAVELENGTH?"))
            return wavelength_m * 1e9  # Convert meters to nm
        except Exception as e:
            logger.error(f"Failed to get wavelength: {e}")
            return 0.0

    def set_output(self, enable: bool) -> bool:
        """
        Enable or disable laser output

        SCPI Command: :OUTPut[slot] {0|1}

        Args:
            enable: True to enable output, False to disable

        Returns:
            bool: Success status
        """
        if not self.is_connected:
            return False
        try:
            state = "1" if enable else "0"
            self.instrument.write(f":OUTPUT{self.slot} {state}")
            time.sleep(0.2)  # Allow relay to switch
            logger.info(f"Laser output: {'ON' if enable else 'OFF'}")
            return True
        except Exception as e:
            logger.error(f"Failed to set output: {e}")
            return False

    def get_output_state(self) -> bool:
        """
        Get laser output enable state

        SCPI Command: :OUTPut[slot]?

        Returns:
            bool: True if output enabled, False if disabled
        """
        if not self.is_connected:
            return False
        try:
            state = self.instrument.query(f":OUTPUT{self.slot}?").strip()
            return state == "1"
        except Exception as e:
            logger.error(f"Failed to get output state: {e}")
            return False

    def set_power_unit(self, unit: PowerUnit) -> bool:
        """
        Set power unit for display and queries

        SCPI Command: :SOURce[slot]:POWer:UNIT {DBM|W}

        Args:
            unit: Power unit (PowerUnit.DBM or PowerUnit.WATT)

        Returns:
            bool: Success status
        """
        if not self.is_connected:
            return False
        try:
            self.instrument.write(f":SOURCE{self.slot}:POWER:UNIT {unit.value}")
            self._power_unit = unit
            return True
        except Exception as e:
            logger.error(f"Failed to set power unit: {e}")
            return False

    def get_power_unit(self) -> str:
        """
        Get current power unit setting

        Returns:
            str: Current power unit ("DBM" or "W")
        """
        if not self.is_connected:
            return "DBM"
        try:
            return self.instrument.query(f":SOURCE{self.slot}:POWER:UNIT?").strip()
        except Exception as e:
            logger.error(f"Failed to get power unit: {e}")
            return "DBM"

    def sweep_wavelength(self, start_nm: float, stop_nm: float,
                         speed_nm_s: float = 5.0, cycles: int = 1) -> bool:
        """
        Configure and start wavelength sweep

        Args:
            start_nm: Start wavelength in nm
            stop_nm: Stop wavelength in nm
            speed_nm_s: Sweep speed in nm/s (5, 40, 80, 100, 200)
            cycles: Number of sweep cycles (1 = one-way, 2 = two-way)

        Returns:
            bool: Success status

        Note:
            Maximum sweep speeds:
            - 81606A, 81607A, 81608A: 200 nm/s bidirectional
            - 81600B: 80 nm/s forward
        """
        if not self.is_connected:
            return False

        try:
            # Convert to meters
            start_m = start_nm * 1e-9
            stop_m = stop_nm * 1e-9

            # Configure sweep
            self.instrument.write(f":SOURCE{self.slot}:WAVELENGTH:SWEEP:START {start_m}")
            self.instrument.write(f":SOURCE{self.slot}:WAVELENGTH:SWEEP:STOP {stop_m}")
            self.instrument.write(f":SOURCE{self.slot}:WAVELENGTH:SWEEP:SPEED {speed_nm_s}NM/S")
            self.instrument.write(f":SOURCE{self.slot}:WAVELENGTH:SWEEP:CYCLES {cycles}")

            # Start sweep
            self.instrument.write(f":SOURCE{self.slot}:WAVELENGTH:SWEEP:STATE 1")

            logger.info(f"Wavelength sweep started: {start_nm}-{stop_nm} nm at {speed_nm_s} nm/s")
            return True

        except Exception as e:
            logger.error(f"Failed to start wavelength sweep: {e}")
            return False

    def stop_sweep(self) -> bool:
        """
        Stop wavelength sweep

        Returns:
            bool: Success status
        """
        if not self.is_connected:
            return False
        try:
            self.instrument.write(f":SOURCE{self.slot}:WAVELENGTH:SWEEP:STATE 0")
            logger.info("Wavelength sweep stopped")
            return True
        except Exception as e:
            logger.error(f"Failed to stop sweep: {e}")
            return False

    def get_sweep_state(self) -> bool:
        """
        Get sweep state

        Returns:
            bool: True if sweeping, False if stopped
        """
        if not self.is_connected:
            return False
        try:
            state = self.instrument.query(f":SOURCE{self.slot}:WAVELENGTH:SWEEP:STATE?").strip()
            return state == "1"
        except Exception as e:
            logger.error(f"Failed to get sweep state: {e}")
            return False

    def set_attenuation_db(self, attenuation_db: float) -> bool:
        """
        Set optical attenuator value (if equipped with Option 003)

        Args:
            attenuation_db: Attenuation in dB (0 to 60 dB)

        Returns:
            bool: Success status

        Note:
            Only available on 81600B Option 003 modules
        """
        if not self.is_connected:
            return False
        try:
            self.instrument.write(f":SOURCE{self.slot}:POWER:ATTENUATION {attenuation_db}")
            logger.info(f"Attenuation set to {attenuation_db} dB")
            return True
        except Exception as e:
            logger.error(f"Failed to set attenuation: {e}")
            return False

    def get_attenuation_db(self) -> float:
        """
        Get current attenuation setting

        Returns:
            float: Current attenuation in dB
        """
        if not self.is_connected:
            return 0.0
        try:
            return float(self.instrument.query(f":SOURCE{self.slot}:POWER:ATTENUATION?"))
        except Exception as e:
            logger.error(f"Failed to get attenuation: {e}")
            return 0.0

    def get_module_info(self) -> Dict[str, str]:
        """
        Get information about installed laser module

        Returns:
            dict: Module information (model, options, capabilities)
        """
        if not self.is_connected:
            return {}

        info = {}
        try:
            # Get module type
            info['identity'] = self.get_identity()

            # Get wavelength range
            try:
                wl_min = float(self.instrument.query(f":SOURCE{self.slot}:WAVELENGTH? MIN")) * 1e9
                wl_max = float(self.instrument.query(f":SOURCE{self.slot}:WAVELENGTH? MAX")) * 1e9
                info['wavelength_range_nm'] = f"{wl_min:.1f} - {wl_max:.1f}"
            except:
                info['wavelength_range_nm'] = "Unknown"

            # Get power range
            try:
                pow_min = float(self.instrument.query(f":SOURCE{self.slot}:POWER? MIN"))
                pow_max = float(self.instrument.query(f":SOURCE{self.slot}:POWER? MAX"))
                info['power_range_dbm'] = f"{pow_min:.1f} - {pow_max:.1f}"
            except:
                info['power_range_dbm'] = "Unknown"

        except Exception as e:
            logger.error(f"Failed to get module info: {e}")

        return info

    def get_status(self) -> Dict[str, any]:
        """
        Get comprehensive laser status

        Returns:
            dict: Complete status including power, wavelength, output state
        """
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
            "power_dbm": self.get_power_dbm(),
            "wavelength_nm": self.get_wavelength_nm(),
            "output_enabled": self.get_output_state(),
            "power_unit": self.get_power_unit(),
            "sweeping": self.get_sweep_state(),
            "identity": self.get_identity(),
            "slot": self.slot
        }

    def reset(self) -> bool:
        """
        Reset instrument to default state

        SCPI Command: *RST

        Returns:
            bool: Success status
        """
        if not self.is_connected:
            return False
        try:
            self.instrument.write("*RST")
            time.sleep(1)  # Wait for reset to complete
            logger.info("Instrument reset to default state")
            return True
        except Exception as e:
            logger.error(f"Failed to reset: {e}")
            return False

    @staticmethod
    def find_hp8164a() -> Optional[str]:
        """
        Search for HP8164A on available GPIB interfaces

        Returns:
            str: VISA resource name if found, None otherwise
        """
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
                        # Check for HP, Agilent, or Keysight 8164
                        if any(x in idn.upper() for x in ["8164", "HP", "HEWLETT", "AGILENT", "KEYSIGHT"]):
                            if "8164" in idn:
                                inst.close()
                                logger.info(f"Found HP8164A at: {resource}")
                                return resource
                        inst.close()
                    except:
                        pass

            logger.warning("HP8164A not found on any GPIB interface")
            return None

        except Exception as e:
            logger.error(f"Failed to search for HP8164A: {e}")
            return None

    def __enter__(self):
        """Context manager entry"""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.disconnect()


# Convenience functions for quick testing

def list_gpib_devices() -> list:
    """
    List all available GPIB devices

    Returns:
        list: List of GPIB resource names
    """
    try:
        rm = pyvisa.ResourceManager()
        resources = rm.list_resources()
        gpib_devices = [r for r in resources if "GPIB" in r]
        return gpib_devices
    except Exception as e:
        logger.error(f"Failed to list GPIB devices: {e}")
        return []


if __name__ == "__main__":
    # Example usage and quick test
    print("="*60)
    print("HP/Agilent 8164A Laser Driver - Quick Test")
    print("="*60)

    # List available GPIB devices
    print("\nAvailable GPIB devices:")
    devices = list_gpib_devices()
    for device in devices:
        print(f"  {device}")

    # Try to find HP8164A
    print("\nSearching for HP8164A...")
    address = HP8164A.find_hp8164a()

    if address:
        print(f"\nConnecting to HP8164A at {address}...")

        # Test with context manager
        with HP8164A(address, slot=0) as laser:
            if laser.is_connected:
                print("\n[OK] Connected successfully")

                # Get identity
                print(f"\nIdentity: {laser.get_identity()}")

                # Get module info
                info = laser.get_module_info()
                print("\nModule Information:")
                for key, value in info.items():
                    print(f"  {key}: {value}")

                # Get current status
                status = laser.get_status()
                print("\nCurrent Status:")
                for key, value in status.items():
                    print(f"  {key}: {value}")

                print("\n[OK] Test complete")
            else:
                print("\n[ERROR] Connection failed")
    else:
        print("\n[WARNING] HP8164A not found")
        print("Please check:")
        print("  - Instrument is powered on")
        print("  - GPIB cable is connected")
        print("  - GPIB address is configured correctly")
