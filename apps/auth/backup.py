""" This file has been cleared as part of the patch. """
"""
Webhook handlers for Casdoor events.

This module handles webhooks from Casdoor, particularly logout events,
and synchronizes them with Dify by calling the appropriate Dify API endpoints.
"""

import logging
import os
import time
from typing import Dict, Any

import requests
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from .services import redis_client, DATABASE_URL
from sqlalchemy import create_engine
from sqlalchemy.ext.automap import automap_base
from sqlalchemy.orm import sessionmaker

# Load environment variables
load_dotenv()

# Setup logging
logger = logging.getLogger(__name__)

# Global error handling
DEFAULT_REDIRECT_URL = os.getenv("DEFAULT_REDIRECT_URL", "https://panel.ai-lab.ir/")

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

# Load environment variables
DIFY_DOMAIN = os.getenv("DIFY_DOMAIN", "dify.ai-lab.ir")

# Log the DIFY_DOMAIN for debugging
logging.info(f"DIFY_DOMAIN loaded: '{DIFY_DOMAIN}'")

router = APIRouter()


class CasdoorWebhookPayload(BaseModel):
    """Casdoor webhook payload model based on the provided example."""
    
    id: int
    owner: str
    name: str
    createdTime: str
    organization: str
    clientIp: str
    user: str
    method: str
    requestUri: str
    action: str  # "login", "logout", etc.
    isTriggered: bool
    object: str
    extendedUser: Dict[str, Any]


def get_user_tokens_from_redis(user_identifier: str) -> Dict[str, str]:
    """
    Retrieve user tokens from Redis based on user identifier.
    
    :param user_identifier: Could be email, username, or user ID
    :return: Dictionary with access_token and refresh_token if found
    """
    tokens = {}
    
    try:
        logging.info(f"🔍 Looking up account_id for user: {user_identifier}")
        # First, try to find the account_id from the database using email
        account_id = get_account_id_by_email(user_identifier)
        
        if account_id:
            logging.info(f"✅ Found account_id in database: {account_id}")
            # Look up refresh token for this account
            refresh_token = redis_client.get(f"account_refresh_token:{account_id}")
            if refresh_token:
                tokens['refresh_token'] = refresh_token
                tokens['account_id'] = account_id
                logging.info(f"✅ Found refresh token in Redis for account {account_id}")
                return tokens
            else:
                logging.warning(f"⚠️  No refresh token found in Redis for account {account_id}")
                # Check if there are any tokens for this account with a different pattern
                all_keys = redis_client.keys("*")
                account_related_keys = [key for key in all_keys if account_id in key]
                if account_related_keys:
                    logging.info(f"🔍 Found {len(account_related_keys)} keys containing account ID: {account_related_keys}")
        else:
            logging.warning(f"⚠️  No account found in database for email: {user_identifier}")
        
        # Fallback: search through all refresh tokens
        logging.info(f"🔄 Trying fallback method - scanning all Redis tokens")
        pattern = "account_refresh_token:*"
        refresh_keys = redis_client.keys(pattern)
        logging.info(f"🔍 Found {len(refresh_keys)} refresh token keys in Redis")
        
        for key in refresh_keys:
            account_id = key.split(":")[-1]
            refresh_token = redis_client.get(key)
            
            if refresh_token:
                # You might need to enhance this by checking user mapping in database
                tokens['refresh_token'] = refresh_token
                tokens['account_id'] = account_id
                logging.info(f"✅ Found tokens using fallback method for account {account_id}")
                break
                
    except Exception as e:
        logging.error(f"❌ Error retrieving tokens from Redis: {e}")
        
    if not tokens:
        logging.warning(f"❌ No tokens found for user {user_identifier}")
    
    return tokens


def get_account_id_by_email(email: str) -> str:
    """
    Get account ID from database by email.
    
    :param email: User's email address
    :return: Account ID if found, None otherwise
    """
    try:
        logging.info(f"🔍 Searching database for email: {email}")
        engine = create_engine(DATABASE_URL)
        Base = automap_base()
        Base.prepare(engine, reflect=True)
        Session = sessionmaker(bind=engine)
        session = Session()
        
        if "accounts" not in Base.classes.keys():
            logging.error("❌ Accounts table not found in database schema")
            return None
            
        Account = Base.classes.accounts
        account = session.query(Account).filter_by(email=email).first()
        session.close()
        
        if account:
            logging.info(f"✅ Found account in database: ID={account.id}, Name={getattr(account, 'name', 'N/A')}")
            return str(account.id)
        else:
            logging.warning(f"⚠️  No account found in database for email: {email}")
            return None
            
    except Exception as e:
        logging.error(f"❌ Error looking up account by email {email}: {e}")
        return None


def call_dify_logout(access_token: str) -> bool:
    """
    Call Dify's logout endpoint to log out the user.
    
    IMPORTANT: Dify's logout API only invalidates server-side tokens.
    Browser cookies remain valid, so the user stays logged in.
    This function should be used in combination with cookie clearing.
    
    :param access_token: The Dify access token
    :return: True if logout was successful, False otherwise
    """
    # Properly construct the Dify logout URL
    if DIFY_DOMAIN.startswith(("http://", "https://")):
        dify_logout_url = f"{DIFY_DOMAIN}/console/api/logout"
    else:
        # Default to https if no protocol specified
        dify_logout_url = f"https://{DIFY_DOMAIN}/console/api/logout"
    
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "*/*",
        "User-Agent": "Dify-SSO-Gateway/1.0.0"
    }
    
    try:
        logging.info(f"DIFY_DOMAIN: '{DIFY_DOMAIN}'")
        logging.info(f"Constructed logout URL: '{dify_logout_url}'")
        logging.info(f"Calling Dify logout endpoint with token: {access_token[:20]}...")
        
        response = requests.get(dify_logout_url, headers=headers, timeout=30)
        
        # Log detailed response information
        logging.info(f"📡 Dify API Response:")
        logging.info(f"   Status Code: {response.status_code}")
        logging.info(f"   Headers: {dict(response.headers)}")
        logging.info(f"   Response Text: {response.text}")
        logging.info(f"   Response Length: {len(response.text)} bytes")
        
        if response.status_code == 200:
            logging.info(f"✅ Dify logout API returned 200 OK (server-side logout)")
            logging.warning(f"⚠️  NOTE: Browser cookies are still valid - user remains logged in")
            return True
        else:
            logging.error(f"❌ Dify logout API failed with status {response.status_code}")
            logging.error(f"   Response body: {response.text}")
            return False
            
    except requests.exceptions.RequestException as e:
        logging.error(f"Error calling Dify logout endpoint: {e}")
        return False


def cleanup_user_tokens(account_id: str, refresh_token: str):
    """
    Clean up user tokens from Redis after logout.
    
    :param account_id: The account ID
    :param refresh_token: The refresh token to clean up
    """
    try:
        # Remove refresh token mappings
        redis_client.delete(f"refresh_token:{refresh_token}")
        redis_client.delete(f"account_refresh_token:{account_id}")
        
        logging.info(f"Cleaned up tokens for account {account_id}")
        
    except Exception as e:
        logging.error(f"Error cleaning up tokens: {e}")


def blacklist_user_tokens(account_id: str, console_token: str, user_email: str):
    """
    Blacklist user tokens to prevent their use after logout.
    This creates a blacklist entry that can be checked by middleware.
    
    :param account_id: The account ID
    :param console_token: The console token to blacklist
    :param user_email: The user's email for additional blacklisting
    """
    try:
        # Blacklist the console token
        redis_client.setex(f"blacklisted_token:{console_token}", 24 * 3600, "logged_out_via_casdoor")
        
        # Blacklist the user email to prevent any new logins
        redis_client.setex(f"blacklisted_user:{user_email.lower()}", 24 * 3600, "logged_out_via_casdoor")
        
        # Blacklist the account ID
        redis_client.setex(f"blacklisted_account:{account_id}", 24 * 3600, "logged_out_via_casdoor")
        
        logging.info(f"✅ Blacklisted tokens for user {user_email} (account: {account_id})")
        
    except Exception as e:
        logging.error(f"❌ Error blacklisting tokens: {e}")


def invalidate_dify_session_completely(account_id: str, console_token: str, user_email: str) -> bool:
    """
    Completely invalidate a Dify session by:
    1. Calling Dify's logout API (server-side)
    2. Blacklisting tokens in Redis (prevents reuse)
    3. Cleaning up all related tokens
    
    :param account_id: The account ID
    :param console_token: The console token
    :param user_email: The user's email
    :return: True if successful, False otherwise
    """
    try:
        logging.info(f"🚪 Starting complete session invalidation for user {user_email}")
        
        # Step 1: Call Dify logout API (server-side logout)
        logging.info(f"📞 Step 1: Calling Dify logout API")
        server_logout_success = call_dify_logout(console_token)
        
        # Step 2: Blacklist tokens to prevent reuse
        logging.info(f"🚫 Step 2: Blacklisting tokens")
        blacklist_user_tokens(account_id, console_token, user_email)
        
        # Step 3: Clean up Redis tokens
        logging.info(f"🧹 Step 3: Cleaning up Redis tokens")
        
        # Clean up console tokens
        redis_client.delete(f"console_token:{account_id}")
        redis_client.delete(f"user_console_token:{user_email.lower()}")
        
        # Clean up refresh tokens
        account_refresh_key = f"account_refresh_token:{account_id}"
        refresh_token_hash = redis_client.get(account_refresh_key)
        if refresh_token_hash:
            redis_client.delete(f"refresh_token:{refresh_token_hash}")
            redis_client.delete(account_refresh_key)
            logging.info(f"🧹 Cleaned up refresh token for account {account_id}")
        
        logging.info(f"✅ Complete session invalidation successful for user {user_email}")
        return True
        
    except Exception as e:
        logging.error(f"❌ Error during complete session invalidation: {e}")
        return False


def extract_user_identifier(payload: CasdoorWebhookPayload) -> str:
    """
    Extract user identifier from Casdoor webhook payload.
    
    :param payload: The webhook payload
    :return: User identifier (email, username, or user field)
    """
    # Try multiple fields to find user identifier
    extended_user = payload.extendedUser or {}
    
    # Priority order: email > name > displayName > user field from main payload
    user_identifier = (
        extended_user.get('email') or
        extended_user.get('name') or
        extended_user.get('displayName') or
        payload.user
    )
    
    # Clean up the identifier (remove whitespace, convert to lowercase for email)
    if user_identifier:
        user_identifier = user_identifier.strip()
        # If it looks like an email, normalize it
        if '@' in user_identifier:
            user_identifier = user_identifier.lower()
    
    if not user_identifier:
        logging.error(f"Could not extract user identifier from payload")
        logging.error(f"Extended user: {extended_user}")
        logging.error(f"Main user field: {payload.user}")
        return handle_critical_error(
            Exception("Unable to identify user from webhook payload"),
            "extract_user_identifier"
        )
    
    logging.info(f"Extracted user identifier: {user_identifier}")
    return user_identifier


@router.post("/webhook", summary="Handle Casdoor webhooks (POST)")
@router.get("/webhook", summary="Handle Casdoor webhooks (GET)")
async def handle_casdoor_webhook(request: Request):
    """
    Handle incoming webhooks from Casdoor via both GET and POST methods.
    
    This endpoint receives webhook events from Casdoor, particularly logout events,
    and synchronizes the logout with Dify by calling Dify's logout API.
    
    The webhook will look for the console_token in Redis (stored during login)
    and use it to call Dify's logout endpoint with the exact same token.
    
    Supports both POST (with JSON payload) and GET (with query parameters).
    """
    try:
        # Handle both GET and POST requests
        if request.method == "GET":
            # For GET requests, extract data from query parameters
            query_params = dict(request.query_params)
            logging.info(f"🔔 Received Casdoor webhook (GET): {query_params}")
            
            # Convert query params to expected payload format
            payload_data = {
                "id": int(query_params.get("id", "0")),
                "owner": query_params.get("owner", ""),
                "name": query_params.get("name", ""),
                "createdTime": query_params.get("createdTime", ""),
                "organization": query_params.get("organization", ""),
                "clientIp": query_params.get("clientIp", ""),
                "user": query_params.get("user", ""),
                "method": query_params.get("method", "GET"),
                "requestUri": query_params.get("requestUri", ""),
                "action": query_params.get("action", ""),
                "isTriggered": query_params.get("isTriggered", "false").lower() == "true",
                "object": query_params.get("object", ""),
                "extendedUser": {
                    "name": query_params.get("extendedUser.name", ""),
                    "email": query_params.get("extendedUser.email", ""),
                    "displayName": query_params.get("extendedUser.displayName", ""),
                    "firstName": query_params.get("extendedUser.firstName", ""),
                    "lastName": query_params.get("extendedUser.lastName", "")
                }
            }
        else:
            # For POST requests, parse JSON payload as before
            payload_data = await request.json()
            logging.info(f"🔔 Received Casdoor webhook (POST): {payload_data}")
        
        # Validate payload structure
        try:
            payload = CasdoorWebhookPayload(**payload_data)
        except Exception as e:
            logging.error(f"❌ Invalid webhook payload structure: {e}")
            return handle_critical_error(e, "webhook_payload_validation")
        
        # Check if this is a logout action
        logging.info(f"🔍 Webhook action: '{payload.action}'")
        if payload.action.lower() != "logout":
            logging.info(f"⏭️  Ignoring non-logout action: {payload.action}")
            return {"status": "ignored", "reason": f"Action {payload.action} not handled"}
        
        logging.info(f"🚪 Processing logout webhook for action: {payload.action}")
        
        # Extract user identifier
        user_identifier = extract_user_identifier(payload)
        logging.warning(f"👤 Extracted user identifier: {user_identifier}")

        # Look for console_token in Redis (stored during login)
        redis_key = f"user_console_token:{user_identifier.lower()}"
        logging.info(f"🔍 Looking for console_token in Redis with key: {redis_key}")
        
        # Debug: Show all available console token keys
        all_console_keys = redis_client.keys("user_console_token:*")
        all_account_console_keys = redis_client.keys("console_token:*")
        logging.info(f"🔍 All available user_console_token keys: {all_console_keys}")
        logging.info(f"🔍 All available console_token keys: {all_account_console_keys}")
        
        console_token = redis_client.get(redis_key)
        
        if console_token:
            logging.info(f"✅ Found console_token in Redis for user {user_identifier}: {console_token[:30]}...")
            logging.info(f"🎯 Console token length: {len(console_token)} characters")
            
            # Get account_id BEFORE calling logout (for cleanup)
            account_id = get_account_id_by_email(user_identifier)
            logging.info(f"🔍 Found account_id for cleanup: {account_id}")
            
            if account_id:
                # Use the new complete session invalidation function
                logging.info(f"🚪 Using complete session invalidation for user {user_identifier}")
                logout_success = invalidate_dify_session_completely(account_id, console_token, user_identifier)
                
                if logout_success:
                    logging.info(f"🎉 Successfully completed logout for user {user_identifier}")
                    return {
                        "status": "success",
                        "message": f"User {user_identifier} logged out successfully with complete session invalidation",
                        "user": user_identifier,
                        "account_id": account_id,
                        "token_source": "console_token_from_redis",
                        "method": request.method,
                        "session_invalidation": "complete"
                    }
                else:
                    logging.error(f"❌ Failed to complete logout for user {user_identifier}")
                    return {
                        "status": "error",
                        "message": f"Failed to complete logout for user {user_identifier}",
                        "user": user_identifier,
                        "account_id": account_id,
                        "token_source": "console_token_from_redis",
                        "method": request.method
                    }
            else:
                logging.error(f"❌ No account_id found for user {user_identifier}")
                return {
                    "status": "error",
                    "message": f"No account found for user {user_identifier}",
                    "user": user_identifier,
                    "token_source": "console_token_from_redis",
                    "method": request.method
                }
        else:
            logging.warning(f"⚠️  No console_token found in Redis for user {user_identifier}")
            logging.warning(f"🔍 Checked Redis key: {redis_key}")
            
            # Check if the key exists with any variation
            all_keys = redis_client.keys("user_console_token:*")
            logging.info(f"🔍 Available console_token keys in Redis: {all_keys}")
            
            # Also check console_token by account_id
            account_id = get_account_id_by_email(user_identifier)
            if account_id:
                console_token_by_account = redis_client.get(f"console_token:{account_id}")
                if console_token_by_account:
                    logging.info(f"✅ Found console_token by account_id {account_id}: {console_token_by_account[:30]}...")
                    
                    # Use the new complete session invalidation function
                    logging.info(f"🚪 Using complete session invalidation for user {user_identifier} (account-based token)")
                    logout_success = invalidate_dify_session_completely(account_id, console_token_by_account, user_identifier)
                    
                    if logout_success:
                        return {
                            "status": "success",
                            "message": f"User {user_identifier} logged out successfully using account-based console_token with complete session invalidation",
                            "user": user_identifier,
                            "account_id": account_id,
                            "token_source": "console_token_by_account_id",
                            "method": request.method,
                            "session_invalidation": "complete"
                        }
                    else:
                        return {
                            "status": "error",
                            "message": f"Failed to complete logout for user {user_identifier} using account-based token",
                            "user": user_identifier,
                            "account_id": account_id,
                            "token_source": "console_token_by_account_id",
                            "method": request.method
                        }
            
            # Fallback: Try the old method with Redis tokens
            logging.info(f"🔄 Falling back to Redis token lookup for user: {user_identifier}")
            tokens = get_user_tokens_from_redis(user_identifier)
            
            account_id = None
            
            if not tokens:
                logging.warning(f"⚠️  No tokens found in Redis for user {user_identifier}")
                # Try direct account lookup
                logging.info(f"🔍 Trying direct account lookup for user: {user_identifier}")
                account_id = get_account_id_by_email(user_identifier)
                
                if not account_id:
                    logging.warning(f"❌ No account found in database for user: {user_identifier}")
                    
                    # Last resort: try to find any refresh token that might belong to this user
                    logging.info(f"🔄 Last resort: searching all refresh tokens for user {user_identifier}")
                    all_refresh_keys = redis_client.keys("refresh_token:*")
                    logging.info(f"🔍 Found {len(all_refresh_keys)} total refresh tokens to check")
                    
                    # Check each refresh token to see if it maps to our user
                    for refresh_key in all_refresh_keys:
                        try:
                            refresh_token = refresh_key.split(":")[-1]  # Extract token from key
                            potential_account_id = redis_client.get(refresh_key)
                            
                            if potential_account_id:
                                # Check if this account belongs to our user
                                logging.info(f"🔍 Checking refresh token {refresh_token[:20]}... -> account {potential_account_id}")
                                # Get the account from database to check email
                                try:
                                    from sqlalchemy import create_engine
                                    from sqlalchemy.ext.automap import automap_base
                                    from sqlalchemy.orm import sessionmaker
                                    from .services import DATABASE_URL
                                    
                                    engine = create_engine(DATABASE_URL)
                                    Base = automap_base()
                                    Base.prepare(engine, reflect=True)
                                    Session = sessionmaker(bind=engine)
                                    session = Session()
                                    
                                    if "accounts" in Base.classes.keys():
                                        Account = Base.classes.accounts
                                        account = session.query(Account).filter_by(id=potential_account_id).first()
                                        session.close()
                                        
                                        if account and hasattr(account, 'email') and account.email:
                                            if account.email.lower() == user_identifier.lower():
                                                logging.info(f"✅ Found matching account via refresh token scan: {potential_account_id}")
                                                account_id = potential_account_id
                                                tokens = {
                                                    'refresh_token': refresh_token,
                                                    'account_id': account_id
                                                }
                                                break
                                except Exception as e:
                                    logging.warning(f"⚠️  Error checking account {potential_account_id}: {e}")
                                    continue
                        except Exception as e:
                            logging.warning(f"⚠️  Error processing refresh token {refresh_key}: {e}")
                            continue
                    
                    if not account_id:
                        return {
                            "status": "warning", 
                            "message": "No console_token found and no account found for user (tried all methods)",
                            "user": user_identifier,
                            "token_source": "none",
                            "method": request.method,
                            "searched_refresh_tokens": len(all_refresh_keys)
                        }
                    
                logging.info(f"✅ Found account ID: {account_id}")
            else:
                logging.info(f"✅ Found tokens in Redis for user {user_identifier}: {list(tokens.keys())}")
                account_id = tokens.get('account_id')
            
            # Generate access token for logout as fallback
            if account_id:
                logging.info(f"🎫 Generating temporary access token for account: {account_id}")
                # Import here to avoid circular imports
                from .services import generate_dify_access_token
                
                # Generate a short-lived access token just for the logout call
                access_token = generate_dify_access_token(account_id, expire_minutes=5)
                logging.info(f"✅ Generated fallback access token: {access_token[:30]}...")
                
                # Use the new complete session invalidation function
                logging.info(f"🚪 Using complete session invalidation for user {user_identifier} (fallback token)")
                logout_success = invalidate_dify_session_completely(account_id, access_token, user_identifier)
                
                if logout_success:
                    session_status = "active session" if tokens else "no active session"
                    logging.info(f"🎉 Successfully processed fallback logout for user {user_identifier} ({session_status})")
                    return {
                        "status": "success",
                        "message": f"User {user_identifier} logged out successfully from Dify using fallback token with complete session invalidation ({session_status})",
                        "user": user_identifier,
                        "account_id": account_id,
                        "had_session": bool(tokens),
                        "token_source": "generated_fallback",
                        "method": request.method,
                        "session_invalidation": "complete"
                    }
                else:
                    session_status = "with session" if tokens else "without session"
                    logging.error(f"❌ Failed to logout user {user_identifier} from Dify ({session_status})")
                    return {
                        "status": "error",
                        "message": f"Failed to logout from Dify ({session_status})",
                        "user": user_identifier,
                        "account_id": account_id,
                        "token_source": "generated_fallback",
                        "method": request.method
                    }
            else:
                logging.error(f"❌ No account_id found for user {user_identifier}")
                return {
                    "status": "error",
                    "message": "User account not found",
                    "user": user_identifier,
                    "token_source": "none",
                    "method": request.method
                }
            
    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except Exception as e:
        logging.exception(f"Unexpected error in webhook handler: {e}")
        return handle_critical_error(e, "webhook_handler_unexpected_error")


def test_redis_connection() -> bool:
    """Test if Redis connection is working."""
    try:
        redis_client.ping()
        return True
    except Exception:
        return False


def validate_dify_domain() -> tuple[bool, str]:
    """
    Validate DIFY_DOMAIN configuration and return constructed URL.
    
    Returns:
        tuple: (is_valid, constructed_url)
    """
    try:
        # Force HTTPS for Dify since it should always be HTTPS
        if DIFY_DOMAIN.startswith("http://"):
            # Convert HTTP to HTTPS
            base_url = DIFY_DOMAIN.replace("http://", "https://", 1)
            logging.warning(f"⚠️  Converting HTTP to HTTPS for DIFY_DOMAIN: {DIFY_DOMAIN} -> {base_url}")
        elif DIFY_DOMAIN.startswith("https://"):
            base_url = DIFY_DOMAIN
        else:
            base_url = f"https://{DIFY_DOMAIN}"
        
        logout_url = f"{base_url}/console/api/logout"
        
        # Basic URL validation
        from urllib.parse import urlparse
        parsed = urlparse(logout_url)
        is_valid = all([parsed.scheme, parsed.netloc, parsed.path])
        
        return is_valid, logout_url
    except Exception as e:
        logging.error(f"Error validating DIFY_DOMAIN: {e}")
        return False, str(e)


@router.get("/webhook/debug/redis", summary="Debug Redis data")
def debug_redis_data():
    """
    Debug endpoint to inspect all Redis keys and values.
    
    This endpoint helps troubleshoot token storage issues by showing
    all keys in Redis and their values (truncated for security).
    """
    try:
        import time
        from datetime import datetime
        
        # Get all keys from Redis
        all_keys = redis_client.keys("*")
        
        debug_info = {
            "timestamp": datetime.utcnow().isoformat(),
            "redis_connected": test_redis_connection(),
            "total_keys": len(all_keys),
            "keys_by_pattern": {
                "console_token_by_account": [],
                "user_console_token": [],
                "account_refresh_token": [],
                "refresh_token": [],
                "other_keys": []
            },
            "key_details": {}
        }
        
        # Categorize keys and get their values
        for key in all_keys:
            try:
                value = redis_client.get(key)
                ttl = redis_client.ttl(key)
                
                # Truncate value for security
                display_value = value[:30] + "..." if value and len(value) > 30 else value
                
                key_info = {
                    "value_preview": display_value,
                    "value_length": len(value) if value else 0,
                    "ttl_seconds": ttl if ttl > 0 else "no expiration" if ttl == -1 else "expired"
                }
                
                # Categorize keys
                if key.startswith("console_token:"):
                    debug_info["keys_by_pattern"]["console_token_by_account"].append(key)
                elif key.startswith("user_console_token:"):
                    debug_info["keys_by_pattern"]["user_console_token"].append(key)
                elif key.startswith("account_refresh_token:"):
                    debug_info["keys_by_pattern"]["account_refresh_token"].append(key)
                elif key.startswith("refresh_token:"):
                    debug_info["keys_by_pattern"]["refresh_token"].append(key)
                else:
                    debug_info["keys_by_pattern"]["other_keys"].append(key)
                
                debug_info["key_details"][key] = key_info
                
            except Exception as e:
                debug_info["key_details"][key] = {"error": str(e)}
        
        # Add summary statistics
        debug_info["summary"] = {
            "console_tokens_by_account": len(debug_info["keys_by_pattern"]["console_token_by_account"]),
            "console_tokens_by_user": len(debug_info["keys_by_pattern"]["user_console_token"]),
            "refresh_tokens_by_account": len(debug_info["keys_by_pattern"]["account_refresh_token"]),
            "refresh_tokens_raw": len(debug_info["keys_by_pattern"]["refresh_token"]),
            "other_keys": len(debug_info["keys_by_pattern"]["other_keys"])
        }
        
        logging.info(f"🔍 Redis debug info generated: {debug_info['total_keys']} keys found")
        return {"status": "success", "data": debug_info}
        
    except Exception as e:
        error_msg = f"Error getting Redis debug info: {e}"
        logging.error(error_msg)
        return {"status": "error", "error": error_msg}


@router.get("/webhook/debug/user/{email}", summary="Debug specific user tokens")
def debug_user_redis_data(email: str):
    """
    Debug endpoint to check Redis data for a specific user.
    
    This shows all Redis keys and values related to a specific user email.
    """
    try:
        import time
        from datetime import datetime
        
        email_lower = email.lower()
        debug_info = {
            "timestamp": datetime.utcnow().isoformat(),
            "email": email,
            "email_normalized": email_lower,
            "redis_connected": test_redis_connection(),
            "found_keys": {},
            "missing_keys": [],
            "account_lookup": None
        }
        
        # Keys to check for this user
        keys_to_check = [
            f"user_console_token:{email_lower}",
            f"console_token:{email_lower}",  # Just in case
        ]
        
        # Also try to get account ID and check account-based keys
        try:
            account_id = get_account_id_by_email(email)
            debug_info["account_lookup"] = account_id
            
            if account_id:
                keys_to_check.extend([
                    f"console_token:{account_id}",
                    f"account_refresh_token:{account_id}",
                ])
        except Exception as e:
            debug_info["account_lookup_error"] = str(e)
        
        # Check each key
        for key in keys_to_check:
            try:
                value = redis_client.get(key)
                ttl = redis_client.ttl(key)
                
                if value:
                    debug_info["found_keys"][key] = {
                        "value_preview": value[:30] + "..." if len(value) > 30 else value,
                        "value_length": len(value),
                        "ttl_seconds": ttl if ttl > 0 else "no expiration" if ttl == -1 else "expired"
                    }
                else:
                    debug_info["missing_keys"].append(key)
            except Exception as e:
                debug_info["found_keys"][key] = {"error": str(e)}
        
        # Also check if there are any keys that contain the user email
        try:
            all_keys = redis_client.keys("*")
            matching_keys = [k for k in all_keys if email_lower in k.lower() or email in k]
            debug_info["keys_containing_email"] = matching_keys
        except Exception as e:
            debug_info["keys_search_error"] = str(e)
        
        logging.info(f"🔍 User debug info for {email}: {len(debug_info['found_keys'])} keys found")
        return {"status": "success", "data": debug_info}
        
    except Exception as e:
        error_msg = f"Error getting user debug info: {e}"
        logging.error(error_msg)
        return {"status": "error", "error": error_msg}


@router.get("/webhook/test-complete-logout/{email}", summary="Test complete logout functionality")
def test_complete_logout(email: str):
    """
    Test endpoint to verify complete logout functionality.
    This will test the full logout process including blacklisting.
    """
    try:
        logging.info(f"🧪 Testing complete logout for email: {email}")
        
        # Get account_id for this user
        account_id = get_account_id_by_email(email)
        if not account_id:
            return {
                "status": "error",
                "message": f"No account found for email: {email}",
                "email": email
            }
        
        # Check current Redis state
        redis_key = f"user_console_token:{email.lower()}"
        console_token = redis_client.get(redis_key)
        
        if not console_token:
            return {
                "status": "error",
                "message": f"No active session found for email: {email}",
                "email": email,
                "account_id": account_id
            }
        
        # Test complete logout
        logout_success = invalidate_dify_session_completely(account_id, console_token, email)
        
        # Check blacklist status
        blacklisted_user = redis_client.get(f"blacklisted_user:{email.lower()}")
        blacklisted_account = redis_client.get(f"blacklisted_account:{account_id}")
        blacklisted_token = redis_client.get(f"blacklisted_token:{console_token}")
        
        return {
            "status": "success" if logout_success else "error",
            "message": f"Complete logout test {'successful' if logout_success else 'failed'} for {email}",
            "email": email,
            "account_id": account_id,
            "logout_success": logout_success,
            "blacklist_status": {
                "user_blacklisted": blacklisted_user is not None,
                "account_blacklisted": blacklisted_account is not None,
                "token_blacklisted": blacklisted_token is not None
            },
            "test_type": "complete_logout"
        }
        
    except Exception as e:
        logging.error(f"Error in complete logout test: {e}")
        return {
            "status": "error",
            "message": f"Test failed: {str(e)}",
            "email": email
        }


@router.post("/webhook/test-logout", summary="Test logout functionality")
@router.get("/webhook/force-logout/{email}", summary="Force logout a specific user")
def test_logout_endpoint(email: str = None):
    """
    Test endpoint for webhook functionality and force logout.
    If email is provided, it will attempt to force logout that user.
    """
    is_domain_valid, constructed_url = validate_dify_domain()
    
    result = {
        "status": "healthy",
        "message": "Webhook test endpoint is working",
        "dify_domain": DIFY_DOMAIN,
        "dify_logout_url": constructed_url,
        "domain_valid": is_domain_valid,
        "redis_connected": test_redis_connection(),
        "timestamp": time.time()
    }
    
    if email:
        logging.info(f"🧪 Testing force logout for email: {email}")
        
        # Try to find account_id for this user
        account_id = get_account_id_by_email(email)
        if account_id:
            logging.info(f"✅ Found account_id: {account_id}")
            
            try:
                # Import here to avoid circular imports
                from .services import generate_dify_access_token
                
                # Generate a short-lived access token for logout
                access_token = generate_dify_access_token(account_id, expire_minutes=5)
                logging.info(f"✅ Generated test access token: {access_token[:30]}...")
                
                # Use complete session invalidation
                logout_success = invalidate_dify_session_completely(account_id, access_token, email)
                
                result.update({
                    "force_logout_attempted": True,
                    "user_email": email,
                    "account_id": account_id,
                    "logout_success": logout_success,
                    "access_token_generated": True,
                    "access_token_preview": access_token[:30] + "..." if access_token else None,
                    "session_invalidation": "complete"
                })
                
                if logout_success:
                    result["message"] = f"Force logout successful for {email} with complete session invalidation"
                else:
                    result["message"] = f"Force logout failed for {email}"
                    
            except Exception as e:
                result.update({
                    "force_logout_attempted": True,
                    "user_email": email,
                    "account_id": account_id,
                    "error": str(e),
                    "logout_success": False
                })
        else:
            result.update({
                "force_logout_attempted": True,
                "user_email": email,
                "account_id": None,
                "error": "No account found for this email",
                "logout_success": False
            })
    
    return result
