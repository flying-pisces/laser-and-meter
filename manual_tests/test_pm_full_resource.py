#!/usr/bin/env python3
"""Test PM100USB with full resource name"""
import sys
import os

pm_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'Python-Driver-for-Thorlabs-power-meter')
sys.path.insert(0, pm_path)

from ThorlabsPowerMeter import ThorlabsPowerMeter

print('Testing PM100USB connection with correct resource name...')
print('='*60)

# Try the full resource name from VISA listing
full_resource = 'USB0::0x1313::0x8072::1905573::0::INSTR'

print(f'Attempting to connect to: {full_resource}')

device_list = ThorlabsPowerMeter.listDevices()
print(f'\nDriver found {device_list.resourceCount} device(s):')
for i, res in enumerate(device_list.resourceName):
    print(f'  {i}: {res}')

print(f'\nTrying connectForce with full resource name...')
device = device_list.connectForce(full_resource)

if device and device.isConnected:
    print('[OK] Connected!')
    print(f'Resource: {device.resourceNameConnected}')

    # Get sensor info
    device.getSensorInfo()
    print(f'Sensor: {device.sensorName}')
    print(f'S/N: {device.sensorSerialNumber}')

    # Configure and read
    device.setWaveLength(1550)
    device.setPowerAutoRange(True)
    device.setAverageTime(0.01)

    for i in range(3):
        device.updatePowerReading(0.1)
        print(f'Power: {device.meterPowerReading} {device.meterPowerUnit}')

    device.disconnect()
else:
    print('[ERROR] Failed to connect')

print('='*60)
