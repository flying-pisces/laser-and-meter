# MaskHub Test Station Integration Guide
## Linking Thorlabs Laser System with EdgeCoupling_Lab Test Station (#129)

## Overview

This document provides a comprehensive strategy for integrating the Thorlabs laser control system with the MaskHub test station "EdgeCoupling_Lab" (#129). The integration enables:

- Real-time status monitoring in MaskHub
- Centralized measurement data storage
- Equipment utilization tracking
- Integration with MaskHub's analysis pipeline

## Architecture Overview

### Three-Tier Integration Approach

```
┌─────────────────────────────────────────────────────────────┐
│                    MaskHub Platform                         │
│  ┌──────────────┐  ┌───────────┐  ┌──────────────────┐    │
│  │ Test Station │  │   Runs    │  │   Measurements   │    │
│  │   #129       │──┤           │──┤                  │    │
│  │EdgeCoupling  │  │           │  │  (Data Storage)  │    │
│  └──────────────┘  └───────────┘  └──────────────────┘    │
│         ▲                 ▲                  ▲              │
│         │                 │                  │              │
│    ┌────┴─────┐     ┌────┴─────┐      ┌────┴─────┐       │
│    │Heartbeats│     │ Run      │      │Measurement│       │
│    │  (Status)│     │Metadata  │      │  Upload   │       │
└────┴──────────┴─────┴──────────┴──────┴──────────┴───────┘
         │                 │                  │
         │                 │                  │
┌────────┴─────────────────┴──────────────────┴──────────┐
│           Thorlabs Laser Control System                 │
│  ┌─────────────┐  ┌──────────────┐  ┌──────────────┐  │
│  │  Heartbeat  │  │ Run Manager  │  │  Measurement │  │
│  │   Client    │  │              │  │   Uploader   │  │
│  └─────────────┘  └──────────────┘  └──────────────┘  │
│         ▲                ▲                   ▲          │
│         │                │                   │          │
│  ┌──────┴────────────────┴───────────────────┴──────┐  │
│  │         Main Application (main.py)               │  │
│  │  - Laser control (CLD1015 pumps)                │  │
│  │  - Power meters (N7748C, PM100USB)              │  │
│  │  - Measurement automation                        │  │
│  └─────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────┘
```

## Integration Tiers

### **Tier 1: Heartbeat Integration** ⭐ START HERE
**Complexity**: Low
**Value**: High
**Implementation Time**: 30 minutes

#### What it does:
- Sends periodic status updates to MaskHub every 30 seconds
- Shows station as "alive" in MaskHub dashboard
- Tracks current operation (IDLE, RUNNING, FAILED, FINISHED)
- Links running tests to MaskHub runs

#### Implementation:

**Step 1: Get MaskHub Test Station ID**

Your test station: **EdgeCoupling_Lab** is ID **#129**

You can verify this in MaskHub at: `https://maskhub.psiquantum.com/teststations/129`

**Step 2: Configure Credentials**

Create or update `C:\project\thorlabs\maskhub_config.json`:

```json
{
  "credentials": {
    "api_url": "https://maskhub.psiquantum.com/api",
    "api_v3_url": "https://maskhub.psiquantum.com/api/v3",
    "api_token": "YOUR_API_TOKEN_HERE"
  },
  "station": {
    "teststation_id": 129,
    "heartbeat_interval": 30,
    "station_name": "EdgeCoupling_Lab"
  },
  "settings": {
    "timeout": 30,
    "max_retries": 5,
    "retry_multiplier": 2,
    "retry_min_wait": 15
  }
}
```

**Step 3: Get API Token**

Option A: Via MaskHub Web UI
1. Log into MaskHub: https://maskhub.psiquantum.com
2. Click your username → "API Token"
3. Copy the token

Option B: Via Python (if you have access):
```python
from maskhub import models
user = models.MaskhubUser.query.filter_by(username='your_email@psiquantum.com').first()
print(user.api_token)
```

**Step 4: Integrate with Your Application**

Add to your main application (`main.py` or `src/main_application.py`):

```python
from maskhub.heartbeat_client import MaskHubHeartbeat

class LaserTestApplication:
    def __init__(self):
        # ... your existing initialization ...

        # Add heartbeat client
        self.heartbeat = MaskHubHeartbeat(
            teststation_id=129,  # EdgeCoupling_Lab
            interval_seconds=30
        )
        self.heartbeat.start()
        self.heartbeat.update_status("IDLE", 0)

    def run_test(self):
        try:
            # Notify MaskHub that test is starting
            self.heartbeat.update_status(
                "RUNNING",
                code=0,
                current_run="Laser_Test_20250930_001",
                meta={
                    'test_type': 'pump_laser_characterization',
                    'operator': 'John_Doe',
                    'pump1_serial': 'M01093719',
                    'pump2_serial': 'M00859480'
                }
            )

            # ... your test logic ...

            # Notify completion
            self.heartbeat.update_status("FINISHED", 0)

        except Exception as e:
            # Notify failure
            self.heartbeat.update_status("FAILED", -1, meta={'error': str(e)})
            raise

    def shutdown(self):
        self.heartbeat.update_status("IDLE", 0)
        self.heartbeat.stop()
```

**Step 5: Test It**

```bash
cd C:\project\thorlabs
python -c "from maskhub.heartbeat_client import test_heartbeat; test_heartbeat(129, 60)"
```

This sends heartbeats for 60 seconds. Check MaskHub at:
`https://maskhub.psiquantum.com/teststations/129`

You should see:
- Green indicator showing station is alive
- Last update timestamp
- Current status

---

### **Tier 2: Run Management Integration** ⭐⭐
**Complexity**: Medium
**Value**: High
**Implementation Time**: 2-3 hours

#### What it does:
- Creates "Run" records in MaskHub for each test sequence
- Groups related measurements together
- Tracks run metadata (operator, configuration, timestamps)
- Enables batch analysis of measurement sets

#### Key Concepts:

**MaskHub Run Structure**:
```
Project (e.g., "Laser Testing")
  └── Mask (e.g., "EdgeCoupler_v1")
       └── Lot (e.g., "THORLABS_2025_Q1")
            └── Wafer (e.g., "LASER_BENCH_001")
                 └── Run (e.g., "Characterization_20250930_143000")
                      ├── Measurement 1 (Pump1 @ 100mA, Signal @ 0dBm)
                      ├── Measurement 2 (Pump1 @ 100mA, Signal @ 1dBm)
                      └── ... (130 total measurements)
```

#### Implementation:

**Step 1: Create MaskHub Hierarchy** (One-time setup)

Using MaskHub web UI or API:

```python
from maskhub.maskhub_service import MaskHubService, MaskHubConfig, RunMetadata

# Initialize service
config = MaskHubConfig(
    api_url="https://maskhub.psiquantum.com/api",
    api_v3_url="https://maskhub.psiquantum.com/api/v3",
    api_token="YOUR_TOKEN"
)
service = MaskHubService(config)

# Create run with metadata
run_metadata = RunMetadata(
    mask_id=YOUR_MASK_ID,  # Get this from MaskHub
    run_name="Pump_Laser_Char_20250930_143000",
    project_id=YOUR_PROJECT_ID,
    operator="John_Doe",
    station="EdgeCoupling_Lab",
    test_software_name="Thorlabs_Laser_Control",
    test_software_version="1.0.0",
    expected_measurement_count=130  # 13 currents × 10 power levels
)

run_id = service.create_run(run_metadata)
print(f"Created run: {run_id}")
```

**Step 2: Update LaserMaskHubIntegration**

Modify `maskhub/laser_maskhub_integration.py`:

```python
class LaserMaskHubIntegration:
    def start_run(self, config: LaserRunConfig, heartbeat: Optional[MaskHubHeartbeat] = None):
        """
        Start a new measurement run in MaskHub

        Args:
            config: Run configuration
            heartbeat: Optional heartbeat client to link with
        """
        if not self.service:
            LOGGER.warning("MaskHub service not available - using local mode")
            self.run_id = f"local_run_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            return self.run_id

        # Create run metadata
        metadata = RunMetadata(
            mask_id=config.mask_id,
            run_name=config.run_name,
            project_id=config.project_id,
            operator=config.operator,
            station=config.station,
            test_software_name="Thorlabs_Laser_Control",
            test_software_version="1.0.0"
        )

        # Create run in MaskHub
        self.run_id = self.service.create_run(metadata)
        self.current_run = config

        # Update heartbeat if provided
        if heartbeat:
            heartbeat.update_status("RUNNING", 0, current_run=config.run_name)

        LOGGER.info(f"Started MaskHub run: {self.run_id}")
        return self.run_id
```

**Step 3: Integration Pattern**

```python
from maskhub.heartbeat_client import MaskHubHeartbeat
from maskhub.laser_maskhub_integration import LaserMaskHubIntegration, LaserRunConfig

# Initialize both
heartbeat = MaskHubHeartbeat(teststation_id=129)
integration = LaserMaskHubIntegration(enable_realtime=True)

# Start heartbeat
heartbeat.start()

# Start run (linked to heartbeat)
config = LaserRunConfig(
    mask_id=YOUR_MASK_ID,
    run_name=f"Laser_Test_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
    lot_name="THORLABS_2025_Q1",
    wafer_name="LASER_BENCH_001",
    operator="John_Doe",
    station="EdgeCoupling_Lab"
)

run_id = integration.start_run(config, heartbeat=heartbeat)

# Run your tests...
for pump_current in pump_currents:
    for signal_power in signal_powers:
        # Take measurement
        measurement = take_measurement(pump_current, signal_power)

        # Add to MaskHub
        integration.add_measurement(measurement)

# Finish run
integration.finish_run(trigger_analysis=True)
heartbeat.update_status("FINISHED", 0)
heartbeat.stop()
```

---

### **Tier 3: Full Measurement Upload Integration** ⭐⭐⭐
**Complexity**: High
**Value**: Maximum
**Implementation Time**: 1 day

#### What it does:
- Uploads raw measurement data (Parquet files) to MaskHub S3 storage
- Creates Measurement records with metadata
- Links measurements to devices, dies, and runs
- Enables MaskHub analysis functions to process data
- Provides centralized data repository

#### Prerequisites:
- Tier 1 (Heartbeat) implemented
- Tier 2 (Run Management) implemented
- MaskHub mask/device structure defined
- AWS S3 credentials configured (if using production)

#### Data Flow:

```
Laser Test → Raw Data (Parquet) → Local Save
                                    ↓
                                 MaskHub Upload
                                    ↓
                        ┌───────────┴────────────┐
                        ↓                        ↓
                 S3 Storage              Measurement Record
             (Raw Parquet files)         (Metadata in DB)
                        ↓                        ↓
                        └───────────┬────────────┘
                                    ↓
                          Analysis Functions
                           (Automated processing)
```

#### Implementation:

**Step 1: Define Device Structure in MaskHub**

You need to create a mask in MaskHub that represents your laser test setup:

1. **Project**: "Laser Characterization"
2. **Mask**: "Thorlabs_CLD1015_Testbed"
3. **Devices** on mask:
   - `Laser_1_M01093719` (x=0, y=0)
   - `Laser_2_M00859480` (x=0, y=1)
   - `PowerMeter_N7748C` (x=1, y=0)
   - `PowerMeter_PM100USB` (x=1, y=1)

**Step 2: Update Measurement Upload Logic**

The existing `laser_maskhub_integration.py` already has most of this - you need to:

1. Configure proper mask_id, device IDs
2. Ensure data format matches MaskHub expectations
3. Add device association logic

```python
def add_measurement(self, measurement: LaserMeasurement):
    """Add measurement and optionally upload to MaskHub"""
    self.measurements.append(measurement)

    if not self.service or not self.enable_realtime:
        return

    # Create MeasurementData for upload
    measurement_data = self._create_measurement_data(measurement)

    # Add to upload queue (background thread handles upload)
    self.upload_queue.put(measurement_data)
    self.upload_stats['pending'] += 1
    self.upload_stats['total'] += 1

def _create_measurement_data(self, laser_meas: LaserMeasurement) -> MeasurementData:
    """Convert laser measurement to MaskHub format"""

    # Save raw data to Parquet
    data_path = self._save_raw_data(laser_meas)

    # Determine device
    device_name = laser_meas.device_id

    # Create measurement metadata
    test_meta = {
        'current_setpoint_ma': laser_meas.current_setpoint_ma,
        'current_actual_ma': laser_meas.current_actual_ma,
        'voltage_v': laser_meas.voltage_v,
        'power_mw': laser_meas.power_mw,
        'temperature_c': laser_meas.temperature_c,
        'timestamp': laser_meas.timestamp.isoformat() if laser_meas.timestamp else None,
        **laser_meas.metadata
    }

    return MeasurementData(
        mask_id=self.current_run.mask_id,
        run_name=self.current_run.run_name,
        lot_name=self.current_run.lot_name,
        wafer_name=self.current_run.wafer_name,
        die_x=laser_meas.position[0],
        die_y=laser_meas.position[1],
        device_name=device_name,
        measurement_type=self.current_run.measurement_type,
        test_station_name=self.current_run.station,
        raw_data_path=data_path,
        test_meta=test_meta,
        sequence=len(self.measurements)
    )
```

**Step 3: Configure Storage**

For local development:
```python
# Uses local filesystem
export MASKHUB_STORAGE="/path/to/local/storage"
```

For production:
```python
# Uses S3
export MASKHUB_STORAGE="s3://your-bucket-name"
# Also need AWS credentials
```

---

## Quick Start Integration

### Minimal Working Example (15 minutes)

```python
# File: thorlabs_maskhub_minimal.py

from maskhub.heartbeat_client import MaskHubHeartbeat
import time

# 1. Initialize heartbeat with your test station ID
heartbeat = MaskHubHeartbeat(teststation_id=129)

# 2. Start sending heartbeats
heartbeat.start()

# 3. Update status
heartbeat.update_status("IDLE", 0)

# 4. Simulate test
print("Starting simulated test...")
heartbeat.update_status("RUNNING", 0, current_run="Test_001")

for i in range(10):
    print(f"  Test step {i+1}/10")
    time.sleep(2)  # Simulate work

heartbeat.update_status("FINISHED", 0)

# 5. Cleanup
time.sleep(5)  # Let final heartbeat send
heartbeat.stop()
print("Test complete - check MaskHub station #129")
```

Run it:
```bash
cd C:\project\thorlabs
python thorlabs_maskhub_minimal.py
```

Then check: `https://maskhub.psiquantum.com/teststations/129`

---

## Configuration Guide

### Environment Variables

```bash
# MaskHub API
export MASKHUB_API="https://maskhub.psiquantum.com/api"
export MASKHUB_API_V3="https://maskhub.psiquantum.com/api/v3"
export MASKHUB_API_TOKEN="your-token-here"

# Test Station
export MASKHUB_TESTSTATION_ID="129"
export MASKHUB_STATION_NAME="EdgeCoupling_Lab"

# Storage (local for testing)
export MASKHUB_STORAGE="C:/project/thorlabs/laser_data"
```

### Configuration File Format

`maskhub_config.json`:
```json
{
  "credentials": {
    "api_url": "https://maskhub.psiquantum.com/api",
    "api_v3_url": "https://maskhub.psiquantum.com/api/v3",
    "api_token": "YOUR_TOKEN"
  },
  "station": {
    "teststation_id": 129,
    "heartbeat_interval": 30,
    "station_name": "EdgeCoupling_Lab",
    "hostname": null
  },
  "run_config": {
    "mask_id": null,
    "project_id": null,
    "default_operator": "Unknown",
    "measurement_type": "laser_characterization"
  },
  "settings": {
    "timeout": 30,
    "max_retries": 5,
    "retry_multiplier": 2,
    "retry_min_wait": 15,
    "enable_realtime_upload": false,
    "auto_save_local": true
  }
}
```

---

## Recommended Implementation Plan

### Phase 1: Basic Monitoring (Week 1)
- [ ] Set up MaskHub credentials
- [ ] Implement Tier 1 (Heartbeat)
- [ ] Test with minimal example
- [ ] Verify station appears in MaskHub dashboard
- [ ] Add heartbeat to existing test scripts

### Phase 2: Run Tracking (Week 2)
- [ ] Create MaskHub project/mask structure
- [ ] Implement Tier 2 (Run Management)
- [ ] Link runs with heartbeats
- [ ] Test end-to-end test with run creation
- [ ] Verify runs appear in MaskHub

### Phase 3: Full Data Integration (Week 3-4)
- [ ] Set up device structure in MaskHub
- [ ] Implement Tier 3 (Measurement Upload)
- [ ] Configure storage (local initially)
- [ ] Test measurement upload
- [ ] Validate data in MaskHub
- [ ] Enable analysis functions

### Phase 4: Production Deployment (Week 5)
- [ ] Switch to production storage (S3)
- [ ] Enable automatic uploads
- [ ] Configure error notifications
- [ ] Set up monitoring dashboards
- [ ] Document operational procedures

---

## MaskHub APIs Reference

### Heartbeat API

**Endpoint**: `POST /api/heartbeats/`

**Headers**:
```
X-API-KEY: your-api-token
Content-Type: application/x-www-form-urlencoded
```

**Payload**:
```python
{
    'teststation_id': 129,
    'status': 'RUNNING',  # IDLE, RUNNING, FAILED, FINISHED
    'code': 0,  # 0=normal, <0=error, >0=custom
    'timestamp': '2025-09-30T14:30:00Z',
    'run_name': 'Optional_Run_Name',  # Links to run
    'meta': '{"key": "value"}'  # JSON string
}
```

**Response**: 200 OK with heartbeat record

### Run Creation API

**Endpoint**: `POST /api/v3/runs/`

**Payload**:
```json
{
    "mask_id": 123,
    "name": "Laser_Test_20250930_001",
    "project_id": 45,
    "description": "Pump laser characterization",
    "config": {"pump_currents": [100, 200, ...]},
    "test_software_name": "Thorlabs_Control",
    "test_software_version": "1.0.0"
}
```

### Measurement Upload API

**Endpoint**: `POST /api/v3/measurements/`

**Payload** (multipart/form-data):
```python
{
    'mask_id': 123,
    'run_name': 'Laser_Test_20250930_001',
    'lot_name': 'THORLABS_LOT',
    'wafer_name': 'LASER_WAFER',
    'die_x': 0,
    'die_y': 0,
    'device_name': 'Laser_1_M01093719',
    'measurement_type': 'laser_iv',
    'test_station_name': 'EdgeCoupling_Lab',
    'test_meta': json.dumps({...}),
    'file': (filename, file_data, 'application/octet-stream')
}
```

---

## Troubleshooting

### Heartbeats Not Appearing

1. **Check credentials**: Verify API token is correct
2. **Check test station ID**: Ensure 129 is correct
3. **Check network**: Can you reach maskhub.psiquantum.com?
4. **Check logs**: Look for error messages in application logs
5. **Test manually**:
   ```python
   import requests
   url = "https://maskhub.psiquantum.com/api/heartbeats/"
   headers = {"X-API-KEY": "your-token"}
   data = {"teststation_id": 129, "status": "TEST", "code": 0}
   response = requests.post(url, headers=headers, data=data)
   print(response.status_code, response.text)
   ```

### Runs Not Creating

1. **Verify mask_id exists**: Check in MaskHub web UI
2. **Check project_id**: Verify project access
3. **Validate run name**: Must be unique
4. **Check API endpoint**: Should be `/api/v3/runs/` not `/api/runs/`

### Measurements Not Uploading

1. **Check run exists**: Measurements require valid run
2. **Verify device structure**: Devices must exist on mask
3. **Check file format**: MaskHub expects Parquet format
4. **Validate metadata**: Ensure test_meta is valid JSON
5. **Check storage**: Verify MASKHUB_STORAGE path exists

---

## Benefits of Integration

1. **Centralized Monitoring**
   - See all test stations in one dashboard
   - Real-time status updates
   - Equipment utilization tracking

2. **Data Management**
   - Centralized data repository
   - Automatic backups
   - Version control for measurements

3. **Analysis Integration**
   - Automatic data processing
   - Custom analysis functions
   - Trend analysis across runs

4. **Collaboration**
   - Share data with team
   - Track who ran which tests
   - Document experimental conditions

5. **Traceability**
   - Complete history of measurements
   - Link data to runs to stations
   - Audit trail for quality control

---

## Next Steps

1. **Get MaskHub Access**
   - Request API token from MaskHub admin
   - Verify you can access station #129

2. **Start with Tier 1**
   - Implement heartbeat integration
   - Test for 1 week
   - Verify stability

3. **Add Run Tracking**
   - Create project/mask structure
   - Implement run creation
   - Link with existing tests

4. **Full Integration**
   - Upload measurements
   - Enable analysis functions
   - Set up dashboards

5. **Optimize**
   - Tune upload performance
   - Configure error handling
   - Set up monitoring

---

## Support

- **MaskHub Documentation**: https://maskhub.psiquantum.com/docs
- **Test Station Dashboard**: https://maskhub.psiquantum.com/teststations/129
- **API Documentation**: https://maskhub.psiquantum.com/docs/api

## Questions?

Common questions answered:

**Q: Do I need to stop using local data storage?**
A: No! The integration supports hybrid mode - data is saved locally AND uploaded to MaskHub.

**Q: What happens if MaskHub is down?**
A: Heartbeat client will log errors but won't crash. Measurements will be saved locally and can be uploaded later.

**Q: How much data can I upload?**
A: Effectively unlimited. MaskHub uses S3 storage with automatic scaling.

**Q: Can I upload historical data?**
A: Yes! You can batch-upload past measurements using the API.

**Q: Do I need to change my existing code?**
A: Minimal changes. The integration is designed to wrap around existing code.
