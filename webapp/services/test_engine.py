"""
Test Engine Service

Manages test sweep execution in background thread and broadcasts
real-time updates via WebSocket.
"""

import threading
import time
import uuid
from typing import List, Tuple, Dict
from datetime import datetime
from webapp.services.instrument_manager import instrument_manager


class TestEngine:
    """Singleton class to manage test execution"""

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
        self._test_lock = threading.Lock()

        # Test state
        self.test_running = False
        self.stop_requested = False
        self.test_data = []
        self.test_id = None
        self.current_point = 0
        self.total_points = 0
        self.progress = 0.0

        # Test thread
        self._test_thread = None

    def start_test(self, pump_pairs: List[Tuple[float, float]], signal_powers: List[float]) -> str:
        """Start test sweep in background thread"""

        if self.test_running:
            raise RuntimeError("Test already running")

        # Generate test ID
        test_id = str(uuid.uuid4())[:8]

        # Reset state
        with self._test_lock:
            self.test_running = True
            self.stop_requested = False
            self.test_data = []
            self.test_id = test_id
            self.current_point = 0
            self.total_points = len(pump_pairs) * len(signal_powers)
            self.progress = 0.0

        # Start test thread
        self._test_thread = threading.Thread(
            target=self._run_test_sweep,
            args=(pump_pairs, signal_powers),
            daemon=True
        )
        self._test_thread.start()

        return test_id

    def stop_test(self):
        """Request test to stop"""
        self.stop_requested = True

    def get_status(self) -> Dict:
        """Get current test status"""
        with self._test_lock:
            return {
                'running': self.test_running,
                'test_id': self.test_id,
                'current_point': self.current_point,
                'total_points': self.total_points,
                'progress': self.progress,
                'data_points': len(self.test_data)
            }

    def get_test_data(self) -> List[Dict]:
        """Get current test data"""
        with self._test_lock:
            return self.test_data.copy()

    def _run_test_sweep(self, pump_pairs: List[Tuple[float, float]], signal_powers: List[float]):
        """Execute test sweep (background thread)"""
        try:
            # Import socketio at runtime to avoid circular imports
            from webapp.app import socketio

            print(f"[TEST] Starting test sweep: {len(pump_pairs)} pump pairs × {len(signal_powers)} signal powers = {len(pump_pairs) * len(signal_powers)} points")

            # Enable laser outputs
            print("[TEST] Enabling laser outputs...")
            try:
                socketio.emit('test_status', {'message': 'Enabling laser outputs...'})
            except Exception as e:
                print(f"[TEST] Warning: Could not emit socketio event: {e}")

            if instrument_manager.pump1 and instrument_manager.connection_status['pump1']['connected']:
                print("[TEST] Enabling pump laser 1 output")
                instrument_manager.pump1.set_output(True)
            if instrument_manager.pump2 and instrument_manager.connection_status['pump2']['connected']:
                print("[TEST] Enabling pump laser 2 output")
                instrument_manager.pump2.set_output(True)
            if instrument_manager.signal and instrument_manager.connection_status['signal']['connected']:
                print("[TEST] Enabling signal laser output")
                instrument_manager.signal.set_output(True)

            print("[TEST] Waiting for stabilization...")
            time.sleep(1.0)

            # Run test sweep
            for pump1_ma, pump2_ma in pump_pairs:
                if self.stop_requested:
                    break

                # Set pump currents
                if instrument_manager.pump1 and instrument_manager.connection_status['pump1']['connected']:
                    instrument_manager.pump1.set_current(pump1_ma)
                if instrument_manager.pump2 and instrument_manager.connection_status['pump2']['connected']:
                    instrument_manager.pump2.set_current(pump2_ma)

                time.sleep(2)  # Stabilization

                for signal_dbm in signal_powers:
                    if self.stop_requested:
                        break

                    with self._test_lock:
                        self.current_point += 1
                        self.progress = (self.current_point / self.total_points) * 100

                    # Set signal power
                    if instrument_manager.signal and instrument_manager.connection_status['signal']['connected']:
                        instrument_manager.signal.set_power_dbm(signal_dbm)

                    time.sleep(2)  # Stabilization

                    # Read power meters
                    meter1_dbm = None
                    meter2_dbm = None

                    if instrument_manager.meter1 and instrument_manager.connection_status['meter1']['connected']:
                        try:
                            meter1_dbm = instrument_manager.meter1.get_power_dbm()
                        except:
                            pass

                    if instrument_manager.meter2 and instrument_manager.connection_status['meter2']['connected']:
                        try:
                            meter2_dbm = instrument_manager.meter2.get_power_dbm()
                        except:
                            pass

                    # Store data
                    data_point = {
                        'timestamp': datetime.now().isoformat(),
                        'pump1_current_ma': pump1_ma,
                        'pump2_current_ma': pump2_ma,
                        'signal_power_dbm': signal_dbm,
                        'meter1_power_dbm': meter1_dbm,
                        'meter2_power_dbm': meter2_dbm,
                    }

                    with self._test_lock:
                        self.test_data.append(data_point)

                    # Emit progress update
                    try:
                        socketio.emit('test_progress', {
                            'current': self.current_point,
                            'total': self.total_points,
                            'progress': self.progress,
                            'data_point': data_point
                        })
                    except Exception as e:
                        print(f"[TEST] Warning: Could not emit progress: {e}")

            # Test complete
            status_msg = f"Test stopped. {len(self.test_data)} points collected." if self.stop_requested else \
                        f"Test complete! {len(self.test_data)} points collected."

            print(f"[TEST] {status_msg}")
            try:
                socketio.emit('test_complete', {
                    'message': status_msg,
                    'data_points': len(self.test_data),
                    'stopped': self.stop_requested
                })
            except Exception as e:
                print(f"[TEST] Warning: Could not emit completion: {e}")

        except Exception as e:
            import traceback
            from webapp.app import socketio

            error_details = traceback.format_exc()
            print(f"[TEST ERROR] Test sweep failed: {e}")
            print(error_details)
            try:
                socketio.emit('test_error', {'error': str(e), 'traceback': error_details})
            except Exception as emit_error:
                print(f"[TEST] Could not emit error: {emit_error}")

        finally:
            # Disable laser outputs
            print("[TEST] Disabling laser outputs...")
            try:
                if instrument_manager.pump1 and instrument_manager.connection_status['pump1']['connected']:
                    print("[TEST] Disabling pump laser 1")
                    instrument_manager.pump1.set_output(False)
                if instrument_manager.pump2 and instrument_manager.connection_status['pump2']['connected']:
                    print("[TEST] Disabling pump laser 2")
                    instrument_manager.pump2.set_output(False)
                if instrument_manager.signal and instrument_manager.connection_status['signal']['connected']:
                    print("[TEST] Disabling signal laser")
                    instrument_manager.signal.set_output(False)
            except Exception as e:
                print(f"[TEST] Error disabling outputs: {e}")

            with self._test_lock:
                self.test_running = False
            print("[TEST] Test thread completed")


# Global instance
test_engine = TestEngine()
