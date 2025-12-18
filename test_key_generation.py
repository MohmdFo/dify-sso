#!/usr/bin/env python3
"""
Test script for verifying tenant encryption key generation in SSO Gateway.

This script tests the encryption key generation functionality without requiring
a full SSO login flow.

Usage:
    python3 test_key_generation.py
"""

import os
import sys
import uuid
from pathlib import Path

# Add the apps directory to the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from apps.auth.services import generate_tenant_encryption_keys


def test_key_generation():
    """Test the encryption key generation function."""
    
    print("=" * 80)
    print("🧪 Testing Tenant Encryption Key Generation")
    print("=" * 80)
    print()
    
    # Generate a test tenant ID
    test_tenant_id = str(uuid.uuid4())
    print(f"📋 Test Tenant ID: {test_tenant_id}")
    print()
    
    try:
        # Generate keys
        print("🔐 Generating encryption keys...")
        public_key = generate_tenant_encryption_keys(test_tenant_id)
        
        # Verify public key format
        assert public_key.startswith("-----BEGIN PUBLIC KEY-----"), "Invalid public key format"
        assert public_key.endswith("-----END PUBLIC KEY-----\n"), "Invalid public key format"
        
        print("✅ Public key generated successfully!")
        print()
        print("📄 Public Key (first 100 chars):")
        print(public_key[:100] + "...")
        print()
        
        # Verify private key file exists
        storage_path = os.getenv("STORAGE_PATH", "storage")
        privkey_path = Path(storage_path) / "privkeys" / test_tenant_id / "private.pem"
        
        assert privkey_path.exists(), f"Private key file not found at {privkey_path}"
        print(f"✅ Private key file created: {privkey_path}")
        
        # Check file permissions
        stat_info = privkey_path.stat()
        permissions = oct(stat_info.st_mode)[-3:]
        print(f"📁 File permissions: {permissions}")
        
        if permissions == "600":
            print("✅ Correct permissions (owner read/write only)")
        else:
            print(f"⚠️  Warning: Permissions should be 600, got {permissions}")
        
        # Check file size
        file_size = privkey_path.stat().st_size
        print(f"📊 Private key size: {file_size} bytes")
        
        if 1600 <= file_size <= 1800:
            print("✅ Key size is within expected range (1600-1800 bytes)")
        else:
            print(f"⚠️  Warning: Key size is unusual ({file_size} bytes)")
        
        print()
        print("=" * 80)
        print("✅ All tests passed!")
        print("=" * 80)
        print()
        print("🧹 Cleanup: Removing test files...")
        
        # Cleanup
        privkey_path.unlink()
        privkey_path.parent.rmdir()
        print("✅ Test files removed")
        
        return True
        
    except Exception as e:
        print()
        print("=" * 80)
        print("❌ Test failed!")
        print("=" * 80)
        print()
        print(f"Error: {type(e).__name__}: {e}")
        print()
        
        # Try to cleanup even on failure
        try:
            storage_path = os.getenv("STORAGE_PATH", "storage")
            privkey_path = Path(storage_path) / "privkeys" / test_tenant_id / "private.pem"
            if privkey_path.exists():
                privkey_path.unlink()
                privkey_path.parent.rmdir()
                print("🧹 Test files cleaned up")
        except:
            pass
        
        return False


if __name__ == "__main__":
    success = test_key_generation()
    sys.exit(0 if success else 1)
