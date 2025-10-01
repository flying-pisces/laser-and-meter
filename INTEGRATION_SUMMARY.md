# MaskHub Integration Summary
## Quick Reference for EdgeCoupling_Lab Test Station (#129)

## What Was Created

This integration provides three levels of connection between your Thorlabs laser control system and MaskHub:

### 1. **Heartbeat Client** (`maskhub/heartbeat_client.py`)
- Sends status updates every 30 seconds
- Shows station as "alive" in MaskHub
- Reports current operation (IDLE, RUNNING, FAILED, FINISHED)
- **Start here - easiest to implement**

### 2. **Enhanced Integration** (updated `laser_maskhub_integration.py`)
- Links measurements to MaskHub runs
- Groups related data together
- Tracks run metadata

### 3. **Full Documentation** (`MASKHUB_STATION_INTEGRATION.md`)
- Complete integration guide
- API reference
- Troubleshooting tips
- Implementation phases

## Files Created/Modified

```
C:\project\thorlabs\
├── maskhub/
│   ├── heartbeat_client.py              ← NEW: Heartbeat functionality
│   ├── laser_maskhub_integration.py     ← (Exists, ready to enhance)
│   └── maskhub_service.py               ← (Exists, working)
├── MASKHUB_STATION_INTEGRATION.md       ← NEW: Complete guide
├── INTEGRATION_SUMMARY.md               ← NEW: This file
└── example_integrated_test.py           ← NEW: Working example

C:\project\maskhub\
└── CLAUDE.md                            ← UPDATED: MaskHub architecture guide
```

## Quick Start (5 Minutes)

### 1. Get Your API Token

Option A - Via MaskHub Web:
1. Go to https://maskhub.psiquantum.com
2. Click your username → "API Token"
3. Copy the token

Option B - Ask a MaskHub admin for your token

### 2. Configure

Edit or create `C:\project\thorlabs\maskhub_config.json`:

```json
{
  "credentials": {
    "api_url": "https://maskhub.psiquantum.com/api",
    "api_v3_url": "https://maskhub.psiquantum.com/api/v3",
    "api_token": "PASTE_YOUR_TOKEN_HERE"
  },
  "station": {
    "teststation_id": 129,
    "station_name": "EdgeCoupling_Lab"
  }
}
```

### 3. Test It

```bash
cd C:\project\thorlabs
python -c "from maskhub.heartbeat_client import test_heartbeat; test_heartbeat(129, 60)"
```

### 4. Check MaskHub

Go to: https://maskhub.psiquantum.com/teststations/129

You should see:
- ✅ Green status indicator
- 🕐 Recent timestamp
- 📊 Heartbeat records

## Integration Levels

### Level 1: Heartbeat Only (Recommended Start) ⭐
**Time**: 15 minutes
**Benefit**: Real-time station monitoring

Add to your code:
```python
from maskhub.heartbeat_client import MaskHubHeartbeat

# Initialize
heartbeat = MaskHubHeartbeat(teststation_id=129)
heartbeat.start()

# Update status
heartbeat.update_status("IDLE", 0)

# ... your code ...

# When done
heartbeat.stop()
```

### Level 2: Run Tracking ⭐⭐
**Time**: 2 hours
**Benefit**: Organize measurements into runs

```python
from maskhub.laser_maskhub_integration import LaserMaskHubIntegration, LaserRunConfig

integration = LaserMaskHubIntegration()

config = LaserRunConfig(
    mask_id=YOUR_MASK_ID,
    run_name="Test_20250930_001",
    operator="Your_Name"
)

run_id = integration.start_run(config)
# ... take measurements ...
integration.finish_run()
```

### Level 3: Full Upload ⭐⭐⭐
**Time**: 1 day
**Benefit**: Centralized data storage & analysis

See `MASKHUB_STATION_INTEGRATION.md` for complete guide.

## Architecture Overview

```
Your Thorlabs System              MaskHub Platform
┌─────────────────┐              ┌──────────────────┐
│  Laser Control  │              │  Test Station    │
│   Application   │              │  #129            │
│                 │              │  EdgeCoupling_Lab│
└────────┬────────┘              └────────▲─────────┘
         │                                │
         │  Heartbeat (every 30s)         │
         │  - Status: IDLE/RUNNING        │
         │  - Current run name            │
         │  - Equipment health            │
         └────────────────────────────────┘
```

## Key Concepts

### Test Station (#129)
Your equipment in MaskHub. Tracks:
- Availability (is it running?)
- Current operation (what's it doing?)
- Measurement history
- Utilization statistics

### Heartbeat
Periodic status update (~30 seconds)
- "I'm alive"
- "I'm currently doing X"
- "Everything is OK" (or "I have an error")

### Run
A group of related measurements
- E.g., "Laser characterization 2025-09-30"
- Contains multiple measurements
- Has metadata (operator, configuration, etc.)

### Measurement
Individual data point
- Raw data file (Parquet)
- Metadata (current, voltage, temperature)
- Links to run, device, test station

## Common Scenarios

### Scenario 1: Simple Status Monitoring
**Goal**: Just want MaskHub to know station is alive

```python
heartbeat = MaskHubHeartbeat(129)
heartbeat.start()
# ... your existing code runs unchanged ...
heartbeat.stop()
```

### Scenario 2: Track When Tests Run
**Goal**: See test activity in MaskHub dashboard

```python
heartbeat = MaskHubHeartbeat(129)
heartbeat.start()

# Before test
heartbeat.update_status("RUNNING", 0, current_run="My_Test")

# ... run test ...

# After test
heartbeat.update_status("FINISHED", 0)
heartbeat.stop()
```

### Scenario 3: Full Integration
**Goal**: Store all data in MaskHub

See `example_integrated_test.py` for complete working example.

## MaskHub URLs

- **Your Test Station**: https://maskhub.psiquantum.com/teststations/129
- **Station Dashboard**: https://maskhub.psiquantum.com/teststations/dashboard
- **API Documentation**: https://maskhub.psiquantum.com/docs/api
- **Main Documentation**: https://maskhub.psiquantum.com/docs

## Status Codes

### Status Strings
- `"IDLE"` - Station ready, not testing
- `"RUNNING"` - Test in progress
- `"FINISHED"` - Test completed successfully
- `"FAILED"` - Test encountered error

### Code Values
- `0` - Normal operation
- `< 0` - Error state (e.g., -1 for failures)
- `> 0` - Custom states (if needed)

## Troubleshooting

### "No MaskHub credentials found"
✅ **This is OK for local-only mode**
- Data still saved locally
- Heartbeats logged to console
- No cloud upload

To fix:
1. Get API token from MaskHub
2. Update `maskhub_config.json`
3. Restart application

### "Connection refused" or "Timeout"
Check:
- [ ] Can you access https://maskhub.psiquantum.com in browser?
- [ ] Is API token correct?
- [ ] Is test station ID correct (129)?
- [ ] Firewall blocking outbound HTTPS?

### "Test station not found"
- Verify test station ID is 129
- Check you have access to EdgeCoupling_Lab station
- Ask MaskHub admin if unsure

### Heartbeats not appearing in MaskHub
1. Check `maskhub_config.json` has correct token
2. Test manually:
   ```bash
   python -c "from maskhub.heartbeat_client import test_heartbeat; test_heartbeat(129, 10)"
   ```
3. Check logs for error messages
4. Verify network connectivity

## Next Steps

### Immediate (Today)
1. [ ] Get MaskHub API token
2. [ ] Configure `maskhub_config.json`
3. [ ] Run heartbeat test
4. [ ] Verify station appears in MaskHub

### Short Term (This Week)
1. [ ] Add heartbeat to existing scripts
2. [ ] Test with real laser runs
3. [ ] Verify status updates work
4. [ ] Share MaskHub URL with team

### Medium Term (Next 2 Weeks)
1. [ ] Set up run tracking
2. [ ] Create mask structure in MaskHub
3. [ ] Link measurements to runs
4. [ ] Configure analysis functions

### Long Term (Next Month)
1. [ ] Enable automatic data upload
2. [ ] Set up monitoring dashboards
3. [ ] Train team on MaskHub access
4. [ ] Document operational procedures

## Benefits

### For You
- 📊 See equipment status at a glance
- 📁 Centralized data storage
- 📈 Track utilization and productivity
- 🔍 Easy data search and retrieval

### For Your Team
- 👥 Know when equipment is available
- 📝 See what tests were run
- 💾 Access historical data
- 🤝 Share results easily

### For Organization
- 📊 Equipment utilization metrics
- 🏭 Resource planning data
- 📈 Performance trending
- ✅ Quality traceability

## Support & Resources

### Documentation
- **This integration**: `MASKHUB_STATION_INTEGRATION.md`
- **MaskHub platform**: https://maskhub.psiquantum.com/docs
- **MaskHub architecture**: `C:\project\maskhub\CLAUDE.md`

### Examples
- **Minimal example**: In `MASKHUB_STATION_INTEGRATION.md`
- **Full example**: `example_integrated_test.py`
- **Existing integration**: `maskhub/laser_maskhub_integration.py`

### Getting Help
1. Check troubleshooting section above
2. Review `MASKHUB_STATION_INTEGRATION.md`
3. Check MaskHub documentation
4. Contact MaskHub administrators
5. Review MaskHub entity code: `C:\project\maskhub\maskhub\entities\test_station\`

## Implementation Checklist

### Prerequisites
- [ ] MaskHub account created
- [ ] Access to EdgeCoupling_Lab station (#129)
- [ ] API token obtained
- [ ] Python environment with `requests` installed

### Tier 1: Heartbeat (Start Here)
- [ ] Create/update `maskhub_config.json`
- [ ] Add API token
- [ ] Test heartbeat: `test_heartbeat(129, 60)`
- [ ] Verify in MaskHub web UI
- [ ] Add to your application code
- [ ] Test with actual operations

### Tier 2: Run Tracking
- [ ] Create MaskHub project
- [ ] Create mask for laser setup
- [ ] Get mask_id
- [ ] Update `LaserRunConfig` with mask_id
- [ ] Test run creation
- [ ] Link runs with heartbeat
- [ ] Verify runs appear in MaskHub

### Tier 3: Full Upload
- [ ] Define device structure
- [ ] Configure storage (local first)
- [ ] Test measurement upload
- [ ] Verify data in MaskHub
- [ ] Enable analysis functions
- [ ] Switch to production storage (S3)

## Configuration Template

Save as `maskhub_config.json`:

```json
{
  "credentials": {
    "api_url": "https://maskhub.psiquantum.com/api",
    "api_v3_url": "https://maskhub.psiquantum.com/api/v3",
    "api_token": "YOUR_TOKEN_HERE"
  },
  "station": {
    "teststation_id": 129,
    "heartbeat_interval": 30,
    "station_name": "EdgeCoupling_Lab"
  },
  "run_config": {
    "mask_id": null,
    "project_id": null,
    "default_operator": "Unknown"
  },
  "settings": {
    "timeout": 30,
    "max_retries": 5,
    "enable_realtime_upload": false,
    "auto_save_local": true
  }
}
```

## Final Notes

### Start Small
- Begin with just heartbeat (Tier 1)
- Get comfortable with that
- Then add run tracking (Tier 2)
- Finally enable full upload (Tier 3)

### Hybrid Mode
You can run in hybrid mode:
- Save data locally (always works)
- AND upload to MaskHub (when available)
- Best of both worlds!

### No Breaking Changes
This integration wraps around your existing code.
Your current system continues to work exactly as before.

### Questions?
Read the comprehensive guide: `MASKHUB_STATION_INTEGRATION.md`

---

**Created**: 2025-09-30
**Test Station**: EdgeCoupling_Lab (#129)
**Integration Version**: 1.0
