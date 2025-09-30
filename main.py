#!/usr/bin/env python3
"""
Main Entry Point for Thorlabs Multi-Instrument Laser Test System

This system controls:
- Dual Pump Lasers (Thorlabs CLD1015) - USB connection
- Signal Laser (HP8164A) - GPIB connection
- Dual Power Meters:
  - Keysight N7748C (HTTP/TCP at 169.254.229.215)
  - Thorlabs PM100USB (USB connection)

Test Sequence:
- 13 pump laser current settings (from SOW0)
- 10 signal laser power levels (from SOW1: 0-17 dBm)
- Total of 130 measurement points

Author: Generated for multi-instrument laser testing
Date: 2025
"""

import sys
import os
from pathlib import Path

# Add src directory to Python path
src_path = Path(__file__).parent / "src"
sys.path.insert(0, str(src_path))

# Import and run main application
from main_application import main

if __name__ == "__main__":
    print("=" * 60)
    print("Thorlabs Multi-Instrument Laser Test System")
    print("=" * 60)
    print()
    print("Instruments:")
    print("  - Pump Laser #1: USB0::0x1313::0x804F::M01093719::INSTR")
    print("  - Pump Laser #2: USB0::0x1313::0x804F::M00859480::INSTR")
    print("  - Signal Laser:  GPIB0::20::INSTR (HP8164A)")
    print("  - Power Meter #1: 169.254.229.215 (Keysight N7748C)")
    print("  - Power Meter #2: USB::0x1313::0x8072 (Thorlabs PM100USB)")
    print()
    print("Starting GUI...")
    print()

    try:
        main()
    except KeyboardInterrupt:
        print("\nApplication terminated by user")
    except Exception as e:
        print(f"\nFatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)