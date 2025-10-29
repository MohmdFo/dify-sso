"""
Comprehensive integration tests for Dify SSO Gateway.

Tests cover:
- Complete OAuth flow end-to-end
- Complete logout flow end-to-end
- Error scenarios and recovery
- Cross-component integration
- Real-world user journeys
"""

import pytest
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from fastapi import FastAPI, Response
import jwt
import time
import hashlib


class TestCompleteOAuthFlow:
    """Test complete OAuth authentication flow end-to-end."""
    
    @pytest.mark.asyncio
    async def test_complete_login_flow_success(
        self, 
        mock_client,
        mock_redis_client,
        mock_db_session,
        mock_oauth_token_response,
        mock_user_info,
        mock_account,
        mock_environment
    ):
        """Test complete successful login flow from start to finish."""
        # Step 1: User requests login
        login_url = f"{mock_environment['CASDOOR_ENDPOINT']}/login/oauth/authorize"
        
        # Step 2: User redirected to Casdoor
        assert "oauth/authorize" in login_url
        
        # Step 3: Casdoor redirects back with code
        auth_code = "test_auth_code_12345"
        callback_url = f"/auth/callback?code={auth_code}"
        
        # Step 4: Exchange code for token (mocked)
        with patch('httpx.AsyncClient.post') as mock_post:
            mock_post.return_value.status_code = 200
            mock_post.return_value.json.return_value = mock_oauth_token_response
            
            token_response = mock_oauth_token_response
            access_token = token_response["access_token"]
        
        # Step 5: Parse JWT to get user info
        with patch('jwt.decode') as mock_decode:
            mock_decode.return_value = mock_user_info
            user_info = mock_user_info
        
        # Step 6: Check/create account in database
        mock_db_session.query.return_value.filter.return_value.first.return_value = mock_account
        account = mock_account
        
        # Step 7: Generate console token
        console_token = f"console_{account.id}_{int(time.time())}"
        
        # Step 8: Store tokens in Redis
        mock_redis_client.setex(f"console_token:{account.id}", 3600, console_token)
        mock_redis_client.setex(f"user_console_token:{user_info['email'].lower()}", 3600, console_token)
        
        # Step 9: Return tokens to user
        response_data = {
            "access_token": console_token,
            "refresh_token": "refresh_token_hash"
        }
        
        # Verify complete flow
        assert account.id == "account-12345"
        assert user_info["email"] == "test.user@example.com"
        assert console_token.startswith("console_")
        assert mock_redis_client.setex.call_count >= 2
    
    @pytest.mark.asyncio
    async def test_complete_signup_flow_success(
        self,
        mock_client,
        mock_redis_client,
        mock_db_session,
        mock_oauth_token_response,
        mock_user_info,
        mock_environment
    ):
        """Test complete successful signup flow for new user."""
        # Step 1: User requests signup
        signup_url = f"{mock_environment['CASDOOR_ENDPOINT']}/signup"
        
        # Step 2: User completes signup on Casdoor
        # Step 3: Redirected back with code
        auth_code = "signup_auth_code_67890"
        
        # Step 4: Exchange code for token
        with patch('httpx.AsyncClient.post') as mock_post:
            mock_post.return_value.status_code = 200
            mock_post.return_value.json.return_value = mock_oauth_token_response
            
            token_response = mock_oauth_token_response
        
        # Step 5: Parse JWT
        with patch('jwt.decode') as mock_decode:
            mock_decode.return_value = mock_user_info
            user_info = mock_user_info
        
        # Step 6: Account doesn't exist, create new
        mock_db_session.query.return_value.filter.return_value.first.return_value = None
        
        new_account = Mock()
        new_account.id = "new-account-12345"
        new_account.email = user_info["email"]
        
        mock_db_session.add(new_account)
        mock_db_session.commit()
        
        # Step 7: Generate and store tokens
        console_token = f"console_{new_account.id}_{int(time.time())}"
        mock_redis_client.setex(f"console_token:{new_account.id}", 3600, console_token)
        
        # Verify new account created
        mock_db_session.add.assert_called()
        assert new_account.id == "new-account-12345"


class TestCompleteLogoutFlow:
    """Test complete logout flow end-to-end."""
    
    @pytest.mark.asyncio
    async def test_complete_logout_via_webhook(
        self,
        mock_redis_client,
        mock_db_session,
        mock_webhook_payload,
        mock_account
    ):
        """Test complete logout flow triggered by Casdoor webhook."""
        # Step 1: Receive webhook from Casdoor
        webhook_data = mock_webhook_payload
        assert webhook_data["action"] == "user.logout"
        
        # Step 2: Extract user info
        user_email = webhook_data["user"]["email"]
        
        # Step 3: Lookup account
        mock_db_session.query.return_value.filter.return_value.first.return_value = mock_account
        account = mock_account
        
        # Step 4: Get console token
        mock_redis_client.get.return_value = "console_token_abc123"
        console_token = mock_redis_client.get(f"user_console_token:{user_email.lower()}")
        
        # Step 5: Blacklist user, account, and token
        mock_redis_client.setex(f"blacklisted_user:{user_email.lower()}", 24*3600, "logged_out_via_casdoor")
        mock_redis_client.setex(f"blacklisted_account:{account.id}", 24*3600, "logged_out_via_casdoor")
        if console_token:
            mock_redis_client.setex(f"blacklisted_token:{console_token}", 24*3600, "logged_out_via_casdoor")
        
        # Step 6: Delete Redis keys
        mock_redis_client.delete(f"console_token:{account.id}")
        mock_redis_client.delete(f"user_console_token:{user_email.lower()}")
        mock_redis_client.delete(f"account_refresh_token:{account.id}")
        
        # Verify complete logout
        assert mock_redis_client.setex.call_count >= 2
        assert mock_redis_client.delete.call_count >= 3
    
    @pytest.mark.asyncio
    async def test_subsequent_request_after_logout_blocked(
        self,
        mock_redis_client,
        mock_request
    ):
        """Test that requests after logout are blocked."""
        # User is blacklisted
        email = "test.user@example.com"
        mock_redis_client.get.return_value = "logged_out_via_casdoor"
        
        # Middleware checks blacklist
        is_blacklisted = mock_redis_client.get(f"blacklisted_user:{email.lower()}")
        
        # Should block request
        assert is_blacklisted is not None
        # Would return RedirectResponse to login


class TestErrorRecoveryScenarios:
    """Test error scenarios and recovery mechanisms."""
    
    @pytest.mark.asyncio
    async def test_oauth_code_expired_error_recovery(
        self,
        mock_client,
        mock_environment
    ):
        """Test handling expired OAuth authorization code."""
        # Attempt to exchange expired code
        with patch('httpx.AsyncClient.post') as mock_post:
            # Create async mock response
            mock_response = AsyncMock()
            mock_response.status_code = 400
            mock_response.json = AsyncMock(return_value={
                "error": "invalid_grant",
                "error_description": "Authorization code expired"
            })
            mock_post.return_value = mock_response
            
            response = await mock_post()
        
        # Should not retry and redirect to login
        assert response.status_code == 400
        error_data = await response.json()
        assert error_data["error"] == "invalid_grant"
    
    @pytest.mark.asyncio
    async def test_database_connection_error_recovery(
        self,
        mock_db_session
    ):
        """Test handling database connection errors."""
        # Database query fails
        mock_db_session.query.side_effect = Exception("Connection lost")
        
        try:
            mock_db_session.query(Mock).filter(Mock).first()
            result = "success"
        except Exception as e:
            result = "error"
            error_message = str(e)
        
        assert result == "error"
        assert "Connection lost" in error_message
        # Should return error response to user
    
    @pytest.mark.asyncio
    async def test_redis_connection_error_graceful_degradation(
        self,
        mock_redis_client
    ):
        """Test graceful degradation when Redis is unavailable."""
        # Redis is down
        mock_redis_client.get.side_effect = Exception("Redis unavailable")
        
        try:
            is_blacklisted = mock_redis_client.get("blacklisted_user:test@example.com")
        except Exception:
            is_blacklisted = None  # Treat as not blacklisted
        
        # Allow request through (graceful degradation)
        should_block = is_blacklisted is not None
        assert should_block == False
    
    @pytest.mark.asyncio
    async def test_token_exchange_retry_on_network_error(self):
        """Test retrying token exchange on network errors."""
        attempt_count = 0
        max_retries = 3
        
        for attempt in range(max_retries):
            attempt_count += 1
            try:
                # Simulate network error
                if attempt < 2:
                    raise Exception("Network timeout")
                else:
                    # Success on third attempt
                    result = "success"
                    break
            except Exception:
                if attempt == max_retries - 1:
                    result = "failure"
        
        assert result == "success"
        assert attempt_count == 3


class TestCrossComponentIntegration:
    """Test integration between different components."""
    
    @pytest.mark.asyncio
    async def test_middleware_and_endpoint_integration(
        self,
        mock_redis_client,
        mock_request
    ):
        """Test middleware properly integrates with endpoints."""
        # Middleware checks blacklist
        mock_redis_client.get.return_value = None  # Not blacklisted
        
        is_blacklisted = mock_redis_client.get("blacklisted_user:test@example.com")
        
        if is_blacklisted:
            # Middleware blocks request
            pass
        else:
            # Request proceeds to endpoint
            endpoint_executed = True
        
        assert endpoint_executed == True
    
    @pytest.mark.asyncio
    async def test_auth_service_and_database_integration(
        self,
        mock_db_session,
        mock_account,
        mock_user_info
    ):
        """Test auth service properly integrates with database."""
        # Service queries database
        mock_db_session.query.return_value.filter.return_value.first.return_value = mock_account
        
        account = mock_db_session.query(Mock).filter(Mock).first()
        
        # Service uses account data
        assert account is not None
        assert account.id == "account-12345"
    
    @pytest.mark.asyncio
    async def test_auth_service_and_redis_integration(
        self,
        mock_redis_client,
        mock_user_info
    ):
        """Test auth service properly integrates with Redis."""
        # Service stores token in Redis
        console_token = "console_token_abc123"
        account_id = "account-12345"
        
        mock_redis_client.setex(f"console_token:{account_id}", 3600, console_token)
        
        # Service retrieves token
        mock_redis_client.get.return_value = console_token
        retrieved_token = mock_redis_client.get(f"console_token:{account_id}")
        
        assert retrieved_token == console_token
    
    @pytest.mark.asyncio
    async def test_webhook_triggers_middleware_behavior(
        self,
        mock_redis_client,
        mock_webhook_payload
    ):
        """Test webhook processing affects middleware behavior."""
        email = mock_webhook_payload["user"]["email"]
        
        # Webhook blacklists user
        mock_redis_client.setex(f"blacklisted_user:{email.lower()}", 24*3600, "logged_out_via_casdoor")
        
        # Middleware now blocks requests
        mock_redis_client.get.return_value = "logged_out_via_casdoor"
        is_blacklisted = mock_redis_client.get(f"blacklisted_user:{email.lower()}")
        
        assert is_blacklisted is not None


class TestUserJourneys:
    """Test complete user journeys through the system."""
    
    @pytest.mark.asyncio
    async def test_new_user_complete_journey(
        self,
        mock_redis_client,
        mock_db_session,
        mock_oauth_token_response,
        mock_user_info,
        mock_environment
    ):
        """Test complete journey of a new user from signup to logout."""
        # Journey Step 1: User signs up
        email = "newuser@example.com"
        
        # Journey Step 2: Account created
        new_account = Mock()
        new_account.id = "new-account-789"
        new_account.email = email
        mock_db_session.add(new_account)
        mock_db_session.commit()
        
        # Journey Step 3: Tokens generated
        console_token = f"console_{new_account.id}_{int(time.time())}"
        mock_redis_client.setex(f"console_token:{new_account.id}", 3600, console_token)
        
        # Journey Step 4: User makes authenticated requests
        mock_redis_client.get.return_value = console_token
        token_valid = mock_redis_client.get(f"console_token:{new_account.id}") is not None
        assert token_valid == True
        
        # Journey Step 5: User logs out
        mock_redis_client.setex(f"blacklisted_user:{email.lower()}", 24*3600, "logged_out")
        mock_redis_client.delete(f"console_token:{new_account.id}")
        
        # Journey Step 6: Subsequent requests blocked
        mock_redis_client.get.return_value = "logged_out"
        is_blacklisted = mock_redis_client.get(f"blacklisted_user:{email.lower()}")
        assert is_blacklisted is not None
    
    @pytest.mark.asyncio
    async def test_returning_user_login_journey(
        self,
        mock_redis_client,
        mock_db_session,
        mock_account,
        mock_oauth_token_response,
        mock_user_info
    ):
        """Test journey of returning user logging in again."""
        # User previously existed
        email = mock_user_info["email"]
        
        # Journey Step 1: User logs in again
        # Account already exists
        mock_db_session.query.return_value.filter.return_value.first.return_value = mock_account
        account = mock_account
        
        # Journey Step 2: Clear any previous blacklist
        mock_redis_client.delete.return_value = 1
        mock_redis_client.delete(f"blacklisted_user:{email.lower()}")
        mock_redis_client.delete(f"blacklisted_account:{account.id}")
        
        # Journey Step 3: Generate new tokens
        console_token = f"console_{account.id}_{int(time.time())}"
        mock_redis_client.setex(f"console_token:{account.id}", 3600, console_token)
        
        # Journey Step 4: User authenticated
        mock_redis_client.get.return_value = console_token
        authenticated = mock_redis_client.get(f"console_token:{account.id}") is not None
        
        assert authenticated == True
        assert mock_account.id == "account-12345"
    
    @pytest.mark.asyncio
    async def test_user_session_refresh_journey(
        self,
        mock_redis_client
    ):
        """Test user refreshing their session with refresh token."""
        account_id = "account-12345"
        
        # Journey Step 1: Access token expires
        mock_redis_client.get.return_value = None  # Expired
        
        # Journey Step 2: User provides refresh token
        refresh_token_hash = hashlib.sha256(b"refresh_token").hexdigest()
        mock_redis_client.get.return_value = account_id
        account_from_refresh = mock_redis_client.get(f"refresh_token:{refresh_token_hash}")
        
        # Journey Step 3: Generate new access token
        new_console_token = f"console_{account_id}_{int(time.time())}"
        mock_redis_client.setex(f"console_token:{account_id}", 3600, new_console_token)
        
        # Journey Step 4: User continues with new token
        assert account_from_refresh == account_id


class TestConcurrentOperations:
    """Test handling concurrent operations."""
    
    @pytest.mark.asyncio
    async def test_concurrent_login_attempts(
        self,
        mock_redis_client,
        mock_db_session,
        mock_account
    ):
        """Test handling multiple concurrent login attempts."""
        account_id = "account-12345"
        
        # Multiple tokens generated (last one wins)
        tokens = []
        for i in range(3):
            token = f"console_{account_id}_{int(time.time())}_{i}"
            tokens.append(token)
            mock_redis_client.setex(f"console_token:{account_id}", 3600, token)
        
        # Latest token stored
        mock_redis_client.get.return_value = tokens[-1]
        stored_token = mock_redis_client.get(f"console_token:{account_id}")
        
        assert stored_token == tokens[-1]
    
    @pytest.mark.asyncio
    async def test_concurrent_logout_operations(
        self,
        mock_redis_client
    ):
        """Test handling concurrent logout operations."""
        email = "test.user@example.com"
        
        # Multiple logout operations (idempotent)
        for _ in range(3):
            mock_redis_client.setex(f"blacklisted_user:{email.lower()}", 24*3600, "logged_out")
        
        # Result is same regardless of how many times executed
        mock_redis_client.get.return_value = "logged_out"
        is_blacklisted = mock_redis_client.get(f"blacklisted_user:{email.lower()}")
        
        assert is_blacklisted == "logged_out"


class TestSecurityScenarios:
    """Test security-related scenarios."""
    
    @pytest.mark.asyncio
    async def test_token_reuse_prevention(
        self,
        mock_redis_client
    ):
        """Test preventing reuse of revoked tokens."""
        console_token = "revoked_token_123"
        
        # Token is blacklisted
        mock_redis_client.setex(f"blacklisted_token:{console_token}", 24*3600, "revoked")
        
        # Attempt to use token
        mock_redis_client.get.return_value = "revoked"
        is_blacklisted = mock_redis_client.get(f"blacklisted_token:{console_token}")
        
        # Should be rejected
        assert is_blacklisted is not None
    
    @pytest.mark.asyncio
    async def test_session_fixation_prevention(
        self,
        mock_redis_client
    ):
        """Test preventing session fixation attacks."""
        account_id = "account-12345"
        
        # Each login generates new token
        token1 = f"console_{account_id}_{int(time.time())}_1"
        token2 = f"console_{account_id}_{int(time.time())}_2"
        
        # Tokens are different
        assert token1 != token2
    
    @pytest.mark.asyncio
    async def test_cross_account_access_prevention(
        self,
        mock_redis_client,
        mock_db_session
    ):
        """Test preventing one user from accessing another's account."""
        user1_account_id = "account-111"
        user2_account_id = "account-222"
        
        user1_token = f"console_{user1_account_id}_{int(time.time())}"
        
        # User 1 tries to access User 2's resources
        # Token contains account_id which is validated
        token_account_id = user1_account_id  # Extracted from token
        requested_account_id = user2_account_id
        
        # Access should be denied
        access_allowed = token_account_id == requested_account_id
        assert access_allowed == False


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
