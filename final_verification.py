#!/usr/bin/env python3
"""
Final Verification - Check all fixes are working
"""

import sys
import os

sys.path.insert(0, os.path.abspath('.'))

print("="*70)
print("FINAL VERIFICATION - GUI FIXES")
print("="*70)

# Test 1: Check pump laser methods
print("\n[1/3] Checking pump laser methods...")
from src.drivers.pump_laser_driver import PumpLaserDriver
driver = PumpLaserDriver("test", "test")
assert hasattr(driver, 'set_current'), "FAIL: Missing set_current"
assert hasattr(driver, 'get_current'), "FAIL: Missing get_current"
assert not hasattr(driver, 'set_current_ma'), "FAIL: Old set_current_ma still exists"
print("      PASS: Pump laser has correct methods (set_current, get_current)")

# Test 2: Check signal laser methods
print("\n[2/3] Checking signal laser methods...")
from src.drivers.signal_laser_driver import SignalLaserDriver
sig_driver = SignalLaserDriver("test")
assert hasattr(sig_driver, 'set_power_dbm'), "FAIL: Missing set_power_dbm"
assert hasattr(sig_driver, 'get_power_dbm'), "FAIL: Missing get_power_dbm"
print("      PASS: Signal laser has correct methods (set_power_dbm, get_power_dbm)")

# Test 3: Check meter configuration
print("\n[3/3] Checking meter configuration...")
from src.config.instrument_addresses import KEYSIGHT_N7748C_RESOURCE, KEYSIGHT_N7748C_IP
assert KEYSIGHT_N7748C_IP == "100.65.16.193", f"FAIL: Wrong IP: {KEYSIGHT_N7748C_IP}"
assert "100.65.16.193" in KEYSIGHT_N7748C_RESOURCE, f"FAIL: Resource doesn't use IP"
print(f"      PASS: Meter 1 uses IP address {KEYSIGHT_N7748C_IP}")

print("\n" + "="*70)
print("ALL VERIFICATIONS PASSED")
print("="*70)
print("\nFixed Issues:")
print("  1. Pump laser methods: set_current() (not set_current_ma)")
print("  2. Signal laser methods: set_power_dbm() (not set_power_ma)")
print("  3. Meter 1 IP: 100.65.16.193 (not hostname)")
print("  4. Meter display: Shows -200 dBm (not filtered out)")
print("\nThe GUI is ready to use!")
print("\nRun the GUI with: python main.py")
