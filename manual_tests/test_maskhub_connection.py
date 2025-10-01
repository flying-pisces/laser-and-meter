#!/usr/bin/env python3
"""
Simple test to verify MaskHub connection
"""

import json
import requests
from pathlib import Path

# Load config
config_path = Path(__file__).parent / "maskhub_config.json"
with open(config_path) as f:
    config = json.load(f)

credentials = config["credentials"]
station_id = config["station"]["teststation_id"]

print("=" * 60)
print("MaskHub Connection Test")
print("=" * 60)
print(f"API URL: {credentials['api_url']}")
print(f"Test Station ID: {station_id}")
print(f"Token: {credentials['api_token'][:20]}...")
print()

# Test 1: Simple GET request to check API is accessible
print("Test 1: Checking API accessibility...")
try:
    response = requests.get(
        f"{credentials['api_url']}/",
        timeout=10
    )
    print(f"[OK] API is accessible (status: {response.status_code})")
except Exception as e:
    print(f"[FAIL] Cannot reach API: {e}")
    exit(1)

# Test 2: Try to get test station info
print("\nTest 2: Fetching test station info...")
try:
    response = requests.get(
        f"{credentials['api_url']}/teststations/{station_id}",
        headers={
            'X-API-KEY': credentials['api_token']
        },
        timeout=10
    )
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        station_data = response.json()
        print(f"[OK] Station found: {station_data.get('name', 'Unknown')}")
    else:
        print(f"Response: {response.text[:200]}")
except Exception as e:
    print(f"[FAIL] Error: {e}")

# Test 3: Try to send a heartbeat
print("\nTest 3: Sending test heartbeat...")
try:
    payload = {
        'teststation_id': station_id,
        'status': 'TEST',
        'code': 0,
    }

    response = requests.post(
        f"{credentials['api_url']}/heartbeats/",
        data=payload,
        headers={
            'X-API-KEY': credentials['api_token'],
            'Content-Type': 'application/x-www-form-urlencoded'
        },
        timeout=10
    )

    print(f"Status: {response.status_code}")
    if response.status_code < 400:
        print("[OK] Heartbeat sent successfully!")
        print(f"Response: {response.json()}")
    else:
        print(f"[FAIL] Heartbeat failed")
        print(f"Response: {response.text[:500]}")

except Exception as e:
    print(f"[FAIL] Error: {e}")
    import traceback
    traceback.print_exc()

print()
print("=" * 60)
print("Test complete")
print("=" * 60)
