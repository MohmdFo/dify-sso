#!/usr/bin/env python3
"""
Quick test script to verify user permissions and access levels.
"""

import os
import requests
import logging
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Load environment variables
load_dotenv()

DIFY_DOMAIN = os.getenv("DIFY_DOMAIN")

def test_user_access(console_token):
    """
    Test user access with the given console token.
    """
    if not DIFY_DOMAIN:
        logging.error("DIFY_DOMAIN not set in environment")
        return False
    
    headers = {
        'Authorization': f'Bearer {console_token}',
        'Content-Type': 'application/json'
    }
    
    base_url = f"https://{DIFY_DOMAIN}"
    
    # Test endpoints that require different permission levels
    test_endpoints = [
        ('/console/api/workspaces/current', 'Current workspace info'),
        ('/console/api/apps', 'Apps list'),
        ('/console/api/datasets', 'Datasets list'),
        ('/console/api/account/profile', 'User profile'),
        ('/console/api/features', 'System features'),
    ]
    
    logging.info(f"🧪 Testing user access with token: {console_token[:20]}...")
    
    for endpoint, description in test_endpoints:
        try:
            url = f"{base_url}{endpoint}"
            response = requests.get(url, headers=headers, timeout=10)
            
            if response.status_code == 200:
                logging.info(f"✅ {description}: SUCCESS")
                data = response.json()
                if 'data' in data:
                    logging.info(f"   Data received: {type(data['data'])}")
            elif response.status_code == 403:
                logging.warning(f"🚫 {description}: FORBIDDEN - Permission denied")
            elif response.status_code == 401:
                logging.warning(f"🔐 {description}: UNAUTHORIZED - Invalid token")
            else:
                logging.warning(f"⚠️  {description}: HTTP {response.status_code}")
                
        except Exception as e:
            logging.error(f"❌ {description}: ERROR - {e}")
    
    return True

def main():
    """
    Interactive test function.
    """
    print("🧪 Dify User Access Tester")
    print("=" * 40)
    
    console_token = input("Enter console token to test: ").strip()
    
    if not console_token:
        print("No token provided. Exiting.")
        return
    
    test_user_access(console_token)

if __name__ == "__main__":
    main()
