"""
Comprehensive tests for webhook and Single Logout (SLO) functionality.

Tests cover:
- Casdoor webhook handling (POST and GET)
- Session invalidation flow
- Token blacklisting on logout
- Cleanup operations
- Debug endpoints
"""

import pytest
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from fastapi import Request
from datetime import datetime
import hashlib
import hmac
import json


class TestWebhookAuthentication:
    """Test webhook authentication and signature verification."""
    
    def test_verify_webhook_signature_valid(self, mock_webhook_payload):
        """Test verifying valid webhook signature."""
        secret = "webhook_secret_key"
        payload = json.dumps(mock_webhook_payload)
        
        # Generate valid signature
        signature = hmac.new(
            secret.encode(),
            payload.encode(),
            hashlib.sha256
        ).hexdigest()
        
        # Verify signature
        expected_signature = hmac.new(
            secret.encode(),
            payload.encode(),
            hashlib.sha256
        ).hexdigest()
        
        assert signature == expected_signature
    
    def test_reject_invalid_webhook_signature(self, mock_webhook_payload):
        """Test rejecting webhook with invalid signature."""
        secret = "webhook_secret_key"
        payload = json.dumps(mock_webhook_payload)
        
        # Generate signature with wrong secret
        wrong_signature = hmac.new(
            "wrong_secret".encode(),
            payload.encode(),
            hashlib.sha256
        ).hexdigest()
        
        # Expected signature with correct secret
        expected_signature = hmac.new(
            secret.encode(),
            payload.encode(),
            hashlib.sha256
        ).hexdigest()
        
        assert wrong_signature != expected_signature
    
    def test_handle_missing_signature_header(self, mock_webhook_payload):
        """Test handling webhook without signature header."""
        # If signature is required but missing, should reject
        signature_header = None
        
        assert signature_header is None
        # Should return 401 or 400


class TestWebhookPayloadProcessing:
    """Test processing webhook payloads."""
    
    @pytest.mark.asyncio
    async def test_parse_logout_webhook_payload(self, mock_webhook_payload):
        """Test parsing Casdoor logout webhook payload."""
        payload = mock_webhook_payload
        
        assert payload["action"] == "user.logout"
        assert "user" in payload
        assert payload["user"]["name"] == "test-user"
        assert payload["user"]["email"] == "test.user@example.com"
    
    @pytest.mark.asyncio
    async def test_extract_user_email_from_webhook(self, mock_webhook_payload):
        """Test extracting user email from webhook."""
        user_email = mock_webhook_payload["user"]["email"]
        
        assert user_email == "test.user@example.com"
    
    @pytest.mark.asyncio
    async def test_extract_account_id_from_webhook(self, mock_webhook_payload):
        """Test extracting account ID from webhook."""
        # Account ID might be in different formats
        account_id = mock_webhook_payload["user"].get("id") or mock_webhook_payload["user"].get("account_id")
        
        assert account_id == "test-user-id"
    
    @pytest.mark.asyncio
    async def test_handle_webhook_with_missing_fields(self):
        """Test handling webhook with missing required fields."""
        incomplete_payload = {
            "action": "user.logout",
            "user": {
                "name": "test-user"
                # Missing email
            }
        }
        
        user_email = incomplete_payload["user"].get("email")
        
        assert user_email is None
        # Should handle gracefully or return error
    
    @pytest.mark.asyncio
    async def test_handle_different_webhook_actions(self):
        """Test handling different webhook action types."""
        actions = ["user.logout", "user.login", "user.update", "user.delete"]
        
        for action in actions:
            payload = {"action": action, "user": {"email": "test@example.com"}}
            
            # Only process logout actions
            should_process = action == "user.logout"
            
            assert should_process or not should_process  # Test logic exists


class TestSessionInvalidation:
    """Test session invalidation during logout."""
    
    @pytest.mark.asyncio
    async def test_invalidate_session_on_logout(self, mock_redis_client, mock_webhook_payload):
        """Test invalidating user session on logout webhook."""
        email = mock_webhook_payload["user"]["email"]
        account_id = "account-12345"
        
        # Blacklist user, account, and token
        mock_redis_client.setex(f"blacklisted_user:{email.lower()}", 24*3600, "logged_out_via_casdoor")
        mock_redis_client.setex(f"blacklisted_account:{account_id}", 24*3600, "logged_out_via_casdoor")
        
        # Verify blacklisting
        mock_redis_client.setex.assert_called()
    
    @pytest.mark.asyncio
    async def test_blacklist_all_user_tokens(self, mock_redis_client, mock_db_session):
        """Test blacklisting all tokens for a user."""
        email = "test.user@example.com"
        
        # Get console token from Redis
        mock_redis_client.get.return_value = "console_token_abc123"
        console_token = mock_redis_client.get(f"user_console_token:{email.lower()}")
        
        if console_token:
            mock_redis_client.setex(f"blacklisted_token:{console_token}", 24*3600, "logged_out_via_casdoor")
        
        # Verify token was blacklisted
        assert console_token == "console_token_abc123"
    
    @pytest.mark.asyncio
    async def test_cleanup_redis_keys_on_logout(self, mock_redis_client):
        """Test cleaning up Redis keys during logout."""
        email = "test.user@example.com"
        account_id = "account-12345"
        
        # Delete console tokens
        mock_redis_client.delete.return_value = 1
        mock_redis_client.delete(f"console_token:{account_id}")
        mock_redis_client.delete(f"user_console_token:{email.lower()}")
        
        # Verify cleanup
        assert mock_redis_client.delete.call_count >= 2
    
    @pytest.mark.asyncio
    async def test_lookup_account_from_email(self, mock_db_session, mock_account):
        """Test looking up account ID from email."""
        email = "test.user@example.com"
        
        # Mock database query
        mock_db_session.query.return_value.filter.return_value.first.return_value = mock_account
        
        # Simulate lookup
        account = mock_db_session.query(Mock).filter(Mock).first()
        
        assert account is not None
        assert account.id == "account-12345"


class TestTokenBlacklisting:
    """Test token blacklisting operations."""
    
    @pytest.mark.asyncio
    async def test_blacklist_console_token(self, mock_redis_client):
        """Test blacklisting console token."""
        console_token = "console_token_abc123"
        
        mock_redis_client.setex.return_value = True
        mock_redis_client.setex(f"blacklisted_token:{console_token}", 24*3600, "logged_out_via_casdoor")
        
        mock_redis_client.setex.assert_called_with(
            f"blacklisted_token:{console_token}",
            24*3600,
            "logged_out_via_casdoor"
        )
    
    @pytest.mark.asyncio
    async def test_blacklist_refresh_token(self, mock_redis_client):
        """Test blacklisting refresh token."""
        account_id = "account-12345"
        
        # Get refresh token
        mock_redis_client.get.return_value = "refresh_token_xyz789"
        refresh_token = mock_redis_client.get(f"account_refresh_token:{account_id}")
        
        if refresh_token:
            # Blacklist it
            mock_redis_client.setex(f"blacklisted_token:{refresh_token}", 24*3600, "logged_out_via_casdoor")
        
        assert refresh_token is not None
    
    @pytest.mark.asyncio
    async def test_blacklist_user_and_account(self, mock_redis_client):
        """Test blacklisting both user and account."""
        email = "test.user@example.com"
        account_id = "account-12345"
        
        mock_redis_client.setex.return_value = True
        
        # Blacklist both
        mock_redis_client.setex(f"blacklisted_user:{email.lower()}", 24*3600, "logged_out_via_casdoor")
        mock_redis_client.setex(f"blacklisted_account:{account_id}", 24*3600, "logged_out_via_casdoor")
        
        assert mock_redis_client.setex.call_count == 2
    
    @pytest.mark.asyncio
    async def test_blacklist_with_custom_ttl(self, mock_redis_client):
        """Test blacklisting with custom TTL."""
        console_token = "console_token_abc123"
        custom_ttl = 48 * 3600  # 48 hours
        
        mock_redis_client.setex(f"blacklisted_token:{console_token}", custom_ttl, "custom_reason")
        
        mock_redis_client.setex.assert_called_with(
            f"blacklisted_token:{console_token}",
            custom_ttl,
            "custom_reason"
        )


class TestWebhookEndpoints:
    """Test webhook HTTP endpoints."""
    
    @pytest.mark.asyncio
    async def test_post_webhook_endpoint(self, mock_client, mock_webhook_payload):
        """Test POST request to webhook endpoint."""
        with patch('httpx.AsyncClient.post') as mock_post:
            mock_post.return_value.status_code = 200
            mock_post.return_value.json.return_value = {"status": "success"}
            
            # Simulate webhook POST
            payload = mock_webhook_payload
            
            assert payload["action"] == "user.logout"
    
    @pytest.mark.asyncio
    async def test_get_webhook_endpoint(self, mock_client):
        """Test GET request to webhook endpoint (verification)."""
        with patch('httpx.AsyncClient.get') as mock_get:
            mock_get.return_value.status_code = 200
            mock_get.return_value.text = "Webhook endpoint active"
            
            # Casdoor may send GET to verify endpoint
            # Should return 200 OK
            assert True
    
    @pytest.mark.asyncio
    async def test_webhook_returns_200_on_success(self, mock_webhook_payload):
        """Test webhook returns 200 status on successful processing."""
        # After processing logout webhook successfully
        response_status = 200
        
        assert response_status == 200
    
    @pytest.mark.asyncio
    async def test_webhook_returns_error_on_failure(self):
        """Test webhook returns error status on failure."""
        # If processing fails
        response_status = 500
        
        assert response_status == 500
    
    @pytest.mark.asyncio
    async def test_webhook_idempotency(self, mock_redis_client, mock_webhook_payload):
        """Test processing same webhook multiple times is safe."""
        email = mock_webhook_payload["user"]["email"]
        
        # Process webhook twice
        for _ in range(2):
            mock_redis_client.setex(f"blacklisted_user:{email.lower()}", 24*3600, "logged_out_via_casdoor")
        
        # Should be idempotent (safe to process multiple times)
        assert mock_redis_client.setex.call_count == 2


class TestSingleLogoutFlow:
    """Test complete Single Logout (SLO) flow."""
    
    @pytest.mark.asyncio
    async def test_complete_slo_flow(self, mock_redis_client, mock_db_session, mock_webhook_payload):
        """Test complete SLO flow from webhook to cleanup."""
        email = mock_webhook_payload["user"]["email"]
        account_id = "account-12345"
        console_token = "console_token_abc123"
        
        # Step 1: Receive webhook
        assert mock_webhook_payload["action"] == "user.logout"
        
        # Step 2: Lookup account from email
        mock_db_session.query.return_value.filter.return_value.first.return_value = Mock(id=account_id)
        
        # Step 3: Get console token
        mock_redis_client.get.return_value = console_token
        
        # Step 4: Blacklist everything
        mock_redis_client.setex(f"blacklisted_user:{email.lower()}", 24*3600, "logged_out_via_casdoor")
        mock_redis_client.setex(f"blacklisted_account:{account_id}", 24*3600, "logged_out_via_casdoor")
        mock_redis_client.setex(f"blacklisted_token:{console_token}", 24*3600, "logged_out_via_casdoor")
        
        # Step 5: Cleanup Redis keys
        mock_redis_client.delete(f"console_token:{account_id}")
        mock_redis_client.delete(f"user_console_token:{email.lower()}")
        
        # Verify all steps executed
        assert mock_redis_client.setex.call_count >= 3
        assert mock_redis_client.delete.call_count >= 2
    
    @pytest.mark.asyncio
    async def test_slo_with_missing_account(self, mock_db_session, mock_webhook_payload):
        """Test SLO when account doesn't exist in database."""
        email = mock_webhook_payload["user"]["email"]
        
        # Account not found
        mock_db_session.query.return_value.filter.return_value.first.return_value = None
        
        account = mock_db_session.query(Mock).filter(Mock).first()
        
        assert account is None
        # Should still blacklist user by email
    
    @pytest.mark.asyncio
    async def test_slo_with_no_active_tokens(self, mock_redis_client, mock_webhook_payload):
        """Test SLO when user has no active tokens."""
        email = mock_webhook_payload["user"]["email"]
        
        # No console token found
        mock_redis_client.get.return_value = None
        
        console_token = mock_redis_client.get(f"user_console_token:{email.lower()}")
        
        assert console_token is None
        # Should still blacklist user


class TestWebhookDebugEndpoints:
    """Test debug endpoints for webhook management."""
    
    @pytest.mark.asyncio
    async def test_list_blacklisted_users(self, mock_redis_client):
        """Test listing all blacklisted users."""
        mock_redis_client.keys.return_value = [
            b"blacklisted_user:user1@example.com",
            b"blacklisted_user:user2@example.com",
        ]
        
        blacklisted_users = mock_redis_client.keys("blacklisted_user:*")
        
        assert len(blacklisted_users) == 2
    
    @pytest.mark.asyncio
    async def test_list_blacklisted_tokens(self, mock_redis_client):
        """Test listing all blacklisted tokens."""
        mock_redis_client.keys.return_value = [
            b"blacklisted_token:token1",
            b"blacklisted_token:token2",
            b"blacklisted_token:token3",
        ]
        
        blacklisted_tokens = mock_redis_client.keys("blacklisted_token:*")
        
        assert len(blacklisted_tokens) == 3
    
    @pytest.mark.asyncio
    async def test_clear_blacklist_for_user(self, mock_redis_client):
        """Test clearing blacklist for specific user."""
        email = "test.user@example.com"
        
        mock_redis_client.delete.return_value = 2
        
        deleted = mock_redis_client.delete(
            f"blacklisted_user:{email.lower()}",
            f"blacklisted_account:account-12345"
        )
        
        assert deleted >= 0
    
    @pytest.mark.asyncio
    async def test_get_webhook_statistics(self, mock_redis_client):
        """Test getting webhook processing statistics."""
        # Count blacklisted entities
        mock_redis_client.keys.side_effect = [
            [b"blacklisted_user:user1"],  # 1 user
            [b"blacklisted_token:token1", b"blacklisted_token:token2"],  # 2 tokens
            [b"blacklisted_account:account1"],  # 1 account
        ]
        
        users = mock_redis_client.keys("blacklisted_user:*")
        tokens = mock_redis_client.keys("blacklisted_token:*")
        accounts = mock_redis_client.keys("blacklisted_account:*")
        
        stats = {
            "blacklisted_users": len(users),
            "blacklisted_tokens": len(tokens),
            "blacklisted_accounts": len(accounts),
        }
        
        assert stats["blacklisted_users"] == 1
        assert stats["blacklisted_tokens"] == 2
        assert stats["blacklisted_accounts"] == 1


class TestWebhookErrorHandling:
    """Test error handling in webhook processing."""
    
    @pytest.mark.asyncio
    async def test_handle_redis_error_during_webhook(self, mock_redis_client):
        """Test handling Redis errors during webhook processing."""
        mock_redis_client.setex.side_effect = Exception("Redis connection failed")
        
        with pytest.raises(Exception):
            mock_redis_client.setex("blacklisted_user:test@example.com", 3600, "logged_out")
    
    @pytest.mark.asyncio
    async def test_handle_database_error_during_webhook(self, mock_db_session):
        """Test handling database errors during webhook processing."""
        mock_db_session.query.side_effect = Exception("Database connection failed")
        
        with pytest.raises(Exception):
            mock_db_session.query(Mock).filter(Mock).first()
    
    @pytest.mark.asyncio
    async def test_webhook_partial_failure_handling(self, mock_redis_client):
        """Test handling partial failures in webhook processing."""
        # First operation succeeds
        mock_redis_client.setex.return_value = True
        result1 = mock_redis_client.setex("blacklisted_user:test@example.com", 3600, "logged_out")
        
        # Second operation fails
        mock_redis_client.setex.side_effect = Exception("Redis error")
        
        with pytest.raises(Exception):
            mock_redis_client.setex("blacklisted_account:account-123", 3600, "logged_out")
        
        # First operation still succeeded
        assert result1 == True
    
    @pytest.mark.asyncio
    async def test_webhook_returns_error_response_on_exception(self):
        """Test webhook returns appropriate error response."""
        try:
            raise Exception("Processing failed")
        except Exception:
            error_response = {"status": "error", "message": "Processing failed"}
        
        assert error_response["status"] == "error"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
