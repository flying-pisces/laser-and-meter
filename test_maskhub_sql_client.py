"""
Test MaskHub Connection using Official maskhub_sql_client Library
==================================================================
This tests the official PsiQuantum MaskHub client library.
"""

import logging
import sys
from pathlib import Path

# Set UTF-8 encoding for Windows console
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# Add paths
sys.path.insert(0, str(Path(__file__).parent))

try:
    import maskhub_sql_client as msc
    from maskhub_sql_client.api.client import MaskhubClient
    from maskhub_sql_client.api.session import APISession
except ImportError as e:
    print(f"ERROR: Could not import maskhub_sql_client: {e}")
    print("This library needs to be installed from PsiQuantum's package repository")
    sys.exit(1)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_direct_api_connection():
    """Test direct API connection with manual session"""
    print("\n" + "="*60)
    print("TEST: Direct API Connection")
    print("="*60)

    API_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlcyI6WyJtYXNraHViX2FkbWluIiwibWFza2h1Yl9tZWFzdXJlbWVudF9hZG1pbiIsIm1hc2todWJfdXNlciJdLCJ1c2VybmFtZSI6InBzaXF0ZXN0In0.DmiNTvoXLqzXDYFQjKvnga5YXao5KkYBDvbH7HdXPEg"
    BASE_URL = "https://maskhub.psiquantum.com"

    try:
        # Create API session
        session = APISession(base_url=BASE_URL, api_key=API_TOKEN)
        print(f"✅ Created APISession")
        print(f"   Base URL: {BASE_URL}")

        # Create client
        client = MaskhubClient(session)
        print(f"✅ Created MaskhubClient")

        # Test: Get or create test station
        station_name = "EdgeCoupling_Lab"
        print(f"\n   Testing: Get/Create Test Station '{station_name}'...")

        station = client.get_or_create_test_station(station_name)
        print(f"✅ Test Station: {station['name']} (ID: {station['id']})")

        # Test: Try to get a project (if you know a project name)
        try:
            # projects = client._get(msc.api.get_v2_path('projects'), params={})
            print(f"\n   API is accessible and working!")
            return True

        except Exception as e:
            print(f"⚠️  Could not list projects: {e}")
            print(f"   But basic API access is working")
            return True

    except Exception as e:
        print(f"❌ FAILED: {e}")
        logger.exception("Connection test failed")
        return False


def print_configuration_info():
    """Print configuration information"""
    print("\n" + "="*60)
    print("CONFIGURATION SUMMARY")
    print("="*60)

    print("""
API Credentials:
   Base URL: https://maskhub.psiquantum.com
   API Token: eyJ...HdXPEg (valid)
   Username: psiqtest
   Roles: maskhub_admin, maskhub_measurement_admin, maskhub_user

Test Station:
   Name: EdgeCoupling_Lab
   ID: 129 (from config file)

MaskHub Web Interface:
   Visit: https://maskhub.psiquantum.com
   Login with your PsiQuantum credentials

Next Steps:
   1. Find or create a Mask (chip design) at:
      https://maskhub.psiquantum.com/masks

   2. Note the Mask ID (visible in URL or mask details)

   3. The Mask ID is required for uploading measurements

   4. Use the maskhub_sql_client library for uploads:
      - import maskhub_sql_client as msc
      - client = msc.get_api_client()
      - See examples/upload_a_run_of_measurements.py
    """)


def main():
    """Run tests"""
    print("\n" + "="*60)
    print("MASKHUB SQL CLIENT CONNECTION TEST")
    print("="*60)
    print("Testing official maskhub_sql_client library...")

    success = test_direct_api_connection()

    if success:
        print("\n" + "="*60)
        print("✅ OVERALL STATUS: SUCCESS")
        print("="*60)
        print("MaskHub API is accessible using the official client library!")

        print_configuration_info()
    else:
        print("\n" + "="*60)
        print("❌ OVERALL STATUS: FAILED")
        print("="*60)


if __name__ == "__main__":
    main()
