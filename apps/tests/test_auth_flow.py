"""
Comprehensive tests for authentication flow in Dify SSO Gateway.

Tests cover:
- OAuth URL generation (login/signup)
- Authorization code exchange
- Callback handling
- Token validation
- User creation and updates
- Session management
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from fastapi.responses import RedirectResponse
from datetime import datetime, timedelta


class TestOAuthURLGeneration:
    """Test OAuth URL generation for login and signup."""
    
    def test_login_url_generation(self, mock_environment):
        """Test Casdoor login URL is correctly generated."""
        from apps.auth.services import get_casdoor_login_url
        
        redirect_uri = "http://localhost:8000/v1/auth/callback"
        url = get_casdoor_login_url(redirect_uri)
        
        assert "https://casdoor.example.com" in url
        assert "client_id=test_client_id" in url
        assert "redirect_uri=" in url
        assert "response_type=code" in url
        assert "scope=openid+profile+email" in url or "scope=openid%20profile%20email" in url
        assert "state=state" in url
    
    def test_signup_url_generation(self, mock_environment):
        """Test Casdoor signup URL is correctly generated."""
        from apps.auth.services import get_casdoor_signup_url
        
        redirect_uri = "http://localhost:8000/v1/auth/callback"
        url = get_casdoor_signup_url(redirect_uri)
        
        assert "https://casdoor.example.com" in url
        assert "/signup/" in url
        assert "client_id=test_client_id" in url
        assert "redirect_uri=" in url
    
    def test_custom_state_parameter(self, mock_environment):
        """Test custom state parameter in OAuth URLs."""
        from apps.auth.services import get_casdoor_login_url
        
        redirect_uri = "http://localhost:8000/v1/auth/callback"
        custom_state = "custom_state_12345"
        url = get_casdoor_login_url(redirect_uri, state=custom_state)
        
        assert f"state={custom_state}" in url


class TestTokenExchange:
    """Test OAuth token exchange with Casdoor."""
    
    @patch('apps.auth.services.requests.post')
    def test_successful_token_exchange(self, mock_post, mock_environment, mock_oauth_token_response):
        """Test successful token exchange with valid authorization code."""
        from apps.auth.services import get_oauth_token
        
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = mock_oauth_token_response
        mock_post.return_value = mock_response
        
        result = get_oauth_token("test_auth_code")
        
        assert result == mock_oauth_token_response
        assert 'id_token' in result
        assert 'access_token' in result
        mock_post.assert_called_once()
    
    @patch('apps.auth.services.requests.post')
    def test_expired_authorization_code(self, mock_post, mock_environment):
        """Test token exchange with expired authorization code."""
        from apps.auth.services import get_oauth_token
        
        mock_response = Mock()
        mock_response.status_code = 400
        mock_response.json.return_value = {
            'error': 'invalid_grant',
            'error_description': 'authorization code has expired'
        }
        mock_response.text = '{"error": "invalid_grant"}'
        mock_post.return_value = mock_response
        
        result = get_oauth_token("expired_code")
        
        # Should return RedirectResponse due to non-retryable error
        assert isinstance(result, RedirectResponse)
    
    @patch('apps.auth.services.requests.post')
    def test_already_used_authorization_code(self, mock_post, mock_environment):
        """Test token exchange with already used authorization code."""
        from apps.auth.services import get_oauth_token
        
        mock_response = Mock()
        mock_response.status_code = 400
        mock_response.json.return_value = {
            'error': 'invalid_grant',
            'error_description': 'authorization code has been used'
        }
        mock_response.text = '{"error": "invalid_grant"}'
        mock_post.return_value = mock_response
        
        result = get_oauth_token("used_code")
        
        # Service will retry on 400/invalid_grant (this was our bug fix)
        # After retries fail, should return RedirectResponse
        assert isinstance(result, RedirectResponse)
        assert mock_post.call_count >= 1  # May retry
    
    @patch('apps.auth.services.requests.post')
    @patch('apps.auth.services.time.sleep')
    def test_retry_on_server_error(self, mock_sleep, mock_post, mock_environment):
        """Test retry logic on server errors (5xx)."""
        from apps.auth.services import get_oauth_token
        
        # First two attempts fail with 500, third succeeds
        mock_response_error = Mock()
        mock_response_error.status_code = 500
        mock_response_error.text = '{"error": "internal_server_error"}'
        
        mock_response_success = Mock()
        mock_response_success.status_code = 200
        mock_response_success.json.return_value = {'id_token': 'test_token'}
        
        mock_post.side_effect = [mock_response_error, mock_response_error, mock_response_success]
        
        result = get_oauth_token("test_code")
        
        assert result == {'id_token': 'test_token'}
        assert mock_post.call_count == 3
        assert mock_sleep.call_count == 2  # Slept between retries


class TestJWTTokenParsing:
    """Test JWT token parsing and validation."""
    
    @patch('apps.auth.services.jwt.decode')
    @patch('apps.auth.services.x509.load_pem_x509_certificate')
    def test_valid_jwt_parsing(self, mock_cert_load, mock_jwt_decode, mock_environment, mock_user_info):
        """Test successful JWT token parsing with valid certificate."""
        from apps.auth.services import parse_jwt_token
        
        # Mock certificate and public key
        mock_cert = Mock()
        mock_public_key = Mock()
        mock_cert.public_key.return_value = mock_public_key
        mock_cert_load.return_value = mock_cert
        
        # Mock JWT decode to return user info
        mock_jwt_decode.return_value = mock_user_info
        
        result = parse_jwt_token("mock_jwt_token")
        
        assert result == mock_user_info
        assert result['email'] == 'test.user@example.com'
        assert result['sub'] == 'user-12345'
    
    @patch('apps.auth.services.jwt.decode')
    @patch('apps.auth.services.x509.load_pem_x509_certificate')
    def test_audience_mismatch_handling(self, mock_cert_load, mock_jwt_decode, mock_environment, mock_user_info):
        """Test JWT parsing with audience mismatch falls back gracefully."""
        from apps.auth.services import parse_jwt_token
        import jwt as pyjwt
        
        mock_cert = Mock()
        mock_public_key = Mock()
        mock_cert.public_key.return_value = mock_public_key
        mock_cert_load.return_value = mock_cert
        
        # First call with verify_aud=False succeeds, second fails with audience error
        mock_jwt_decode.side_effect = [
            {**mock_user_info, 'aud': 'different_audience'},  # Without verification
            pyjwt.InvalidAudienceError('Audience mismatch')  # With verification
        ]
        
        result = parse_jwt_token("mock_jwt_token")
        
        # Should fallback to decoded payload without audience verification
        assert result is not None
        assert 'email' in result
    
    @patch('apps.auth.services.x509.load_pem_x509_certificate')
    def test_certificate_loading_error(self, mock_cert_load, mock_environment):
        """Test handling of certificate loading errors."""
        from apps.auth.services import parse_jwt_token
        
        mock_cert_load.side_effect = Exception("Certificate load failed")
        
        result = parse_jwt_token("mock_jwt_token")
        
        # Should return RedirectResponse due to critical error
        assert isinstance(result, RedirectResponse)


class TestCallbackEndpoint:
    """Test /auth/callback endpoint."""
    
    def test_callback_missing_code(self, mock_fastapi_request):
        """Test callback endpoint with missing authorization code."""
        from apps.auth.routers import callback
        
        mock_fastapi_request.query_params = {}
        
        response = callback(mock_fastapi_request)
        
        assert isinstance(response, RedirectResponse)
        # Should redirect to error page
    
    @patch('apps.auth.routers.get_oauth_token')
    @patch('apps.auth.routers.parse_jwt_token')
    @patch('apps.auth.routers.process_dify_login')
    def test_callback_success_flow(
        self, mock_process_login, mock_parse_jwt, mock_get_token,
        mock_fastapi_request, mock_oauth_token_response, mock_user_info
    ):
        """Test successful callback flow."""
        from apps.auth.routers import callback
        
        mock_fastapi_request.query_params = {'code': 'test_auth_code'}
        mock_get_token.return_value = mock_oauth_token_response
        mock_parse_jwt.return_value = mock_user_info
        mock_process_login.return_value = RedirectResponse(
            url="https://dify.example.com?access_token=test&refresh_token=test",
            status_code=302
        )
        
        response = callback(mock_fastapi_request)
        
        assert isinstance(response, RedirectResponse)
        assert response.status_code == 302
        mock_get_token.assert_called_once_with('test_auth_code')
        mock_parse_jwt.assert_called_once()
        mock_process_login.assert_called_once()
    
    @patch('apps.auth.routers.get_oauth_token')
    @patch('apps.auth.routers.handle_critical_error')
    def test_callback_handles_service_error(self, mock_handle_error, mock_get_token, mock_fastapi_request):
        """Test callback handles errors from service functions."""
        from apps.auth.routers import callback
        
        mock_fastapi_request.query_params = {'code': 'test_code'}
        # get_oauth_token returns a dict without id_token to trigger error handling
        mock_get_token.return_value = {'access_token': 'test'}  # Missing id_token
        
        # Mock the error handler to return a redirect
        from fastapi.responses import RedirectResponse
        mock_handle_error.return_value = RedirectResponse(url="https://panel.example.com/", status_code=302)
        
        response = callback(mock_fastapi_request)
        
        # Should call error handler and return redirect
        assert isinstance(response, RedirectResponse)
        assert response.status_code == 302
        mock_handle_error.assert_called_once()


class TestLoginEndpoint:
    """Test /auth/login endpoint."""
    
    def test_login_redirects_to_casdoor(self, mock_fastapi_request, mock_environment):
        """Test login endpoint redirects to Casdoor."""
        from apps.auth.routers import login
        
        response = login(mock_fastapi_request)
        
        assert isinstance(response, RedirectResponse)
        assert response.status_code == 302
        assert "casdoor.example.com" in response.headers['location']
        assert "client_id=test_client_id" in response.headers['location']


class TestSignupEndpoint:
    """Test /auth/signup endpoint."""
    
    def test_signup_redirects_to_casdoor(self, mock_fastapi_request, mock_environment):
        """Test signup endpoint redirects to Casdoor signup."""
        from apps.auth.routers import signup
        
        response = signup(mock_fastapi_request)
        
        assert isinstance(response, RedirectResponse)
        assert response.status_code == 302
        assert "casdoor.example.com" in response.headers['location']
        assert "/signup/" in response.headers['location']


class TestStatusEndpoints:
    """Test authentication status endpoints."""
    
    def test_public_status_no_auth(self, mock_fastapi_request):
        """Test public status endpoint without authentication."""
        from apps.auth.routers import auth_status_public
        
        result = auth_status_public(mock_fastapi_request)
        
        assert result['endpoint'] == 'public_status'
        assert result['has_cookie_token'] == False
        assert result['has_auth_header'] == False
    
    def test_public_status_with_token(self, mock_fastapi_request):
        """Test public status endpoint with authentication token."""
        from apps.auth.routers import auth_status_public
        
        mock_fastapi_request.cookies = {'console_token': 'test_token_12345'}
        
        result = auth_status_public(mock_fastapi_request)
        
        assert result['has_cookie_token'] == True
        assert 'cookie_token_prefix' in result
    
    def test_protected_status_authenticated(self, mock_fastapi_request):
        """Test protected status endpoint with authenticated user."""
        from apps.auth.routers import auth_status_protected
        
        mock_fastapi_request.state = Mock()
        mock_fastapi_request.state.user_id = 'user-12345'
        mock_fastapi_request.state.token = 'test_token'
        
        result = auth_status_protected(mock_fastapi_request)
        
        assert result['authenticated'] == True
        assert result['user_id'] == 'user-12345'
        assert result['middleware_processed'] == True


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
