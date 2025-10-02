#!/usr/bin/env python3
"""
Detailed Test for Power Meter #1 (Keysight N7748C)
Compares VISA reading with HTTP reading
"""

import sys
import os
import requests

sys.path.insert(0, os.path.abspath('.'))

from src.drivers.power_meter_driver_dotnet import KeysightN7748CDriver
from src.config.instrument_addresses import KEYSIGHT_N7748C_RESOURCE, KEYSIGHT_N7748C_IP, KEYSIGHT_N7748C_CHANNEL

def test_http_reading():
    """Test HTTP interface reading"""
    print("\n" + "="*70)
    print("HTTP INTERFACE TEST")
    print("="*70)

    url = f"http://{KEYSIGHT_N7748C_IP}/pm/index.html?page=ch1"
    print(f"Web URL: {url}")
    print("(Check this URL in browser to see web interface reading)")

    # Try to fetch power via HTTP API if available
    api_url = f"http://{KEYSIGHT_N7748C_IP}/pm/data.cgi?cmd=getpower&ch=1"
    try:
        response = requests.get(api_url, timeout=5)
        print(f"\nHTTP API Response: {response.text}")
    except Exception as e:
        print(f"\nHTTP API not available (expected): {e}")

    return True


def test_visa_reading():
    """Test VISA interface reading"""
    print("\n" + "="*70)
    print("VISA INTERFACE TEST")
    print("="*70)

    driver = KeysightN7748CDriver(KEYSIGHT_N7748C_RESOURCE, channel=KEYSIGHT_N7748C_CHANNEL)

    print(f"Resource: {KEYSIGHT_N7748C_RESOURCE}")
    print(f"IP: {KEYSIGHT_N7748C_IP}")
    print(f"Channel: {KEYSIGHT_N7748C_CHANNEL}")

    print("\nConnecting...")
    if not driver.connect():
        print("FAILED to connect")
        return False

    print("Connected successfully")

    # Get identity
    identity = driver.get_identity()
    print(f"\nIdentity: {identity}")

    # Configure
    driver.configure_for_measurement()
    print("Configured for measurement")

    # Read power multiple times
    print("\nReading power 5 times:")
    for i in range(5):
        power_dbm = driver.get_power_dbm()
        power_mw = driver.get_power_mw()
        print(f"  Reading {i+1}: {power_dbm:.2f} dBm ({power_mw:.9f} mW)")

    # Try raw SCPI commands
    print("\nRaw SCPI Commands:")
    try:
        print(f"  :FETC{KEYSIGHT_N7748C_CHANNEL}:POW? = {driver.instrument.query(f':FETC{KEYSIGHT_N7748C_CHANNEL}:POW?')}")
    except Exception as e:
        print(f"  FETC failed: {e}")

    try:
        print(f"  :READ{KEYSIGHT_N7748C_CHANNEL}:POW? = {driver.instrument.query(f':READ{KEYSIGHT_N7748C_CHANNEL}:POW?')}")
    except Exception as e:
        print(f"  READ failed: {e}")

    try:
        print(f"  :MEAS{KEYSIGHT_N7748C_CHANNEL}:POW? = {driver.instrument.query(f':MEAS{KEYSIGHT_N7748C_CHANNEL}:POW?')}")
    except Exception as e:
        print(f"  MEAS failed: {e}")

    # Check unit
    try:
        unit = driver.instrument.query(f":SENS{KEYSIGHT_N7748C_CHANNEL}:POW:UNIT?")
        print(f"\nPower Unit: {unit.strip()}")
    except Exception as e:
        print(f"  Failed to get unit: {e}")

    # Disconnect
    driver.disconnect()
    print("\nDisconnected")

    return True


def main():
    print("="*70)
    print("KEYSIGHT N7748C DETAILED TEST")
    print("="*70)
    print("\nThis test will:")
    print("1. Show HTTP web interface URL")
    print("2. Test VISA connection and readings")
    print("3. Compare raw SCPI responses")
    print("\nExpected: -200 dBm (no signal connected)")

    test_http_reading()
    test_visa_reading()

    print("\n" + "="*70)
    print("TEST COMPLETE")
    print("="*70)
    print("\nNOTE: -200 dBm indicates no optical signal (expected)")
    print("If you connect an optical signal, the value should change")
    print(f"Web Interface: http://{KEYSIGHT_N7748C_IP}/pm/index.html?page=ch1")


if __name__ == "__main__":
    main()
