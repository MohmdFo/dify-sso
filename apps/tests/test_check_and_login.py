#!/usr/bin/env python3
"""
Test script for the check-and-login endpoint
"""

import requests
from urllib.parse import quote

def test_check_and_login():
    """Test the check-and-login endpoint"""
    
    # Test with a username (URL encoded)
    username = "kaviani.masoud29@gmail.com"
    encoded_username = quote(username)
    
    # Test the endpoint locally (assuming server runs on 8000)
    test_url = f"http://localhost:8000/auth/check-and-login?username={encoded_username}"
    
    print(f"Testing endpoint: {test_url}")
    
    try:
        # First check the Casdoor API directly
        casdoor_url = f"https://casdoor-sidecar.ai-lab.ir/api/v1/users/status?username={encoded_username}"
        print(f"Checking Casdoor API: {casdoor_url}")
        
        response = requests.get(casdoor_url)
        print(f"Casdoor API Response: {response.status_code}")
        if response.status_code == 200:
            data = response.json()
            print(f"User status: {data.get('status', {}).get('status')}")
            print(f"Full response: {data}")
        else:
            print(f"Error: {response.text}")
            
    except Exception as e:
        print(f"Error testing Casdoor API: {e}")

if __name__ == "__main__":
    test_check_and_login()
