"""
Instrument Manager Service

Manages connections to all 5 instruments and provides thread-safe access
to instrument state and real-time readings.
"""

import threading
import time
from typing import Dict, Optional
from datetime import datetime

# Import instrument drivers
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

from src.drivers.pump_laser_driver import PumpLaserDriver
from signallaser.hp8164a import HP8164A as SignalLaserDriver
from src.drivers.power_meter_driver_dotnet import KeysightN7748CDriver, ThorlabsPM100USBDriver
from src.config.instrument_addresses import (
    PUMP_LASER_1_ADDRESS,
    PUMP_LASER_2_ADDRESS,
    SIGNAL_LASER_ADDRESS,
    KEYSIGHT_N7748C_RESOURCE as POWER_METER_N7748C_ADDRESS,
    THORLABS_PM100USB_ADDRESS as POWER_METER_PM100USB_ADDRESS
)


class InstrumentManager:
    """Singleton class to manage all instruments"""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, '_initialized'):
            return

        self._initialized = True
        self._state_lock = threading.Lock()

        # Instruments
        self.pump1: Optional[PumpLaserDriver] = None
        self.pump2: Optional[PumpLaserDriver] = None
        self.signal: Optional[SignalLaserDriver] = None
        self.meter1: Optional[KeysightN7748CDriver] = None
        self.meter2: Optional[ThorlabsPM100USBDriver] = None

        # Connection status
        self.connection_status = {
            'pump1': {'connected': False, 'identity': '', 'address': PUMP_LASER_1_ADDRESS},
            'pump2': {'connected': False, 'identity': '', 'address': PUMP_LASER_2_ADDRESS},
            'signal': {'connected': False, 'identity': '', 'address': SIGNAL_LASER_ADDRESS},
            'meter1': {'connected': False, 'identity': '', 'address': POWER_METER_N7748C_ADDRESS},
            'meter2': {'connected': False, 'identity': '', 'address': POWER_METER_PM100USB_ADDRESS},
        }

        # Real-time readings cache
        self.readings = {
            'pump1': {'actual_ma': None, 'setpoint_ma': None},
            'pump2': {'actual_ma': None, 'setpoint_ma': None},
            'signal': {'power_dbm': None, 'setpoint_dbm': None},
            'meter1': {'power_dbm': None},
            'meter2': {'power_dbm': None},
            'timestamp': None
        }

        # Background update thread
        self._update_thread = None
        self._running = False

    def connect_all(self) -> Dict[str, bool]:
        """
        Connect to all instruments.
        Continues even if some instruments fail - graceful degradation.
        At least 1 power meter is sufficient for measurements.
        """
        results = {}

        # Pump Laser 1
        try:
            self.pump1 = PumpLaserDriver(PUMP_LASER_1_ADDRESS)
            connected = self.pump1.connect()
            identity = self.pump1.get_identity() if connected else ""
            with self._state_lock:
                self.connection_status['pump1']['connected'] = connected
                self.connection_status['pump1']['identity'] = identity
            results['pump1'] = connected
            if connected:
                print("[OK] Pump Laser 1 connected")
        except Exception as e:
            print(f"[FAIL] Pump Laser 1: {e}")
            results['pump1'] = False

        # Pump Laser 2
        try:
            self.pump2 = PumpLaserDriver(PUMP_LASER_2_ADDRESS)
            connected = self.pump2.connect()
            identity = self.pump2.get_identity() if connected else ""
            with self._state_lock:
                self.connection_status['pump2']['connected'] = connected
                self.connection_status['pump2']['identity'] = identity
            results['pump2'] = connected
            if connected:
                print("[OK] Pump Laser 2 connected")
        except Exception as e:
            print(f"[FAIL] Pump Laser 2: {e}")
            results['pump2'] = False

        # Signal Laser
        try:
            self.signal = SignalLaserDriver(SIGNAL_LASER_ADDRESS)
            connected = self.signal.connect()
            identity = self.signal.get_identity() if connected else ""
            with self._state_lock:
                self.connection_status['signal']['connected'] = connected
                self.connection_status['signal']['identity'] = identity
            results['signal'] = connected
            if connected:
                print("[OK] Signal Laser connected")
        except Exception as e:
            print(f"[FAIL] Signal Laser: {e}")
            results['signal'] = False

        # Power Meter 1 (Keysight N7748C)
        try:
            self.meter1 = KeysightN7748CDriver(POWER_METER_N7748C_ADDRESS, channel=1)
            connected = self.meter1.connect()
            identity = self.meter1.get_identity() if connected else ""
            with self._state_lock:
                self.connection_status['meter1']['connected'] = connected
                self.connection_status['meter1']['identity'] = identity
            if connected:
                self.meter1.configure_for_measurement()
                print("[OK] Power Meter 1 (Keysight) connected")
            results['meter1'] = connected
        except Exception as e:
            print(f"[FAIL] Power Meter 1 (Keysight): {e}")
            results['meter1'] = False

        # Power Meter 2 (Thorlabs PM100USB)
        try:
            self.meter2 = ThorlabsPM100USBDriver(POWER_METER_PM100USB_ADDRESS)
            connected = self.meter2.connect()
            identity = self.meter2.get_identity() if connected else ""
            with self._state_lock:
                self.connection_status['meter2']['connected'] = connected
                self.connection_status['meter2']['identity'] = identity
            if connected:
                self.meter2.configure_for_measurement()
                print("[OK] Power Meter 2 (Thorlabs) connected")
            results['meter2'] = connected
        except Exception as e:
            print(f"[FAIL] Power Meter 2 (Thorlabs): {e}")
            results['meter2'] = False

        # Check if at least one power meter is connected
        power_meters_connected = results.get('meter1', False) or results.get('meter2', False)
        if power_meters_connected:
            print("[OK] At least one power meter available - measurements can proceed")
        else:
            print("[WARN] No power meters connected - measurements will not be possible")

        return results

    def start_realtime_updates(self):
        """Start background thread for real-time instrument updates"""
        if self._update_thread and self._update_thread.is_alive():
            return

        self._running = True
        self._update_thread = threading.Thread(target=self._update_loop, daemon=True)
        self._update_thread.start()

    def stop_realtime_updates(self):
        """Stop background update thread"""
        self._running = False
        if self._update_thread:
            self._update_thread.join(timeout=2)

    def _update_loop(self):
        """
        Background loop to update instrument readings.
        Gracefully handles missing/disconnected instruments without error spam.
        """
        while self._running:
            try:
                timestamp = datetime.now().isoformat()

                # Update pump laser 1
                if self.pump1 and self.connection_status['pump1']['connected']:
                    try:
                        actual1 = self.pump1.get_current_actual()
                        setpoint1 = self.pump1.get_current_setpoint()
                        with self._state_lock:
                            self.readings['pump1']['actual_ma'] = actual1
                            self.readings['pump1']['setpoint_ma'] = setpoint1
                    except Exception:
                        # Silently skip if instrument temporarily unavailable
                        pass

                # Update pump laser 2
                if self.pump2 and self.connection_status['pump2']['connected']:
                    try:
                        actual2 = self.pump2.get_current_actual()
                        setpoint2 = self.pump2.get_current_setpoint()
                        with self._state_lock:
                            self.readings['pump2']['actual_ma'] = actual2
                            self.readings['pump2']['setpoint_ma'] = setpoint2
                    except Exception:
                        pass

                # Update signal laser
                if self.signal and self.connection_status['signal']['connected']:
                    try:
                        power_dbm = self.signal.get_power_dbm()
                        with self._state_lock:
                            self.readings['signal']['power_dbm'] = power_dbm
                    except Exception:
                        pass

                # Update power meter 1
                if self.meter1 and self.connection_status['meter1']['connected']:
                    try:
                        dbm1 = self.meter1.get_power_dbm()
                        with self._state_lock:
                            self.readings['meter1']['power_dbm'] = dbm1
                    except Exception:
                        pass

                # Update power meter 2
                if self.meter2 and self.connection_status['meter2']['connected']:
                    try:
                        dbm2 = self.meter2.get_power_dbm()
                        with self._state_lock:
                            self.readings['meter2']['power_dbm'] = dbm2
                    except Exception:
                        pass

                with self._state_lock:
                    self.readings['timestamp'] = timestamp

                time.sleep(0.5)  # Update every 500ms

            except Exception:
                # Silently continue - no error spam
                time.sleep(1)

    def get_status(self) -> Dict:
        """Get current connection status for all instruments"""
        with self._state_lock:
            return self.connection_status.copy()

    def get_readings(self) -> Dict:
        """Get latest instrument readings"""
        with self._state_lock:
            return self.readings.copy()

    def disconnect_all(self):
        """Disconnect all instruments"""
        self.stop_realtime_updates()

        instruments = [
            ('pump1', self.pump1),
            ('pump2', self.pump2),
            ('signal', self.signal),
            ('meter1', self.meter1),
            ('meter2', self.meter2),
        ]

        for name, inst in instruments:
            if inst:
                try:
                    inst.disconnect()
                    with self._state_lock:
                        self.connection_status[name]['connected'] = False
                except Exception as e:
                    print(f"Error disconnecting {name}: {e}")


# Global instance
instrument_manager = InstrumentManager()
