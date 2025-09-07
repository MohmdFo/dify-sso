# Check and Login Endpoint Documentation

## Overview

The `/check-and-login` endpoint provides a smart login flow that checks a user's last status in Casdoor and handles cleanup if the user was previously logged out before initiating a new login.

## Endpoint

```
GET /auth/check-and-login?username={username}
```

## Parameters

- `username` (string, required): The email/username to check in Casdoor (URL encoded)

## Flow

1. **Status Check**: The endpoint calls the Casdoor API to check the user's last status:
   ```
   GET https://casdoor-sidecar.ai-lab.ir/api/v1/users/status?username={username}
   ```

2. **Conditional Cleanup**: If the last status was "logout":
   - Returns an HTML page that clears all cookies and localStorage for the Dify domain
   - Shows a loading screen with cleanup progress
   - Automatically redirects to the Casdoor login page after 2 seconds

3. **Normal Login**: If the status is not "logout" (or if status check fails):
   - Directly redirects to the Casdoor login flow

## Usage Examples

### Basic Usage
```
GET /auth/check-and-login?username=user@example.com
```

### URL Encoded Username
```
GET /auth/check-and-login?username=kaviani.masoud29%40gmail.com
```

## Response Types

### Case 1: User's last status was "logout"
- **Response**: HTML page with JavaScript that:
  - Clears all cookies for current domain and Dify domain
  - Clears localStorage and sessionStorage
  - Shows loading animation
  - Redirects to Casdoor login after cleanup

### Case 2: User's last status was "login" or other
- **Response**: HTTP 302 redirect to Casdoor login URL

### Case 3: Status check fails
- **Response**: HTTP 302 redirect to Casdoor login URL (fallback behavior)

## JavaScript Cleanup Actions

When cleanup is needed, the HTML page performs:

1. **Cookie Cleanup**:
   - Clears all cookies for current domain
   - Specifically targets common auth cookies: `console_token`, `session`, `auth`, `user`, `token`
   - Attempts to clear cookies for Dify domain

2. **Storage Cleanup**:
   - Clears `localStorage`
   - Clears `sessionStorage`

3. **User Experience**:
   - Shows a professional loading screen
   - Provides feedback about cleanup progress
   - Automatically redirects after completion

## Environment Variables

The endpoint uses:
- `DIFY_DOMAIN`: Used to determine which domain's cookies to clear

## Error Handling

- If Casdoor API is unreachable: Falls back to normal login flow
- If API returns error: Falls back to normal login flow
- If any exception occurs: Falls back to normal login flow

## Integration

To use this endpoint instead of the regular login:

```html
<!-- Replace regular login links -->
<a href="/auth/login">Login</a>

<!-- With smart login links -->
<a href="/auth/check-and-login?username=user@example.com">Login</a>
```

Or use JavaScript to construct the URL:
```javascript
const username = getUsernameFromForm(); // your logic
const loginUrl = `/auth/check-and-login?username=${encodeURIComponent(username)}`;
window.location.href = loginUrl;
```
