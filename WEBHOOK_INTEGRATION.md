# Casdoor Webhook Integration for Real-time Logout

This document explains how to configure Casdoor webhooks for real-time logout notifications, replacing the polling-based middleware approach.

## Overview

Instead of checking user status on every request, this webhook-based approach allows Casdoor to notify the SSO Gateway immediately when users log out. This provides:

- **Real-time logout**: Immediate token invalidation (no delay)
- **Better performance**: No overhead on regular requests
- **Scalability**: No API rate limiting issues
- **Efficiency**: Event-driven instead of polling

## Webhook Endpoints

### 1. Casdoor Logout Webhook
**Endpoint**: `POST /auth/webhook/logout`  
**Purpose**: Receives official Casdoor webhook notifications

**Payload Format**:
```json
{
  "action": "logout",
  "user": {
    "name": "username",
    "id": "user-id",
    "email": "user@example.com",
    "organization": "your-org"
  },
  "timestamp": 1693622400,
  "application": "your-app",
  "organization": "your-org"
}
```

### 2. Simple Logout Webhook
**Endpoint**: `POST /auth/webhook/logout/simple`  
**Purpose**: Simple endpoint for custom integrations or testing

**Payload Format**:
```json
{
  "user_id": "user-123",
  "user_name": "username",
  "reason": "manual_logout"
}
```

### 3. Force Logout
**Endpoint**: `POST /auth/logout/force`  
**Purpose**: Administrative endpoint to force logout users

### 4. Webhook Status
**Endpoint**: `GET /auth/webhook/status`  
**Purpose**: Check webhook endpoint health and configuration

## Casdoor Configuration

### Step 1: Access Casdoor Admin Panel

1. Login to your Casdoor admin panel
2. Navigate to **Applications** → Your Application
3. Go to the **Webhooks** or **Callbacks** section

### Step 2: Configure Logout Webhook

Add a new webhook with these settings:

**Webhook URL**: 
```
https://your-sso-gateway-domain.com/v1/auth/webhook/logout
```

**Webhook Events**: 
- Select `user.logout` or `logout` event
- Ensure the webhook is enabled

**HTTP Method**: `POST`

**Content-Type**: `application/json`

**Headers** (if authentication required):
```
Authorization: Bearer your-webhook-secret
```

### Step 3: Test Webhook

After configuration, test the webhook:

1. **Manual Test**:
   ```bash
   curl -X POST "https://your-sso-gateway.com/v1/auth/webhook/logout/simple" \
     -H "Content-Type: application/json" \
     -d '{
       "user_id": "test-user",
       "user_name": "testuser",
       "reason": "test_logout"
     }'
   ```

2. **Check Status**:
   ```bash
   curl "https://your-sso-gateway.com/v1/auth/webhook/status"
   ```

## Environment Variables

No additional environment variables are required for webhook functionality. The existing configuration is sufficient:

```bash
# Redis for token storage (already configured)
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=your-redis-password
REDIS_DB=0
```

## Webhook Security

### Option 1: Webhook Secret Verification

If you want to secure webhooks with a shared secret:

```python
# Add to webhooks.py
import hmac
import hashlib

WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "your-webhook-secret")

def verify_webhook_signature(payload: bytes, signature: str) -> bool:
    """Verify webhook signature from Casdoor."""
    expected_signature = hmac.new(
        WEBHOOK_SECRET.encode(),
        payload,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(f"sha256={expected_signature}", signature)

@router.post("/webhook/logout")
async def casdoor_logout_webhook(request: Request):
    # Verify signature
    signature = request.headers.get("X-Webhook-Signature")
    body = await request.body()
    
    if not verify_webhook_signature(body, signature):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    
    # Process webhook...
```

### Option 2: IP Allowlisting

Configure your firewall to only allow webhook requests from Casdoor's IP addresses.

### Option 3: API Key Authentication

Add API key authentication to webhook endpoints:

```python
from fastapi import Header

@router.post("/webhook/logout")
async def casdoor_logout_webhook(
    payload: CasdoorWebhookPayload,
    x_api_key: str = Header(...)
):
    if x_api_key != os.getenv("WEBHOOK_API_KEY"):
        raise HTTPException(status_code=401, detail="Invalid API key")
    # Process webhook...
```

## Testing the Integration

### 1. Setup Test Environment

```bash
# Start your SSO Gateway
uvicorn apps.main:app --host 0.0.0.0 --port 8000

# Check webhook status
curl http://localhost:8000/v1/auth/webhook/status
```

### 2. Test Logout Flow

1. **User logs in** through normal SSO flow
2. **Verify tokens exist**:
   ```bash
   # Check that user has active tokens
   redis-cli get "account_refresh_token:user-123"
   ```

3. **Simulate Casdoor logout**:
   ```bash
   curl -X POST "http://localhost:8000/v1/auth/webhook/logout/simple" \
     -H "Content-Type: application/json" \
     -d '{
       "user_id": "user-123",
       "reason": "test_logout"
     }'
   ```

4. **Verify tokens cleared**:
   ```bash
   # Check that tokens are removed
   redis-cli get "account_refresh_token:user-123"
   # Should return (nil)
   ```

### 3. Test Real Casdoor Integration

1. **Configure webhook in Casdoor** (as described above)
2. **User logs in** through your application
3. **User logs out through Casdoor interface**
4. **Check logs** for webhook notification:
   ```bash
   docker logs your-sso-gateway | grep "LogoutWebhook"
   ```

## Monitoring and Logging

### Webhook Request Logs

```bash
# View webhook processing logs
docker logs your-container | grep "LogoutWebhook"

# Example log output:
[LogoutWebhook] Received webhook: action=logout, user=john.doe
[LogoutWebhook] Successfully processed logout for user user-123 in 5.23ms
```

### Performance Metrics

Each webhook response includes processing time:

```json
{
  "status": "success",
  "message": "User user-123 logged out successfully",
  "processing_time_ms": 5.23,
  "timestamp": 1693622400
}
```

### Health Monitoring

Monitor webhook endpoint health:

```bash
# Check webhook status
curl http://your-sso-gateway/v1/auth/webhook/status

# Expected response:
{
  "status": "active",
  "endpoints": {
    "casdoor_logout": "/auth/webhook/logout",
    "simple_logout": "/auth/webhook/logout/simple"
  }
}
```

## Advantages Over Middleware Approach

| Aspect | Middleware (Polling) | Webhook (Event-driven) |
|--------|---------------------|------------------------|
| **Performance** | Every request overhead | No request overhead |
| **Latency** | Up to 30s delay | Immediate (< 100ms) |
| **Scalability** | Limited by API calls | Unlimited scaling |
| **Resource Usage** | High (continuous polling) | Low (event-driven) |
| **Real-time** | No (cached checks) | Yes (instant notification) |
| **Complexity** | High (middleware logic) | Low (simple webhook) |

## Fallback Strategy

For maximum reliability, you can implement a hybrid approach:

1. **Primary**: Webhook for real-time logout
2. **Fallback**: Periodic token cleanup job
3. **Safety**: Token expiration times

```python
# Optional: Periodic cleanup job
@router.post("/admin/cleanup-expired-tokens")
async def cleanup_expired_tokens():
    """Cleanup expired tokens as a safety measure."""
    # Implementation for periodic cleanup
    pass
```

## Migration from Middleware

If you're migrating from the middleware approach:

1. **Deploy webhook endpoints** (this implementation)
2. **Configure Casdoor webhooks** 
3. **Test webhook functionality**
4. **Remove middleware** from main.py (already done in this implementation)
5. **Monitor for any issues**

The webhook approach is now ready and configured in your application!
