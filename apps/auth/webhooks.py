"""
Webhook-based logout handler for Casdoor integration.

This module provides webhook endpoints that Casdoor can call to notify
when users log out, providing real-time session invalidation.
"""

import json
import logging
import os
import time
from typing import Optional, Tuple

from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request, Header
from fastapi.responses import Response

from .services import clear_user_tokens

load_dotenv()

router = APIRouter()

# Webhook security configuration
WEBHOOK_API_KEY = os.getenv("WEBHOOK_API_KEY", "")

def extract_user_id(payload: dict) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract user ID and name from Casdoor webhook payload.
    
    Priority order:
    1. payload["user"] - Primary user identifier (username)
    2. payload["extendedUser"]["name"] - From extended user fields
    3. payload["extendedUser"]["email"] - Email as fallback
    4. payload["object"] parsed for user info - Last resort
    
    :param payload: Webhook payload from Casdoor
    :return: Tuple of (user_id, user_name)
    """
    user_id = None
    user_name = None
    user_email = None
    
    # Enhanced logging for debugging
    logging.info(f"[ExtractUser] === USER EXTRACTION DEBUG ===")
    logging.info(f"[ExtractUser] Payload keys: {list(payload.keys())}")
    
    # Priority 1: Check 'user' field first (most reliable for Casdoor)
    user_field = payload.get('user')
    logging.info(f"[ExtractUser] Step 1 - user field: '{user_field}' (type: {type(user_field)})")
    
    if user_field and isinstance(user_field, str) and user_field.strip():
        user_id = user_field.strip()
        user_name = user_field.strip()
        logging.info(f"[ExtractUser] ✅ SUCCESS via 'user' field: '{user_id}'")
        return user_id, user_name
    else:
        logging.warning(f"[ExtractUser] 'user' field is empty, None, or invalid: '{user_field}'")
    
    # Priority 2: Check extendedUser (if available)
    extended_user = payload.get('extendedUser')
    logging.info(f"[ExtractUser] Step 2 - extendedUser: {extended_user} (type: {type(extended_user)})")
    
    if extended_user and isinstance(extended_user, dict):
        # Try name first
        ext_name = extended_user.get('name')
        ext_email = extended_user.get('email')
        ext_display = extended_user.get('displayName')
        
        logging.info(f"[ExtractUser] extendedUser.name: '{ext_name}'")
        logging.info(f"[ExtractUser] extendedUser.email: '{ext_email}'")
        logging.info(f"[ExtractUser] extendedUser.displayName: '{ext_display}'")
        
        if ext_name and isinstance(ext_name, str) and ext_name.strip():
            user_id = ext_name.strip()
            user_name = ext_name.strip()
            user_email = ext_email
            logging.info(f"[ExtractUser] ✅ SUCCESS via extendedUser.name: '{user_id}'")
            return user_id, user_name
            
        elif ext_email and isinstance(ext_email, str) and ext_email.strip():
            user_id = ext_email.strip()
            user_name = ext_email.strip()
            user_email = ext_email.strip()
            logging.info(f"[ExtractUser] ✅ SUCCESS via extendedUser.email: '{user_id}'")
            return user_id, user_name
    else:
        logging.warning(f"[ExtractUser] extendedUser is None, not a dict, or empty: {extended_user}")
    
    # Priority 3: Try to parse 'object' field as JSON (last resort)
    obj_field = payload.get('object')
    logging.info(f"[ExtractUser] Step 3 - object field: {type(obj_field)} (checking for JSON...)")
    
    if obj_field and isinstance(obj_field, str):
        try:
            obj_data = json.loads(obj_field)
            logging.info(f"[ExtractUser] Parsed object data: {obj_data}")
            
            # Look for user info in parsed object
            obj_name = obj_data.get('name')
            obj_email = obj_data.get('email')
            obj_owner = obj_data.get('owner')
            
            if obj_name and isinstance(obj_name, str) and obj_name.strip():
                user_id = obj_name.strip()
                user_name = obj_name.strip()
                logging.info(f"[ExtractUser] ✅ SUCCESS via object.name: '{user_id}'")
                return user_id, user_name
                
            elif obj_email and isinstance(obj_email, str) and obj_email.strip():
                user_id = obj_email.strip()
                user_name = obj_email.strip()
                logging.info(f"[ExtractUser] ✅ SUCCESS via object.email: '{user_id}'")
                return user_id, user_name
                
        except (json.JSONDecodeError, AttributeError) as e:
            logging.warning(f"[ExtractUser] Could not parse object field as JSON: {e}")
    
    # If we get here, no valid user identifier was found
    logging.error(f"[ExtractUser] ❌ FAILED: No valid user identifier found in any field")
    logging.error(f"[ExtractUser] Available data summary:")
    logging.error(f"[ExtractUser] - user: '{payload.get('user')}'")
    logging.error(f"[ExtractUser] - extendedUser: {payload.get('extendedUser')}")
    logging.error(f"[ExtractUser] - object: {payload.get('object')}")
    
    return None, None


def verify_api_key(api_key: Optional[str]) -> bool:
    """
    Verify API key for webhook endpoints.
    
    :param api_key: API key from request header
    :return: True if API key is valid
    """
    if not WEBHOOK_API_KEY:
        return False  # API key is required
        
    return api_key == WEBHOOK_API_KEY

@router.post("/webhook/logout", summary="Casdoor logout webhook")
async def casdoor_logout_webhook(request: Request):
    """
    Handle logout webhook notifications from Casdoor.
    
    This endpoint is called by Casdoor when a user logs out.
    It immediately clears the user's tokens from Redis.
    
    Configure this endpoint in Casdoor as a logout webhook:
    URL: https://your-sso-gateway.com/v1/auth/webhook/logout
    Method: POST
    Content-Type: application/json
    Events: logout
    
    :param request: FastAPI request object
    :return: Status response
    """
    start_time = time.time()
    client_ip = request.headers.get("x-forwarded-for") or request.client.host
    
    logging.info(f"[LogoutWebhook] === NEW WEBHOOK REQUEST from {client_ip} ===")
    
    # Get and parse JSON payload
    try:
        body = await request.body()
        payload = json.loads(body.decode())
        
        # Enhanced payload logging
        logging.info(f"[LogoutWebhook] Payload summary:")
        logging.info(f"[LogoutWebhook] - Action: '{payload.get('action')}'")
        logging.info(f"[LogoutWebhook] - User: '{payload.get('user')}'") 
        logging.info(f"[LogoutWebhook] - Owner: '{payload.get('owner')}'")
        logging.info(f"[LogoutWebhook] - Organization: '{payload.get('organization')}'")
        logging.info(f"[LogoutWebhook] - Client IP: '{payload.get('clientIp')}'")
        logging.info(f"[LogoutWebhook] - Extended User: {type(payload.get('extendedUser'))} = {payload.get('extendedUser')}")
        logging.info(f"[LogoutWebhook] - Full payload: {json.dumps(payload, indent=2)}")
        
    except json.JSONDecodeError as e:
        logging.error(f"[LogoutWebhook] Invalid JSON payload from {client_ip}: {e}")
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    except Exception as e:
        logging.error(f"[LogoutWebhook] Failed to read request body from {client_ip}: {e}")
        raise HTTPException(status_code=400, detail="Failed to read request body")
    
    # Check if this is a logout action
    action = payload.get("action", "").lower()
    logging.info(f"[LogoutWebhook] Processing action: '{action}'")
    
    # For Casdoor, the action should be "logout" for logout events
    if action != "logout":
        logging.info(f"[LogoutWebhook] Ignoring non-logout action: '{action}'")
        return {
            "status": "ignored", 
            "reason": f"Action '{action}' is not logout",
            "timestamp": int(time.time())
        }
    
    # Extract user identifier with enhanced logging
    logging.info(f"[LogoutWebhook] Starting user extraction...")
    user_id, user_name = extract_user_id(payload)
    
    # More detailed error handling for missing user info
    if not user_id and not user_name:
        logging.error(f"[LogoutWebhook] ❌ CRITICAL: No user identifier found!")
        logging.error(f"[LogoutWebhook] This usually means:")
        logging.error(f"[LogoutWebhook] 1. 'Extended user fields' is NOT enabled in Casdoor webhook config")
        logging.error(f"[LogoutWebhook] 2. The user field is empty in the webhook") 
        logging.error(f"[LogoutWebhook] 3. The webhook is triggered without proper user context")
        logging.error(f"[LogoutWebhook] 📋 ACTION REQUIRED: Enable 'Extended user fields' in Casdoor webhook settings")
        
        # Return more helpful error message
        raise HTTPException(
            status_code=400, 
            detail={
                "error": "No user identifier found in webhook payload",
                "solution": "Enable 'Extended user fields' in Casdoor webhook configuration",
                "payload_received": {
                    "action": action,
                    "user": payload.get("user"),
                    "extendedUser": payload.get("extendedUser"),
                    "owner": payload.get("owner")
                }
            }
        )
    
    # Clear user tokens (prefer user_name for consistency with login process)
    identifier = user_name or user_id
    logging.info(f"[LogoutWebhook] 🎯 Attempting IMMEDIATE LOGOUT for user: '{identifier}' via Dify API + Redis cleanup")
    
    success = clear_user_tokens(identifier)
    processing_time = (time.time() - start_time) * 1000
    
    if success:
        logging.info(f"[LogoutWebhook] ✅ SUCCESS: User '{identifier}' immediately logged out via Dify API in {processing_time:.2f}ms")
        
        return {
            "status": "success",
            "message": f"User '{identifier}' immediately logged out from Dify",
            "user_id": user_id,
            "user_name": user_name,
            "method": "dify_api_logout + redis_cleanup + blacklisting",
            "processing_time_ms": round(processing_time, 2),
            "timestamp": int(time.time())
        }
    else:
        logging.warning(f"[LogoutWebhook] ⚠️ PARTIAL SUCCESS: Some logout methods failed for user '{identifier}', but logout was signaled")
        
        # Don't return 500 error - partial success is still acceptable
        return {
            "status": "partial_success", 
            "message": f"User '{identifier}' logout partially completed - some methods failed but logout was signaled",
            "user_id": user_id,
            "user_name": user_name,
            "method": "partial_logout_methods",
            "processing_time_ms": round(processing_time, 2),
            "timestamp": int(time.time()),
            "note": "Check logs for details on which methods succeeded/failed"
        }

@router.post("/webhook/logout/simple", summary="Simple logout webhook")
async def simple_logout_webhook(request: Request):
    """
    Simple logout webhook endpoint for custom integrations.
    
    This endpoint accepts a JSON payload with user_id and clears their tokens.
    Useful for testing or custom logout integrations.
    
    Expected JSON payload: {"user_id": "string", "user_name": "string", "reason": "string"}
    
    :param request: FastAPI request object
    :return: Status response
    """
    start_time = time.time()
    
    try:
        body = await request.body()
        payload = json.loads(body.decode())
    except json.JSONDecodeError as e:
        logging.error(f"[SimpleLogoutWebhook] Invalid JSON payload: {e}")
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    
    user_id = payload.get("user_id")
    user_name = payload.get("user_name")
    reason = payload.get("reason", "webhook_logout")
    
    if not user_id:
        raise HTTPException(status_code=400, detail="user_id is required")
    
    logging.info(f"[SimpleLogoutWebhook] Processing logout for user {user_id}")
    
    # Clear user tokens
    success = clear_user_tokens(user_id)
    
    if success:
        processing_time = (time.time() - start_time) * 1000
        logging.info(f"[SimpleLogoutWebhook] Successfully processed logout for user {user_id} in {processing_time:.2f}ms")
        
        return {
            "status": "success",
            "message": f"User {user_id} logged out successfully",
            "user_id": user_id,
            "user_name": user_name,
            "reason": reason,
            "processing_time_ms": round(processing_time, 2),
            "timestamp": int(time.time())
        }
    else:
        logging.error(f"[SimpleLogoutWebhook] Failed to clear tokens for user {user_id}")
        raise HTTPException(status_code=500, detail="Failed to clear user tokens")

@router.get("/webhook/status", summary="Webhook endpoint status")
async def webhook_status():
    """
    Check the status of webhook endpoints.
    
    :return: Webhook endpoint status information
    """
    return {
        "status": "active",
        "endpoints": {
            "casdoor_logout": "/v1/auth/webhook/logout",
            "simple_logout": "/v1/auth/webhook/logout/simple"
        },
        "webhook_configuration": {
            "casdoor_webhook_url": "https://your-domain.com/v1/auth/webhook/logout",
            "method": "POST",
            "content_type": "application/json",
            "events": ["logout"],
            "security": "None - No authentication required",
            "description": "Configure this URL in Casdoor as a logout webhook"
        },
        "casdoor_setup_instructions": {
            "step1": "Go to Casdoor Admin Panel",
            "step2": "Navigate to Applications → Your Application",
            "step3": "Go to Webhooks section",
            "step4": "Create new webhook with URL: https://your-domain.com/v1/auth/webhook/logout",
            "step5": "Set Method: POST",
            "step6": "Set Content-Type: application/json",
            "step7": "Select Events: logout",
            "step8": "⚠️ CRITICAL: Enable 'Extended user fields' checkbox",
            "step9": "Leave headers empty (no authentication required)",
            "step10": "Save and activate the webhook"
        },
        "troubleshooting": {
            "common_errors": {
                "no_user_identifier": {
                    "error": "No user identifier found in webhook payload",
                    "cause": "Extended user fields not enabled in Casdoor webhook",
                    "solution": "Enable 'Extended user fields' checkbox in Casdoor webhook configuration"
                },
                "empty_extended_user": {
                    "error": "extendedUser is None",
                    "cause": "Webhook triggered without user context or Extended user fields disabled",
                    "solution": "Ensure Extended user fields is enabled and webhook is properly configured"
                }
            }
        },
        "timestamp": int(time.time())
    }

@router.post("/logout/force", summary="Force logout user")
async def force_logout_user(request: Request):
    """
    Force logout a user by clearing their tokens.
    
    This endpoint can be used for administrative purposes to force
    logout a specific user.
    
    Expected JSON payload: {"user_id": "string", "user_name": "string", "reason": "string"}
    
    :param request: FastAPI request object
    :return: Logout status
    """
    start_time = time.time()
    
    try:
        body = await request.body()
        payload = json.loads(body.decode())
    except json.JSONDecodeError as e:
        logging.error(f"[ForceLogout] Invalid JSON payload: {e}")
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    
    user_id = payload.get("user_id")
    user_name = payload.get("user_name")
    reason = payload.get("reason", "force_logout")
    
    if not user_id:
        raise HTTPException(status_code=400, detail="user_id is required")
    
    logging.info(f"[ForceLogout] Force logout requested for user {user_id}")
    
    # Clear user tokens
    success = clear_user_tokens(user_id)
    
    if success:
        processing_time = (time.time() - start_time) * 1000
        logging.info(f"[ForceLogout] Successfully force logged out user {user_id} in {processing_time:.2f}ms")
        
        return {
            "status": "success",
            "action": "force_logout",
            "message": f"User {user_id} force logged out successfully",
            "user_id": user_id,
            "user_name": user_name,
            "reason": reason,
            "processing_time_ms": round(processing_time, 2),
            "timestamp": int(time.time())
        }
    else:
        logging.error(f"[ForceLogout] Failed to force logout user {user_id}")
        raise HTTPException(status_code=500, detail="Failed to force logout user")


@router.post("/logout/immediate", summary="Immediate logout trigger")
async def immediate_logout_trigger(request: Request):
    """
    Immediate logout endpoint that can be called externally.
    
    This endpoint triggers Dify's internal logout mechanism by:
    1. Finding the user in the database  
    2. Generating a valid JWT token for them
    3. Calling Dify's /logout endpoint with that token
    4. Clearing all associated sessions
    
    Expected JSON payload: {"user_id": "string", "reason": "string"}
    
    :param request: FastAPI request object
    :return: Logout status
    """
    start_time = time.time()
    
    try:
        body = await request.body()
        payload = json.loads(body.decode())
    except json.JSONDecodeError as e:
        logging.error(f"[ImmediateLogout] Invalid JSON payload: {e}")
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    
    user_id = payload.get("user_id")
    reason = payload.get("reason", "external_logout_trigger")
    
    if not user_id:
        raise HTTPException(status_code=400, detail="user_id is required")
    
    logging.info(f"[ImmediateLogout] Processing immediate logout for user {user_id}")
    
    # Use the enhanced logout function that calls Dify's API
    success = clear_user_tokens(user_id)
    processing_time = (time.time() - start_time) * 1000
    
    if success:
        logging.info(f"[ImmediateLogout] ✅ Successfully triggered immediate logout for user {user_id} in {processing_time:.2f}ms")
        
        return {
            "status": "success",
            "action": "immediate_logout",
            "message": f"User '{user_id}' immediately logged out via Dify API",
            "user_id": user_id,
            "reason": reason,
            "processing_time_ms": round(processing_time, 2),
            "timestamp": int(time.time()),
            "method": "dify_api_logout + redis_cleanup + blacklisting"
        }
    else:
        logging.warning(f"[ImmediateLogout] ⚠️ Partial success for immediate logout of user {user_id} in {processing_time:.2f}ms")
        
        # Don't return 500 error - partial success is still acceptable
        return {
            "status": "partial_success",
            "action": "immediate_logout", 
            "message": f"User '{user_id}' logout partially completed - some methods failed but logout was signaled",
            "user_id": user_id,
            "reason": reason,
            "processing_time_ms": round(processing_time, 2),
            "timestamp": int(time.time()),
            "method": "partial_logout_methods",
            "note": "Check logs for details on which methods succeeded/failed"
        }


@router.get("/logout-check.js", summary="JavaScript client for logout checking")
async def logout_check_js():
    """
    Provide JavaScript code that can be included in the frontend to
    automatically check logout status and clear local storage.
    
    Include this script in your Dify frontend:
    <script src="/v1/auth/logout-check.js"></script>
    
    :return: JavaScript code for automatic logout checking
    """
    js_code = """
// Automatic Casdoor logout checker for Dify
(function() {
    // Configuration
    const CHECK_INTERVAL = 30000; // Check every 30 seconds
    const API_BASE = '/v1/auth';
    
    // Get user ID from local storage or JWT token
    function getCurrentUserId() {
        // Try to get from localStorage first
        const storedUser = localStorage.getItem('dify_current_user');
        if (storedUser) {
            try {
                const userData = JSON.parse(storedUser);
                return userData.id || userData.name || userData.username;
            } catch (e) {
                console.warn('[DifyLogoutChecker] Could not parse stored user data:', e);
            }
        }
        
        // Try to extract from console_token cookie
        const token = document.cookie
            .split('; ')
            .find(row => row.startsWith('console_token='));
        
        if (token) {
            try {
                // This is a simplified JWT decode - in production you might want a proper library
                const payload = token.split('=')[1].split('.')[1];
                const decoded = JSON.parse(atob(payload));
                return decoded.user_id || decoded.sub || decoded.username;
            } catch (e) {
                console.warn('[DifyLogoutChecker] Could not decode token:', e);
            }
        }
        
        return null;
    }
    
    // Check if user was logged out via Casdoor
    async function checkLogoutStatus() {
        const userId = getCurrentUserId();
        if (!userId) {
            return; // No user to check
        }
        
        try {
            const response = await fetch(`${API_BASE}/logout-status/${encodeURIComponent(userId)}`);
            const data = await response.json();
            
            if (data.is_logged_out_via_casdoor) {
                console.log('[DifyLogoutChecker] User was logged out via Casdoor - clearing local storage');
                
                // Clear all relevant local storage and cookies
                localStorage.clear();
                sessionStorage.clear();
                
                // Clear cookies
                document.cookie.split(";").forEach(function(c) {
                    document.cookie = c.replace(/^ +/, "").replace(/=.*/, "=;expires=" + new Date().toUTCString() + ";path=/");
                });
                
                // Show logout message
                alert('You have been logged out from another location. Please log in again.');
                
                // Redirect to login
                window.location.href = '/v1/auth/login';
                
                return true; // User was logged out
            }
        } catch (error) {
            console.warn('[DifyLogoutChecker] Failed to check logout status:', error);
        }
        
        return false; // User still logged in
    }
    
    // Start checking periodically
    function startLogoutChecker() {
        // Check immediately
        checkLogoutStatus();
        
        // Then check periodically  
        setInterval(checkLogoutStatus, CHECK_INTERVAL);
        
        console.log('[DifyLogoutChecker] Started automatic logout checking');
    }
    
    // Start when DOM is ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', startLogoutChecker);
    } else {
        startLogoutChecker();
    }
    
    // Export for manual use
    window.DifyLogoutChecker = {
        check: checkLogoutStatus,
        getCurrentUserId: getCurrentUserId
    };
})();
"""
    
    return Response(content=js_code, media_type="application/javascript")
