import logging

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse

from .services import (
    get_casdoor_login_url, 
    get_casdoor_signup_url, 
    get_oauth_token, 
    parse_jwt_token,
    process_dify_login
)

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
    id_token = token_info.get("id_token")
    if not id_token:
        raise HTTPException(status_code=400, detail="Token response missing id_token")

    try:
        user_info = parse_jwt_token(id_token)
        logging.info("JWT token parsed successfully.")
    except Exception as e:
        logging.exception("Error parsing token")
        raise HTTPException(status_code=400, detail=f"Error parsing token: {str(e)}")

    # Process login and redirect with tokens – mimic Dify’s SSO flow.
    # Note: You may choose to compute this redirect URI dynamically as well,
    # perhaps from a configuration or another endpoint.
    return process_dify_login(user_info, redirect_uri=f"http://213.233.184.201/apps")
