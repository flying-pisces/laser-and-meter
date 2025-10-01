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
KEYSIGHT_N7748C_RESOURCE = "TCPIP0::K-N7748C-00152::inst0::INSTR"  # Corrected from N7745C typo in SOW1
KEYSIGHT_N7748C_CHANNEL = 1

THORLABS_PM100USB_ADDRESS = "USB0::0x1313::0x8072::1905573::0::INSTR"  # USBInstrument4

# Test Sequence Configuration (from SOW images)

# SOW0: Pump Laser Current Settings (13 measurement points)
PUMP_LASER_CURRENTS = [
    # (Item#, Pump Laser#1 mA, Pump Laser#2 mA)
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
    (13, 100, 100)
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