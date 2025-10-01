# Test Suite Organization

This directory contains organized unit and integration tests for the Thorlabs laser characterization system.

## Test Structure

### Unit Tests (Individual Drivers)
- `test_pump_laser_driver.py` - CLD1015 pump laser driver tests
- `test_signal_laser_driver.py` - HP/Agilent 8164A signal laser tests
- `test_keysight_n7748c_driver.py` - Keysight N7748C power meter tests
- `test_thorlabs_pm100usb_driver.py` - Thorlabs PM100USB power meter tests

### Integration Tests
- `test_system_integration_limited.py` - Limited multi-instrument integration test

## Running Tests

### Run All Tests
```bash
python -m pytest src/tests/
```

### Run Specific Test File
```bash
python -m pytest src/tests/test_pump_laser_driver.py
```

### Run Individual Test
```bash
python src/tests/test_pump_laser_driver.py
```

## Test Requirements

- Hardware instruments must be connected
- VISA drivers must be installed
- All dependencies from requirements.txt installed

## Test Coverage

- ✓ Pump laser connection and control
- ✓ Signal laser SCPI commands
- ✓ Keysight power meter HTTP/TCPIP interface
- ✓ Thorlabs PM100USB .NET and VISA drivers
- ✓ Multi-instrument coordination

## Manual Test Scripts (Root Directory)

For quick manual verification, see root directory:
- `test_power_meter.py` - Quick Thorlabs PM100USB test
- `test_maskhub_connection.py` - MaskHub connectivity test
