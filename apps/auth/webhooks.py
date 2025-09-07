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
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from .services import redis_client, DATABASE_URL
from sqlalchemy import create_engine
from sqlalchemy.ext.automap import automap_base
from sqlalchemy.orm import sessionmaker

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
            logging.info(f"✅ Dify logout API returned 200 OK")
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


def extract_user_identifier(payload: CasdoorWebhookPayload) -> str:
    """
    Extract user identifier from Casdoor webhook payload.
    
    :param payload: The webhook payload
    :return: User identifier (email, username, or user field)
    """
    # Try multiple fields to find user identifier
    extended_user = payload.extendedUser or {}
    logging.warning(f"Exxtended user: {extended_user}")
    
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
        raise HTTPException(status_code=400, detail="Unable to identify user from webhook payload")
    
    logging.info(f"Extracted user identifier: {user_identifier}")
    return user_identifier


@router.post("/webhook", summary="Handle Casdoor webhooks")
async def handle_casdoor_webhook(request: Request):
    """
    Handle incoming webhooks from Casdoor.
    
    This endpoint receives webhook events from Casdoor, particularly logout events,
    and synchronizes the logout with Dify by calling Dify's logout API.
    
    The webhook will look for the console_token in the user's cookies (if available)
    and use it to call Dify's logout endpoint with the exact same token.
    
    Expected webhook payload format from Casdoor:
    {
        "id": 9078,
        "owner": "built-in",
        "name": "68f55b28-7380-46b1-9bde-64fe1576e3b3",
        "createdTime": "2022-01-01T01:03:42+08:00",
        "organization": "built-in",
        "clientIp": "159.89.126.192",
        "user": "admin",
        "method": "POST",
        "requestUri": "/api/logout",
        "action": "logout",
        "isTriggered": false,
        "object": "...",
        "extendedUser": {
            "name": "admin",
            "email": "admin@example.com",
            "displayName": "Admin"
        }
    }
    """
    try:
        # Parse the webhook payload
        payload_data = await request.json()
        logging.info(f"🔔 Received Casdoor webhook: {payload_data}")
        
        # Validate payload structure
        try:
            payload = CasdoorWebhookPayload(**payload_data)
        except Exception as e:
            logging.error(f"❌ Invalid webhook payload structure: {e}")
            raise HTTPException(status_code=400, detail=f"Invalid payload structure: {str(e)}")
        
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
        console_token = redis_client.get(f"user_console_token:{user_identifier.lower()}")
        
        if console_token:
            logging.info(f"✅ Found console_token in Redis for user {user_identifier}: {console_token[:30]}...")
            
            # Call Dify logout endpoint directly with the console_token
            logging.info(f"� Calling Dify logout API with console_token for user {user_identifier}")
            logout_success = call_dify_logout(console_token)
            logging.info(f"🎯 Dify logout result: {'SUCCESS' if logout_success else 'FAILED'}")
            
            if logout_success:
                # Optional: Clean up any Redis tokens if they exist
                logging.info(f"🧹 Checking for tokens to clean up for user {user_identifier}")
                tokens = get_user_tokens_from_redis(user_identifier)
                if tokens:
                    refresh_token = tokens.get('refresh_token')
                    account_id = tokens.get('account_id')
                    if refresh_token and account_id:
                        logging.info(f"🧹 Cleaning up Redis tokens for account {account_id}")
                        cleanup_user_tokens(account_id, refresh_token)
                        logging.info(f"✅ Token cleanup completed")
                else:
                    logging.info(f"ℹ️  No Redis tokens to clean up")
                
                logging.info(f"🎉 Successfully logged out user {user_identifier} from Dify using console_token")
                return {
                    "status": "success",
                    "message": f"User {user_identifier} logged out successfully from Dify using console_token",
                    "user": user_identifier,
                    "token_source": "console_token_from_redis"
                }
            else:
                logging.error(f"❌ Failed to logout user {user_identifier} from Dify using console_token")
                return {
                    "status": "error",
                    "message": f"Failed to logout from Dify using console_token",
                    "user": user_identifier,
                    "token_source": "console_token_from_redis"
                }
        else:
            logging.warning(f"⚠️  No console_token found in Redis for user {user_identifier}")
            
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
                    return {
                        "status": "warning", 
                        "message": "No console_token in cookies and no active session found for user",
                        "user": user_identifier,
                        "token_source": "none"
                    }
                    
                logging.info(f"✅ Found account ID via direct lookup: {account_id}")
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
                
                # Call Dify logout endpoint
                logging.info(f"📞 Calling Dify logout API with generated token for user {user_identifier}")
                logout_success = call_dify_logout(access_token)
                logging.info(f"🎯 Dify logout result: {'SUCCESS' if logout_success else 'FAILED'}")
                
                if logout_success:
                    # Clean up tokens from Redis (only if we had tokens)
                    if tokens:
                        refresh_token = tokens.get('refresh_token')
                        if refresh_token:
                            logging.info(f"🧹 Cleaning up tokens for account {account_id}")
                            cleanup_user_tokens(account_id, refresh_token)
                            logging.info(f"✅ Token cleanup completed")
                        else:
                            logging.info(f"ℹ️  No refresh token to clean up")
                    else:
                        logging.info(f"ℹ️  No session tokens to clean up (direct logout)")
                    
                    session_status = "active session" if tokens else "no active session"
                    logging.info(f"🎉 Successfully processed fallback logout for user {user_identifier} ({session_status})")
                    return {
                        "status": "success",
                        "message": f"User {user_identifier} logged out successfully from Dify using fallback token ({session_status})",
                        "user": user_identifier,
                        "account_id": account_id,
                        "had_session": bool(tokens),
                        "token_source": "generated_fallback"
                    }
                else:
                    session_status = "with session" if tokens else "without session"
                    logging.error(f"❌ Failed to logout user {user_identifier} from Dify ({session_status})")
                    return {
                        "status": "error",
                        "message": f"Failed to logout from Dify ({session_status})",
                        "user": user_identifier,
                        "account_id": account_id,
                        "token_source": "generated_fallback"
                    }
            else:
                logging.error(f"❌ No account_id found for user {user_identifier}")
                return {
                    "status": "error",
                    "message": "User account not found",
                    "user": user_identifier,
                    "token_source": "none"
                }
            
    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except Exception as e:
        logging.exception(f"Unexpected error in webhook handler: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/webhook/test", summary="Test webhook endpoint")
def test_webhook():
    """
    Test endpoint to verify webhook functionality.
    
    This endpoint can be used to test if the webhook system is working correctly.
    """
    is_domain_valid, constructed_url = validate_dify_domain()
    
    return {
        "status": "healthy",
        "message": "Webhook endpoint is working",
        "dify_domain": DIFY_DOMAIN,
        "dify_logout_url": constructed_url,
        "domain_valid": is_domain_valid,
        "redis_connected": test_redis_connection()
    }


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


@router.post("/webhook/test-logout", summary="Test logout functionality")
async def test_logout(request: Request):
    """
    Test endpoint to manually trigger a logout flow.
    
    This endpoint will:
    1. First check for console_token in cookies
    2. If found, use it directly for logout
    3. If not found, fall back to the old method (payload-based)
    
    Expected payload (only needed if no console_token in cookies):
    {
        "user": "test@example.com",
        "account_id": "some-account-id"  // optional
    }
    """
    try:
        import time
        
        # Check for console_token in cookies first
        console_token = request.cookies.get('console_token')
        
        if console_token:
            logging.info(f"🍪 Found console_token in cookies: {console_token[:30]}...")
            
            # Call Dify logout endpoint directly
            logging.info(f"📞 Calling Dify logout API with console_token from cookies")
            logout_success = call_dify_logout(console_token)
            logging.info(f"🎯 Dify logout result: {'SUCCESS' if logout_success else 'FAILED'}")
            
            result = {
                "status": "success" if logout_success else "error",
                "message": f"Test logout {'succeeded' if logout_success else 'failed'} using console_token from cookies",
                "token_source": "console_token_from_cookies",
                "token_preview": console_token[:30] + "...",
                "timestamp": time.time()
            }
            
            return result
        
        # Fallback: Use payload method
        logging.info(f"⚠️  No console_token in cookies, falling back to payload-based logout")
        
        payload_data = await request.json()
        logging.info(f"🧪 Test logout request: {payload_data}")
        
        user_identifier = payload_data.get("user")
        if not user_identifier:
            return {"status": "error", "error": "Missing 'user' field in payload"}
        
        # Create a mock payload for testing
        mock_payload = CasdoorWebhookPayload(
            id=9999,
            owner="test",
            name="test-logout",
            createdTime="2023-01-01T00:00:00+00:00",
            organization="test",
            clientIp="127.0.0.1",
            user=user_identifier,
            method="POST",
            requestUri="/api/logout",
            action="logout",
            isTriggered=True,
            object="test-object",
            extendedUser={
                "email": user_identifier,
                "name": user_identifier.split("@")[0] if "@" in user_identifier else user_identifier
            }
        )
        
        # Extract user identifier
        extracted_user = extract_user_identifier(mock_payload)
        logging.info(f"👤 Extracted user identifier: {extracted_user}")
        
        # Get user tokens from Redis
        tokens = get_user_tokens_from_redis(extracted_user)
        account_id = payload_data.get("account_id") or (tokens.get('account_id') if tokens else None)
        
        if not account_id and not tokens:
            # Try direct lookup
            account_id = get_account_id_by_email(extracted_user)
        
        if not account_id:
            return {
                "status": "error", 
                "error": f"No account found for {extracted_user}",
                "token_source": "payload_fallback"
            }
        
        # Generate access token
        from .services import generate_dify_access_token
        access_token = generate_dify_access_token(account_id, expire_minutes=5)
        
        # Test logout
        logout_success = call_dify_logout(access_token)
        
        result = {
            "status": "success" if logout_success else "error",
            "message": f"Test logout {'succeeded' if logout_success else 'failed'} using generated token",
            "user": extracted_user,
            "account_id": account_id,
            "token_source": "generated_fallback",
            "generated_token_preview": access_token[:30] + "...",
            "had_redis_session": bool(tokens),
            "timestamp": time.time()
        }
        
        return result
        
    except Exception as e:
        logging.exception(f"Error in test logout: {e}")
        return {"status": "error", "error": str(e), "timestamp": time.time()}
        data = await request.json()
        user_identifier = data.get('user')
        account_id = data.get('account_id')
        
        if not user_identifier:
            raise HTTPException(status_code=400, detail="User identifier required")
        
        # If account_id is provided, use it directly
        if account_id:
            from .services import generate_dify_access_token
            access_token = generate_dify_access_token(account_id, expire_minutes=5)
            logout_success = call_dify_logout(access_token)
            
            return {
                "status": "success" if logout_success else "failed",
                "message": f"Test logout for user {user_identifier}",
                "dify_logout_called": logout_success
            }
        else:
            # Try to find tokens in Redis
            tokens = get_user_tokens_from_redis(user_identifier)
            if not tokens:
                return {
                    "status": "error",
                    "message": f"No tokens found for user {user_identifier}"
                }
            
            account_id = tokens.get('account_id')
            if account_id:
                from .services import generate_dify_access_token
                access_token = generate_dify_access_token(account_id, expire_minutes=5)
                logout_success = call_dify_logout(access_token)
                
                return {
                    "status": "success" if logout_success else "failed",
                    "message": f"Test logout for user {user_identifier}",
                    "dify_logout_called": logout_success,
                    "account_id": account_id
                }
            else:
                return {
                    "status": "error",
                    "message": "Invalid account_id in tokens"
                }
        
    except Exception as e:
        logging.exception(f"Error in test logout: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/webhook/test-cookie-logout", summary="Test logout using console_token from cookies")
async def test_cookie_logout(request: Request):
    """
    Test endpoint to verify logout using console_token from cookies.
    
    This endpoint simulates the exact flow that happens when Casdoor webhook
    is called with the user's browser cookies containing console_token.
    
    To test this:
    1. Make sure you're logged into Dify (have console_token cookie)
    2. Call this endpoint from the browser or with cookies
    """
    try:
        import time
        
        # Extract console_token from cookies
        console_token = request.cookies.get('console_token')
        refresh_token_cookie = request.cookies.get('refresh_token')
        
        if not console_token:
            return {
                "status": "error",
                "message": "No console_token found in cookies. Make sure you're logged into Dify first.",
                "cookies_found": list(request.cookies.keys()),
                "timestamp": time.time()
            }
        
        logging.info(f"🍪 Testing logout with console_token: {console_token[:30]}...")
        
        # Call Dify logout endpoint directly with the console_token
        logout_success = call_dify_logout(console_token)
        
        result = {
            "status": "success" if logout_success else "error",
            "message": f"Cookie-based logout {'succeeded' if logout_success else 'failed'}",
            "console_token_preview": console_token[:30] + "...",
            "has_refresh_token_cookie": bool(refresh_token_cookie),
            "refresh_token_preview": refresh_token_cookie[:20] + "..." if refresh_token_cookie else None,
            "cookies_found": list(request.cookies.keys()),
            "logout_success": logout_success,
            "timestamp": time.time()
        }
        
        logging.info(f"🧪 Cookie logout test result: {result}")
        return result
        
    except Exception as e:
        logging.exception(f"Error in cookie logout test: {e}")
        return {"status": "error", "error": str(e), "timestamp": time.time()}


@router.get("/webhook/debug/environment", summary="Debug environment configuration")
async def debug_environment():
    """Debug endpoint to check environment configuration"""
    try:
        from datetime import datetime
        is_valid, logout_url = validate_dify_domain()
        
        env_info = {
            "DIFY_DOMAIN": DIFY_DOMAIN,
            "logout_url": logout_url,
            "url_is_valid": is_valid,
            "environment": os.environ.get("ENVIRONMENT", "unknown"),
            "redis_url": redis_client.connection_pool.connection_kwargs.get("host", "unknown"),
            "timestamp": datetime.utcnow().isoformat()
        }
        
        logging.info(f"🔍 Environment debug info: {env_info}")
        return {"status": "success", "data": env_info}
    
    except Exception as e:
        error_msg = f"Error getting environment info: {e}"
        logging.error(error_msg)
        return {"status": "error", "error": error_msg}


@router.get("/webhook/debug/test-dify-logout/{email}", summary="Test Dify logout directly")
async def test_dify_logout(email: str):
    """Test Dify logout by simulating a browser request"""
    try:
        import time
        
        logging.info(f"🧪 Testing Dify logout for {email}")
        
        # Get account and generate token
        account_id = get_account_id_by_email(email)
        if not account_id:
            return {
                "status": "error", 
                "error": f"No account found for {email}"
            }
        
        # Generate access token
        from .services import generate_dify_access_token
        access_token = generate_dify_access_token(account_id, expire_minutes=5)
        
        # Test Dify logout with different approaches
        is_valid, logout_url = validate_dify_domain()
        
        if not is_valid:
            return {
                "status": "error",
                "error": f"Invalid logout URL: {logout_url}"
            }
        
        import requests
        
        # Test 1: Simple GET request (current approach)
        try:
            start_time = time.time()
            response1 = requests.get(
                logout_url,
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=30
            )
            duration1 = time.time() - start_time
            
            test1_result = {
                "method": "GET with Bearer token",
                "status_code": response1.status_code,
                "duration_ms": int(duration1 * 1000),
                "headers": dict(response1.headers),
                "response_text": response1.text[:500] if response1.text else None,
                "success": response1.status_code in [200, 302, 204]
            }
        except Exception as e:
            test1_result = {
                "method": "GET with Bearer token",
                "error": str(e),
                "success": False
            }
        
        # Test 2: POST request with Bearer token
        try:
            start_time = time.time()
            response2 = requests.post(
                logout_url,
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=30
            )
            duration2 = time.time() - start_time
            
            test2_result = {
                "method": "POST with Bearer token",
                "status_code": response2.status_code,
                "duration_ms": int(duration2 * 1000),
                "headers": dict(response2.headers),
                "response_text": response2.text[:500] if response2.text else None,
                "success": response2.status_code in [200, 302, 204]
            }
        except Exception as e:
            test2_result = {
                "method": "POST with Bearer token",
                "error": str(e),
                "success": False
            }
        
        # Test 3: GET with browser-like headers and session
        try:
            session = requests.Session()
            session.headers.update({
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.5",
                "Accept-Encoding": "gzip, deflate, br",
                "Connection": "keep-alive",
                "Upgrade-Insecure-Requests": "1",
            })
            
            # First try to establish a session by accessing the main page
            base_url = logout_url.replace("/console/api/logout", "")
            
            start_time = time.time()
            response3 = session.get(
                logout_url,
                timeout=30,
                allow_redirects=True
            )
            duration3 = time.time() - start_time
            
            test3_result = {
                "method": "GET with browser session",
                "status_code": response3.status_code,
                "duration_ms": int(duration3 * 1000),
                "headers": dict(response3.headers),
                "response_text": response3.text[:500] if response3.text else None,
                "success": response3.status_code in [200, 302, 204],
                "final_url": response3.url
            }
        except Exception as e:
            test3_result = {
                "method": "GET with browser session",
                "error": str(e),
                "success": False
            }
        
        result = {
            "status": "success",
            "email": email,
            "account_id": account_id,
            "logout_url": logout_url,
            "access_token_preview": access_token[:30] + "...",
            "tests": [test1_result, test2_result, test3_result],
            "any_success": any([test1_result.get("success"), test2_result.get("success"), test3_result.get("success")]),
            "timestamp": time.time()
        }
        
        logging.info(f"🧪 Dify logout test completed for {email}: {result}")
        return result
        
    except Exception as e:
        error_msg = f"Error testing Dify logout: {e}"
        logging.error(error_msg)
        return {"status": "error", "error": error_msg}


@router.get("/webhook/debug/{email}", summary="Debug user tokens")
def debug_user_tokens(email: str):
    """
    Debug endpoint to check user tokens and database records.
    
    This endpoint helps troubleshoot why a user's logout might not be working.
    """
    try:
        debug_info = {
            "email": email,
            "timestamp": time.time(),
        }
        
        # Check database for user account
        logging.info(f"🔍 Debug: Looking up account for {email}")
        account_id = get_account_id_by_email(email)
        debug_info["account_found"] = account_id is not None
        debug_info["account_id"] = account_id
        
        if account_id:
            # Check Redis for tokens
            refresh_token = redis_client.get(f"account_refresh_token:{account_id}")
            debug_info["redis_refresh_token_found"] = refresh_token is not None
            if refresh_token:
                debug_info["refresh_token_preview"] = refresh_token[:20] + "..."
            
            # Check if reverse mapping exists
            if refresh_token:
                reverse_mapping = redis_client.get(f"refresh_token:{refresh_token}")
                debug_info["redis_reverse_mapping"] = reverse_mapping == account_id
        
        # Check all Redis keys for debugging
        all_account_keys = redis_client.keys("account_refresh_token:*")
        all_refresh_keys = redis_client.keys("refresh_token:*")
        debug_info["total_account_tokens"] = len(all_account_keys)
        debug_info["total_refresh_tokens"] = len(all_refresh_keys)
        
        # Test token generation
        if account_id:
            from .services import generate_dify_access_token
            try:
                test_token = generate_dify_access_token(account_id, expire_minutes=5)
                debug_info["token_generation_works"] = True
                debug_info["test_token_preview"] = test_token[:30] + "..."
            except Exception as e:
                debug_info["token_generation_works"] = False
                debug_info["token_generation_error"] = str(e)
        
        # Test Dify URL construction
        is_valid, constructed_url = validate_dify_domain()
        debug_info["dify_url_valid"] = is_valid
        debug_info["dify_logout_url"] = constructed_url
        
        return debug_info
        
    except Exception as e:
        logging.exception(f"Error in debug endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/webhook/debug/redis", summary="Debug Redis tokens")
def debug_redis_tokens():
    """
    Debug endpoint to see all tokens in Redis.
    
    This helps understand what tokens are actually stored.
    """
    try:
        # Get all account refresh tokens
        account_keys = redis_client.keys("account_refresh_token:*")
        refresh_keys = redis_client.keys("refresh_token:*")
        
        account_tokens = {}
        for key in account_keys:
            account_id = key.split(":")[-1]
            token = redis_client.get(key)
            if token:
                account_tokens[account_id] = token[:20] + "..."
        
        refresh_tokens = {}
        for key in refresh_keys:
            token = key.split(":")[-1]
            account_id = redis_client.get(key)
            if account_id:
                refresh_tokens[token[:20] + "..."] = account_id
        
        return {
            "total_account_tokens": len(account_keys),
            "total_refresh_tokens": len(refresh_keys),
            "account_tokens": account_tokens,
            "refresh_tokens": refresh_tokens,
            "redis_info": {
                "connected": test_redis_connection(),
                "keys_pattern_account": "account_refresh_token:*",
                "keys_pattern_refresh": "refresh_token:*"
            }
        }
        
    except Exception as e:
        logging.exception(f"Error in Redis debug endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/webhook/debug/simulate-login", summary="Simulate login token creation")
async def simulate_login_tokens(request: Request):
    """
    Debug endpoint to simulate token creation for testing.
    
    Expected payload:
    {
        "email": "test@example.com",
        "account_id": "some-account-id"  // optional, will look up if not provided
    }
    """
    try:
        data = await request.json()
        email = data.get('email')
        account_id = data.get('account_id')
        
        if not email:
            raise HTTPException(status_code=400, detail="Email is required")
        
        # Look up account_id if not provided
        if not account_id:
            account_id = get_account_id_by_email(email)
            if not account_id:
                raise HTTPException(status_code=404, detail=f"No account found for email: {email}")
        
        # Import token generation functions
        from .services import generate_dify_refresh_token, generate_dify_access_token
        
        logging.info(f"🧪 Simulating token creation for account {account_id}")
        
        # Generate tokens (same as during login)
        access_token = generate_dify_access_token(account_id, expire_minutes=60)
        refresh_token = generate_dify_refresh_token(account_id)
        
        # Verify tokens were stored
        stored_refresh = redis_client.get(f"account_refresh_token:{account_id}")
        reverse_mapping = redis_client.get(f"refresh_token:{refresh_token}")
        
        return {
            "status": "success",
            "account_id": account_id,
            "email": email,
            "access_token_preview": access_token[:30] + "...",
            "refresh_token_preview": refresh_token[:20] + "...",
            "redis_storage": {
                "account_key_stored": stored_refresh is not None,
                "reverse_mapping_stored": reverse_mapping is not None,
                "stored_token_matches": stored_refresh == refresh_token if stored_refresh else False,
                "reverse_mapping_matches": reverse_mapping == account_id if reverse_mapping else False
            }
        }
        
    except Exception as e:
        logging.exception(f"Error in simulate login: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/webhook/debug/test-dify-logout", summary="Test direct Dify logout call")
async def test_dify_logout_direct(request: Request):
    """
    Test endpoint to directly call Dify logout API and see the detailed response.
    
    Expected payload:
    {
        "email": "test@example.com",
        "include_cookies": false  // optional, tries to include browser cookies
    }
    """
    try:
        data = await request.json()
        email = data.get('email')
        include_cookies = data.get('include_cookies', False)
        
        if not email:
            raise HTTPException(status_code=400, detail="Email is required")
        
        # Look up account and generate token
        account_id = get_account_id_by_email(email)
        if not account_id:
            raise HTTPException(status_code=404, detail=f"No account found for email: {email}")
        
        from .services import generate_dify_access_token
        access_token = generate_dify_access_token(account_id, expire_minutes=5)
        
        # Construct the correct URL
        if DIFY_DOMAIN.startswith(("http://", "https://")):
            dify_logout_url = f"{DIFY_DOMAIN}/console/api/logout"
        else:
            dify_logout_url = f"https://{DIFY_DOMAIN}/console/api/logout"
        
        # Prepare headers exactly like browser
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "*/*",
            "Accept-Encoding": "gzip, deflate, br, zstd", 
            "Accept-Language": "en-US,en;q=0.9",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
            "Sec-Ch-Ua": '"Chromium";v="140", "Not=A?Brand";v="24", "Google Chrome";v="140"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"macOS"',
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors", 
            "Sec-Fetch-Site": "same-origin",
            "Priority": "u=1, i"
        }
        
        # Add cookies if requested
        cookies = {}
        if include_cookies:
            cookies["console_token"] = access_token
            cookies["locale"] = "fa-IR"
        
        logging.info(f"🧪 Testing direct Dify logout call")
        logging.info(f"   URL: {dify_logout_url}")
        logging.info(f"   Token: {access_token[:30]}...")
        logging.info(f"   Include Cookies: {include_cookies}")
        
        try:
            response = requests.get(
                dify_logout_url, 
                headers=headers, 
                cookies=cookies if cookies else None,
                timeout=30,
                allow_redirects=False
            )
            
            response_data = {
                "status": "completed",
                "url": dify_logout_url,
                "method": "GET",
                "status_code": response.status_code,
                "headers": dict(response.headers),
                "cookies_sent": cookies,
                "response_text": response.text,
                "response_size": len(response.text),
                "successful": response.status_code == 200
            }
            
            # Try to parse JSON if possible
            try:
                response_data["response_json"] = response.json()
            except:
                response_data["response_json"] = None
                
            return response_data
            
        except requests.exceptions.RequestException as e:
            return {
                "status": "error",
                "url": dify_logout_url,
                "error": str(e),
                "error_type": type(e).__name__
            }
        
    except Exception as e:
        logging.exception(f"Error in direct Dify logout test: {e}")
        raise HTTPException(status_code=500, detail=str(e))
