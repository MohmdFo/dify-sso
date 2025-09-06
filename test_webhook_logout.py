#!/usr/bin/env python3
"""
Test webhook-triggered logout with real Bearer tokens.

This simulates what happens when Casdoor sends a logout webhook.
"""

import requests
import json
import sys
import os

def test_webhook_logout():
    """Test the webhook endpoint with a logout payload."""
    print("🧪 Testing webhook-triggered logout with Bearer tokens...")
    
    # The webhook payload that Casdoor sends
    webhook_payload = {
        "action": "logout",
        "object": {
            "email": "test.user@example.com",
            "name": "Test User",
            "sub": "test.user@example.com",
            "username": "testuser"
        },
        "timestamp": "2024-01-09T10:00:00Z"
    }
    
    try:
        # Test the webhook endpoint (assuming it's running on localhost:8000)
        webhook_url = "http://localhost:8000/webhook/casdoor"
        
        print(f"📡 Sending webhook to: {webhook_url}")
        print(f"📋 Payload: {json.dumps(webhook_payload, indent=2)}")
        
        response = requests.post(
            webhook_url,
            json=webhook_payload,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "Casdoor-Webhook/1.0",
            },
            timeout=10
        )
        
        print(f"📊 Response Status: {response.status_code}")
        print(f"📄 Response Body: {response.text}")
        
        if response.status_code == 200:
            print("✅ Webhook logout successful!")
            
            # Check response content
            try:
                result = response.json()
                if result.get("message") == "Logout processed successfully":
                    print("🎯 Perfect! Logout was processed successfully")
                    return True
            except:
                pass
                
        else:
            print(f"⚠️ Webhook returned {response.status_code}")
            
    except requests.exceptions.ConnectionError:
        print("🔌 Cannot connect to webhook endpoint (is the server running?)")
        print("💡 To test this, run: python -m uvicorn apps.main:app --reload")
        
    except Exception as e:
        print(f"❌ Webhook test failed: {e}")
    
    return False

def test_external_logout_endpoint():
    """Test the external logout endpoint directly."""
    print("\n🧪 Testing external logout endpoint...")
    
    try:
        logout_url = "http://localhost:8000/logout/test.user@example.com"
        
        print(f"📡 Calling logout endpoint: {logout_url}")
        
        response = requests.post(
            logout_url,
            headers={"Content-Type": "application/json"},
            timeout=10
        )
        
        print(f"📊 Response Status: {response.status_code}")
        print(f"📄 Response Body: {response.text}")
        
        if response.status_code == 200:
            try:
                result = response.json()
                if result.get("success"):
                    print("✅ External logout successful!")
                    return True
            except:
                pass
                
    except requests.exceptions.ConnectionError:
        print("🔌 Cannot connect to logout endpoint (is the server running?)")
        
    except Exception as e:
        print(f"❌ External logout test failed: {e}")
    
    return False

def main():
    print("🚀 Testing Webhook-Triggered Bearer Token Logout")
    print("=" * 55)
    
    webhook_success = test_webhook_logout()
    external_success = test_external_logout_endpoint()
    
    print("\n" + "=" * 55)
    print("📊 WEBHOOK TEST RESULTS")
    print("=" * 55)
    print(f"{'✅' if webhook_success else '❌'} Webhook Logout: {'PASS' if webhook_success else 'FAIL'}")
    print(f"{'✅' if external_success else '❌'} External Logout: {'PASS' if external_success else 'FAIL'}")
    
    if webhook_success or external_success:
        print("\n🎉 At least one logout method is working!")
        print("\n📝 Next steps:")
        print("1. Ensure the sidecar server is running in your deployment")
        print("2. Configure Casdoor to send webhooks to your sidecar")
        print("3. Set DIFY_DOMAIN and DIFY_INTERNAL_DOMAIN environment variables")
        print("4. Monitor logs to ensure Bearer token authentication works")
        return True
    else:
        print("\n⚠️ Could not test with running server.")
        print("\n📝 To test properly:")
        print("1. Run: python -m uvicorn apps.main:app --reload")
        print("2. Then run this test again")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
