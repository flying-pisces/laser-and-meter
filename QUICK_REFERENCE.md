# Quick Reference Guide

## Start the Application

```bash
python main.py
```

## Resource Cleanup (Critical for PM100USB)

### Automatic Cleanup
- **On startup** - Runs automatically when `main.py` launches
- **Before tests** - Runs automatically before each test

### Manual Cleanup
1. Open `main.py` GUI
2. Go to "Device Status" tab
3. Click "Cleanup All Resources" button

### Command Line Cleanup
```python
python -c "from main import cleanup_all_resources; [print(line) for line in cleanup_all_resources()]"
```

## Test Connections

### Using GUI
1. Run `python main.py`
2. Go to "Device Status" tab
3. Click "Test All Connections"

### Manual Tests
```bash
# Test power meter
python manual_tests/test_power_meter.py

# Test MaskHub
python manual_tests/test_maskhub_connection.py

# Test pump laser
python pumplaser/examples/laser_test.py
```

## Run Full Tests

```bash
# All automated tests
python -m pytest src/tests/

# Specific test
python src/tests/test_pump_laser_driver.py
```

## Troubleshooting

### "Device in use" Error
1. Click "Cleanup All Resources" in GUI
2. Close other Python scripts
3. Check Task Manager for Python processes
4. Unplug/replug USB device

### No devices detected
```bash
# List VISA resources
python -c "import pyvisa; print(pyvisa.ResourceManager().list_resources())"
```

### MaskHub not connecting
```bash
# Test connection
python manual_tests/test_maskhub_connection.py

# Check config
cat maskhub_config.json
```

## File Structure

```
main.py                    # PRIMARY APPLICATION ← START HERE
src/tests/                 # Automated unit tests
manual_tests/              # Quick verification scripts
CLAUDE.md                  # Developer documentation
CLEANUP_SUMMARY.md         # Recent changes
```

## Common Tasks

### Run a sweep test
1. Start `python main.py`
2. Test connections in "Device Status" tab
3. Configure test in "Test Configuration" tab
4. Click "Start Test"
5. View results in "Test Results" tab

### Configure MaskHub
1. In GUI: "Test Configuration" tab → "Configure MaskHub"
2. Or edit: `maskhub_config.json`

### Save test results
- Click "Save Results" button in GUI
- Or find in `laser_data/` directory

## Dependencies

```bash
pip install pyvisa pyvisa-py requests pandas pyarrow tenacity psutil pythonnet
```

## Need Help?

- See `CLAUDE.md` for complete documentation
- See `src/tests/README.md` for test details
- See `manual_tests/README.md` for manual test guide
