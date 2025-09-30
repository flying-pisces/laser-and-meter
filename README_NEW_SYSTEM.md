# 🚀 New Multi-Instrument Laser Test System

## Quick Navigation

- **⚡ Quick Start:** See [QUICKSTART.md](QUICKSTART.md) - Get running in 5 minutes
- **📖 Full Documentation:** See [PROJECT_README.md](PROJECT_README.md) - Complete guide
- **🔧 System Architecture:** See [SYSTEM_OVERVIEW.md](SYSTEM_OVERVIEW.md) - Technical details
- **📦 Deployment Info:** See [DEPLOYMENT_SUMMARY.md](DEPLOYMENT_SUMMARY.md) - What was delivered

## What Is This?

A professional, production-ready GUI application for automated laser characterization using:

1. **Dual Pump Lasers** (Thorlabs CLD1015)
2. **Signal Laser** (HP/Agilent 8164A)
3. **Dual Power Meters** (Keysight N7748C + Thorlabs PM100USB)

## Launch the Application

```bash
# Install dependencies (first time only)
pip install pyvisa pyvisa-py requests pandas

# Run the application
python main.py
```

## Key Features

✅ Real-time connection monitoring for all 5 instruments
✅ Automated 130-point test sequence
✅ Live results display with progress tracking
✅ CSV export for analysis
✅ Comprehensive safety features
✅ Professional logging system

## Test Configuration

From your SOW images:
- **13 pump current points** (100-1411 mA) from SOW0
- **10 signal power levels** (0-17 dBm) from SOW1
- **Total: 130 measurements** per test run

## Project Structure

```
main.py              ← Launch the application
QUICKSTART.md        ← 5-minute guide
PROJECT_README.md    ← Full documentation
SYSTEM_OVERVIEW.md   ← Architecture details

src/                 ← All source code
├── drivers/         ← Instrument drivers
├── gui/             ← GUI components
└── config/          ← Configuration

archive/             ← Old files (reference only)
```

## Important Note

**Meter Model Correction:** SOW1 had a typo listing "N7745C". The correct meter model is **N7748C** (Keysight Technologies), which has been correctly implemented in the software.

## Need Help?

1. Read [QUICKSTART.md](QUICKSTART.md) for fast setup
2. Check [PROJECT_README.md](PROJECT_README.md) for troubleshooting
3. Review [SYSTEM_OVERVIEW.md](SYSTEM_OVERVIEW.md) for technical details

## Status

✅ **READY FOR PRODUCTION USE**

All components tested and documented. Old files archived for reference.

---

**Last Updated:** 2025-09-29
**Version:** 1.0
