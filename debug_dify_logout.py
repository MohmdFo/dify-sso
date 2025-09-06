#!/usr/bin/env python3
"""
Debug script to test different Bearer token formats against Dify's logout endpoint.
This helps diagnose why we're getting 500 errors.
"""

import sys
import os
import requests
import json
import jwt
import datetime
import uuid

# Add the project root to sys.path
sys.path.append('/Users/mohmdfo/dev/sharif/dify-sso-gateway')

def test_token_format(token_payload, secret_key, dify_url, user_id):
    """Test a specific token format against Dify's logout endpoint."""
    try:
        # Generate token
        token = jwt.encode(token_payload, secret_key, algorithm="HS256")
        if isinstance(token, bytes):
            token = token.decode("utf-8")
        
        print(f"🧪 Testing token with payload: {json.dumps(token_payload, indent=2)}")
        print(f"📋 Generated token: {token[:30]}...")
        
        # Test logout endpoint
        logout_url = f"{dify_url}/console/api/logout"
        response = requests.get(
            logout_url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "*/*",
                "User-Agent": "Debug-Script/1.0",
            },
            timeout=10
        )
        
        print(f"📊 Response Status: {response.status_code}")
        print(f"📄 Response Body: {response.text}")
        
        if response.status_code == 200:
            print("✅ SUCCESS: Token format works!")
            return True
        elif response.status_code == 500:
            print("❌ 500 ERROR: Token format causes internal error")
        elif response.status_code == 401:
            print("🔒 401 ERROR: Token not authenticated (might be normal)")
        else:
            print(f"⚠️ OTHER ERROR: {response.status_code}")
            
        return False
        
    except Exception as e:
        print(f"❌ Exception testing token: {e}")
        return False

def main():
    print("🔍 Debugging Bearer Token 500 Errors")
    print("=" * 50)
    
    # Configuration
    user_id = "test.user@example.com"
    dify_url = "https://dify.ai-lab.ir"  # Change this to your Dify URL
    secret_key = os.getenv("SECRET_KEY", "your-secret-key")
    
    print(f"🎯 Target User: {user_id}")
    print(f"🌐 Dify URL: {dify_url}")
    print(f"🔑 Secret Key: {secret_key[:10]}...")
    print()
    
    # Test different token formats
    now = datetime.datetime.utcnow()
    exp_dt = now + datetime.timedelta(minutes=5)
    
    token_formats = [
        {
            "name": "Minimal Dify Format (Current)",
            "payload": {
                "user_id": user_id,
                "exp": int(exp_dt.timestamp()),
                "iss": "SELF_HOSTED",
                "sub": "Console API Passport",
            }
        },
        {
            "name": "Original Dify Format",
            "payload": {
                "user_id": user_id,
                "exp": int(exp_dt.timestamp()),
                "iss": "SELF_HOSTED",
                "sub": "Console API Passport",
                "iat": int(now.timestamp()),
            }
        },
        {
            "name": "Extended Format",
            "payload": {
                "user_id": user_id,
                "account_id": user_id,
                "exp": int(exp_dt.timestamp()),
                "iss": "SELF_HOSTED",
                "sub": "Console API Passport",
                "iat": int(now.timestamp()),
                "jti": str(uuid.uuid4()),
            }
        },
        {
            "name": "Simple Format",
            "payload": {
                "user_id": user_id,
                "exp": int(exp_dt.timestamp()),
            }
        },
        {
            "name": "Account Format",
            "payload": {
                "account_id": user_id,
                "exp": int(exp_dt.timestamp()),
                "iss": "SELF_HOSTED",
                "sub": "Console API Passport",
            }
        }
    ]
    
    success_count = 0
    
    for i, token_format in enumerate(token_formats, 1):
        print(f"\n📋 Test {i}/{len(token_formats)}: {token_format['name']}")
        print("-" * 40)
        
        success = test_token_format(token_format['payload'], secret_key, dify_url, user_id)
        if success:
            success_count += 1
        
        print()
    
    print("=" * 50)
    print("📊 SUMMARY")
    print("=" * 50)
    print(f"✅ Successful formats: {success_count}/{len(token_formats)}")
    
    if success_count == 0:
        print("\n💡 TROUBLESHOOTING TIPS:")
        print("1. Check if SECRET_KEY matches Dify's SECRET_KEY")
        print("2. Verify Dify URL is correct and accessible")
        print("3. Check if user exists in Dify's database")
        print("4. Try testing with a user that's currently logged in")
        print("5. Check Dify's logs for more detailed error info")
        print("\n🔧 ALTERNATIVE APPROACHES TO TRY:")
        print("- Use Redis direct session cleanup (already implemented)")
        print("- Try different logout endpoints (/api/logout, /logout)")
        print("- Use cookie-based authentication instead of Bearer")
    else:
        print(f"\n🎉 Found {success_count} working token format(s)!")
        print("Update the generate_dify_access_token() function to use the working format.")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n⏹️ Script interrupted by user")
    except Exception as e:
        print(f"\n❌ Script failed: {e}")
        sys.exit(1)
