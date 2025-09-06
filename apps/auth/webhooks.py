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

from .services import clear_user_tokens

load_dotenv()

router = APIRouter()

# Webhook security configuration
WEBHOOK_API_KEY = os.getenv("WEBHOOK_API_KEY", "")

def extract_user_id(payload: dict) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract user ID and name from Casdoor webhook payload.
    
    Based on Casdoor's actual webhook format:
    1. payload["extendedUser"]["id"] and ["name"] - Main user info
    2. payload["user"] - Username string (fallback)
    3. payload["extendedUser"]["email"] - Email as identifier (fallback)
    
    :param payload: Webhook payload from Casdoor
    :return: Tuple of (user_id, user_name)
    """
    user_id = None
    user_name = None
    user_email = None
    
    # 1. Check extendedUser first (primary source for Casdoor webhooks)
    extended_user = payload.get("extendedUser", {})
    if isinstance(extended_user, dict):
        user_id = extended_user.get("id")  # UUID format like "9eb20f79-3bb5-4e74-99ac-39e3b9a171e8"
        user_name = extended_user.get("name")  # Username like "admin"
        user_email = extended_user.get("email")  # Email like "admin@example.com"
    
    # 2. Check user field (fallback - this is usually just the username string)
    if not user_name:
        user = payload.get("user")
        if isinstance(user, str):
            user_name = user
            # If we don't have user_id yet, use the username as identifier
            if not user_id:
                user_id = user
    
    # 3. Use email as fallback identifier if no other ID found
    if not user_id and user_email:
        user_id = user_email
    
    # Log extraction for debugging
    logging.info(f"[ExtractUser] Extracted - ID: {user_id}, Name: {user_name}, Email: {user_email}")
    
    return user_id, user_name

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
    
    # Get and parse JSON payload
    try:
        body = await request.body()
        payload = json.loads(body.decode())
        logging.info(f"[LogoutWebhook] Received payload: {json.dumps(payload, indent=2)}")
    except json.JSONDecodeError as e:
        logging.error(f"[LogoutWebhook] Invalid JSON payload: {e}")
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    except Exception as e:
        logging.error(f"[LogoutWebhook] Failed to read request body: {e}")
        raise HTTPException(status_code=400, detail="Failed to read request body")
    
    # Check if this is a logout action
    action = payload.get("action", "").lower()
    logging.info(f"[LogoutWebhook] Received webhook: action={action}")
    
    # For Casdoor, the action should be "logout" for logout events
    if action != "logout":
        logging.info(f"[LogoutWebhook] Ignoring non-logout action: {action}")
        return {
            "status": "ignored", 
            "reason": f"Action '{action}' is not logout",
            "timestamp": int(time.time())
        }
    
    # Extract user identifier
    user_id, user_name = extract_user_id(payload)
    if not user_id and not user_name:
        logging.error("[LogoutWebhook] No user identifier found in webhook payload")
        logging.error(f"[LogoutWebhook] Full payload for debugging: {payload}")
        raise HTTPException(status_code=400, detail="No user identifier found in webhook payload")
    
    # Clear user tokens (prefer user_name for consistency with login process)
    identifier = user_name or user_id
    success = clear_user_tokens(identifier)
    
    if success:
        processing_time = (time.time() - start_time) * 1000
        logging.info(f"[LogoutWebhook] Successfully processed logout for user {identifier} in {processing_time:.2f}ms")
        
        return {
            "status": "success",
            "message": f"User {identifier} logged out successfully",
            "user_id": user_id,
            "user_name": user_name,
            "processing_time_ms": round(processing_time, 2),
            "timestamp": int(time.time())
        }
    else:
        logging.error(f"[LogoutWebhook] Failed to clear tokens for user {identifier}")
        raise HTTPException(status_code=500, detail="Failed to clear user tokens")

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
            "step8": "Leave headers empty (no authentication required)",
            "step9": "Save and activate the webhook"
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
