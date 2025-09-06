#!/usr/bin/env python3
"""
Test the complete logout flow with Bearer token authentication.

This script tests the new logout functionality by:
1. Generating a Bearer token like Dify would
2. Testing the /console/api/logout endpoint with proper authentication
3. Verifying the logout works as expected

Run this script to verify that the Bearer token approach works.
"""

import requests
import sys
import os
import logging

# Add the project root to sys.path so we can import our modules
sys.path.append('/Users/mohmdfo/dev/sharif/dify-sso-gateway')

from apps.auth.services import generate_dify_access_token, clear_user_tokens

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def test_bearer_token_generation():
    """Test that we can generate Bearer tokens correctly."""
    print("🧪 Testing Bearer token generation...")
    
    test_user = "test.user@example.com"
    
    try:
        # Generate token
        token = generate_dify_access_token(test_user, expire_minutes=5)
        print(f"✅ Generated token: {token[:20]}...{token[-20:]}")
        
        # Try to decode it to verify structure
        import jwt
        decoded = jwt.decode(token, options={"verify_signature": False})
        print(f"✅ Token payload: {decoded}")
        
        # Check required claims
        required_claims = ["user_id", "exp", "iss", "sub"]
        for claim in required_claims:
            if claim in decoded:
                print(f"✅ Has required claim '{claim}': {decoded[claim]}")
            else:
                print(f"❌ Missing claim '{claim}'")
                return False
        
        return True
        
    except Exception as e:
        print(f"❌ Token generation failed: {e}")
        return False

def test_manual_logout_api():
    """Test calling Dify's logout API directly with Bearer token."""
    print("\n🧪 Testing manual logout API call...")
    
    test_user = "test.user@example.com"
    
    try:
        # Generate Bearer token
        token = generate_dify_access_token(test_user, expire_minutes=5)
        print(f"📋 Using token for {test_user}")
        
        # Try different Dify domains
        domains = [
            "https://dify.ai-lab.ir",
            "http://dify.ai-lab.ir", 
            "http://localhost:3000",  # Local development
        ]
        
        for domain in domains:
            try:
                logout_url = f"{domain}/console/api/logout"
                print(f"🌐 Testing logout URL: {logout_url}")
                
                response = requests.get(
                    logout_url,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        "Accept": "*/*",
                        "User-Agent": "Dify-SSO-Gateway/1.0",
                    },
                    timeout=5
                )
                
                print(f"📊 Response: {response.status_code}")
                print(f"📄 Headers: {dict(response.headers)}")
                
                if response.text:
                    print(f"📄 Body: {response.text}")
                
                if response.status_code == 200:
                    print(f"✅ Logout successful for {domain}")
                    return True
                elif response.status_code == 401:
                    print(f"🔒 Authentication failed for {domain} (token might be invalid)")
                elif response.status_code == 404:
                    print(f"🔍 Endpoint not found for {domain}")
                else:
                    print(f"⚠️ Unexpected response {response.status_code} from {domain}")
                    
            except requests.exceptions.ConnectionError:
                print(f"🔌 Cannot connect to {domain}")
            except requests.exceptions.Timeout:
                print(f"⏰ Timeout connecting to {domain}")
            except Exception as e:
                print(f"❌ Error testing {domain}: {e}")
        
        return False
        
    except Exception as e:
        print(f"❌ Manual logout test failed: {e}")
        return False

def test_complete_logout_service():
    """Test the complete logout service function."""
    print("\n🧪 Testing complete logout service...")
    
    test_user = "test.user@example.com"
    
    try:
        print(f"🎯 Attempting logout for user: {test_user}")
        
        # Call our logout service
        result = clear_user_tokens(test_user)
        
        if result:
            print(f"✅ Logout service completed successfully")
        else:
            print(f"⚠️ Logout service completed with warnings")
            
        return result
        
    except Exception as e:
        print(f"❌ Complete logout test failed: {e}")
        return False

def test_webhook_payload_simulation():
    """Simulate a webhook call to test the complete flow."""
    print("\n🧪 Simulating webhook payload...")
    
    # Simulate the webhook payload you showed earlier
    webhook_payload = {
        "action": "logout",
        "object": {
            "email": "test.user@example.com",
            "name": "Test User",
            "sub": "test.user@example.com"
        }
    }
    
    try:
        # Extract user ID like our webhook handler does
        user_object = webhook_payload.get("object", {})
        user_id = (
            user_object.get("email") or
            user_object.get("sub") or  
            user_object.get("name") or
            user_object.get("username") or
            "unknown_user"
        )
        
        print(f"📧 Extracted user ID: {user_id}")
        
        # Test logout
        result = clear_user_tokens(user_id)
        
        if result:
            print(f"✅ Webhook simulation successful")
        else:
            print(f"⚠️ Webhook simulation completed with warnings")
            
        return result
        
    except Exception as e:
        print(f"❌ Webhook simulation failed: {e}")
        return False

def main():
    """Run all tests."""
    print("🚀 Starting Bearer Token Logout Tests")
    print("=" * 50)
    
    tests = [
        ("Bearer Token Generation", test_bearer_token_generation),
        ("Manual Logout API", test_manual_logout_api),
        ("Complete Logout Service", test_complete_logout_service),
        ("Webhook Simulation", test_webhook_payload_simulation),
    ]
    
    results = []
    
    for test_name, test_func in tests:
        print(f"\n📋 Running: {test_name}")
        try:
            result = test_func()
            results.append((test_name, result))
            print(f"{'✅ PASS' if result else '⚠️  PARTIAL'}: {test_name}")
        except Exception as e:
            print(f"❌ FAIL: {test_name} - {e}")
            results.append((test_name, False))
    
    print("\n" + "=" * 50)
    print("📊 TEST RESULTS SUMMARY")
    print("=" * 50)
    
    for test_name, result in results:
        status = "✅ PASS" if result else "❌ FAIL/PARTIAL"
        print(f"{status}: {test_name}")
    
    success_count = sum(1 for _, result in results if result)
    total_count = len(results)
    
    print(f"\n🏆 Overall: {success_count}/{total_count} tests passed")
    
    if success_count >= total_count * 0.75:
        print("🎉 Bearer token logout implementation looks good!")
        return True
    else:
        print("⚠️ Some issues detected - check logs above")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
