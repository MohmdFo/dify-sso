#!/usr/bin/env python3
"""
Test script to verify webhook payload handling and user extraction
"""
import json

# Test payloads based on what you showed from Casdoor
test_payloads = [
    {
        "name": "Full payload with user field and extendedUser",
        "payload": {
            "id": 9078,
            "owner": "built-in",
            "name": "68f55b28-7380-46b1-9bde-64fe1576e3b3",
            "createdTime": "2022-01-01T01:03:42+08:00",
            "organization": "built-in",
            "clientIp": "159.89.126.192",
            "user": "admin",
            "method": "POST",
            "requestUri": "/api/logout",
            "action": "logout",
            "isTriggered": False,
            "object": '{"owner":"admin","name":"application_123","organization":"built-in"}',
            "extendedUser": {
                "name": "admin",
                "email": "admin@example.com",
                "displayName": "Admin"
            }
        }
    },
    {
        "name": "Payload with only user field (extendedUser missing)",
        "payload": {
            "id": 9079,
            "owner": "built-in",
            "user": "testuser",
            "action": "logout",
            "clientIp": "127.0.0.1",
            "extendedUser": None
        }
    },
    {
        "name": "Payload with empty user field but valid extendedUser",
        "payload": {
            "id": 9080,
            "owner": "built-in",
            "user": "",
            "action": "logout",
            "clientIp": "127.0.0.1",
            "extendedUser": {
                "name": "testuser2",
                "email": "testuser2@example.com"
            }
        }
    },
    {
        "name": "Payload with neither user nor extendedUser (should fail)",
        "payload": {
            "id": 9081,
            "owner": "built-in",
            "user": "",
            "action": "logout",
            "clientIp": "127.0.0.1",
            "extendedUser": None
        }
    }
]

def test_user_extraction():
    """Test the user extraction logic with various payloads"""
    
    # Import the function (assuming you're running from project root)
    import sys
    import os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'apps'))
    
    try:
        from auth.webhooks import extract_user_id
        
        print("🧪 Testing User Extraction Logic")
        print("=" * 60)
        
        for i, test_case in enumerate(test_payloads, 1):
            print(f"\n{i}. {test_case['name']}")
            print("-" * 40)
            
            payload = test_case['payload']
            print(f"Input payload:")
            print(f"  - user: '{payload.get('user')}'")
            print(f"  - extendedUser: {payload.get('extendedUser')}")
            print(f"  - action: '{payload.get('action')}'")
            
            try:
                user_id, user_name = extract_user_id(payload)
                
                if user_id and user_name:
                    print(f"✅ SUCCESS: user_id='{user_id}', user_name='{user_name}'")
                else:
                    print(f"❌ FAILED: user_id='{user_id}', user_name='{user_name}'")
                    
            except Exception as e:
                print(f"❌ ERROR: {e}")
        
        print(f"\n" + "=" * 60)
        print("🎯 Test Summary:")
        print("- Test 1 should succeed (both user and extendedUser available)")
        print("- Test 2 should succeed (user field only)")  
        print("- Test 3 should succeed (extendedUser only)")
        print("- Test 4 should fail (no user info)")
        
    except ImportError as e:
        print(f"❌ Could not import extract_user_id function: {e}")
        print("Make sure you're running this from the project root directory")

if __name__ == "__main__":
    test_user_extraction()
