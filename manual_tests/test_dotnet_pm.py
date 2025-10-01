#!/usr/bin/env python3
"""Test .NET driver loading for PM100USB"""
import os
import sys

pm_path = os.path.join(os.path.dirname(__file__), 'Python-Driver-for-Thorlabs-power-meter')
sys.path.insert(0, pm_path)

print('Testing .NET DLL loading...')
print('='*60)

try:
    import pythonnet
    print('1. pythonnet imported OK')

    import clr
    print('2. CLR loaded OK')

    dll_path = os.path.join(pm_path, 'Thorlabs_DotNet_dll')
    print(f'3. DLL path: {dll_path}')

    if dll_path.upper() not in [path.upper() for path in sys.path]:
        sys.path.insert(0, dll_path)
        print(f'   Added to sys.path')

    dll_file = os.path.join(dll_path, 'Thorlabs.TLPM_64.Interop.dll')
    print(f'4. DLL file exists: {os.path.exists(dll_file)}')

    print('5. Attempting to add reference...')
    try:
        clr.AddReference('Thorlabs.TLPM_64.Interop')
        print('   [OK] Reference added')
    except Exception as e:
        print(f'   [ERROR] {e}')
        print('   Trying alternative method...')
        clr.AddReference(dll_file)
        print('   [OK] Reference added via file path')

    print('6. Attempting to import TLPM...')
    from Thorlabs.TLPM_64.Interop import TLPM
    print('   [OK] TLPM imported')

    print('7. Listing devices...')
    from ThorlabsPowerMeter import ThorlabsPowerMeter
    deviceList = ThorlabsPowerMeter.listDevices()
    print(f'   Found {deviceList.resourceCount} device(s)')

    if deviceList.resourceCount > 0:
        print(f'   Connecting to: {deviceList.resourceName[0]}')
        device = deviceList.connect(deviceList.resourceName[0])

        if device and device.isConnected:
            print('   [OK] Connected successfully!')
            device.disconnect()
        else:
            print('   [ERROR] Connection returned None')

    print('\n[SUCCESS] All components loaded successfully!')

except Exception as e:
    import traceback
    print(f'\n[ERROR] {e}')
    traceback.print_exc()

print('='*60)
