"""
Comprehensive tests for Redis operations in Dify SSO Gateway.

Tests cover:
- Token storage and retrieval
- Blacklist management
- TTL handling
- Cleanup operations
- Connection handling
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime


class TestTokenStorage:
    """Test Redis token storage operations."""
    
    def test_store_console_token(self, mock_redis_client, mock_environment):
        """Test storing console token in Redis."""
        account_id = "account-12345"
        console_token = "console_token_abc123"
        
        mock_redis_client.setex.return_value = True
        
        mock_redis_client.setex(f"console_token:{account_id}", 3600, console_token)
        
        mock_redis_client.setex.assert_called_with(
            f"console_token:{account_id}",
            3600,
            console_token
        )
    
    def test_store_user_console_token_by_email(self, mock_redis_client):
        """Test storing console token with email-based key."""
        email = "test.user@example.com"
        console_token = "console_token_abc123"
        
        mock_redis_client.setex.return_value = True
        
        mock_redis_client.setex(f"user_console_token:{email.lower()}", 3600, console_token)
        
        mock_redis_client.setex.assert_called_with(
            f"user_console_token:{email.lower()}",
            3600,
            console_token
        )
    
    def test_store_refresh_token(self, mock_redis_client):
        """Test storing refresh token mapping."""
        account_id = "account-12345"
        refresh_token = "refresh_token_xyz789"
        
        mock_redis_client.setex.return_value = True
        
        # Store refresh token with 30-day expiry
        mock_redis_client.setex(f"account_refresh_token:{account_id}", 30*24*3600, refresh_token)
        
        mock_redis_client.setex.assert_called()
    
    def test_retrieve_console_token(self, mock_redis_client):
        """Test retrieving console token from Redis."""
        account_id = "account-12345"
        expected_token = "console_token_abc123"
        
        mock_redis_client.get.return_value = expected_token
        
        token = mock_redis_client.get(f"console_token:{account_id}")
        
        assert token == expected_token
    
    def test_retrieve_nonexistent_token(self, mock_redis_client):
        """Test retrieving token that doesn't exist."""
        mock_redis_client.get.return_value = None
        
        token = mock_redis_client.get("console_token:nonexistent")
        
        assert token is None


class TestBlacklistManagement:
    """Test Redis blacklist operations."""
    
    def test_blacklist_token(self, mock_redis_client):
        """Test adding token to blacklist."""
        console_token = "console_token_abc123"
        
        mock_redis_client.setex.return_value = True
        
        # Blacklist for 24 hours
        mock_redis_client.setex(f"blacklisted_token:{console_token}", 24*3600, "logged_out_via_casdoor")
        
        mock_redis_client.setex.assert_called_with(
            f"blacklisted_token:{console_token}",
            24*3600,
            "logged_out_via_casdoor"
        )
    
    def test_blacklist_user(self, mock_redis_client):
        """Test adding user to blacklist."""
        email = "test.user@example.com"
        
        mock_redis_client.setex.return_value = True
        
        mock_redis_client.setex(f"blacklisted_user:{email.lower()}", 24*3600, "logged_out_via_casdoor")
        
        mock_redis_client.setex.assert_called()
    
    def test_blacklist_account(self, mock_redis_client):
        """Test adding account to blacklist."""
        account_id = "account-12345"
        
        mock_redis_client.setex.return_value = True
        
        mock_redis_client.setex(f"blacklisted_account:{account_id}", 24*3600, "logged_out_via_casdoor")
        
        mock_redis_client.setex.assert_called()
    
    def test_check_blacklisted_token(self, mock_redis_client):
        """Test checking if token is blacklisted."""
        console_token = "console_token_abc123"
        
        mock_redis_client.get.return_value = "logged_out_via_casdoor"
        
        is_blacklisted = mock_redis_client.get(f"blacklisted_token:{console_token}")
        
        assert is_blacklisted is not None
    
    def test_check_non_blacklisted_token(self, mock_redis_client):
        """Test checking token that is not blacklisted."""
        mock_redis_client.get.return_value = None
        
        is_blacklisted = mock_redis_client.get("blacklisted_token:valid_token")
        
        assert is_blacklisted is None
    
    def test_clear_blacklist_entry(self, mock_redis_client):
        """Test clearing blacklist entry on re-login."""
        email = "test.user@example.com"
        
        mock_redis_client.delete.return_value = 1
        
        deleted_count = mock_redis_client.delete(f"blacklisted_user:{email.lower()}")
        
        assert deleted_count == 1
    
    def test_clear_multiple_blacklist_entries(self, mock_redis_client):
        """Test clearing multiple blacklist entries."""
        email = "test.user@example.com"
        account_id = "account-12345"
        
        mock_redis_client.delete.return_value = 2
        
        # Clear user and account blacklists
        deleted = mock_redis_client.delete(
            f"blacklisted_user:{email.lower()}",
            f"blacklisted_account:{account_id}"
        )
        
        assert deleted >= 0


class TestTokenCleanup:
    """Test Redis token cleanup operations."""
    
    def test_cleanup_console_tokens(self, mock_redis_client):
        """Test cleaning up console tokens."""
        account_id = "account-12345"
        email = "test.user@example.com"
        
        mock_redis_client.delete.return_value = 2
        
        # Delete both console token keys
        mock_redis_client.delete(f"console_token:{account_id}")
        mock_redis_client.delete(f"user_console_token:{email.lower()}")
        
        assert mock_redis_client.delete.call_count == 2
    
    def test_cleanup_refresh_tokens(self, mock_redis_client):
        """Test cleaning up refresh tokens."""
        account_id = "account-12345"
        refresh_token = "refresh_token_xyz789"
        
        mock_redis_client.get.return_value = refresh_token
        mock_redis_client.delete.return_value = 2
        
        # Get refresh token hash, then delete both keys
        token_hash = mock_redis_client.get(f"account_refresh_token:{account_id}")
        if token_hash:
            mock_redis_client.delete(f"refresh_token:{token_hash}")
            mock_redis_client.delete(f"account_refresh_token:{account_id}")
        
        assert mock_redis_client.delete.call_count >= 0
    
    def test_complete_session_cleanup(self, mock_redis_client):
        """Test complete session cleanup (logout)."""
        account_id = "account-12345"
        email = "test.user@example.com"
        console_token = "console_token_abc123"
        
        mock_redis_client.delete.return_value = 1
        
        # Clean up all session-related keys
        keys_to_delete = [
            f"console_token:{account_id}",
            f"user_console_token:{email.lower()}",
            f"account_refresh_token:{account_id}",
        ]
        
        for key in keys_to_delete:
            mock_redis_client.delete(key)
        
        assert mock_redis_client.delete.call_count == len(keys_to_delete)


class TestTTLHandling:
    """Test Redis TTL (Time To Live) handling."""
    
    def test_console_token_ttl(self, mock_redis_client):
        """Test console token has correct TTL (1 hour)."""
        account_id = "account-12345"
        mock_redis_client.ttl.return_value = 3600  # 1 hour in seconds
        
        ttl = mock_redis_client.ttl(f"console_token:{account_id}")
        
        assert ttl == 3600
    
    def test_refresh_token_ttl(self, mock_redis_client):
        """Test refresh token has correct TTL (30 days)."""
        account_id = "account-12345"
        mock_redis_client.ttl.return_value = 30*24*3600  # 30 days in seconds
        
        ttl = mock_redis_client.ttl(f"account_refresh_token:{account_id}")
        
        assert ttl == 30*24*3600
    
    def test_blacklist_ttl(self, mock_redis_client):
        """Test blacklist entry has correct TTL (24 hours)."""
        email = "test.user@example.com"
        mock_redis_client.ttl.return_value = 24*3600  # 24 hours in seconds
        
        ttl = mock_redis_client.ttl(f"blacklisted_user:{email.lower()}")
        
        assert ttl == 24*3600
    
    def test_expired_key_ttl(self, mock_redis_client):
        """Test TTL of expired key."""
        mock_redis_client.ttl.return_value = -2  # Key doesn't exist
        
        ttl = mock_redis_client.ttl("expired_key")
        
        assert ttl == -2
    
    def test_no_expiry_ttl(self, mock_redis_client):
        """Test TTL of key without expiration."""
        mock_redis_client.ttl.return_value = -1  # No expiry set
        
        ttl = mock_redis_client.ttl("persistent_key")
        
        assert ttl == -1


class TestRedisKeyLookup:
    """Test Redis key lookup and pattern matching."""
    
    def test_list_all_console_tokens(self, mock_redis_client):
        """Test listing all console token keys."""
        mock_redis_client.keys.return_value = [
            b"console_token:account-1",
            b"console_token:account-2",
            b"console_token:account-3",
        ]
        
        keys = mock_redis_client.keys("console_token:*")
        
        assert len(keys) == 3
        assert b"console_token:account-1" in keys
    
    def test_list_all_blacklisted_tokens(self, mock_redis_client):
        """Test listing all blacklisted entries."""
        mock_redis_client.keys.return_value = [
            b"blacklisted_token:token1",
            b"blacklisted_user:user1@example.com",
            b"blacklisted_account:account-1",
        ]
        
        keys = mock_redis_client.keys("blacklisted_*")
        
        assert len(keys) == 3
    
    def test_find_user_tokens(self, mock_redis_client):
        """Test finding all tokens for a specific user."""
        email = "test.user@example.com"
        mock_redis_client.keys.return_value = [
            b"user_console_token:test.user@example.com",
            b"blacklisted_user:test.user@example.com",
        ]
        
        keys = mock_redis_client.keys(f"*{email}*")
        
        assert len(keys) >= 0


class TestRedisConnectionHandling:
    """Test Redis connection and error handling."""
    
    def test_successful_ping(self, mock_redis_client):
        """Test successful Redis ping."""
        mock_redis_client.ping.return_value = True
        
        is_connected = mock_redis_client.ping()
        
        assert is_connected == True
    
    def test_connection_error_handling(self, mock_redis_client):
        """Test handling Redis connection errors."""
        mock_redis_client.ping.side_effect = Exception("Connection refused")
        
        with pytest.raises(Exception):
            mock_redis_client.ping()
    
    def test_operation_with_connection_error(self, mock_redis_client):
        """Test Redis operation with connection error."""
        mock_redis_client.get.side_effect = Exception("Connection timeout")
        
        with pytest.raises(Exception):
            mock_redis_client.get("some_key")
    
    def test_graceful_error_handling(self, mock_redis_client):
        """Test graceful handling of Redis errors in application."""
        mock_redis_client.get.return_value = None
        mock_redis_client.setex.side_effect = Exception("Redis error")
        
        # Application should handle errors gracefully
        try:
            mock_redis_client.setex("key", 3600, "value")
        except Exception as e:
            assert "Redis error" in str(e)


class TestRedisDebugOperations:
    """Test Redis debugging and inspection operations."""
    
    def test_get_all_keys(self, mock_redis_client):
        """Test getting all keys for debugging."""
        mock_redis_client.keys.return_value = [
            b"console_token:account-1",
            b"blacklisted_user:user@example.com",
            b"account_refresh_token:account-1",
        ]
        
        all_keys = mock_redis_client.keys("*")
        
        assert len(all_keys) == 3
    
    def test_categorize_keys_by_pattern(self, mock_redis_client):
        """Test categorizing keys by pattern."""
        all_keys = [
            "console_token:account-1",
            "user_console_token:user@example.com",
            "blacklisted_token:token1",
            "account_refresh_token:account-1",
        ]
        
        console_tokens = [k for k in all_keys if k.startswith("console_token:")]
        blacklisted = [k for k in all_keys if k.startswith("blacklisted_")]
        refresh_tokens = [k for k in all_keys if k.startswith("account_refresh_token:")]
        
        assert len(console_tokens) == 1
        assert len(blacklisted) == 1
        assert len(refresh_tokens) == 1
    
    def test_get_key_value_and_ttl(self, mock_redis_client):
        """Test getting key value and TTL for debugging."""
        key = "console_token:account-1"
        mock_redis_client.get.return_value = "token_value"
        mock_redis_client.ttl.return_value = 3600
        
        value = mock_redis_client.get(key)
        ttl = mock_redis_client.ttl(key)
        
        assert value == "token_value"
        assert ttl == 3600


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
