# Casdoor Webhook Configuration

This document explains how to configure Casdoor webhooks to work with the Dify SSO Gateway logout functionality.

## Overview

The webhook feature allows Casdoor to notify the Dify SSO Gateway when a user logs out from Casdoor, so that the gateway can also log out the user from Dify to maintain session synchronization.

## Webhook Endpoints

### Main Webhook Endpoint
- **URL**: `https://your-gateway-domain.com/v1/auth/webhook`
- **Method**: `POST`
- **Content-Type**: `application/json`

### Test Endpoints
- **Health Check**: `GET /v1/auth/webhook/test`
- **Manual Test**: `POST /v1/auth/webhook/test-logout`

## Casdoor Configuration

### Step 1: Access Casdoor Admin Panel
1. Log into your Casdoor admin panel
2. Navigate to the organization settings (e.g., `organization_sharif`)

### Step 2: Create Webhook
1. Go to the Webhooks section
2. Click "Add" or "Create New Webhook"

### Step 3: Configure Webhook Settings

#### Basic Settings
- **Organization**: `organization_sharif` (or your organization name)
- **Name**: `Dify SSO Gateway Logout Webhook`
- **Address**: `https://your-sso-gateway-domain.com/v1/auth/webhook`
- **Method**: `POST`
- **Content Type**: `application/json`

#### Headers (Optional)
If you need authentication headers, add them here:
- Name: `Authorization`
- Value: `Bearer your-webhook-secret-token` (if needed)

#### Events
Select the events you want to trigger the webhook:
- ✅ **logout** - This is the main event we handle

#### Extended User Fields
Enable these fields to be sent in the webhook payload:
- ✅ **Name**
- ✅ **Email**
- ✅ **DisplayName**
- ✅ **FirstName**
- ✅ **LastName**

#### Additional Settings
- **Is Active**: ✅ Enabled
- **Is One Organization Only**: ✅ (if you want to limit to one organization)

### Step 4: Save and Test
1. Save the webhook configuration
2. Test using the test endpoint: `GET /v1/auth/webhook/test`

## Expected Webhook Payload

When a user logs out, Casdoor will send a POST request with this payload structure:

```json
{
  "id": 9078,
  "owner": "built-in",
  "name": "68f55b28-7380-46b1-9bde-64fe1576e3b3",
  "createdTime": "2022-01-01T01:03:42+08:00",
  "organization": "organization_sharif",
  "clientIp": "159.89.126.192",
  "user": "admin",
  "method": "POST",
  "requestUri": "/api/logout",
  "action": "logout",
  "isTriggered": false,
  "object": "{...}",
  "extendedUser": {
    "name": "admin",
    "email": "admin@example.com",
    "displayName": "Admin",
    "firstName": "John",
    "lastName": "Doe"
  }
}
```

## How It Works

### Logout Flow
1. User clicks logout in Casdoor
2. Casdoor processes the logout
3. Casdoor sends webhook to SSO Gateway
4. SSO Gateway receives webhook with user info
5. SSO Gateway looks up user's Dify tokens in Redis
6. SSO Gateway calls Dify's logout API: `GET https://dify.ai-lab.ir/console/api/logout`
7. SSO Gateway cleans up tokens from Redis
8. User is logged out from both Casdoor and Dify

### Error Handling
- If user tokens are not found in Redis, a warning is logged but webhook returns success
- If Dify logout API fails, the error is logged and webhook returns error status
- All webhook requests and responses are logged for debugging

## Testing the Webhook

### 1. Health Check
```bash
curl -X GET "https://your-sso-gateway-domain.com/v1/auth/webhook/test"
```

Expected response:
```json
{
  "status": "healthy",
  "message": "Webhook endpoint is working",
  "dify_domain": "dify.ai-lab.ir",
  "redis_connected": true
}
```

### 2. Manual Logout Test
```bash
curl -X POST "https://your-sso-gateway-domain.com/v1/auth/webhook/test-logout" \
  -H "Content-Type: application/json" \
  -d '{
    "user": "test@example.com",
    "account_id": "some-account-id"
  }'
```

### 3. Full Webhook Test
You can test the full webhook by sending a mock Casdoor payload:

```bash
curl -X POST "https://your-sso-gateway-domain.com/v1/auth/webhook" \
  -H "Content-Type: application/json" \
  -d '{
    "id": 1234,
    "owner": "built-in",
    "name": "test-logout",
    "createdTime": "2025-09-07T10:00:00Z",
    "organization": "organization_sharif",
    "clientIp": "192.168.1.1",
    "user": "testuser",
    "method": "POST",
    "requestUri": "/api/logout",
    "action": "logout",
    "isTriggered": false,
    "object": "{}",
    "extendedUser": {
      "name": "testuser",
      "email": "test@example.com",
      "displayName": "Test User"
    }
  }'
```

## Troubleshooting

### Common Issues

#### 1. Webhook not receiving requests
- Check Casdoor webhook configuration
- Verify webhook URL is accessible from Casdoor
- Check firewall/security group settings

#### 2. User not found errors
- Verify user email in webhook payload matches database
- Check Redis connection and token storage
- Review logs for token lookup errors

#### 3. Dify logout API failures
- Verify DIFY_DOMAIN environment variable
- Check network connectivity to Dify instance
- Verify access token generation

### Logs
All webhook activities are logged with INFO level. Check your application logs for:
- `Received Casdoor webhook`
- `Successfully processed logout for user`
- `Failed to logout user from Dify`

### Environment Variables
Make sure these environment variables are set:
```bash
DIFY_DOMAIN=dify.ai-lab.ir
SECRET_KEY=your-secret-key-here
REDIS_HOST=your-redis-host
REDIS_PORT=6379
# ... other required variables
```

## Security Considerations

1. **HTTPS Only**: Always use HTTPS for webhook endpoints
2. **Authentication**: Consider adding webhook signature verification
3. **Rate Limiting**: Implement rate limiting for webhook endpoints
4. **Input Validation**: All webhook payloads are validated against expected schema
5. **Token Cleanup**: Tokens are properly cleaned up after logout

## API Documentation

Once your application is running, you can view the complete API documentation at:
- Swagger UI: `https://your-sso-gateway-domain.com/docs`
- ReDoc: `https://your-sso-gateway-domain.com/redoc`

The webhook endpoints will be listed under the "Webhooks" tag.
