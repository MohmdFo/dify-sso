#!/usr/bin/env python3
"""
Test script for Casdoor webhook functionality.

This script allows you to test the webhook endpoints locally without needing Casdoor to send actual webhook requests.
"""

import json
import requests
import sys
import time

# Configuration
WEBHOOK_BASE_URL = "http://localhost:8001/v1/auth"  # Adjust port as needed
DIFY_DOMAIN = "dify.ai-lab.ir"

def test_webhook_health():
    """Test the webhook health check endpoint."""
    print("🔍 Testing webhook health check...")
    
    try:
        response = requests.get(f"{WEBHOOK_BASE_URL}/webhook/test", timeout=10)
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Webhook health check passed")
            print(f"   Status: {result.get('status')}")
            print(f"   Dify Domain: {result.get('dify_domain')}")
            print(f"   Dify Logout URL: {result.get('dify_logout_url')}")
            print(f"   Domain Valid: {result.get('domain_valid')}")
            print(f"   Redis Connected: {result.get('redis_connected')}")
            return True
        else:
            print(f"❌ Health check failed: {response.status_code} - {response.text}")
            return False
    except requests.exceptions.RequestException as e:
        print(f"❌ Health check failed: Connection error - {e}")
        return False

def test_manual_logout(user_email="test@example.com", account_id=None):
    """Test manual logout functionality."""
    print(f"🔍 Testing manual logout for user: {user_email}")
    
    payload = {"user": user_email}
    if account_id:
        payload["account_id"] = account_id
    
    try:
        response = requests.post(
            f"{WEBHOOK_BASE_URL}/webhook/test-logout",
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=10
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Manual logout test completed")
            print(f"   Status: {result.get('status')}")
            print(f"   Message: {result.get('message')}")
            if result.get('account_id'):
                print(f"   Account ID: {result.get('account_id')}")
            return True
        else:
            print(f"❌ Manual logout failed: {response.status_code} - {response.text}")
            return False
    except requests.exceptions.RequestException as e:
        print(f"❌ Manual logout failed: Connection error - {e}")
        return False

def test_full_webhook(user_email="test@example.com"):
    """Test the full webhook endpoint with a mock Casdoor payload."""
    print(f"🔍 Testing full webhook with mock Casdoor payload...")
    
    # Mock Casdoor webhook payload
    payload = {
        "id": int(time.time()),  # Use timestamp as ID
        "owner": "built-in",
        "name": f"test-logout-{int(time.time())}",
        "createdTime": "2025-09-07T10:00:00Z",
        "organization": "organization_sharif",
        "clientIp": "192.168.1.100",
        "user": user_email.split('@')[0],  # Username from email
        "method": "POST",
        "requestUri": "/api/logout",
        "action": "logout",
        "isTriggered": False,
        "object": '{"test": true}',
        "extendedUser": {
            "name": user_email.split('@')[0],
            "email": user_email,
            "displayName": "Test User",
            "firstName": "Test",
            "lastName": "User"
        }
    }
    
    try:
        response = requests.post(
            f"{WEBHOOK_BASE_URL}/webhook",
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=10
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Full webhook test completed")
            print(f"   Status: {result.get('status')}")
            print(f"   Message: {result.get('message')}")
            if result.get('user'):
                print(f"   User: {result.get('user')}")
            if result.get('account_id'):
                print(f"   Account ID: {result.get('account_id')}")
            return True
        else:
            print(f"❌ Full webhook test failed: {response.status_code} - {response.text}")
            return False
    except requests.exceptions.RequestException as e:
        print(f"❌ Full webhook test failed: Connection error - {e}")
        return False

def main():
    """Run all webhook tests."""
    print("🚀 Starting Casdoor Webhook Tests")
    print(f"   Base URL: {WEBHOOK_BASE_URL}")
    print("-" * 50)
    
    tests_passed = 0
    total_tests = 0
    
    # Test 1: Health check
    total_tests += 1
    if test_webhook_health():
        tests_passed += 1
    print()
    
    # Test 2: Manual logout (without account ID)
    total_tests += 1
    if test_manual_logout("test@example.com"):
        tests_passed += 1
    print()
    
    # Test 3: Manual logout (with account ID) 
    total_tests += 1
    if test_manual_logout("test@example.com", "test-account-123"):
        tests_passed += 1
    print()
    
    # Test 4: Full webhook simulation
    total_tests += 1
    if test_full_webhook("test@example.com"):
        tests_passed += 1
    print()
    
    # Summary
    print("-" * 50)
    print(f"🏁 Tests completed: {tests_passed}/{total_tests} passed")
    
    if tests_passed == total_tests:
        print("🎉 All tests passed! Webhook functionality is working correctly.")
        return 0
    else:
        print("⚠️  Some tests failed. Check the output above for details.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
