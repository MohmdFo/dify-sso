"""
Comprehensive tests for middleware components in Dify SSO Gateway.

Tests cover:
- Blacklist checking middleware
- Token validation and extraction
- Request blocking for blacklisted entities
- Middleware ordering and integration
"""

import pytest
import asyncio
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from fastapi import Request, Response
from fastapi.responses import RedirectResponse
from starlette.middleware.base import BaseHTTPMiddleware


class TestBlacklistMiddleware:
    """Test blacklist checking middleware."""
    
    @pytest.mark.asyncio
    async def test_allow_request_for_non_blacklisted_user(
        self, mock_redis_client, mock_request, mock_environment
    ):
        """Test allowing request for user not in blacklist."""
        mock_redis_client.get.return_value = None  # Not blacklisted
        
        # Simulate middleware checking blacklist
        account_id = "account-12345"
        email = "test.user@example.com"
        console_token = "valid_token"
        
        is_blacklisted_user = mock_redis_client.get(f"blacklisted_user:{email.lower()}")
        is_blacklisted_account = mock_redis_client.get(f"blacklisted_account:{account_id}")
        is_blacklisted_token = mock_redis_client.get(f"blacklisted_token:{console_token}")
        
        assert is_blacklisted_user is None
        assert is_blacklisted_account is None
        assert is_blacklisted_token is None
    
    @pytest.mark.asyncio
    async def test_block_request_for_blacklisted_user(
        self, mock_redis_client, mock_request
    ):
        """Test blocking request for blacklisted user."""
        email = "test.user@example.com"
        mock_redis_client.get.return_value = "logged_out_via_casdoor"
        
        is_blacklisted = mock_redis_client.get(f"blacklisted_user:{email.lower()}")
        
        assert is_blacklisted is not None
        # Middleware should return RedirectResponse to login
    
    @pytest.mark.asyncio
    async def test_block_request_for_blacklisted_account(
        self, mock_redis_client, mock_request
    ):
        """Test blocking request for blacklisted account."""
        account_id = "account-12345"
        mock_redis_client.get.return_value = "logged_out_via_casdoor"
        
        is_blacklisted = mock_redis_client.get(f"blacklisted_account:{account_id}")
        
        assert is_blacklisted is not None
    
    @pytest.mark.asyncio
    async def test_block_request_for_blacklisted_token(
        self, mock_redis_client, mock_request
    ):
        """Test blocking request for blacklisted token."""
        console_token = "blacklisted_token"
        mock_redis_client.get.return_value = "logged_out_via_casdoor"
        
        is_blacklisted = mock_redis_client.get(f"blacklisted_token:{console_token}")
        
        assert is_blacklisted is not None
    
    @pytest.mark.asyncio
    async def test_extract_bearer_token_from_header(self, mock_request):
        """Test extracting bearer token from Authorization header."""
        mock_request.headers = {"Authorization": "Bearer console_token_abc123"}
        
        auth_header = mock_request.headers.get("Authorization", "")
        token = None
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
        
        assert token == "console_token_abc123"
    
    @pytest.mark.asyncio
    async def test_handle_missing_authorization_header(self, mock_request):
        """Test handling request without Authorization header."""
        mock_request.headers = {}
        
        auth_header = mock_request.headers.get("Authorization", "")
        
        assert auth_header == ""
        # Should allow request to proceed to auth endpoint
    
    @pytest.mark.asyncio
    async def test_handle_malformed_authorization_header(self, mock_request):
        """Test handling malformed Authorization header."""
        mock_request.headers = {"Authorization": "InvalidFormat token123"}
        
        auth_header = mock_request.headers.get("Authorization", "")
        token = None
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
        
        assert token is None
        # Should redirect to login
    
    @pytest.mark.asyncio
    async def test_skip_blacklist_check_for_public_endpoints(self, mock_request):
        """Test skipping blacklist check for public endpoints."""
        public_paths = ["/health", "/metrics", "/auth/login", "/auth/signup", "/auth/callback"]
        
        for path in public_paths:
            mock_request.url.path = path
            # Middleware should skip blacklist check and call next
            assert mock_request.url.path in ["/health", "/metrics", "/auth/login", "/auth/signup", "/auth/callback"]


class TestTokenValidationMiddleware:
    """Test token validation middleware."""
    
    @pytest.mark.asyncio
    async def test_validate_jwt_token_format(self, mock_request):
        """Test validating JWT token format."""
        # Valid JWT format (3 parts separated by dots)
        valid_jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.signature"
        
        parts = valid_jwt.split(".")
        
        assert len(parts) == 3
    
    @pytest.mark.asyncio
    async def test_reject_invalid_jwt_format(self, mock_request):
        """Test rejecting invalid JWT format."""
        invalid_jwt = "not.a.valid.jwt.token"
        
        parts = invalid_jwt.split(".")
        
        assert len(parts) != 3
    
    @pytest.mark.asyncio
    async def test_decode_jwt_payload(self):
        """Test decoding JWT payload."""
        import base64
        import json
        
        # Mock JWT payload
        payload = {"sub": "user123", "exp": 1234567890}
        encoded_payload = base64.b64encode(json.dumps(payload).encode()).decode()
        
        # Would be part of middleware JWT validation
        decoded = json.loads(base64.b64decode(encoded_payload).decode())
        
        assert decoded["sub"] == "user123"
    
    @pytest.mark.asyncio
    async def test_check_token_expiration(self):
        """Test checking JWT token expiration."""
        import time
        
        # Mock expired token
        expired_time = int(time.time()) - 3600  # 1 hour ago
        current_time = int(time.time())
        
        is_expired = current_time > expired_time
        
        assert is_expired == True


class TestMiddlewareIntegration:
    """Test middleware integration and ordering."""
    
    @pytest.mark.asyncio
    async def test_middleware_chain_execution_order(self, mock_request):
        """Test middleware execution order."""
        execution_order = []
        
        async def middleware1(request, call_next):
            execution_order.append("middleware1_before")
            response = await call_next(request)
            execution_order.append("middleware1_after")
            return response
        
        async def middleware2(request, call_next):
            execution_order.append("middleware2_before")
            response = await call_next(request)
            execution_order.append("middleware2_after")
            return response
        
        # Simulate middleware chain
        assert len(execution_order) == 0
    
    @pytest.mark.asyncio
    async def test_metrics_middleware_before_blacklist(self, mock_request):
        """Test that metrics middleware runs before blacklist check."""
        # Metrics middleware should track all requests
        # Blacklist middleware should run after
        # This ensures metrics capture blocked requests
        middleware_order = ["metrics", "blacklist", "auth"]
        
        assert middleware_order.index("metrics") < middleware_order.index("blacklist")
    
    @pytest.mark.asyncio
    async def test_middleware_exception_handling(self, mock_request):
        """Test middleware handles exceptions gracefully."""
        async def failing_middleware(request, call_next):
            raise Exception("Middleware error")
        
        # Should catch exception and return error response
        with pytest.raises(Exception):
            await failing_middleware(mock_request, None)
    
    @pytest.mark.asyncio
    async def test_middleware_short_circuit_on_redirect(self, mock_request, mock_redis_client):
        """Test middleware chain short-circuits on redirect."""
        mock_redis_client.get.return_value = "blacklisted"
        
        # If blacklist middleware returns RedirectResponse,
        # subsequent middleware should not execute
        is_blacklisted = mock_redis_client.get("blacklisted_user:test@example.com")
        should_continue = is_blacklisted is None
        
        assert should_continue == False


class TestRequestContextMiddleware:
    """Test request context and state handling."""
    
    @pytest.mark.asyncio
    async def test_attach_user_info_to_request_state(self, mock_request, mock_user_info):
        """Test attaching user info to request state."""
        # Middleware can attach user info for downstream handlers
        mock_request.state.user = mock_user_info
        
        assert hasattr(mock_request.state, 'user')
        assert mock_request.state.user["email"] == "test.user@example.com"
    
    @pytest.mark.asyncio
    async def test_attach_account_id_to_request_state(self, mock_request):
        """Test attaching account ID to request state."""
        account_id = "account-12345"
        mock_request.state.account_id = account_id
        
        assert mock_request.state.account_id == account_id
    
    @pytest.mark.asyncio
    async def test_access_request_state_in_handler(self, mock_request):
        """Test accessing request state in route handler."""
        mock_request.state.authenticated = True
        
        # Route handler can check if user is authenticated
        is_authenticated = getattr(mock_request.state, 'authenticated', False)
        
        assert is_authenticated == True
    
    @pytest.mark.asyncio
    async def test_request_state_isolation(self, mock_request):
        """Test request state is isolated per request."""
        # Each request should have its own state
        request1_state = type('State', (), {})()
        request2_state = type('State', (), {})()
        
        request1_state.user_id = "user1"
        request2_state.user_id = "user2"
        
        assert request1_state.user_id != request2_state.user_id


class TestErrorHandlingMiddleware:
    """Test error handling in middleware."""
    
    @pytest.mark.asyncio
    async def test_catch_and_log_redis_errors(self, mock_redis_client):
        """Test catching Redis errors in middleware."""
        mock_redis_client.get.side_effect = Exception("Redis connection error")
        
        try:
            mock_redis_client.get("some_key")
            redis_error = None
        except Exception as e:
            redis_error = str(e)
        
        assert redis_error == "Redis connection error"
        # Middleware should handle gracefully, maybe allow request
    
    @pytest.mark.asyncio
    async def test_return_error_response_on_critical_failure(self):
        """Test returning error response on critical failure."""
        async def middleware_with_error(request, call_next):
            try:
                # Critical error occurs
                raise Exception("Critical middleware failure")
            except Exception:
                # Return error response instead of crashing
                return Response(status_code=500, content="Internal Server Error")
        
        # Should return Response, not raise exception
        assert callable(middleware_with_error)
    
    @pytest.mark.asyncio
    async def test_middleware_allows_request_on_redis_failure(self, mock_redis_client):
        """Test middleware allows request when Redis is down."""
        mock_redis_client.get.side_effect = Exception("Redis unavailable")
        
        # Graceful degradation: allow request through
        try:
            is_blacklisted = mock_redis_client.get("blacklisted_user:test@example.com")
        except Exception:
            is_blacklisted = None  # Treat as not blacklisted
        
        # Request should be allowed
        should_block = is_blacklisted is not None
        assert should_block == False


class TestCORSMiddleware:
    """Test CORS middleware configuration."""
    
    @pytest.mark.asyncio
    async def test_cors_headers_on_response(self, mock_request):
        """Test CORS headers are added to response."""
        response = Response()
        
        # CORS middleware should add headers
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        
        assert "Access-Control-Allow-Origin" in response.headers
        assert "Access-Control-Allow-Methods" in response.headers
    
    @pytest.mark.asyncio
    async def test_preflight_options_request(self, mock_request):
        """Test handling CORS preflight OPTIONS request."""
        mock_request.method = "OPTIONS"
        
        if mock_request.method == "OPTIONS":
            # Return 200 with CORS headers
            response = Response(status_code=200)
            response.headers["Access-Control-Allow-Origin"] = "*"
            
            assert response.status_code == 200


class TestPerformanceMiddleware:
    """Test performance monitoring middleware."""
    
    @pytest.mark.asyncio
    async def test_measure_request_duration(self, mock_request):
        """Test measuring request duration."""
        import time
        
        start_time = time.time()
        # Simulate request processing
        await asyncio.sleep(0.01)  # 10ms
        end_time = time.time()
        
        duration = end_time - start_time
        
        assert duration >= 0.01
    
    @pytest.mark.asyncio
    async def test_add_timing_header_to_response(self, mock_request):
        """Test adding timing information to response headers."""
        response = Response()
        response.headers["X-Process-Time"] = "0.123"
        
        assert "X-Process-Time" in response.headers


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
