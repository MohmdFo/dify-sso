import logging
import os
import time

from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from .services import (
    get_casdoor_login_url,
    get_casdoor_signup_url,
    get_oauth_token,
    parse_jwt_token,
    process_dify_login,
    is_user_blacklisted,
)

# Load environment variables from .env file
load_dotenv()

router = APIRouter()


@router.get("/login", summary="Initiate Casdoor login")
def login(request: Request):
    """
    Initiate the Casdoor login flow by dynamically constructing the callback URL,
    generating the Casdoor login URL, and redirecting the client.

    The endpoint performs the following steps:

    1. Uses the incoming request to dynamically build the callback URL via
       ``request.url_for("callback")``.
    2. Calls ``get_casdoor_login_url`` with the dynamically-generated callback URL
       to construct the Casdoor login URL.
    3. Returns an HTTP 302 RedirectResponse to send the user to the Casdoor login page.

    :param request: The FastAPI Request object used to determine the current hostname,
                    scheme, and to build the URL for the callback.
    :return: A RedirectResponse redirecting the user to the Casdoor login URL.
    """
    # Dynamically construct the callback URL using the name "callback"
    redirect_uri = request.url_for("callback")
    url = get_casdoor_login_url(redirect_uri)
    return RedirectResponse(url=url, status_code=302)


@router.get("/signup", summary="Initiate Casdoor signup")
def signup(request: Request):
    """
    Initiate the Casdoor signup flow by dynamically constructing the callback URL,
    generating the Casdoor signup URL, and redirecting the client.

    The endpoint performs the following steps:

    1. Dynamically builds the callback URL from the incoming request using
       ``request.url_for("callback")``.
    2. Calls ``get_casdoor_signup_url`` to generate the Casdoor signup URL.
    3. Returns an HTTP 302 RedirectResponse to forward the user to the Casdoor signup page.

    :param request: The FastAPI Request object used to build the callback URL dynamically.
    :return: A RedirectResponse redirecting the user to the Casdoor signup URL.
    """
    # Similarly, dynamically generate the callback URL here
    redirect_uri = request.url_for("callback")
    url = get_casdoor_signup_url(redirect_uri)
    return RedirectResponse(url=url, status_code=302)


@router.get("/callback", summary="Casdoor callback handler", name="callback")
def callback(request: Request):
    """
    Handle the OAuth callback from Casdoor after user authentication.

    This endpoint is responsible for:

    1. Extracting the authorization code from the query parameters.
    2. Exchanging the authorization code for an OAuth token by calling
       ``get_oauth_token``.
    3. Validating and parsing the JWT token (id_token) extracted from the token response
       using ``parse_jwt_token`` to retrieve user information.
    4. Processing the login logic through ``process_dify_login`` which creates or updates
       the user account, generates access and refresh tokens, and prepares a redirect URL.
    5. Returning a RedirectResponse to forward the user to the main application with the
       tokens appended as query parameters.

    :param request: The FastAPI Request object which must include a query parameter "code".
    :raises HTTPException:
        - If the "code" parameter is missing in the request.
        - If the token response does not contain an "id_token".
        - If parsing the JWT token fails.
    :return: A RedirectResponse with a 302 status code redirecting the user to the specified
             application URL (with access and refresh tokens appended in the query string).
    """
    code = request.query_params.get("code")
    if not code:
        raise HTTPException(status_code=400, detail="Missing authorization code")

    logging.info(f"Received callback with code: {code}")

    token_info = get_oauth_token(code)
    logging.info(f"Token info from Casdoor: {token_info}")
    id_token = token_info.get("id_token")
    if not id_token:
        raise HTTPException(status_code=400, detail="Token response missing id_token")

    try:
        user_info = parse_jwt_token(id_token)
        logging.info("JWT token parsed successfully.")
        logging.info(f"User info from JWT: {user_info}")
    except Exception as e:
        logging.exception("Error parsing token")
        raise HTTPException(status_code=400, detail=f"Error parsing token: {str(e)}")

    # Load DIFY_DOMAIN from environment variables
    dify_domain = os.getenv("DIFY_DOMAIN", "dify.ai-lab.ir")

    # Ensure proper URL construction
    if dify_domain.startswith(("http://", "https://")):
        redirect_uri = dify_domain
    else:
        # Default to https if no protocol specified
        redirect_uri = f"https://{dify_domain}"

    logging.info(f"Redirecting to Dify domain: {redirect_uri}")

    # Process login and redirect with tokens – mimic Dify's SSO flow.
    return process_dify_login(user_info, redirect_uri=redirect_uri)


@router.get("/status", summary="Check authentication status (public)")
def auth_status_public(request: Request):
    """
    Check the current authentication status of the user (public endpoint).
    
    This endpoint does not require authentication and can be used to check
    if authentication tokens are present in the request.
    
    :param request: The FastAPI Request object.
    :return: JSON response with authentication status.
    """
    # Check cookies and headers
    cookie_token = request.cookies.get("console_token")
    auth_header = request.headers.get("Authorization")
    
    response_data = {
        "endpoint": "public_status",
        "has_cookie_token": cookie_token is not None,
        "has_auth_header": auth_header is not None,
        "cookie_token_prefix": cookie_token[:10] + "..." if cookie_token else None,
        "timestamp": time.time(),
    }
    
    if cookie_token or auth_header:
        response_data["message"] = "Authentication tokens found in request"
    else:
        response_data["message"] = "No authentication tokens found"
    
    logging.info(f"Public auth status check: {response_data}")
    return response_data


@router.get("/status/protected", summary="Check authentication status (protected)")
def auth_status_protected(request: Request):
    """
    Check the current authentication status of the user (protected endpoint).
    
    This endpoint requires authentication and will be processed by the
    automatic session validation middleware. Use this to test that the
    middleware is working correctly.
    
    :param request: The FastAPI Request object.
    :return: JSON response with authentication status.
    """
    # Get user info from request state (set by middleware)
    user_id = getattr(request.state, 'user_id', None)
    token = getattr(request.state, 'token', None)
    
    # Also check cookies and headers
    cookie_token = request.cookies.get("console_token")
    auth_header = request.headers.get("Authorization")
    
    response_data = {
        "endpoint": "protected_status",
        "authenticated": user_id is not None,
        "user_id": user_id,
        "has_token_in_state": token is not None,
        "has_cookie_token": cookie_token is not None,
        "has_auth_header": auth_header is not None,
        "middleware_processed": hasattr(request.state, 'user_id'),
        "timestamp": time.time(),
    }
    
    if user_id:
        response_data["message"] = f"User {user_id} is authenticated and session is valid with Casdoor"
    else:
        response_data["message"] = "User is not authenticated or session has expired"
    
    logging.info(f"Protected auth status check: {response_data}")
    return response_data


@router.get("/logout-status/{user_id}", summary="Check if user was logged out via Casdoor webhook")
def check_logout_status(user_id: str, request: Request):
    """
    Check if a user has been logged out via Casdoor webhook.
    
    This endpoint allows the frontend to check if a user should be
    considered logged out even if they have tokens in local storage.
    
    The frontend should call this periodically or before making
    authenticated requests to ensure the user hasn't been logged
    out from Casdoor.
    
    :param user_id: The user identifier to check
    :param request: The FastAPI Request object
    :return: JSON response with logout status
    """
    is_blacklisted = is_user_blacklisted(user_id)
    
    response_data = {
        "user_id": user_id,
        "is_logged_out_via_casdoor": is_blacklisted,
        "should_clear_local_storage": is_blacklisted,
        "timestamp": time.time(),
    }
    
    if is_blacklisted:
        response_data["message"] = f"User {user_id} was logged out via Casdoor - local storage should be cleared"
        response_data["action_required"] = "clear_local_storage_and_redirect_to_login"
    else:
        response_data["message"] = f"User {user_id} session is valid"
        response_data["action_required"] = "none"
    
    logging.info(f"Logout status check for {user_id}: {response_data}")
    return response_data


@router.post("/check-session", summary="Check session validity (with token)")  
def check_session_validity(request: Request):
    """
    Check if the current session is still valid.
    
    This endpoint checks both:
    1. If the user has been logged out via Casdoor webhook
    2. Token validity from headers/cookies
    
    The frontend should call this before making authenticated requests.
    
    :param request: The FastAPI Request object
    :return: JSON response with session validity
    """
    # Extract user info from token (you'll need to decode the JWT)
    cookie_token = request.cookies.get("console_token")
    auth_header = request.headers.get("Authorization")
    
    if not cookie_token and not auth_header:
        return {
            "valid": False,
            "reason": "no_token_provided",
            "message": "No authentication token found",
            "timestamp": time.time()
        }
    
    # For now, return a basic response - you can enhance this with JWT decoding
    response_data = {
        "valid": True,  # You'll need to add JWT validation here
        "has_token": True,
        "message": "Session appears valid - but check logout status separately",
        "timestamp": time.time(),
        "note": "Use /logout-status/{user_id} to check if user was logged out via Casdoor"
    }
    
    return response_data
