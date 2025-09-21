# Global Error Handling Strategy

## Overview

This document describes the global error handling strategy implemented across the Dify SSO Gateway to ensure robust operation and improved user experience.

## Problem Statement

Previously, the application would crash or return HTTP error responses when encountering exceptions, leading to:
- Poor user experience with technical error messages
- Application crashes that required manual intervention
- Lack of centralized error logging for debugging

## Solution

A global error handling strategy has been implemented with the following characteristics:

### 1. Centralized Error Handler

Each module now includes a `handle_critical_error()` function that:
- Logs all errors as **CRITICAL** level with full stack traces
- Redirects users to a safe fallback URL instead of showing error pages
- Provides context information about where the error occurred

```python
def handle_critical_error(error: Exception, context: str = "Unknown") -> RedirectResponse:
    """
    Global error handler that logs critical errors and redirects users to DEFAULT_REDIRECT_URL
    instead of crashing the application.
    
    Args:
        error: The exception that occurred
        context: Context information about where the error occurred
        
    Returns:
        RedirectResponse to DEFAULT_REDIRECT_URL
    """
    logger.critical(
        f"Critical error in {context}: {type(error).__name__}: {str(error)}",
        exc_info=True
    )
    return RedirectResponse(url=DEFAULT_REDIRECT_URL, status_code=302)
```

### 2. Configuration

The default redirect URL is configurable via environment variables:

```env
DEFAULT_REDIRECT_URL=https://panel.ai-lab.ir/
```

If not set, it defaults to `https://panel.ai-lab.ir/`.

### 3. Implementation Scope

The error handling has been implemented across all modules:

- **apps/auth/services.py**: Core business logic and database operations
- **apps/auth/routers.py**: API endpoints and request handling
- **apps/auth/backup.py**: Webhook handling and backup operations
- **apps/metrics/routers.py**: Metrics and monitoring endpoints

### 4. Error Scenarios Covered

All `raise HTTPException` statements have been replaced with `handle_critical_error()` calls for:

- Database connection failures
- Authentication token parsing errors
- Missing required data/tables
- External API call failures
- Webhook payload validation errors
- Metrics generation failures

## Benefits

### 1. Improved User Experience
- Users are redirected to a safe page instead of seeing technical error messages
- No more application crashes that leave users stranded

### 2. Better Debugging
- All errors are logged as CRITICAL with full context
- Stack traces are preserved for debugging
- Context information helps identify the source of problems

### 3. Operational Resilience
- Application continues running even when individual requests fail
- Graceful degradation instead of complete failures
- Consistent error handling patterns across all modules

## Monitoring and Alerting

### Log Format
All critical errors are logged in the following format:
```
CRITICAL:module_name:Critical error in context_name: ErrorType: Error message
```

### Recommended Monitoring
Set up alerts for CRITICAL log level messages to be notified of issues immediately.

## Testing

A test script `test_error_handling.py` has been provided to verify:
- Error handlers are properly implemented in all modules
- DEFAULT_REDIRECT_URL is configured consistently
- RedirectResponse objects are returned correctly

Run the test with:
```bash
python test_error_handling.py
```

## Deployment Considerations

### Environment Variables
Ensure `DEFAULT_REDIRECT_URL` is set in your production environment:
```env
DEFAULT_REDIRECT_URL=https://your-safe-fallback-page.com/
```

### Log Monitoring
- Configure log aggregation to capture CRITICAL level messages
- Set up alerts for rapid response to issues
- Ensure logs are retained for sufficient debugging periods

### Fallback Page
The redirect URL should point to a page that:
- Provides a friendly error message to users
- Offers navigation back to the main application
- Optionally includes a way to report the issue

## Migration Notes

This change is backward compatible and does not require database migrations. However:

1. Update your environment configuration to include `DEFAULT_REDIRECT_URL`
2. Update monitoring/alerting to watch for CRITICAL log messages
3. Test the fallback URL to ensure it provides a good user experience

## Future Enhancements

Potential improvements for future versions:
- Different redirect URLs for different error types
- Error reporting integration
- Automatic retry mechanisms for transient failures
- Circuit breaker patterns for external dependencies
