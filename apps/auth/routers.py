import logging
import os
import time
import requests

from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, HTMLResponse

from .services import (
    get_casdoor_login_url,
    get_casdoor_signup_url,
    get_oauth_token,
    parse_jwt_token,
    process_dify_login,
)


# Load environment variables from .env file
load_dotenv()

router = APIRouter()


@router.get("/check-and-login", summary="Check user status and handle login with cleanup")
def check_and_login(username: str, request: Request):
    """
    Check user's last status in Casdoor and handle cleanup if needed before login.
    
    This endpoint:
    1. Checks the user's last status in Casdoor
    2. If the last status was 'logout', returns HTML to clear Dify domain cookies/localStorage
    3. Then redirects to the login flow
    
    :param username: The username to check in Casdoor
    :param request: The FastAPI Request object
    :return: HTML response for cleanup or redirect to login
    """
    try:
        # Check user status in Casdoor
        casdoor_status_url = f"https://casdoor-sidecar.ai-lab.ir/api/v1/users/status?username={username}"
        response = requests.get(casdoor_status_url)
        
        if response.status_code != 200:
            logging.error(f"Failed to check user status: {response.status_code} - {response.text}")
            # If we can't check status, proceed with normal login
            redirect_uri = request.url_for("callback")
            url = get_casdoor_login_url(redirect_uri)
            return RedirectResponse(url=url, status_code=302)
        
        status_data = response.json()
        last_status = status_data.get("status", {}).get("status")
        
        logging.info(f"User {username} last status: {last_status}")
        
        # If last status was logout, return HTML to clear cookies and localStorage
        if last_status == "logout":
            dify_domain = os.getenv("DIFY_DOMAIN", "http://localhost")
            # Extract domain without protocol
            if "://" in dify_domain:
                dify_domain_clean = dify_domain.split("://")[1]
            else:
                dify_domain_clean = dify_domain
            
            redirect_uri = request.url_for("callback")
            login_url = get_casdoor_login_url(redirect_uri)
            
            cleanup_html = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <title>Preparing Login...</title>
                <meta charset="utf-8">
                <style>
                    body {{
                        font-family: Arial, sans-serif;
                        display: flex;
                        justify-content: center;
                        align-items: center;
                        height: 100vh;
                        margin: 0;
                        background-color: #f5f5f5;
                    }}
                    .loading-container {{
                        text-align: center;
                        background: white;
                        padding: 2rem;
                        border-radius: 8px;
                        box-shadow: 0 2px 10px rgba(0,0,0,0.1);
                    }}
                    .spinner {{
                        border: 4px solid #f3f3f3;
                        border-top: 4px solid #3498db;
                        border-radius: 50%;
                        width: 40px;
                        height: 40px;
                        animation: spin 1s linear infinite;
                        margin: 0 auto 1rem;
                    }}
                    @keyframes spin {{
                        0% {{ transform: rotate(0deg); }}
                        100% {{ transform: rotate(360deg); }}
                    }}
                </style>
            </head>
            <body>
                <div class="loading-container">
                    <div class="spinner"></div>
                    <h3>Preparing your login...</h3>
                    <p>Cleaning up previous session data</p>
                </div>
                
                <script>
                    console.log('Clearing cookies and localStorage for Dify domain');
                    
                    // Clear all cookies for the current domain
                    document.cookie.split(";").forEach(function(c) {{ 
                        document.cookie = c.replace(/^ +/, "").replace(/=.*/, "=;expires=" + new Date().toUTCString() + ";path=/"); 
                    }});
                    
                    // Clear localStorage
                    try {{
                        localStorage.clear();
                        console.log('localStorage cleared');
                    }} catch(e) {{
                        console.log('Could not clear localStorage:', e);
                    }}
                    
                    // Clear sessionStorage
                    try {{
                        sessionStorage.clear();
                        console.log('sessionStorage cleared');
                    }} catch(e) {{
                        console.log('Could not clear sessionStorage:', e);
                    }}
                    
                    // Try to clear cookies for Dify domain specifically
                    var difyDomain = '{dify_domain_clean}';
                    var cookiesToClear = ['console_token', 'session', 'auth', 'user', 'token'];
                    
                    cookiesToClear.forEach(function(cookieName) {{
                        // Clear for current domain
                        document.cookie = cookieName + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/";
                        document.cookie = cookieName + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/;domain=" + window.location.hostname;
                        
                        // Try to clear for Dify domain
                        document.cookie = cookieName + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/;domain=" + difyDomain;
                        document.cookie = cookieName + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/;domain=." + difyDomain;
                    }});
                    
                    console.log('Cleanup complete, redirecting to login...');
                    
                    // Redirect to login after cleanup
                    setTimeout(function() {{
                        window.location.href = '{login_url}';
                    }}, 2000);
                </script>
            </body>
            </html>
            """
            
            return HTMLResponse(content=cleanup_html)
        
        else:
            # If status is not logout, proceed with normal login
            redirect_uri = request.url_for("callback")
            url = get_casdoor_login_url(redirect_uri)
            return RedirectResponse(url=url, status_code=302)
            
    except Exception as e:
        logging.error(f"Error checking user status: {str(e)}")
        # If there's any error, proceed with normal login
        redirect_uri = request.url_for("callback")
        url = get_casdoor_login_url(redirect_uri)
        return RedirectResponse(url=url, status_code=302)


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
