"""
MaskHub Heartbeat Client for Thorlabs Laser Station
====================================================

Sends periodic status updates to MaskHub test station to track:
- Station availability
- Current operation status
- Active run information
- Equipment health
"""

import logging
import time
import threading
from datetime import datetime
from typing import Optional, Dict, Any
from dataclasses import dataclass

import requests

from .maskhub_config import MaskHubConfigManager

LOGGER = logging.getLogger(__name__)


@dataclass
class HeartbeatConfig:
    """Configuration for heartbeat updates"""
    teststation_id: int  # MaskHub test station ID (e.g., 129 for EdgeCoupling_Lab)
    interval_seconds: int = 30  # Send heartbeat every 30 seconds
    enabled: bool = True


class MaskHubHeartbeat:
    """
    Manages periodic heartbeat updates to MaskHub test station

    Usage:
        heartbeat = MaskHubHeartbeat(teststation_id=129)
        heartbeat.start()

        # Update status during operations
        heartbeat.update_status("RUNNING", 0, current_run="Laser_Test_20250930")

        # Stop when done
        heartbeat.stop()
    """

    def __init__(self,
                 teststation_id: int,
                 config_manager: Optional[MaskHubConfigManager] = None,
                 interval_seconds: int = 30):
        """
        Initialize heartbeat client

        Args:
            teststation_id: MaskHub test station ID
            config_manager: Optional config manager (creates new if None)
            interval_seconds: Seconds between heartbeat updates
        """
        self.config = HeartbeatConfig(
            teststation_id=teststation_id,
            interval_seconds=interval_seconds
        )

        # Get MaskHub credentials
        self.config_manager = config_manager or MaskHubConfigManager()
        self.credentials = self.config_manager.get_credentials()

        if not self.credentials:
            LOGGER.warning("No MaskHub credentials - heartbeats will be logged only")
            self.config.enabled = False

        # Runtime state
        self.current_status = "IDLE"
        self.current_code = 0
        self.current_run: Optional[str] = None
        self.current_meta: Dict[str, Any] = {}

        # Threading
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._running = False

    def start(self):
        """Start sending periodic heartbeats"""
        if self._running:
            LOGGER.warning("Heartbeat already running")
            return

        self._stop_event.clear()
        self._running = True
        self._thread = threading.Thread(
            target=self._heartbeat_loop,
            daemon=True,
            name="MaskHubHeartbeat"
        )
        self._thread.start()
        LOGGER.info(f"Started heartbeat for test station {self.config.teststation_id}")

    def stop(self):
        """Stop sending heartbeats"""
        if not self._running:
            return

        LOGGER.info("Stopping heartbeat...")
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)
        self._running = False
        LOGGER.info("Heartbeat stopped")

    def update_status(self,
                     status: str,
                     code: int = 0,
                     current_run: Optional[str] = None,
                     meta: Optional[Dict[str, Any]] = None):
        """
        Update current status information

        Args:
            status: Status string (e.g., "IDLE", "RUNNING", "FAILED", "FINISHED")
            code: Status code (< 0 for errors, 0 for normal, > 0 for custom states)
            current_run: Optional name of current run
            meta: Optional metadata dictionary
        """
        self.current_status = status
        self.current_code = code
        self.current_run = current_run
        if meta:
            self.current_meta.update(meta)

        LOGGER.debug(f"Status updated: {status} (code={code}, run={current_run})")

    def send_heartbeat_now(self) -> bool:
        """
        Send heartbeat immediately (outside normal interval)

        Returns:
            True if successful, False otherwise
        """
        return self._send_heartbeat()

    def _heartbeat_loop(self):
        """Background thread loop for sending periodic heartbeats"""
        while not self._stop_event.is_set():
            try:
                self._send_heartbeat()
            except Exception as e:
                LOGGER.error(f"Error sending heartbeat: {e}")

            # Wait for next interval (or stop signal)
            self._stop_event.wait(self.config.interval_seconds)

    def _send_heartbeat(self) -> bool:
        """
        Send a single heartbeat to MaskHub

        Returns:
            True if successful, False otherwise
        """
        if not self.config.enabled or not self.credentials:
            # Log-only mode
            LOGGER.info(
                f"[LOCAL] Heartbeat: station={self.config.teststation_id}, "
                f"status={self.current_status}, code={self.current_code}, "
                f"run={self.current_run}"
            )
            return True

        try:
            # Prepare heartbeat payload
            payload = {
                'teststation_id': self.config.teststation_id,
                'status': self.current_status,
                'code': self.current_code,
                'timestamp': datetime.utcnow().isoformat() + 'Z',
            }

            # Add optional fields
            if self.current_run:
                payload['run_name'] = self.current_run

            if self.current_meta:
                import json
                payload['meta'] = json.dumps(self.current_meta)

            # Send POST request to MaskHub
            url = f"{self.credentials.api_url}/heartbeats/"
            headers = {
                'X-API-KEY': self.credentials.api_token,
                'Content-Type': 'application/x-www-form-urlencoded'
            }

            response = requests.post(
                url,
                data=payload,
                headers=headers,
                timeout=10
            )

            if response.status_code < 400:
                LOGGER.debug(f"Heartbeat sent successfully: {response.status_code}")
                return True
            else:
                LOGGER.error(f"Heartbeat failed: {response.status_code} - {response.text}")
                return False

        except requests.exceptions.RequestException as e:
            LOGGER.error(f"Failed to send heartbeat: {e}")
            return False
        except Exception as e:
            LOGGER.error(f"Unexpected error sending heartbeat: {e}")
            return False

    def __enter__(self):
        """Context manager entry"""
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        if exc_type:
            # Report error status
            self.update_status("FAILED", -1, meta={
                'error': str(exc_val),
                'error_type': exc_type.__name__
            })
            self.send_heartbeat_now()
        else:
            # Report completion
            self.update_status("FINISHED", 0)
            self.send_heartbeat_now()

        self.stop()


# Convenience function for testing
def test_heartbeat(teststation_id: int, duration_seconds: int = 60):
    """
    Test heartbeat functionality for specified duration

    Args:
        teststation_id: Test station ID in MaskHub
        duration_seconds: How long to run test
    """
    print(f"Testing heartbeat for station {teststation_id} for {duration_seconds}s...")

    with MaskHubHeartbeat(teststation_id) as heartbeat:
        heartbeat.update_status("TESTING", 0, meta={'test_mode': True})

        for i in range(duration_seconds // 10):
            print(f"Heartbeat running... ({i*10}s)")
            time.sleep(10)

        print("Heartbeat test complete")


if __name__ == "__main__":
    # Quick test
    import sys
    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) > 1:
        station_id = int(sys.argv[1])
    else:
        station_id = 129  # Default to EdgeCoupling_Lab

    test_heartbeat(station_id, duration_seconds=60)
