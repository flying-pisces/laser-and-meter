# MaskHub Integration - Quick Reference Card

## ✅ Setup Status

| Item | Status | Value |
|------|--------|-------|
| API Token | ✅ Configured | `eyJ...PEg` |
| Test Station | ✅ Created | EdgeCoupling_Lab (ID: 129) |
| Connection | ✅ Tested | All tests PASSED |
| Mask ID | ⚠️ **NEEDED** | Get from https://maskhub.psiquantum.com/masks |

---

## 🚀 Quick Start (3 Steps)

### 1. Get Your Mask ID
```
Visit: https://maskhub.psiquantum.com/masks
Find your chip design → Copy the ID number
```

### 2. Integrate Code into main.py
```
Follow: MASKHUB_GUI_INTEGRATION_GUIDE.md
Time: ~30 minutes
Lines to add: ~300
```

### 3. Run Test with Upload
```
1. Set Mask ID in GUI
2. Check "Enable MaskHub Upload"
3. Run test → uploads automatically
4. View plot → click "Upload Plot to MaskHub"
```

---

## 📊 What Gets Uploaded

### During Test Sweep
- **Each measurement point** → Real-time upload
- **Data format**: Parquet files
- **Metadata**: pump currents, signal power, meter readings
- **Location**: `POST /api/v3/measurements`

### After Test Complete
- **Plots** → Manual upload via button
- **Format**: PNG image (150 DPI)
- **Location**: Attached to run as file

---

## 🔧 Key Files

| File | Purpose |
|------|---------|
| `maskhub_config.json` | Credentials & settings (✅ configured) |
| `maskhub/maskhub_service.py` | Upload service (✅ working) |
| `main.py` | Your GUI (needs integration) |
| `laser_data/{run_name}/` | Local data backup (auto-created) |

---

## 📍 Important URLs

```
MaskHub Web:        https://maskhub.psiquantum.com
Your Test Station:  https://maskhub.psiquantum.com/teststations/129
Find Masks:         https://maskhub.psiquantum.com/masks
View Runs:          https://maskhub.psiquantum.com/runs
API Docs:           https://maskhub.psiquantum.com/api/v2/
```

---

## 🐛 Common Issues

### Upload Not Working?
```python
# Check in GUI:
1. "Enable MaskHub Upload" is checked ✓
2. Mask ID is filled in
3. Status shows "✓ Connected to MaskHub"

# Still not working? Run:
python test_maskhub_connection.py
```

### Can't Find Mask ID?
```
1. Go to https://maskhub.psiquantum.com/masks
2. Login with PsiQuantum credentials
3. Search for your chip design name
4. Click on it → URL will show: /masks/{ID}
5. Copy that ID number
```

### Uploads Failing?
```
Data is ALWAYS saved locally to:
laser_data/{run_name}/

You can manually upload later or re-run upload
```

---

## 💡 Pro Tips

### Test Run Names
Use descriptive names:
```
Good: Chuck_Yin_Laser_Test_20251009_Sweep1
Bad:  test_1
```

### Batch Uploads
If network fails during test:
- Data saves locally automatically
- Re-upload from `laser_data/` directory later
- Or re-run test with upload enabled

### Plot Quality
Plots saved at 150 DPI for good quality
Change in code if needed: `fig.savefig(plot_file, dpi=300)`

---

## 📦 Integration Checklist

- [ ] Read `MASKHUB_GUI_INTEGRATION_GUIDE.md`
- [ ] Get Mask ID from MaskHub web interface
- [ ] Add MaskHub imports to main.py
- [ ] Add MaskHubPanel class
- [ ] Modify setup_ui() to add panel
- [ ] Update start_test() for run creation
- [ ] Update _run_test_sweep() for uploads
- [ ] Update plot_results() for plot upload
- [ ] Test with small dataset first
- [ ] Verify uploads on MaskHub web interface

---

## 📞 Getting Help

### Test Connection
```bash
python test_maskhub_connection.py
```

### Check Config
```bash
cat maskhub_config.json  # Linux/Mac
type maskhub_config.json  # Windows
```

### View Documentation
```
Full docs: MASKHUB_INTEGRATION_SUMMARY.md
GUI guide: MASKHUB_GUI_INTEGRATION_GUIDE.md
```

---

## ✨ What You'll See After Integration

### In GUI
```
┌─────────────────────────────────────────┐
│ MaskHub Integration                      │
├─────────────────────────────────────────┤
│ ☑ Enable MaskHub Upload                 │
│   ✓ Connected to MaskHub                │
│                                          │
│ Mask ID: [123]  (Required)              │
│ Run Name: [Chuck_Yin_Laser_Test_...]    │
│ Operator: [Chuck Yin]                   │
│ Uploads: 15/20 (2 failed)               │
└─────────────────────────────────────────┘
```

### On MaskHub
```
Your Run Page:
  - Name: Chuck_Yin_Laser_Test_20251009_143022
  - Measurements: 20 uploaded
  - Attachments: test_results_plot.png
  - Status: Complete
  - Test Station: EdgeCoupling_Lab
```

---

**Ready? Start with getting your Mask ID, then follow the integration guide!**
