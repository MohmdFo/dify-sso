#!/usr/bin/env python3
"""
Test script to verify global error handling implementation.

This script tests that all critical errors are being logged and redirected
to DEFAULT_REDIRECT_URL instead of crashing the application.
"""

import os
import sys
import importlib.util
from unittest.mock import patch, MagicMock

# Add the current directory to Python path
sys.path.insert(0, '/Users/mohmdfo/dev/sharif/dify-sso-gateway')

def test_services_error_handler():
    """Test error handler in services.py"""
    try:
        from apps.auth.services import handle_critical_error
        
        # Test the error handler
        error = Exception("Test error")
        result = handle_critical_error(error, "test_context")
        
        print("✅ Services error handler working correctly")
        print(f"   - Returns RedirectResponse: {type(result).__name__}")
        print(f"   - Redirect URL: {result.headers.get('location', 'N/A')}")
        return True
    except Exception as e:
        print(f"❌ Services error handler failed: {e}")
        return False

def test_routers_error_handler():
    """Test error handler in routers.py"""
    try:
        from apps.auth.routers import handle_critical_error
        
        # Test the error handler
        error = Exception("Test error")
        result = handle_critical_error(error, "test_context")
        
        print("✅ Routers error handler working correctly")
        print(f"   - Returns RedirectResponse: {type(result).__name__}")
        print(f"   - Redirect URL: {result.headers.get('location', 'N/A')}")
        return True
    except Exception as e:
        print(f"❌ Routers error handler failed: {e}")
        return False

def test_metrics_error_handler():
    """Test error handler in metrics/routers.py"""
    try:
        from apps.metrics.routers import handle_critical_error
        
        # Test the error handler
        error = Exception("Test error")
        result = handle_critical_error(error, "test_context")
        
        print("✅ Metrics error handler working correctly")
        print(f"   - Returns RedirectResponse: {type(result).__name__}")
        print(f"   - Redirect URL: {result.headers.get('location', 'N/A')}")
        return True
    except Exception as e:
        print(f"❌ Metrics error handler failed: {e}")
        return False

def test_backup_error_handler():
    """Test error handler in backup.py"""
    try:
        from apps.auth.backup import handle_critical_error
        
        # Test the error handler
        error = Exception("Test error")
        result = handle_critical_error(error, "test_context")
        
        print("✅ Backup error handler working correctly")
        print(f"   - Returns RedirectResponse: {type(result).__name__}")
        print(f"   - Redirect URL: {result.headers.get('location', 'N/A')}")
        return True
    except Exception as e:
        print(f"❌ Backup error handler failed: {e}")
        return False

def test_default_redirect_url():
    """Test DEFAULT_REDIRECT_URL configuration"""
    try:
        # Test default value
        from apps.auth.services import DEFAULT_REDIRECT_URL as services_url
        from apps.auth.routers import DEFAULT_REDIRECT_URL as routers_url
        from apps.metrics.routers import DEFAULT_REDIRECT_URL as metrics_url
        from apps.auth.backup import DEFAULT_REDIRECT_URL as backup_url
        
        expected_default = "https://panel.ai-lab.ir/"
        
        all_urls = [services_url, routers_url, metrics_url, backup_url]
        all_match = all(url == expected_default for url in all_urls)
        
        if all_match:
            print("✅ DEFAULT_REDIRECT_URL configured correctly in all modules")
            print(f"   - URL: {expected_default}")
        else:
            print("❌ DEFAULT_REDIRECT_URL mismatch between modules")
            for i, (module, url) in enumerate([
                ("services", services_url),
                ("routers", routers_url), 
                ("metrics", metrics_url),
                ("backup", backup_url)
            ]):
                print(f"   - {module}: {url}")
        
        return all_match
    except Exception as e:
        print(f"❌ DEFAULT_REDIRECT_URL test failed: {e}")
        return False

def main():
    """Run all error handling tests"""
    print("🧪 Testing Global Error Handling Implementation")
    print("=" * 50)
    
    tests = [
        test_services_error_handler,
        test_routers_error_handler,
        test_metrics_error_handler,
        test_backup_error_handler,
        test_default_redirect_url,
    ]
    
    results = []
    for test in tests:
        print(f"\n📋 Running: {test.__name__}")
        try:
            result = test()
            results.append(result)
        except Exception as e:
            print(f"❌ Test {test.__name__} crashed: {e}")
            results.append(False)
    
    print("\n" + "=" * 50)
    print("📊 Test Summary:")
    passed = sum(results)
    total = len(results)
    print(f"   - Passed: {passed}/{total}")
    print(f"   - Failed: {total - passed}/{total}")
    
    if passed == total:
        print("✅ All tests passed! Global error handling is working correctly.")
        return 0
    else:
        print("❌ Some tests failed. Please check the implementation.")
        return 1

if __name__ == "__main__":
    exit(main())
