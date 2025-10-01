# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Multi-instrument laser characterization system integrating:
- **Dual pump lasers** (Thorlabs CLD1015)
- **Signal laser** (HP/Agilent 8164A)
- **Dual power meters** (Keysight N7748C via TCPIP, Thorlabs PM100USB via USB)
- **MaskHub integration** for cloud data upload with local fallback
- **GUI and CLI interfaces** for automated sweep testing

## Development Commands

### Install Dependencies
```bash
# Core dependencies
pip install pyvisa pyvisa-py requests pandas pyarrow tenacity psutil

# Power meter .NET driver
cd Python-Driver-for-Thorlabs-power-meter
pip install pythonnet
```

### Run Main Application
```bash
# Main GUI application with resource cleanup (RECOMMENDED)
python main.py

# Alternative: Full multi-instrument system
python src/main_application.py
```

### Run Tests
```bash
# Automated unit tests (in src/tests/)
python -m pytest src/tests/                           # All tests
python src/tests/test_pump_laser_driver.py            # Pump laser tests
python src/tests/test_keysight_n7748c_driver.py       # Keysight meter
python src/tests/test_thorlabs_pm100usb_driver.py     # PM100USB tests
python src/tests/test_system_integration_limited.py   # Integration test

# Manual verification tests (in manual_tests/)
python manual_tests/test_power_meter.py               # Quick PM100USB test
python manual_tests/test_maskhub_connection.py        # MaskHub connectivity

# Example scripts
python pumplaser/examples/laser_test.py               # Test CLD1015 lasers
```

## Architecture

### Main Application Architecture

**Primary Interface: `main.py`** (Enhanced Dual Laser System)
- **Resource cleanup on startup** - Closes all existing VISA/USB/Python processes
- **Critical for PM100USB** - Only allows single application access
- Dual CLD1015 pump lasers + Keysight N7748C or Thorlabs PM100USB power meter
- HTTP power meter integration (IP: 169.254.229.215)
- Smart current selection UI with multi-level test configuration
- MaskHub integration with local fallback
- **Pre-test cleanup** - Ensures exclusive instrument access before each test run

**Alternative: `src/main_application.py`** (Full Multi-Instrument System)
- All five instruments: 2 pump lasers + signal laser + 2 power meters
- VISA/TCPIP/GPIB communication stack
- Comprehensive test matrix from SOW (13 pump currents × 10 signal powers)
- Modular driver architecture with centralized configuration

### Resource Cleanup Features (main.py)

The main application includes comprehensive resource management:
1. **Startup cleanup** - Closes all VISA resources and triggers garbage collection
2. **Process detection** - Identifies other Python processes using instruments
3. **Pre-test cleanup** - Ensures clean state before each test run
4. **Manual cleanup button** - User-triggered resource release
5. **Automatic disconnection** - Safe laser shutdown after tests

### Key Module Structure

```
.
├── main.py                       # PRIMARY APPLICATION (with resource cleanup)
├── enhanced_end_to_end_test_gui.py  # Source file for main.py
│
├── src/
│   ├── drivers/                  # Individual instrument drivers
│   │   ├── pump_laser_driver.py      # CLD1015 via VISA USB
│   │   ├── signal_laser_driver.py    # 8164A via VISA GPIB
│   │   └── power_meter_driver.py     # N7748C (TCPIP) + PM100USB (USB)
│   ├── gui/
│   │   └── main_window.py            # Multi-tab GUI with InstrumentStatus widget
│   ├── config/
│   │   └── instrument_addresses.py   # Centralized address/test config
│   ├── main_application.py           # TestApplication controller (alternative)
│   └── tests/                        # Automated unit & integration tests
│       ├── README.md
│       ├── test_pump_laser_driver.py
│       ├── test_signal_laser_driver.py
│       ├── test_keysight_n7748c_driver.py
│       ├── test_thorlabs_pm100usb_driver.py
│       └── test_system_integration_limited.py
│
├── manual_tests/                 # Quick verification scripts
│   ├── README.md
│   ├── test_power_meter.py
│   ├── test_dotnet_pm.py
│   ├── test_pm_full_resource.py
│   └── test_maskhub_connection.py
│
├── pumplaser/                    # Standalone pump laser package
│   ├── pump_laser.py             # CLD1015 driver
│   └── examples/                 # Laser control examples
│
├── maskhub/                      # MaskHub integration
│   ├── maskhub_service.py        # Core API service with retry logic
│   ├── laser_maskhub_integration.py  # Laser-specific integration
│   └── maskhub_config.py         # Config management
│
└── Python-Driver-for-Thorlabs-power-meter/
    ├── ThorlabsPowerMeter.py     # .NET wrapper via pythonnet
    └── test_setup.py             # DLL verification
```

### Communication Protocols

- **VISA USB**: Pump lasers (CLD1015), Thorlabs PM100USB
- **VISA TCPIP**: Keysight N7748C (169.254.229.215)
- **VISA GPIB**: Signal laser (HP 8164A)
- **HTTP REST**: Alternative N7748C interface (Channel 1 readings)
- **MaskHub REST API**: Data upload with tenacity retry

### Instrument Address Configuration

All addresses centralized in `src/config/instrument_addresses.py`:
- Pump Laser 1: `USB0::0x1313::0x804F::M01093719::INSTR`
- Pump Laser 2: `USB0::0x1313::0x804F::M00859480::0::INSTR`
- Keysight N7748C: `TCPIP0::K-N7748C-00152::inst0::INSTR`
- Thorlabs PM100USB: `USB0::0x1313::0x8072::1905573::0::INSTR`
- Signal Laser: `GPIB0::20::INSTR`

### Test Configuration

**Dual Laser Tests** (enhanced_end_to_end_test_gui.py):
- Configurable current levels with smart checkbox selection
- Auto-enable lower currents when higher currents selected
- Per-laser configuration and stabilization timing
- MaskHub upload with local fallback

**Full System Tests** (src/main_application.py):
- 13 pump current pairs (100-1411 mA, defined in `PUMP_LASER_CURRENTS`)
- 10 signal power levels (0-17 dBm, defined in `SIGNAL_LASER_POWERS_DBM`)
- 5 readings per point with 2s stabilization (configurable)

## MaskHub Integration

### Setup
```python
# Create config file ~/.maskhub_config.json
{
  "api_url": "https://maskhub.psiquantum.com/api",
  "api_token": "your_token"
}
```

### Architecture
- `MaskHubService`: Core upload service with exponential backoff retry
- `LaserMaskHubIntegration`: Laser-specific wrapper
- Automatic local-only fallback if MaskHub unavailable
- Failed upload tracking and retry logic

## Common Development Patterns

### Running the Application
```bash
# Start main GUI (recommended - includes resource cleanup)
python main.py

# The application will:
# 1. Perform automatic resource cleanup on startup
# 2. Detect available laser resources
# 3. Initialize MaskHub integration
# 4. Display device status tab for connection testing
```

### Troubleshooting Resource Access Issues

**PM100USB "Device in use" errors:**
1. Click "Cleanup All Resources" button in main.py GUI
2. Close any other Python scripts using instruments
3. Check for hung Python processes: Task Manager → Python processes
4. Unplug/replug USB device as last resort

**Manual cleanup:**
```python
from main import cleanup_all_resources
report = cleanup_all_resources()
for line in report:
    print(line)
```

### Adding New Instrument
1. Create driver in `src/drivers/` extending base pattern (connect/disconnect/query)
2. Add address to `src/config/instrument_addresses.py`
3. Update `InstrumentStatus` widget in `src/gui/main_window.py`
4. Add to `TestApplication.__init__()` in `src/main_application.py`

### Troubleshooting VISA
```bash
# List available resources
python -c "import pyvisa; print(pyvisa.ResourceManager().list_resources())"

# Test specific instruments
python manual_tests/test_power_meter.py
python pumplaser/examples/laser_test.py
```

## Platform Notes

- **Windows**: Primary platform, full USB/GPIB access
- **WSL/Linux**: Thorlabs .NET driver requires Mono runtime
- NI-VISA backend recommended over pyvisa-py for performance

## PM100USB Power Meter Integration Status

### Current Situation
The Thorlabs PM100USB (S/N: 1905573) at `USB0::0x1313::0x8072::1905573::0::INSTR` is detected by both .NET and VISA interfaces but connection attempts fail.

### Detection Results
- **VISA Detection**: ✓ Device found at 2 resource strings
  - `USB0::0x1313::0x8072::1905573::0::INSTR`
  - `USB0::0x1313::0x8072::a&118ef4bb&0&0000::0::INSTR`
- **VISA Connection**: ✗ Fails with `VI_ERROR_RSRC_NFOUND`
- **.NET Driver Detection**: ✓ Found as `USB0::0x1313::0x8072::::INSTR`
- **.NET Driver Connection**: ✗ Fails silently (returns None)

### Possible Causes
1. **Driver Conflict**: Another application may have exclusive access
2. **USB Port Issue**: Device may need different USB port or hub
3. **Permissions**: Windows may require administrative access
4. **Driver Version**: .NET DLL may be incompatible with device firmware
5. **Device State**: Power meter may need reset or reboot

### Implemented Solution in GUI
The `PowerMeterThorlabs` class in `enhanced_end_to_end_test_gui.py` implements:
- Dual connection strategy (.NET primary, VISA fallback)
- Graceful failure handling with status messages
- Resource name detection and display

### Workaround Options
1. **Use Keysight N7748C**: Already working via HTTP at 169.254.229.215
2. **Thorlabs Software**: Use official Thorlabs Optical Power Monitor software
3. **Device Reset**: Power cycle the PM100USB
4. **Driver Reinstall**: Reinstall Thorlabs TLPM drivers from official source

### Testing Commands
```bash
# Test .NET driver
python test_power_meter.py

# Test VISA detection
python -c "import pyvisa; rm = pyvisa.ResourceManager(); print(rm.list_resources())"

# Test integration
python test_dotnet_pm.py
```