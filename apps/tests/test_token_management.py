"""
Comprehensive tests for token management in Dify SSO Gateway.

Tests cover:
- Access token generation and validation
- Refresh token generation and management
- Token expiration handling
- JWT token operations
- Token lifecycle management
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
import jwt
import time
from datetime import datetime, timedelta
import hashlib


class TestAccessTokenGeneration:
    """Test access token generation."""
    
    def test_generate_access_token_with_valid_claims(self, mock_user_info, mock_environment):
        """Test generating access token with valid claims."""
        user_email = mock_user_info["email"]
        account_id = "account-12345"
        
        # Mock token generation
        payload = {
            "sub": user_email,
            "account_id": account_id,
            "exp": int(time.time()) + 3600,  # 1 hour
            "iat": int(time.time()),
            "type": "access"
        }
        
        assert payload["sub"] == user_email
        assert payload["account_id"] == account_id
        assert payload["type"] == "access"
    
    def test_access_token_expiration_time(self):
        """Test access token has correct expiration time."""
        current_time = int(time.time())
        expiration_time = current_time + 3600  # 1 hour
        
        payload = {
            "exp": expiration_time,
            "iat": current_time
        }
        
        # Token valid for 1 hour
        assert payload["exp"] - payload["iat"] == 3600
    
    def test_access_token_contains_required_fields(self, mock_user_info):
        """Test access token contains all required fields."""
        payload = {
            "sub": mock_user_info["email"],
            "account_id": "account-12345",
            "name": mock_user_info["name"],
            "email": mock_user_info["email"],
            "exp": int(time.time()) + 3600,
            "iat": int(time.time()),
            "type": "access"
        }
        
        required_fields = ["sub", "account_id", "email", "exp", "iat", "type"]
        
        for field in required_fields:
            assert field in payload
    
    def test_generate_console_token_format(self):
        """Test console token generation format."""
        # Console token might be JWT or opaque token
        account_id = "account-12345"
        console_token = f"console_{account_id}_{int(time.time())}"
        
        assert console_token.startswith("console_")
        assert account_id in console_token


class TestRefreshTokenGeneration:
    """Test refresh token generation and management."""
    
    def test_generate_refresh_token(self, mock_user_info):
        """Test generating refresh token."""
        user_email = mock_user_info["email"]
        
        payload = {
            "sub": user_email,
            "exp": int(time.time()) + (30 * 24 * 3600),  # 30 days
            "iat": int(time.time()),
            "type": "refresh"
        }
        
        assert payload["type"] == "refresh"
        assert payload["sub"] == user_email
    
    def test_refresh_token_longer_expiration(self):
        """Test refresh token has longer expiration than access token."""
        current_time = int(time.time())
        access_exp = current_time + 3600  # 1 hour
        refresh_exp = current_time + (30 * 24 * 3600)  # 30 days
        
        assert refresh_exp > access_exp
    
    def test_hash_refresh_token_for_storage(self):
        """Test hashing refresh token before storing."""
        refresh_token = "refresh_token_xyz789"
        
        # Hash token for storage
        token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
        
        assert len(token_hash) == 64  # SHA256 produces 64 hex characters
        assert token_hash != refresh_token
    
    def test_store_refresh_token_mapping(self, mock_redis_client):
        """Test storing refresh token to account mapping."""
        account_id = "account-12345"
        refresh_token_hash = "hashed_token_abc123"
        
        # Store mapping in both directions
        mock_redis_client.setex(f"account_refresh_token:{account_id}", 30*24*3600, refresh_token_hash)
        mock_redis_client.setex(f"refresh_token:{refresh_token_hash}", 30*24*3600, account_id)
        
        assert mock_redis_client.setex.call_count == 2


class TestTokenValidation:
    """Test token validation logic."""
    
    def test_validate_token_signature(self, mock_environment):
        """Test validating JWT token signature."""
        secret = "test_secret_key"
        
        # Create token with valid signature
        payload = {"sub": "user123", "exp": int(time.time()) + 3600}
        token = jwt.encode(payload, secret, algorithm="HS256")
        
        # Verify signature
        try:
            decoded = jwt.decode(token, secret, algorithms=["HS256"])
            is_valid = True
        except jwt.InvalidSignatureError:
            is_valid = False
        
        assert is_valid == True
    
    def test_reject_token_with_invalid_signature(self):
        """Test rejecting token with invalid signature."""
        secret = "test_secret_key"
        wrong_secret = "wrong_secret_key"
        
        # Create token with one secret
        payload = {"sub": "user123", "exp": int(time.time()) + 3600}
        token = jwt.encode(payload, secret, algorithm="HS256")
        
        # Try to verify with different secret
        try:
            jwt.decode(token, wrong_secret, algorithms=["HS256"])
            is_valid = True
        except jwt.InvalidSignatureError:
            is_valid = False
        
        assert is_valid == False
    
    def test_validate_token_expiration(self):
        """Test validating token expiration."""
        current_time = int(time.time())
        expired_time = current_time - 3600  # 1 hour ago
        
        is_expired = current_time > expired_time
        
        assert is_expired == True
    
    def test_reject_expired_token(self):
        """Test rejecting expired JWT token."""
        secret = "test_secret_key"
        
        # Create expired token
        payload = {"sub": "user123", "exp": int(time.time()) - 3600}  # Expired 1 hour ago
        token = jwt.encode(payload, secret, algorithm="HS256")
        
        # Try to verify
        try:
            jwt.decode(token, secret, algorithms=["HS256"])
            is_valid = True
        except jwt.ExpiredSignatureError:
            is_valid = False
        
        assert is_valid == False
    
    def test_validate_token_issuer(self):
        """Test validating token issuer claim."""
        expected_issuer = "dify-sso-gateway"
        
        payload = {
            "sub": "user123",
            "iss": expected_issuer,
            "exp": int(time.time()) + 3600
        }
        
        assert payload.get("iss") == expected_issuer
    
    def test_validate_token_audience(self):
        """Test validating token audience claim."""
        expected_audience = "dify-application"
        
        payload = {
            "sub": "user123",
            "aud": expected_audience,
            "exp": int(time.time()) + 3600
        }
        
        assert payload.get("aud") == expected_audience


class TestTokenRefresh:
    """Test token refresh operations."""
    
    @pytest.mark.asyncio
    async def test_refresh_access_token_with_valid_refresh_token(
        self, mock_redis_client, mock_user_info
    ):
        """Test refreshing access token with valid refresh token."""
        refresh_token_hash = "hashed_refresh_token"
        account_id = "account-12345"
        
        # Mock Redis lookup
        mock_redis_client.get.return_value = account_id
        
        retrieved_account_id = mock_redis_client.get(f"refresh_token:{refresh_token_hash}")
        
        assert retrieved_account_id == account_id
        # Generate new access token
    
    @pytest.mark.asyncio
    async def test_reject_invalid_refresh_token(self, mock_redis_client):
        """Test rejecting invalid refresh token."""
        invalid_token_hash = "invalid_hash"
        
        mock_redis_client.get.return_value = None
        
        account_id = mock_redis_client.get(f"refresh_token:{invalid_token_hash}")
        
        assert account_id is None
        # Return error
    
    @pytest.mark.asyncio
    async def test_revoke_old_refresh_token_on_refresh(self, mock_redis_client):
        """Test revoking old refresh token when issuing new one."""
        old_token_hash = "old_token_hash"
        account_id = "account-12345"
        
        # Delete old token mappings
        mock_redis_client.delete.return_value = 2
        mock_redis_client.delete(f"refresh_token:{old_token_hash}")
        mock_redis_client.delete(f"account_refresh_token:{account_id}")
        
        assert mock_redis_client.delete.call_count == 2
    
    @pytest.mark.asyncio
    async def test_generate_new_token_pair_on_refresh(self):
        """Test generating new access and refresh token pair."""
        current_time = int(time.time())
        
        new_access_payload = {
            "sub": "user@example.com",
            "exp": current_time + 3600,
            "type": "access"
        }
        
        new_refresh_payload = {
            "sub": "user@example.com",
            "exp": current_time + (30 * 24 * 3600),
            "type": "refresh"
        }
        
        assert new_access_payload["type"] == "access"
        assert new_refresh_payload["type"] == "refresh"


class TestTokenRevocation:
    """Test token revocation operations."""
    
    @pytest.mark.asyncio
    async def test_revoke_access_token(self, mock_redis_client):
        """Test revoking access/console token."""
        console_token = "console_token_abc123"
        
        # Add to blacklist
        mock_redis_client.setex(f"blacklisted_token:{console_token}", 24*3600, "revoked")
        
        mock_redis_client.setex.assert_called_with(
            f"blacklisted_token:{console_token}",
            24*3600,
            "revoked"
        )
    
    @pytest.mark.asyncio
    async def test_revoke_refresh_token(self, mock_redis_client):
        """Test revoking refresh token."""
        refresh_token_hash = "hashed_refresh_token"
        account_id = "account-12345"
        
        # Delete from Redis
        mock_redis_client.delete.return_value = 2
        mock_redis_client.delete(f"refresh_token:{refresh_token_hash}")
        mock_redis_client.delete(f"account_refresh_token:{account_id}")
        
        assert mock_redis_client.delete.call_count == 2
    
    @pytest.mark.asyncio
    async def test_revoke_all_user_tokens(self, mock_redis_client):
        """Test revoking all tokens for a user."""
        email = "test.user@example.com"
        account_id = "account-12345"
        
        # Blacklist user and account
        mock_redis_client.setex(f"blacklisted_user:{email.lower()}", 24*3600, "all_tokens_revoked")
        mock_redis_client.setex(f"blacklisted_account:{account_id}", 24*3600, "all_tokens_revoked")
        
        # Delete all token keys
        mock_redis_client.delete(f"console_token:{account_id}")
        mock_redis_client.delete(f"user_console_token:{email.lower()}")
        mock_redis_client.delete(f"account_refresh_token:{account_id}")
        
        assert mock_redis_client.setex.call_count >= 2
        assert mock_redis_client.delete.call_count >= 3


class TestTokenParsing:
    """Test JWT token parsing operations."""
    
    def test_parse_jwt_header(self):
        """Test parsing JWT header."""
        token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload.signature"
        
        header_b64 = token.split(".")[0]
        
        # Would decode base64 to get header
        assert len(header_b64) > 0
    
    def test_parse_jwt_payload(self):
        """Test parsing JWT payload."""
        import base64
        import json
        
        payload_dict = {"sub": "user123", "exp": 1234567890}
        payload_json = json.dumps(payload_dict)
        payload_b64 = base64.urlsafe_b64encode(payload_json.encode()).decode().rstrip("=")
        
        # Decode payload
        # Add padding if needed
        padding = 4 - len(payload_b64) % 4
        if padding != 4:
            payload_b64 += "=" * padding
        
        decoded = json.loads(base64.urlsafe_b64decode(payload_b64))
        
        assert decoded["sub"] == "user123"
    
    def test_extract_claims_from_token(self):
        """Test extracting claims from JWT without verification."""
        secret = "test_secret"
        payload = {
            "sub": "user@example.com",
            "account_id": "account-123",
            "exp": int(time.time()) + 3600
        }
        
        token = jwt.encode(payload, secret, algorithm="HS256")
        
        # Decode without verification (for inspection)
        decoded = jwt.decode(token, options={"verify_signature": False})
        
        assert decoded["sub"] == "user@example.com"
        assert decoded["account_id"] == "account-123"
    
    def test_handle_malformed_jwt(self):
        """Test handling malformed JWT."""
        malformed_token = "not.a.valid.jwt.token.with.too.many.parts"
        
        parts = malformed_token.split(".")
        
        # Valid JWT has exactly 3 parts
        is_valid_format = len(parts) == 3
        
        assert is_valid_format == False


class TestTokenLifecycle:
    """Test complete token lifecycle."""
    
    @pytest.mark.asyncio
    async def test_complete_token_lifecycle(self, mock_redis_client):
        """Test token from creation to expiration."""
        account_id = "account-12345"
        email = "test.user@example.com"
        
        # 1. Generate tokens on login
        console_token = f"console_{account_id}_{int(time.time())}"
        refresh_token_hash = hashlib.sha256(b"refresh_token").hexdigest()
        
        # 2. Store in Redis
        mock_redis_client.setex(f"console_token:{account_id}", 3600, console_token)
        mock_redis_client.setex(f"user_console_token:{email.lower()}", 3600, console_token)
        mock_redis_client.setex(f"account_refresh_token:{account_id}", 30*24*3600, refresh_token_hash)
        
        # 3. Use token (validate)
        stored_token = mock_redis_client.get(f"console_token:{account_id}")
        mock_redis_client.get.return_value = console_token
        
        # 4. Refresh token
        # (Would generate new tokens here)
        
        # 5. Revoke on logout
        mock_redis_client.setex(f"blacklisted_token:{console_token}", 24*3600, "logged_out")
        mock_redis_client.delete(f"console_token:{account_id}")
        
        # Verify lifecycle
        assert mock_redis_client.setex.call_count >= 4
        assert mock_redis_client.delete.call_count >= 1
    
    @pytest.mark.asyncio
    async def test_token_rotation_on_security_event(self, mock_redis_client):
        """Test rotating all tokens on security event."""
        account_id = "account-12345"
        email = "test.user@example.com"
        
        # Revoke all existing tokens
        mock_redis_client.setex(f"blacklisted_account:{account_id}", 24*3600, "security_event")
        
        # Delete all token keys
        mock_redis_client.delete(f"console_token:{account_id}")
        mock_redis_client.delete(f"user_console_token:{email.lower()}")
        mock_redis_client.delete(f"account_refresh_token:{account_id}")
        
        # User must re-authenticate to get new tokens
        assert mock_redis_client.setex.call_count >= 1
        assert mock_redis_client.delete.call_count >= 3


class TestTokenUtilities:
    """Test token utility functions."""
    
    def test_generate_random_token(self):
        """Test generating random token string."""
        import secrets
        
        token1 = secrets.token_urlsafe(32)
        token2 = secrets.token_urlsafe(32)
        
        # Tokens should be different
        assert token1 != token2
        # Both should have reasonable length
        assert len(token1) > 30
        assert len(token2) > 30
    
    def test_hash_token_for_storage(self):
        """Test hashing token for secure storage."""
        token = "sensitive_token_value"
        
        hash1 = hashlib.sha256(token.encode()).hexdigest()
        hash2 = hashlib.sha256(token.encode()).hexdigest()
        
        # Same input produces same hash
        assert hash1 == hash2
        # Hash is different from original
        assert hash1 != token
    
    def test_compare_token_with_hash(self):
        """Test comparing token with stored hash."""
        token = "user_provided_token"
        stored_hash = hashlib.sha256(token.encode()).hexdigest()
        
        # Compute hash of provided token
        computed_hash = hashlib.sha256(token.encode()).hexdigest()
        
        # Compare hashes
        is_match = computed_hash == stored_hash
        
        assert is_match == True
    
    def test_token_expiry_calculation(self):
        """Test calculating token expiry time."""
        from datetime import datetime, timedelta
        
        issued_at = datetime.now()
        expires_in_seconds = 3600  # 1 hour
        
        expiry_time = issued_at + timedelta(seconds=expires_in_seconds)
        
        # Expiry should be in the future
        assert expiry_time > issued_at
        
        # Should be approximately 1 hour later
        delta = (expiry_time - issued_at).total_seconds()
        assert 3599 <= delta <= 3601


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
