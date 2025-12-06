"""
Pytest configuration and shared fixtures for Dify SSO Gateway tests.

This module provides reusable fixtures, mock data, and test utilities
for comprehensive test coverage across all modules.
"""

import os
import sys
import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, MagicMock, patch, AsyncMock
from typing import Dict, Any
import jwt

# Add project root to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))


# ============================================================================
# Mock Data
# ============================================================================

@pytest.fixture
def mock_env_vars():
    """Mock environment variables for testing."""
    return {
        'CASDOOR_ENDPOINT': 'https://casdoor.example.com',
        'CASDOOR_CLIENT_ID': 'test_client_id',
        'CASDOOR_CLIENT_SECRET': 'test_client_secret',
        'CASDOOR_ORG_NAME': 'test_org',
        'CASDOOR_APP_NAME': 'test_app',
        'CASDOOR_CERT': '''-----BEGIN CERTIFICATE-----
MIIDXTCCAkWgAwIBAgIJAKL0UG+mRKKzMA0GCSqGSIb3DQEBCwUAMEUxCzAJBgNV
BAYTAkFVMRMwEQYDVQQIDApTb21lLVN0YXRlMSEwHwYDVQQKDBhJbnRlcm5ldCBX
aWRnaXRzIFB0eSBMdGQwHhcNMjMwMTAxMDAwMDAwWhcNMjQwMTAxMDAwMDAwWjBF
MQswCQYDVQQGEwJBVTETMBEGA1UECAwKU29tZS1TdGF0ZTEhMB8GA1UECgwYSW50
ZXJuZXQgV2lkZ2l0cyBQdHkgTHRkMIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIB
CgKCAQEA0Z3VS5JJcds3xfn/fvHnAcVP2ynNwmZGhlMKxqVYg9GQBS0XQPZMHVWX
-----END CERTIFICATE-----''',
        'DATABASE_URL': 'postgresql://test:test@localhost:5432/test_db',
        'REDIS_HOST': 'localhost',
        'REDIS_PORT': '6379',
        'REDIS_PASSWORD': 'test_password',
        'REDIS_DB': '0',
        'DIFY_DOMAIN': 'dify.example.com',
        'SECRET_KEY': 'test_secret_key_for_jwt_signing_12345',
        'DEFAULT_REDIRECT_URL': 'https://panel.example.com/',
    }


@pytest.fixture
def mock_user_info():
    """Mock user information from Casdoor JWT."""
    return {
        'sub': 'user-12345',
        'email': 'test.user@example.com',
        'name': 'Test User',
        'preferred_username': 'testuser',
        'aud': 'test_client_id',
        'iss': 'https://casdoor.example.com',
        'exp': int((datetime.utcnow() + timedelta(hours=1)).timestamp()),
        'iat': int(datetime.utcnow().timestamp()),
    }


@pytest.fixture
def mock_oauth_token_response():
    """Mock OAuth token response from Casdoor."""
    return {
        'access_token': 'mock_access_token_12345',
        'token_type': 'Bearer',
        'refresh_token': 'mock_refresh_token_67890',
        'expires_in': 3600,
        'id_token': 'mock_id_token_jwt',
        'scope': 'openid profile email'
    }


@pytest.fixture
def mock_account_data():
    """Mock account data from database."""
    return {
        'id': 'account-uuid-12345',
        'email': 'test.user@example.com',
        'name': 'Test User',
        'status': 'active',
        'created_at': datetime.utcnow(),
        'updated_at': datetime.utcnow(),
        'initialized_at': datetime.utcnow(),
        'last_login_at': datetime.utcnow(),
        'last_active_at': datetime.utcnow(),
        'interface_language': 'en-US',
        'interface_theme': 'light',
        'timezone': 'UTC',
        'is_anonymous': False,
    }


@pytest.fixture
def mock_tenant_data():
    """Mock tenant data from database."""
    return {
        'id': 'tenant-uuid-12345',
        'name': "Test User's Workspace",
        'created_at': datetime.utcnow(),
        'updated_at': datetime.utcnow(),
    }


@pytest.fixture
def mock_webhook_payload():
    """Mock webhook payload from Casdoor."""
    return {
        'action': 'user.logout',
        'user': {
            'id': 'test-user-id',
            'email': 'test.user@example.com',
            'name': 'test-user'
        },
        'timestamp': '2024-01-01T12:00:00Z'
    }

@pytest.fixture
def console_token():
    """Mock console token for testing."""
    return "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJ0ZXN0LXVzZXIiLCJlbWFpbCI6InRlc3RAZXhhbXBsZS5jb20iLCJleHAiOjk5OTk5OTk5OTl9.test"

@pytest.fixture
def mock_template_data():
    """Mock template data for testing."""
    return {
        'app': {
            'name': 'Test Template',
            'description': 'A test template',
            'mode': 'workflow',
            'icon_type': 'emoji',
            'icon': '🧪',
            'icon_background': '#F0F0F0',
            'enable_site': True,
            'enable_api': True
        },
        'workflow': {
            'graph': {
                'nodes': [
                    {
                        'id': 'start',
                        'type': 'start',
                        'data': {
                            'title': 'Start',
                            'variables': [
                                {
                                    'name': 'query',
                                    'type': 'text-input',
                                    'label': 'Test Query',
                                    'required': True
                                }
                            ]
                        },
                        'position': {'x': 100, 'y': 100}
                    },
                    {
                        'id': 'end',
                        'type': 'end',
                        'data': {
                            'title': 'End',
                            'outputs': [
                                {
                                    'name': 'result',
                                    'type': 'text',
                                    'value': '{{#start.query#}}'
                                }
                            ]
                        },
                        'position': {'x': 300, 'y': 100}
                    }
                ],
                'edges': [
                    {
                        'id': 'start-to-end',
                        'source': 'start',
                        'target': 'end',
                        'type': 'custom'
                    }
                ],
                'viewport': {'x': 0, 'y': 0, 'zoom': 1}
            },
            'features': {
                'opening_statement': 'Welcome to the test template!',
                'suggested_questions': ['What is this?', 'How does it work?'],
                'speech_to_text': {'enabled': False},
                'text_to_speech': {'enabled': False},
                'citation': {'enabled': False},
                'moderation': {'enabled': False}
            },
            'environment_variables': [],
            'conversation_variables': []
        }
    }


# ============================================================================
# Mock Services
# ============================================================================

@pytest.fixture
def mock_redis_client():
    """Mock Redis client."""
    mock_redis = MagicMock()
    mock_redis.get.return_value = None
    mock_redis.set.return_value = True
    mock_redis.setex.return_value = True
    mock_redis.delete.return_value = 1
    mock_redis.keys.return_value = []
    mock_redis.ping.return_value = True
    return mock_redis


@pytest.fixture
def mock_db_session():
    """Mock database session."""
    mock_session = MagicMock()
    mock_session.query.return_value = mock_session
    mock_session.filter_by.return_value = mock_session
    mock_session.filter.return_value = mock_session
    mock_session.first.return_value = None
    mock_session.all.return_value = []
    mock_session.commit.return_value = None
    mock_session.rollback.return_value = None
    mock_session.close.return_value = None
    return mock_session


@pytest.fixture
def mock_account():
    """Mock account object."""
    account = MagicMock()
    account.id = 'account-12345'  # Changed from 'account-uuid-12345' for consistency
    account.email = 'test.user@example.com'
    account.name = 'Test User'
    account.status = 'active'
    account.created_at = datetime.utcnow()
    account.updated_at = datetime.utcnow()
    account.is_anonymous = False
    account.__table__ = MagicMock()
    account.__table__.columns = [
        MagicMock(name='id'),
        MagicMock(name='email'),
        MagicMock(name='name'),
        MagicMock(name='status'),
        MagicMock(name='is_anonymous'),
        MagicMock(name='last_login_at'),
        MagicMock(name='last_active_at'),
        MagicMock(name='current_tenant_id'),
    ]
    return account


@pytest.fixture
def mock_tenant():
    """Mock tenant object."""
    tenant = MagicMock()
    tenant.id = 'tenant-uuid-12345'
    tenant.name = "Test User's Workspace"
    tenant.created_at = datetime.utcnow()
    tenant.updated_at = datetime.utcnow()
    return tenant


# ============================================================================
# HTTP Mocks
# ============================================================================

@pytest.fixture
def mock_requests_response():
    """Mock requests Response object."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {}
    mock_response.text = '{}'
    mock_response.headers = {'Content-Type': 'application/json'}
    return mock_response


@pytest.fixture
def mock_fastapi_request():
    """Mock FastAPI Request object."""
    mock_request = MagicMock()
    mock_request.query_params = {}
    mock_request.headers = {}
    mock_request.cookies = {}
    mock_request.client = MagicMock()
    mock_request.client.host = '127.0.0.1'
    mock_request.url_for.return_value = 'http://localhost:8000/v1/auth/callback'
    mock_request.url = MagicMock()
    mock_request.url.path = '/test'
    mock_request.method = 'GET'
    mock_request.state = MagicMock()
    return mock_request


@pytest.fixture
def mock_request(mock_fastapi_request):
    """Alias for mock_fastapi_request for convenience."""
    return mock_fastapi_request


@pytest.fixture
def mock_client():
    """Mock HTTP client (httpx.AsyncClient)."""
    mock_http_client = MagicMock()
    mock_http_client.get = AsyncMock()
    mock_http_client.post = AsyncMock()
    mock_http_client.put = AsyncMock()
    mock_http_client.delete = AsyncMock()
    return mock_http_client


# ============================================================================
# JWT Utilities
# ============================================================================

@pytest.fixture
def create_mock_jwt():
    """Factory fixture to create mock JWT tokens."""
    def _create_jwt(payload: Dict[str, Any], secret: str = 'test_secret') -> str:
        """Create a mock JWT token."""
        return jwt.encode(payload, secret, algorithm='HS256')
    return _create_jwt


@pytest.fixture
def decode_mock_jwt():
    """Factory fixture to decode mock JWT tokens."""
    def _decode_jwt(token: str, secret: str = 'test_secret') -> Dict[str, Any]:
        """Decode a mock JWT token."""
        return jwt.decode(token, secret, algorithms=['HS256'])
    return _decode_jwt


# ============================================================================
# Test Utilities
# ============================================================================

@pytest.fixture
def assert_redirect():
    """Utility to assert redirect responses."""
    def _assert_redirect(response, expected_url: str = None, status_code: int = 302):
        """Assert that response is a redirect."""
        assert response.status_code == status_code
        if expected_url:
            assert expected_url in response.headers.get('location', '')
    return _assert_redirect


@pytest.fixture
def assert_json_response():
    """Utility to assert JSON responses."""
    def _assert_json(response, status_code: int = 200, contains: Dict[str, Any] = None):
        """Assert JSON response structure and content."""
        assert response.status_code == status_code
        if contains:
            response_data = response.json()
            for key, value in contains.items():
                assert key in response_data
                if value is not None:
                    assert response_data[key] == value
    return _assert_json


@pytest.fixture
def mock_environment(mock_env_vars):
    """Context manager to mock environment variables."""
    with patch.dict(os.environ, mock_env_vars, clear=False):
        yield mock_env_vars  # Return the env vars dict


# ============================================================================
# Integration Test Helpers
# ============================================================================

@pytest.fixture
def full_oauth_flow_mocks(
    mock_redis_client,
    mock_db_session,
    mock_account,
    mock_tenant,
    mock_oauth_token_response,
    mock_user_info
):
    """Complete set of mocks for full OAuth flow testing."""
    return {
        'redis': mock_redis_client,
        'db_session': mock_db_session,
        'account': mock_account,
        'tenant': mock_tenant,
        'oauth_response': mock_oauth_token_response,
        'user_info': mock_user_info,
    }


# ============================================================================
# Cleanup
# ============================================================================

@pytest.fixture(autouse=True)
def cleanup_after_test():
    """Cleanup after each test."""
    yield
    # Reset any global state if needed
    pass
