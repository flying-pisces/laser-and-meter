"""
Instrument Address Configuration
Centralized configuration for all instrument addresses
"""

# Pump Lasers (Thorlabs CLD1015)
PUMP_LASER_1_ADDRESS = "USB0::0x1313::0x804F::M01093719::INSTR"  # USBInstrument2
PUMP_LASER_2_ADDRESS = "USB0::0x1313::0x804F::M00859480::0::INSTR"  # USBInstrument3

# Signal Laser (HP/Agilent 8164A)
SIGNAL_LASER_ADDRESS = "GPIB0::20::INSTR"

# Power Meters
# Keysight N7748C - Use IP address for reliability (same as EC2-EDWA project)
KEYSIGHT_N7748C_IP = "100.65.16.193"
KEYSIGHT_N7748C_RESOURCE = f"TCPIP0::{KEYSIGHT_N7748C_IP}::inst0::INSTR"
KEYSIGHT_N7748C_CHANNEL = 1

THORLABS_PM100USB_ADDRESS = "USB0::0x1313::0x8072::1905573::0::INSTR"  # USBInstrument4

# Test Sequence Configuration (from SOW images)

# SOW: Pump Laser Current Settings
# Yellow line indicates current limits:
#   - Pump#1: 50mA is MINIMUM for default testing (values above yellow line unchecked by default)
#   - Pump#2: 200mA is MINIMUM for default testing (values above yellow line unchecked by default)
PUMP_LASER_CURRENTS = [
    # (Item#, Pump Laser#1 mA, Pump Laser#2 mA, Default_Checked)
    # Above yellow line - unchecked by default (outside safe testing range)
    (1, 1450, 1300, False),
    (2, 1400, 1200, False),
    (3, 1300, 1100, False),
    (4, 1200, 1000, False),
    (5, 1100, 900, False),
    (6, 1000, 800, False),
    (7, 900, 700, False),
    (8, 800, 600, False),
    (9, 700, 500, False),
    (10, 600, 400, False),
    (11, 500, 300, False),
    (12, 400, 200, False),  # Pump2 at yellow line
    (13, 300, 100, False),
    (14, 200, 100, False),
    (15, 100, 100, False),
    # Below yellow line - checked by default (safe testing range)
    (16, 50, 200, True),    # Pump1 at yellow line, Pump2 at yellow line
    (17, 50, 100, True),    # Pump1 at yellow line
    (18, 50, 50, True),     # Both at minimum - ADDED per requirements
]

# SOW1: Signal Laser Power Settings (10 levels in dBm)
SIGNAL_LASER_POWERS_DBM = [0, 1, 3, 5, 7, 9, 11, 13, 15, 17]

# Test Parameters
DEFAULT_STABILIZATION_TIME_S = 2.0  # Time to wait after setting parameters
DEFAULT_READINGS_PER_POINT = 5  # Number of readings to average per point

# Dictionary format for easier access
INSTRUMENT_ADDRESSES = {
    "pump_laser_1": PUMP_LASER_1_ADDRESS,
    "pump_laser_2": PUMP_LASER_2_ADDRESS,
    "signal_laser": SIGNAL_LASER_ADDRESS,
    "power_meter_1": KEYSIGHT_N7748C_RESOURCE,
    "power_meter_2": THORLABS_PM100USB_ADDRESS
}