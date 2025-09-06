# Bearer Token Logout System Documentation

## Overview

The Dify SSO Gateway now implements a **Bearer Token-based logout system** that automatically logs users out of Dify when they log out of Casdoor, **without requiring any changes to Dify's source code**.

## How It Works

### 1. Webhook Trigger
When a user logs out of Casdoor, Casdoor sends a webhook to our sidecar:
```bash
POST /webhook/casdoor
Content-Type: application/json

{
  "action": "logout",
  "object": {
    "email": "user@example.com",
    "name": "User Name",
    "sub": "user@example.com"
  }
}
```

### 2. Bearer Token Generation
The sidecar generates a **Dify-compatible Bearer token** using the same format and claims that Dify expects:

```python
def generate_dify_access_token(account_id: str, expire_minutes: int = 60):
    payload = {
        # Core Dify claims
        "user_id": account_id,
        "exp": int(exp_dt.timestamp()),
        "iss": "SELF_HOSTED",           # Dify's standard issuer
        "sub": "Console API Passport",   # Dify's standard subject
        "iat": int(now.timestamp()),
        
        # Additional compatibility claims
        "account_id": account_id,
        "console_token": True,
        "token_type": "access_token",
        "email": account_id,
        # ... more claims
    }
    
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")
```

### 3. Official Dify API Call
The sidecar calls Dify's **official logout endpoint** using the Bearer token, exactly like a browser would:

```python
response = requests.get(
    f"{dify_domain}/console/api/logout",
    headers={
        "Authorization": f"Bearer {bearer_token}",
        "Content-Type": "application/json",
        "Accept": "*/*",
        "User-Agent": "Dify-SSO-Gateway/1.0",
    },
    timeout=5
)
```

This triggers Dify's internal logout logic:
- `AccountService.logout(account=account)` - Clears refresh tokens from Redis
- `flask_login.logout_user()` - Ends the Flask session

### 4. Fallback Methods
If the official API call fails (network issues, etc.), the system has multiple fallbacks:

1. **Redis cleanup**: Manually clear refresh tokens from Redis
2. **Blacklist**: Add user to logout blacklist
3. **Signal files**: Create logout signal files for monitoring

## Key Benefits

✅ **No Dify modifications**: Uses Dify's official API endpoints
✅ **Immediate logout**: Users are logged out instantly when they logout from Casdoor  
✅ **Proper authentication**: Uses Bearer tokens that Dify recognizes
✅ **Fault tolerance**: Multiple fallback methods ensure logout works
✅ **Production ready**: Handles network issues, timeouts, and containerized deployments

## Configuration

### Environment Variables

```bash
# Dify domains
DIFY_DOMAIN=dify.ai-lab.ir                    # External domain
DIFY_INTERNAL_DOMAIN=dify-service:3000        # Internal k8s service (optional)

# JWT secret (should match Dify's SECRET_KEY)
SECRET_KEY=your-dify-secret-key
JWT_SECRET=your-dify-secret-key               # Alternative name

# Database and Redis (for fallbacks)
DB_HOST=localhost
DB_NAME=dify
REDIS_HOST=localhost
```

### Casdoor Webhook Setup

Configure Casdoor to send logout webhooks to:
```
POST https://your-sidecar-domain/webhook/casdoor
```

## Testing

Run the test suites to verify everything works:

```bash
# Test Bearer token generation and logout flow
python test_bearer_logout.py

# Test webhook integration
python test_webhook_logout.py
```

## Deployment Architecture

```
┌─────────────┐    webhook    ┌─────────────┐    Bearer token    ┌─────────────┐
│   Casdoor   │ ────────────→ │   Sidecar   │ ─────────────────→ │    Dify     │
│  (logout)   │               │   Gateway   │   GET /console/    │ (logout API)│
└─────────────┘               └─────────────┘    api/logout      └─────────────┘
                                     │                                   │
                                     ↓                                   ↓
                              ┌─────────────┐                   ┌─────────────┐
                              │    Redis    │                   │  PostgreSQL │
                              │ (fallback)  │                   │ (fallback)  │
                              └─────────────┘                   └─────────────┘
```

## Monitoring and Logs

The system provides detailed logging to help with debugging:

```
[LogoutService] Starting logout process for user: user@example.com
[LogoutService] ✅ Generated bearer token for user user@example.com  
[LogoutService] Attempting official logout: GET https://dify.ai-lab.ir/console/api/logout
[LogoutService] ✅ Official logout succeeded: https://dify.ai-lab.ir/console/api/logout -> 200
[LogoutService] 🎯 PERFECT! User user@example.com officially logged out via Dify API
```

## Troubleshooting

### Token Authentication Issues
- Ensure `SECRET_KEY` matches Dify's secret
- Check that JWT claims match Dify's expectations
- Verify token is not expired

### Network Connectivity
- Set `DIFY_INTERNAL_DOMAIN` for k8s deployments
- Check firewall rules between sidecar and Dify
- Monitor DNS resolution in containerized environments

### Fallback Issues
- Verify Redis connectivity for fallback cleanup
- Check PostgreSQL access for database operations
- Monitor filesystem permissions for signal files

## Security Considerations

- Bearer tokens are short-lived (5 minutes for logout operations)
- Tokens are generated with proper expiration claims
- Fallback methods ensure logout even if primary method fails
- All operations are logged for audit trails

## API Endpoints

The sidecar exposes these endpoints:

- `POST /webhook/casdoor` - Receives Casdoor logout webhooks
- `POST /logout/{user_id}` - Manual logout endpoint for testing
- `GET /health` - Health check endpoint

## Success Criteria

A successful logout is confirmed when:

1. **HTTP 200** response from Dify's `/console/api/logout`
2. **Response JSON** contains `{"result": "success"}` 
3. **User session** is cleared from Dify's Redis
4. **Refresh tokens** are invalidated

The system considers logout successful if any of the fallback methods work, ensuring reliability even in degraded conditions.
