# Smart Login with Casdoor Status Check

## Overview

The login flow now includes automatic status checking and cleanup when users return from Casdoor authentication. The system checks if the user's last status in Casdoor was "logout" and performs cleanup before completing the login.

## How It Works

The smart cleanup logic is integrated into the existing `/auth/callback` endpoint that handles Casdoor OAuth callbacks.

## Flow

1. **Normal Login**: User clicks login and goes through normal Casdoor OAuth flow
2. **Callback Processing**: When Casdoor redirects back to `/auth/callback`:
   - The system extracts user information from the JWT token
   - Calls Casdoor API to check the user's last status: 
     ```
     GET https://casdoor-sidecar.ai-lab.ir/api/v1/users/status?username={email}
     ```
3. **Conditional Cleanup**: If the last status was "logout":
   - Returns an HTML page that clears all cookies and localStorage for the Dify domain
   - Shows a loading screen with cleanup progress
   - Automatically redirects to Dify with proper authentication tokens after 2 seconds
4. **Normal Flow**: If the status is not "logout" (or if status check fails):
   - Proceeds directly with normal token processing and Dify redirect

## User Experience

### Case 1: User's last status was "logout"
- After successful Casdoor authentication, user sees a cleanup page
- Page shows: "Preparing your login... Cleaning up previous session data for {email}"
- Loading animation indicates progress
- Automatic redirect to Dify with fresh session after cleanup

### Case 2: User's last status was "login" or other  
- Normal, immediate redirect to Dify after Casdoor authentication
- No cleanup page shown

### Case 3: Status check fails
- Falls back to normal login flow (no cleanup page)
- Ensures the login process always works even if Casdoor status API is unavailable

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
   - Shows professional loading screen with user's email
   - Provides feedback about cleanup progress
   - Automatically redirects to Dify with proper tokens after completion

## Implementation Details

The status check logic is built into the existing OAuth callback flow:

- **User Identification**: Uses `email`, `name`, or `preferred_username` from JWT token
- **Status API**: Calls Casdoor's status API with the extracted username
- **Error Handling**: Falls back to normal flow if status check fails
- **Token Integration**: Cleanup page redirects with proper authentication tokens

## Environment Variables

- `DIFY_DOMAIN`: Used to determine which domain's cookies to clear and where to redirect

## No Code Changes Required for Frontend

The smart cleanup works automatically with existing login flows:
- Users still click regular login buttons
- No changes needed to existing login links or forms
- Cleanup happens transparently when needed

## Benefits

1. **Automatic**: No manual intervention required
2. **Transparent**: Works with existing login flows
3. **Robust**: Falls back gracefully if status check fails
4. **User-Friendly**: Clear feedback during cleanup process
5. **Reliable**: Ensures clean browser state for users who previously logged out
