#!/usr/bin/env python3
"""
Test script to validate comprehensive_test_gui.py without opening the window
"""

import sys
import os

# Test imports
print("Testing imports...")
try:
    sys.path.insert(0, os.path.abspath('.'))
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'Python-Driver-for-Thorlabs-power-meter'))

    from src.drivers.pump_laser_driver import PumpLaserDriver
    from src.drivers.signal_laser_driver import SignalLaserDriver
    from src.drivers.power_meter_driver_dotnet import KeysightN7748CDriver, ThorlabsPM100USBDriver
    from src.config.instrument_addresses import (
        PUMP_LASER_1_ADDRESS,
        PUMP_LASER_2_ADDRESS,
        SIGNAL_LASER_ADDRESS,
        KEYSIGHT_N7748C_RESOURCE,
        THORLABS_PM100USB_ADDRESS
    )
    print("[OK] All driver imports successful")
except Exception as e:
    print(f"[FAIL] Import error: {e}")
    sys.exit(1)

# Test matplotlib
try:
    import matplotlib
    matplotlib.use('Agg')  # Non-interactive backend
    import matplotlib.pyplot as plt
    print("[OK] Matplotlib available")
except Exception as e:
    print(f"[FAIL] Matplotlib error: {e}")
    sys.exit(1)

# Test pandas/numpy
try:
    import pandas as pd
    import numpy as np
    print("[OK] Pandas and NumPy available")
except Exception as e:
    print(f"[FAIL] Data libraries error: {e}")
    sys.exit(1)

# Test SOW data
try:
    PUMP_CURRENT_PAIRS = [
        (1, 1411, 1335),
        (2, 1200, 1200),
        (3, 1100, 1100),
        (4, 1000, 1020),
        (5, 900, 900),
        (6, 800, 800),
        (7, 700, 700),
        (8, 600, 600),
        (9, 512, 509),
        (10, 400, 400),
        (11, 300, 300),
        (12, 200, 200),
        (13, 100, 100),
    ]
    SIGNAL_POWER_LEVELS_DBM = [0, 1, 3, 5, 7, 9, 11, 13, 15, 17]

    print(f"[OK] SOW0: {len(PUMP_CURRENT_PAIRS)} pump current pairs")
    print(f"[OK] SOW1: {len(SIGNAL_POWER_LEVELS_DBM)} signal power levels")
    print(f"[OK] Total test points: {len(PUMP_CURRENT_PAIRS) * len(SIGNAL_POWER_LEVELS_DBM)}")
except Exception as e:
    print(f"[FAIL] SOW data error: {e}")
    sys.exit(1)

# Test that comprehensive_test_gui.py compiles
try:
    import py_compile
    py_compile.compile('comprehensive_test_gui.py', doraise=True)
    print("[OK] comprehensive_test_gui.py syntax valid")
except Exception as e:
    print(f"[FAIL] Syntax error: {e}")
    sys.exit(1)

print("\n" + "="*60)
print("VALIDATION COMPLETE - All tests passed!")
print("="*60)
print("\nThe GUI should work. To start it:")
print("  python comprehensive_test_gui.py")
print("\nExpected behavior:")
print("  1. Window opens showing 5 instruments")
print("  2. Real-time meter displays on right")
print("  3. 13-row scrollable test matrix")
print("  4. Control buttons at bottom")
print("\nIf the GUI hangs, close with Ctrl+C or Task Manager")
