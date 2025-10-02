# Thorlabs Official Examples Reference

## Source Repository
- **GitHub**: https://github.com/Thorlabs/Current_And_Temperature_Controller_Examples
- **Local Clone**: `pumplaser/Current_And_Temperature_Controller_Examples/` (not tracked in git)

## Clone Instructions
```bash
cd pumplaser
git clone https://github.com/Thorlabs/Current_And_Temperature_Controller_Examples.git
```

## Key Examples Used

### CLD10xy Python Examples
- **Location**: `Python/CLD10xy Laser Diode Controllers/`
- **Files**:
  - `CLD1010 using PyVISA.py` - Official SCPI commands
  - `CLD1010_ctypes.py` - DLL-based control
  - `README.md` - Documentation

### Official SCPI Commands
```python
# Set current (Amperes)
instr.write("source1:current:level:amplitude 0.065")

# Get current setpoint
instr.query("source1:current:level:amplitude?")
```

## Our Implementation
See `OFFICIAL_THORLABS_SCPI_ANALYSIS.md` for detailed analysis and `src/drivers/pump_laser_driver.py` for implementation.

---
**Note**: The Thorlabs examples repository is cloned locally but not tracked in our git repository to avoid nested git repo issues.
