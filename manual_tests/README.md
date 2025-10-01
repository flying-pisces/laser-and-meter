# Manual Test Scripts

Quick verification scripts for individual instrument testing and debugging.

## Available Tests

### Power Meter Tests
- **test_power_meter.py** - Test Thorlabs PM100USB via .NET driver and VISA
- **test_dotnet_pm.py** - Specific .NET driver connection test
- **test_pm_full_resource.py** - Full resource name testing for PM100USB

### MaskHub Integration
- **test_maskhub_connection.py** - Test MaskHub API connectivity and authentication

## Usage

Run individual test scripts directly:

```bash
python manual_tests/test_power_meter.py
python manual_tests/test_maskhub_connection.py
```

## Purpose

These scripts are for:
- Quick hardware verification
- Troubleshooting connection issues
- Testing individual components without full system setup
- Debugging instrument communication

## See Also

- **src/tests/** - Automated unit and integration tests
- **main.py** - Main GUI application
