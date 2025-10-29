# Test Suite Documentation

## Overview
Comprehensive test suite for the Dify SSO Gateway project covering all business logic and components with extensive mocking.

## Test Structure

### `conftest.py`
Central configuration file containing:
- **Fixtures**: 20+ reusable pytest fixtures for mocking components
- **Mock Data**: Factory functions for users, accounts, tenants, OAuth responses, webhooks
- **Utilities**: JWT helpers, assertion utilities, environment mocking

### Test Files

#### `test_auth_flow.py` (360+ lines, 30+ tests)
Tests OAuth authentication flow:
- OAuth URL generation with state and PKCE
- Token exchange with retry logic
- JWT token parsing and validation
- Callback endpoint handling
- Login/signup redirects
- Status endpoints (check, logged_in, logged_out)

**Key Test Classes:**
- `TestOAuthURLGeneration`
- `TestTokenExchange`
- `TestJWTTokenParsing`
- `TestCallbackEndpoint`
- `TestLoginEndpoint`
- `TestSignupEndpoint`
- `TestStatusEndpoints`

#### `test_database_operations.py` (250+ lines, 15+ tests)
Tests database interactions:
- Account creation and updates
- Tenant management (creation, lookup, updates)
- Integration records (GitHub, Slack, Notion)
- User info extraction from tokens
- Database schema reflection and compatibility

**Key Test Classes:**
- `TestAccountCreation`
- `TestTenantManagement`
- `TestIntegrationRecords`
- `TestUserInfoExtraction`
- `TestDatabaseSchemaReflection`

#### `test_redis_operations.py` (400+ lines, 40+ tests)
Tests Redis operations:
- Token storage (console tokens, refresh tokens)
- Blacklist management (users, accounts, tokens)
- Token cleanup on logout
- TTL handling (1 hour for access, 30 days for refresh, 24 hours for blacklist)
- Key lookup and pattern matching
- Connection error handling
- Debug operations

**Key Test Classes:**
- `TestTokenStorage`
- `TestBlacklistManagement`
- `TestTokenCleanup`
- `TestTTLHandling`
- `TestRedisKeyLookup`
- `TestRedisConnectionHandling`
- `TestRedisDebugOperations`

#### `test_middleware.py` (350+ lines, 30+ tests)
Tests middleware components:
- Blacklist checking middleware
- Token validation and extraction from Bearer header
- Request blocking for blacklisted entities
- Middleware chain execution order
- Request context and state handling
- Error handling and graceful degradation
- CORS configuration
- Performance monitoring

**Key Test Classes:**
- `TestBlacklistMiddleware`
- `TestTokenValidationMiddleware`
- `TestMiddlewareIntegration`
- `TestRequestContextMiddleware`
- `TestErrorHandlingMiddleware`
- `TestCORSMiddleware`
- `TestPerformanceMiddleware`

#### `test_webhooks_slo.py` (400+ lines, 35+ tests)
Tests webhook and Single Logout (SLO):
- Webhook signature verification
- Payload processing and validation
- Session invalidation on logout
- Token blacklisting (all user tokens)
- Redis cleanup operations
- Complete SLO flow end-to-end
- Debug endpoints
- Error handling and partial failures

**Key Test Classes:**
- `TestWebhookAuthentication`
- `TestWebhookPayloadProcessing`
- `TestSessionInvalidation`
- `TestTokenBlacklisting`
- `TestWebhookEndpoints`
- `TestSingleLogoutFlow`
- `TestWebhookDebugEndpoints`
- `TestWebhookErrorHandling`

#### `test_token_management.py` (500+ lines, 45+ tests)
Tests token lifecycle:
- Access token generation with claims
- Refresh token generation and storage
- Token validation (signature, expiration, issuer, audience)
- Token refresh operations
- Token revocation (individual and bulk)
- JWT parsing (header, payload, claims)
- Complete token lifecycle
- Token rotation on security events
- Utility functions (hashing, random generation)

**Key Test Classes:**
- `TestAccessTokenGeneration`
- `TestRefreshTokenGeneration`
- `TestTokenValidation`
- `TestTokenRefresh`
- `TestTokenRevocation`
- `TestTokenParsing`
- `TestTokenLifecycle`
- `TestTokenUtilities`

#### `test_metrics.py` (450+ lines, 40+ tests)
Tests metrics and monitoring:
- Prometheus metrics collection (Counter, Histogram, Gauge)
- Metrics endpoints (/metrics in Prometheus format)
- Health checks (liveness, readiness, dependency verification)
- Request tracking (method, path, duration, user agent)
- Error monitoring (OAuth, auth failures, database, Redis)
- Metrics labels (endpoint, method, status code)
- Metrics aggregation (average, percentile, rate, success rate)
- Business metrics (logins, signups, logouts, active sessions)

**Key Test Classes:**
- `TestPrometheusMetrics`
- `TestMetricsEndpoints`
- `TestHealthCheckEndpoints`
- `TestRequestTracking`
- `TestErrorMonitoring`
- `TestMetricsLabels`
- `TestMetricsAggregation`
- `TestMetricsMiddleware`
- `TestBusinessMetrics`

#### `test_integration.py` (500+ lines, 25+ tests)
Integration tests for complete flows:
- Complete OAuth flow (login and signup)
- Complete logout flow via webhook
- Error recovery scenarios (expired code, DB/Redis failures, retries)
- Cross-component integration (middleware + endpoints, service + DB/Redis)
- User journeys (new user, returning user, session refresh)
- Concurrent operations (multiple logins, idempotent logouts)
- Security scenarios (token reuse prevention, session fixation, cross-account access)

**Key Test Classes:**
- `TestCompleteOAuthFlow`
- `TestCompleteLogoutFlow`
- `TestErrorRecoveryScenarios`
- `TestCrossComponentIntegration`
- `TestUserJourneys`
- `TestConcurrentOperations`
- `TestSecurityScenarios`

## Running Tests

### Install Dependencies
```bash
# Install pytest and dependencies
pip install pytest pytest-asyncio pytest-cov

# Or using poetry
poetry add --group dev pytest pytest-asyncio pytest-cov
```

### Run All Tests
```bash
# Run all tests
pytest apps/tests/

# Run with verbose output
pytest apps/tests/ -v

# Run with coverage
pytest apps/tests/ --cov=apps --cov-report=html
```

### Run Specific Test Files
```bash
# Run auth flow tests
pytest apps/tests/test_auth_flow.py -v

# Run database tests
pytest apps/tests/test_database_operations.py -v

# Run Redis tests
pytest apps/tests/test_redis_operations.py -v

# Run middleware tests
pytest apps/tests/test_middleware.py -v

# Run webhook tests
pytest apps/tests/test_webhooks_slo.py -v

# Run token tests
pytest apps/tests/test_token_management.py -v

# Run metrics tests
pytest apps/tests/test_metrics.py -v

# Run integration tests
pytest apps/tests/test_integration.py -v
```

### Run Specific Test Classes
```bash
# Run specific test class
pytest apps/tests/test_auth_flow.py::TestOAuthURLGeneration -v

# Run specific test method
pytest apps/tests/test_auth_flow.py::TestOAuthURLGeneration::test_generate_oauth_url_with_state -v
```

### Run Tests with Markers
```bash
# Run only async tests
pytest apps/tests/ -m asyncio -v

# Run specific pattern
pytest apps/tests/ -k "oauth" -v
```

## Test Coverage

### Components Covered
- ✅ OAuth authentication flow (login, signup, callback)
- ✅ Database operations (accounts, tenants, integrations)
- ✅ Redis operations (token storage, blacklisting, TTL)
- ✅ Middleware (blacklist checking, token validation, CORS)
- ✅ Webhooks (Casdoor logout, SLO, session invalidation)
- ✅ Token management (generation, validation, refresh, revocation)
- ✅ Metrics (Prometheus, health checks, monitoring)
- ✅ Integration flows (end-to-end user journeys)

### Test Scenarios Covered
- ✅ Success paths (happy path scenarios)
- ✅ Error paths (invalid data, expired tokens, connection failures)
- ✅ Edge cases (missing fields, malformed data, concurrent operations)
- ✅ Security (token reuse, session fixation, cross-account access)
- ✅ Performance (request duration, rate calculation)
- ✅ Recovery (retry logic, graceful degradation)

## Mock Data

### Available Fixtures
- `mock_environment`: Environment variables
- `mock_redis_client`: Mocked Redis client
- `mock_db_session`: Mocked SQLAlchemy session
- `mock_account`: Sample account object
- `mock_tenant`: Sample tenant object
- `mock_user_info`: Sample user information from JWT
- `mock_oauth_token_response`: Sample OAuth token response
- `mock_webhook_payload`: Sample Casdoor webhook payload
- `mock_request`: Mocked FastAPI request
- `mock_client`: Mocked HTTP client

### Utility Functions
- `create_mock_jwt_token()`: Generate mock JWT
- `create_mock_account()`: Create mock account with custom data
- `assert_valid_url()`: Validate URL format
- `assert_has_query_params()`: Check URL query parameters

## Best Practices

### Writing New Tests
1. **Use fixtures**: Leverage existing fixtures from `conftest.py`
2. **Mock external dependencies**: Mock Redis, database, HTTP calls
3. **Test both success and failure**: Cover happy path and error cases
4. **Use descriptive names**: Test method names should describe what they test
5. **Organize by class**: Group related tests into classes
6. **Add docstrings**: Document what each test verifies

### Example Test Structure
```python
class TestMyFeature:
    """Test my feature description."""
    
    @pytest.mark.asyncio
    async def test_success_scenario(self, mock_redis_client, mock_db_session):
        """Test successful operation."""
        # Arrange
        mock_redis_client.get.return_value = "expected_value"
        
        # Act
        result = perform_operation()
        
        # Assert
        assert result == "expected_value"
    
    @pytest.mark.asyncio
    async def test_error_scenario(self, mock_redis_client):
        """Test error handling."""
        # Arrange
        mock_redis_client.get.side_effect = Exception("Connection failed")
        
        # Act & Assert
        with pytest.raises(Exception):
            perform_operation()
```

## Continuous Integration

### GitHub Actions Example
```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - name: Set up Python
        uses: actions/setup-python@v2
        with:
          python-version: '3.11'
      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          pip install pytest pytest-asyncio pytest-cov
      - name: Run tests
        run: pytest apps/tests/ --cov=apps --cov-report=xml
      - name: Upload coverage
        uses: codecov/codecov-action@v2
```

## Statistics

### Total Test Coverage
- **Total Test Files**: 8
- **Total Lines of Test Code**: ~3,000+
- **Total Test Methods**: 200+
- **Total Test Classes**: 60+

### Test Distribution
- Auth Flow: 30+ tests
- Database: 15+ tests
- Redis: 40+ tests
- Middleware: 30+ tests
- Webhooks/SLO: 35+ tests
- Token Management: 45+ tests
- Metrics: 40+ tests
- Integration: 25+ tests

## Notes

- All tests use mocking to avoid dependencies on external services
- Tests are designed to run quickly (no real network calls)
- Fixtures are reusable across all test files
- Tests follow pytest best practices and conventions
- Async tests use `pytest.mark.asyncio` decorator
- Mock data reflects realistic production scenarios
