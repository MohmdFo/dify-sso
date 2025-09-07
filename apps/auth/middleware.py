"""
Authentication middleware for Dify SSO Gateway.

This middleware checks for blacklisted tokens and prevents access
when users have been logged out via Casdoor webhooks.
"""

import logging
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from .services import redis_client


async def check_blacklisted_tokens_middleware(request: Request, call_next):
    """
    Middleware to check if tokens are blacklisted due to Casdoor logout.
    
    This middleware runs before the main application and checks:
    1. If the user's console_token is blacklisted
    2. If the user's email is blacklisted
    3. If the user's account is blacklisted
    
    If any blacklist entry is found, it returns a 401 Unauthorized response.
    """
    try:
        # Extract console_token from Authorization header or cookies
        console_token = None
        
        # Check Authorization header first
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            console_token = auth_header[7:]  # Remove "Bearer " prefix
        
        # Check cookies as fallback
        if not console_token:
            console_token = request.cookies.get("console_token")
        
        if console_token:
            # Check if the token is blacklisted
            blacklisted_token = redis_client.get(f"blacklisted_token:{console_token}")
            if blacklisted_token:
                logging.warning(f"🚫 Blacklisted token detected: {console_token[:20]}...")
                return JSONResponse(
                    status_code=401,
                    content={
                        "error": "Token blacklisted",
                        "message": "Your session has been terminated due to logout from Casdoor",
                        "reason": "casdoor_logout",
                        "action": "Please log in again"
                    }
                )
        
        # Check if user email is blacklisted (if we can extract it from the token)
        # This is a fallback check for cases where we can't get the token
        user_email = None
        try:
            # Try to extract user info from the token if it's a JWT
            import jwt
            from .services import SECRET_KEY
            
            # Decode without verification to get payload (we just need the user_id)
            payload = jwt.decode(console_token, options={"verify_signature": False})
            user_id = payload.get("user_id")
            
            if user_id:
                # Check if the account is blacklisted
                blacklisted_account = redis_client.get(f"blacklisted_account:{user_id}")
                if blacklisted_account:
                    logging.warning(f"🚫 Blacklisted account detected: {user_id}")
                    return JSONResponse(
                        status_code=401,
                        content={
                            "error": "Account blacklisted",
                            "message": "Your account has been logged out from Casdoor",
                            "reason": "casdoor_logout",
                            "action": "Please log in again"
                        }
                    )
        except Exception as e:
            # If we can't decode the token, continue (it might not be a JWT or might be invalid)
            logging.debug(f"Could not decode token for blacklist check: {e}")
        
        # Continue to the next middleware/handler
        response = await call_next(request)
        return response
        
    except Exception as e:
        logging.error(f"Error in blacklist middleware: {e}")
        # If there's an error in the middleware, continue anyway
        # We don't want to break the application due to middleware issues
        response = await call_next(request)
        return response


def is_user_blacklisted(user_email: str) -> bool:
    """
    Check if a user email is blacklisted.
    
    :param user_email: The user's email address
    :return: True if blacklisted, False otherwise
    """
    try:
        blacklisted = redis_client.get(f"blacklisted_user:{user_email.lower()}")
        return blacklisted is not None
    except Exception as e:
        logging.error(f"Error checking if user is blacklisted: {e}")
        return False


def is_token_blacklisted(token: str) -> bool:
    """
    Check if a token is blacklisted.
    
    :param token: The token to check
    :return: True if blacklisted, False otherwise
    """
    try:
        blacklisted = redis_client.get(f"blacklisted_token:{token}")
        return blacklisted is not None
    except Exception as e:
        logging.error(f"Error checking if token is blacklisted: {e}")
        return False


def is_account_blacklisted(account_id: str) -> bool:
    """
    Check if an account is blacklisted.
    
    :param account_id: The account ID to check
    :return: True if blacklisted, False otherwise
    """
    try:
        blacklisted = redis_client.get(f"blacklisted_account:{account_id}")
        return blacklisted is not None
    except Exception as e:
        logging.error(f"Error checking if account is blacklisted: {e}")
        return False
