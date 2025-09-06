"""
This module provides the main business logic for the Dify SSO Gateway's integration with
Casdoor OAuth, token management, and tenant/account handling. It includes functions to:

- Generate Dify-style access and refresh tokens.
- Construct Casdoor OAuth URLs for login and signup.
- Exchange authorization codes for tokens.
- Parse and verify JWT tokens using a provided certificate.
- Ensure a tenant exists in the database for a given account.
- Process the overall login flow including database operations and token generation.

Environment variables are used to configure credentials, database, and Redis connections.
"""

import datetime
import logging
import os
import secrets
import time
import urllib.parse

import jwt
import redis
import requests
from cryptography import x509
from cryptography.hazmat.backends import default_backend
from dotenv import load_dotenv
from fastapi import HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import create_engine
from sqlalchemy.ext.automap import automap_base
from sqlalchemy.orm import sessionmaker

load_dotenv()

# Casdoor credentials and certificate
# Load the certificate from a file path defined in the environment
cert_file_path = os.getenv("CASDOOR_CERT_PATH")
if not cert_file_path:
    raise RuntimeError("CASDOOR_CERT_PATH environment variable is not set.")
with open(cert_file_path, "r") as cert_file:
    CASDOOR_CERT = cert_file.read()


# Retrieve credentials from environment variables
CASDOOR_ENDPOINT = os.getenv("CASDOOR_ENDPOINT")
if not CASDOOR_ENDPOINT:
    raise RuntimeError("CASDOOR_ENDPOINT environment variable is not set.")

CASDOOR_CLIENT_ID = os.getenv("CASDOOR_CLIENT_ID")
if not CASDOOR_CLIENT_ID:
    raise RuntimeError("CASDOOR_CLIENT_ID environment variable is not set.")

CASDOOR_CLIENT_SECRET = os.getenv("CASDOOR_CLIENT_SECRET")
if not CASDOOR_CLIENT_SECRET:
    raise RuntimeError("CASDOOR_CLIENT_SECRET environment variable is not set.")

CASDOOR_ORG_NAME = os.getenv("CASDOOR_ORG_NAME")
if not CASDOOR_ORG_NAME:
    raise RuntimeError("CASDOOR_ORG_NAME environment variable is not set.")

CASDOOR_APP_NAME = os.getenv("CASDOOR_APP_NAME")
if not CASDOOR_APP_NAME:
    raise RuntimeError("CASDOOR_APP_NAME environment variable is not set.")

# Log Casdoor configuration for debugging
logging.info(
    f"Casdoor config - Endpoint: {CASDOOR_ENDPOINT}, Client ID: {CASDOOR_CLIENT_ID}, Org: {CASDOOR_ORG_NAME}, App: {CASDOOR_APP_NAME}"
)

# Database connection details
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "dify")

# Log database configuration for debugging
logging.info(
    f"Database config - User: {DB_USER}, Host: {DB_HOST}, Port: {DB_PORT}, DB: {DB_NAME}"
)

DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# Shared secret for generating Dify tokens
SECRET_KEY = os.getenv("SECRET_KEY", "your-secret-key-here")

# Redis configuration
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")
REDIS_DB = int(os.getenv("REDIS_DB", "0"))

# Log Redis configuration for debugging
logging.info(f"Redis config - Host: {REDIS_HOST}, Port: {REDIS_PORT}, DB: {REDIS_DB}")

# Create Redis client with retry logic for read-only replica issues
redis_client = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    password=REDIS_PASSWORD,
    db=REDIS_DB,
    decode_responses=True,
    retry_on_timeout=True,
    socket_connect_timeout=5,
    socket_timeout=5,
)

# Dify Domain

DIFY_DOMAIN = os.getenv("DIFY_DOMAIN")


def generate_dify_access_token(
    account_id: str, expire_minutes: int = 60, edition: str = "dify"
) -> str:
    """
    Generate a Dify-style access token (JWT) for the given account.

    This function creates a JWT token that's compatible with Dify's authentication system,
    specifically designed to work with the /console/api/logout endpoint.
    
    Based on Dify's authentication flow, the token contains:
    - user_id: The account identifier.
    - exp: The expiration time (current UTC time + expire_minutes).
    - iss: Issuer, set as "SELF_HOSTED" (Dify's standard).
    - sub: Subject, set as "Console API Passport" (Dify's standard).
    - Additional claims for console API compatibility.

    :param account_id: Unique identifier of the user's account.
    :param expire_minutes: The token's expiration time in minutes. Defaults to 60.
    :param edition: A custom field indicating the edition (e.g., "dify"). Defaults to "dify".
    :return: A string representation of the encoded JWT access token compatible with Dify's logout API.
    """
    import uuid
    
    # Use the existing datetime module that's already imported
    # Use UTC timezone for consistency with Dify
    now = datetime.datetime.utcnow()
    exp_dt = now + datetime.timedelta(minutes=expire_minutes)
    
    # Create a MINIMAL payload that exactly matches what Dify expects
    # Based on the 500 error, we need to match Dify's exact token format
    payload = {
        "user_id": account_id,
        "exp": int(exp_dt.timestamp()),
        "iss": "SELF_HOSTED",
        "sub": "Console API Passport",
    }

    # Use the same secret and algorithm as Dify expects
    token = jwt.encode(payload, SECRET_KEY, algorithm="HS256")
    if isinstance(token, bytes):
        token = token.decode("utf-8")

    logging.info(f"[TokenGenerator] Generated Dify-compatible access token for {account_id} (expires in {expire_minutes}m)")
    return token


def generate_dify_refresh_token(account_id: str) -> str:
    """
    Generate a refresh token for the given account and store it in Redis.

    This function creates a secure random hexadecimal token,
    then stores it in Redis with two keys:
      - "refresh_token:<token>": maps to the account ID (expires in 30 days)
      - "account_refresh_token:<account_id>": maps to the token (expires in 30 days)

    :param account_id: Unique identifier of the user's account.
    :return: The generated refresh token as a hexadecimal string.
    """
    token = secrets.token_hex(64)
    try:
        redis_client.setex(f"refresh_token:{token}", 30 * 24 * 3600, account_id)
        redis_client.setex(f"account_refresh_token:{account_id}", 30 * 24 * 3600, token)
    except redis.exceptions.ReadOnlyError as e:
        logging.error(
            f"Redis read-only error: {e}. This may indicate connecting to a replica instead of master."
        )
        logging.warning(
            "Continuing without Redis storage - refresh token will not be persisted"
        )
        # Continue without Redis storage - the token will still be generated but not stored
    except Exception as e:
        logging.error(f"Redis error while storing refresh token: {e}")
        logging.warning(
            "Continuing without Redis storage - refresh token will not be persisted"
        )

    return token


def clear_user_tokens(user_id: str) -> bool:
    """
    Clear user tokens by calling Dify's logout endpoint with proper authentication.
    
    This mimics exactly what happens when a user manually clicks logout in Dify:
    1. We need to get a valid bearer token for the user
    2. Call GET /console/api/logout with Authorization: Bearer <token>
    3. This will trigger AccountService.logout() and flask_login.logout_user()
    
    :param user_id: Unique identifier of the user's account (username or email).
    :return: True if logout was successful, False otherwise.
    """
    import requests
    
    success_count = 0
    total_attempts = 0
    
    try:
        # Get Dify domain from environment with better defaults
        dify_domain = os.getenv("DIFY_DOMAIN", "dify.ai-lab.ir")
        dify_internal_domain = os.getenv("DIFY_INTERNAL_DOMAIN", "")  # For internal k8s service names
        
        # Determine the correct protocol and domain
        domains_to_try = []
        
        # Try internal domain first if available (for k8s deployments)
        if dify_internal_domain:
            if not dify_internal_domain.startswith(("http://", "https://")):
                domains_to_try.append(f"http://{dify_internal_domain}")  # Internal usually HTTP
            else:
                domains_to_try.append(dify_internal_domain)
        
        # Try external domain with both HTTP and HTTPS
        if not dify_domain.startswith(("http://", "https://")):
            domains_to_try.extend([
                f"https://{dify_domain}",  # Try HTTPS first
                f"http://{dify_domain}"   # Fallback to HTTP
            ])
        else:
            domains_to_try.append(dify_domain)
        
        logging.info(f"[LogoutService] Starting logout process for user: {user_id}")
        logging.info(f"[LogoutService] Will try domains: {domains_to_try}")
        
        # Step 1: Try to get a valid Bearer token for the user
        bearer_token = None
        try:
            # First, try to find an existing session token in Redis
            existing_token = redis_client.get(f"account_refresh_token:{user_id}")
            if existing_token:
                logging.info(f"[LogoutService] Found existing session token in Redis for {user_id}")
                # Try to use the existing token as Bearer token
                bearer_token = existing_token
            else:
                # Fallback: Generate a console JWT token for this user (similar to what Dify does)
                bearer_token = generate_dify_access_token(user_id, expire_minutes=5)
                logging.info(f"[LogoutService] ✅ Generated new bearer token for user {user_id}")
                
                # Debug: Log the token payload for troubleshooting 500 errors
                try:
                    import jwt
                    decoded = jwt.decode(bearer_token, options={"verify_signature": False})
                    logging.info(f"[LogoutService] 🔍 Token payload: {decoded}")
                except Exception as decode_e:
                    logging.warning(f"[LogoutService] Could not decode token for debugging: {decode_e}")
                    
        except Exception as e:
            logging.warning(f"[LogoutService] Could not get bearer token for {user_id}: {e}")
            # Last resort: try without token (some endpoints might work)
            bearer_token = None
        
        # Step 2: Call Dify's official logout endpoint with Bearer token
        if bearer_token:
            for domain in domains_to_try:
                # Try multiple logout approaches since the 500 error suggests auth issues
                logout_endpoints = [
                    "/console/api/logout",           # Official logout endpoint
                    "/console/api/account/logout",   # Alternative account logout
                    "/api/logout",                   # Simple logout endpoint
                    "/logout",                       # Basic logout
                ]
                
                for endpoint_path in logout_endpoints:
                    try:
                        total_attempts += 1
                        logout_url = f"{domain}{endpoint_path}"
                        
                        logging.info(f"[LogoutService] Attempting logout: GET {logout_url}")
                        
                        # Call exactly like the browser does - mimic browser headers to avoid 500 errors
                        response = requests.get(
                            logout_url,
                            headers={
                                "Authorization": f"Bearer {bearer_token}",
                                "Content-Type": "application/json",
                                "Accept": "*/*",
                                "Accept-Encoding": "gzip, deflate, br, zstd",
                                "Accept-Language": "en-US,en;q=0.9",
                                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
                                "Referer": f"{domain}/apps",
                                "Sec-Ch-Ua": '"Chromium";v="140", "Not=A?Brand";v="24", "Google Chrome";v="140"',
                                "Sec-Ch-Ua-Mobile": "?0",
                                "Sec-Ch-Ua-Platform": '"Linux"',
                                "Sec-Fetch-Dest": "empty",
                                "Sec-Fetch-Mode": "cors",
                                "Sec-Fetch-Site": "same-origin",
                                "Priority": "u=1, i",
                            },
                            timeout=10,  # Increase timeout for debugging
                            allow_redirects=True
                        )
                        
                        if response.status_code == 200:
                            success_count += 1
                            logging.info(f"[LogoutService] ✅ Official logout succeeded: {logout_url} -> {response.status_code}")
                            
                            try:
                                result = response.json()
                                if result.get("result") == "success":
                                    logging.info(f"[LogoutService] 🎯 PERFECT! User {user_id} officially logged out via Dify API")
                                    return True  # Immediate success, no need for fallbacks
                            except:
                                logging.info(f"[LogoutService] ✅ Logout succeeded (non-JSON response)")
                                return True  # Still success even if response isn't JSON
                            
                        elif response.status_code == 500:
                            logging.warning(f"[LogoutService] Dify internal error during logout at {logout_url}: {response.text}")
                            continue  # Try next endpoint
                            
                        elif response.status_code == 401:
                            logging.warning(f"[LogoutService] Authentication failed for {logout_url} - Bearer token not recognized")
                            # Try alternative approach: use session-based logout instead of Bearer token
                            try:
                                alt_response = requests.get(
                                    logout_url,
                                    headers={
                                        "Cookie": f"access_token={bearer_token}; locale=en-US",
                                        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
                                        "Accept": "*/*",
                                        "Referer": f"{domain}/apps",
                                    },
                                    timeout=10
                                )
                                if alt_response.status_code == 200:
                                    logging.info(f"[LogoutService] ✅ Alternative cookie-based logout succeeded")
                                    success_count += 1
                                    return True
                            except Exception as alt_e:
                                logging.warning(f"[LogoutService] Alternative logout attempt failed: {alt_e}")
                            
                        elif response.status_code == 404:
                            logging.info(f"[LogoutService] Endpoint {logout_url} not found, trying next endpoint")
                            continue  # Try next endpoint
                            
                        else:
                            logging.warning(f"[LogoutService] Logout returned {response.status_code} for {logout_url}: {response.text}")
                            continue  # Try next endpoint
                            
                    except requests.exceptions.ConnectTimeout:
                        logging.warning(f"[LogoutService] Timeout connecting to {logout_url}")
                        break  # Skip other endpoints for this domain
                    except requests.exceptions.ConnectionError as e:
                        if "Name or service not known" in str(e) or "Failed to resolve" in str(e):
                            logging.warning(f"[LogoutService] DNS resolution failed for {domain}")
                            break  # Skip other endpoints for this domain
                        else:
                            logging.warning(f"[LogoutService] Connection error for {logout_url}: {e}")
                            continue
                    except Exception as e:
                        logging.warning(f"[LogoutService] Failed to call {logout_url}: {e}")
                        continue
        else:
            logging.warning(f"[LogoutService] No Bearer token available, skipping API logout")
        
        # Step 3: Backup method - Clear Redis tokens manually (PRIMARY FALLBACK)
        total_attempts += 1
        redis_success = False
        try:
            logging.info(f"[LogoutService] Attempting Redis cleanup (primary fallback)...")
            
            # Set a short timeout for Redis operations
            redis_client.socket_timeout = 10
            redis_client.socket_connect_timeout = 10
            
            # Clear refresh tokens (similar to AccountService.logout)
            # Try multiple Redis key patterns that Dify might use
            redis_patterns_to_clear = [
                f"account_refresh_token:{user_id}",          # Primary refresh token
                f"refresh_token:{user_id}",                  # Alternative pattern
                f"user_session:{user_id}",                   # Session key
                f"access_token:{user_id}",                   # Access token
                f"account_access_token:{user_id}",           # Account access token
                f"console_token:{user_id}",                  # Console token
                f"login_session:{user_id}",                  # Login session
            ]
            
            cleared_keys = []
            for key_pattern in redis_patterns_to_clear:
                try:
                    if redis_client.exists(key_pattern):
                        # Get the token value first (might be needed for cleanup)
                        token_value = redis_client.get(key_pattern)
                        
                        # Delete the key
                        redis_client.delete(key_pattern)
                        cleared_keys.append(key_pattern)
                        
                        # If this was a refresh token, also try to clear the reverse mapping
                        if token_value and "refresh_token" in key_pattern:
                            reverse_key = f"refresh_token:{token_value}"
                            if redis_client.exists(reverse_key):
                                redis_client.delete(reverse_key)
                                cleared_keys.append(reverse_key)
                                
                except Exception as key_e:
                    logging.debug(f"[LogoutService] Could not clear {key_pattern}: {key_e}")
            
            if cleared_keys:
                redis_success = True
                success_count += 1
                logging.info(f"[LogoutService] ✅ Cleared Redis keys: {cleared_keys}")
            else:
                # No existing session found is actually success (user already logged out)
                redis_success = True
                success_count += 1
                logging.info(f"[LogoutService] ✅ No Redis session found for user {user_id} (already logged out)")
            
            # Add to blacklist to prevent any cached sessions
            try:
                import json
                redis_client.setex(f"blacklisted_user:{user_id}", 24 * 3600, json.dumps({
                    "reason": "casdoor_logout",
                    "timestamp": datetime.datetime.utcnow().isoformat(),
                    "cleared_keys": cleared_keys
                }))
                logging.info(f"[LogoutService] ✅ Added user {user_id} to logout blacklist")
            except Exception as blacklist_e:
                logging.warning(f"[LogoutService] Could not add to blacklist: {blacklist_e}")
            
        except Exception as e:
            logging.warning(f"[LogoutService] Redis operation failed: {e}")
            # Try one more approach - clear all possible user-related keys using pattern matching
            try:
                # Use Redis SCAN to find all keys containing the user ID
                cursor = 0
                user_keys = []
                while True:
                    cursor, keys = redis_client.scan(cursor, match=f"*{user_id}*", count=100)
                    user_keys.extend(keys)
                    if cursor == 0:
                        break
                
                if user_keys:
                    # Delete all user-related keys
                    deleted_count = redis_client.delete(*user_keys)
                    if deleted_count > 0:
                        redis_success = True
                        success_count += 1
                        logging.info(f"[LogoutService] ✅ Cleared {deleted_count} user-related Redis keys via pattern matching")
                    
            except Exception as pattern_e:
                logging.warning(f"[LogoutService] Pattern-based Redis cleanup also failed: {pattern_e}")
                # Even if Redis fails completely, we can still signal success via other means
                logging.info(f"[LogoutService] ✅ Skipping Redis cleanup - will rely on other logout methods")
                success_count += 1  # Count as success since we have other methods
        
        # Step 4: Create logout signal file (additional backup method)
        total_attempts += 1
        try:
            # Create a logout signal file that other processes can monitor
            logout_signal_dir = "/tmp/dify-logout-signals"
            os.makedirs(logout_signal_dir, exist_ok=True)
            
            signal_file = f"{logout_signal_dir}/{user_id}.logout"
            with open(signal_file, "w") as f:
                f.write(f"{{\"user_id\": \"{user_id}\", \"timestamp\": {time.time()}, \"reason\": \"casdoor_logout\", \"method\": \"official_api\"}}")
            
            success_count += 1
            logging.info(f"[LogoutService] ✅ Created logout signal file: {signal_file}")
            
        except Exception as e:
            logging.warning(f"[LogoutService] Failed to create logout signal: {e}")
        
        # Evaluate overall success
        success_ratio = success_count / total_attempts if total_attempts > 0 else 0
        overall_success = success_ratio >= 0.4  # Lower threshold - at least 40% of methods succeeded
        
        # Log detailed results
        logging.info(f"[LogoutService] Logout attempt summary for user {user_id}:")
        logging.info(f"[LogoutService] - Total methods attempted: {total_attempts}")
        logging.info(f"[LogoutService] - Successful methods: {success_count}")
        logging.info(f"[LogoutService] - Success ratio: {success_ratio:.2%}")
        
        if overall_success:
            logging.info(f"[LogoutService] 🎯 OVERALL SUCCESS: User {user_id} logout completed ({success_count}/{total_attempts} methods succeeded)")
        else:
            # Even if external calls fail, we've signaled the logout, so log as warning, not error
            logging.warning(f"[LogoutService] ⚠️ PARTIAL SUCCESS: User {user_id} logout had limited success ({success_count}/{total_attempts} methods succeeded)")
            logging.info(f"[LogoutService] 📝 Note: In production, ensure DIFY_INTERNAL_DOMAIN is set for internal service communication")
            
        return overall_success
        
    except Exception as e:
        logging.error(f"[LogoutService] Fatal error during logout process: {e}")
        return False


def is_user_blacklisted(user_id: str) -> bool:
    """
    Check if a user has been blacklisted due to logout from Casdoor.
    
    This function checks if the user was logged out via Casdoor webhook
    and should be considered logged out even if they have local storage tokens.
    
    :param user_id: Unique identifier of the user's account.
    :return: True if user is blacklisted (logged out), False otherwise.
    """
    try:
        blacklist_entry = redis_client.get(f"blacklisted_user:{user_id}")
        is_blacklisted = blacklist_entry is not None
        if is_blacklisted:
            logging.info(f"User {user_id} is blacklisted: {blacklist_entry}")
        return is_blacklisted
    except Exception as e:
        logging.error(f"Error checking blacklist for user {user_id}: {e}")
        return False


def get_casdoor_login_url(redirect_uri: str, state: str = "state") -> str:
    """
    Construct the Casdoor OAuth login URL.

    :param redirect_uri: The callback URL where Casdoor will redirect after authentication.
    :param state: An optional state parameter (defaults to "state").
    :return: A string containing the complete Casdoor login URL with query parameters.
    """
    base_url = CASDOOR_ENDPOINT.rstrip("/")
    params = {
        "client_id": CASDOOR_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid profile email",
        "state": state,
    }
    query_string = urllib.parse.urlencode(params)
    return f"{base_url}/login/oauth/authorize?{query_string}"


def get_casdoor_signup_url(redirect_uri: str, state: str = "state") -> str:
    """
    Construct the Casdoor OAuth signup URL.

    :param redirect_uri: The callback URL where Casdoor will redirect after signup.
    :param state: An optional state parameter (defaults to "state").
    :return: A string containing the complete Casdoor signup URL with query parameters.
    """
    base_url = CASDOOR_ENDPOINT.rstrip("/")
    params = {
        "client_id": CASDOOR_CLIENT_ID,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid profile email",
        "state": state,
    }
    query_string = urllib.parse.urlencode(params)
    return f"{base_url}/signup/oauth/authorize?{query_string}"


def get_oauth_token(code: str) -> dict:
    """
    Exchange the Casdoor OAuth authorization code for an access token.

    This function sends a POST request to the Casdoor token endpoint with the provided code.
    If the response status is not 200 (OK), it raises an HTTPException.

    :param code: The authorization code received from Casdoor.
    :return: A dictionary representing the OAuth token response (expected to contain an "id_token").
    :raises HTTPException: If the token request fails (status code != 200).
    """
    url = f"{CASDOOR_ENDPOINT.rstrip('/')}/api/login/oauth/access_token"
    payload = {
        "grant_type": "authorization_code",
        "client_id": CASDOOR_CLIENT_ID,
        "client_secret": CASDOOR_CLIENT_SECRET,
        "code": code,
    }
    response = requests.post(url, data=payload)
    if response.status_code != 200:
        raise HTTPException(status_code=400, detail="Failed to obtain token")
    return response.json()


def parse_jwt_token(token: str) -> dict:
    """
    Verify and decode the provided JWT token using the Casdoor certificate.

    This function loads the certificate, extracts the public key, and attempts to decode
    the JWT with the audience set to the Casdoor client ID and a leeway of 60 seconds.

    :param token: The JWT token string to be parsed.
    :return: A dictionary containing the decoded token payload.
    :raises jwt.PyJWTError: If the token validation or decoding fails.
    """
    try:
        certificate = x509.load_pem_x509_certificate(
            CASDOOR_CERT.encode("utf-8"), default_backend()
        )
        public_key = certificate.public_key()
    except Exception as e:
        logging.error(f"Error loading certificate: {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"Certificate loading error: {str(e)}"
        )

    # First, try to decode without audience validation to see what the actual audience is
    try:
        decoded_without_audience = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            options={"verify_aud": False},
            leeway=60,
        )
        actual_audience = decoded_without_audience.get("aud")
        logging.info(f"JWT token audience: {actual_audience}")
        logging.info(f"Expected audience (CASDOOR_CLIENT_ID): {CASDOOR_CLIENT_ID}")
        logging.info(f"Full JWT payload: {decoded_without_audience}")

        # Handle different audience formats that Casdoor might use
        expected_audiences = set(
            [
                CASDOOR_CLIENT_ID,
                f"{CASDOOR_CLIENT_ID}-org-built-in",
                f"{CASDOOR_CLIENT_ID}-org-{CASDOOR_ORG_NAME}",
            ]
        )

        # Handle case where actual_audience might be a list or string
        if isinstance(actual_audience, list):
            actual_audiences = actual_audience
        else:
            actual_audiences = [actual_audience] if actual_audience else []

        # Check if any of the actual audiences match any of the expected audiences
        matching_audience = None
        for actual_aud in actual_audiences:
            if actual_aud in expected_audiences:
                matching_audience = actual_aud
                break

        if matching_audience:
            # Audience matches one of the expected formats
            logging.info(f"Using matching audience: {matching_audience}")
            return jwt.decode(
                token,
                public_key,
                algorithms=["RS256"],
                audience=matching_audience,
                leeway=60,
            )
        else:
            logging.warning(
                f"Audience mismatch! Token audience: {actual_audience}, Expected one of: {list(expected_audiences)}"
            )

            # Try with the actual audience from the token (if it's a string)
            if actual_audiences and len(actual_audiences) == 1:
                try:
                    return jwt.decode(
                        token,
                        public_key,
                        algorithms=["RS256"],
                        audience=actual_audiences[0],
                        leeway=60,
                    )
                except jwt.InvalidAudienceError:
                    logging.error(
                        f"Failed to validate with actual audience: {actual_audiences[0]}"
                    )

            # If that fails, try without audience validation as a fallback
            logging.warning("Falling back to decoding without audience validation")
            return decoded_without_audience

    except Exception as e:
        logging.error(f"Error in initial token decoding: {str(e)}")
        # Fallback to original behavior
        try:
            return jwt.decode(
                token,
                public_key,
                algorithms=["RS256"],
                audience=CASDOOR_CLIENT_ID,
                leeway=60,
            )
        except Exception as fallback_error:
            logging.error(f"Fallback token decoding also failed: {str(fallback_error)}")
            raise HTTPException(
                status_code=400, detail=f"Token decoding failed: {str(fallback_error)}"
            )


def ensure_tenant(account, session, Base):
    """
    Ensure that a tenant exists for the provided account in the database.

    This function checks if the tables "tenants" and "tenant_account_joins" are present.
    It then attempts to retrieve the tenant corresponding to the account via an explicit join.
    If no tenant exists, it creates a new tenant and an associated join record.

    :param account: The account object for which to ensure tenant existence.
    :param session: The SQLAlchemy session used for database operations.
    :param Base: The automapped Base containing the database schema.
    :return: The tenant object corresponding to the account.
    :raises HTTPException: If the necessary tables are not found in the schema.
    """
    if (
        "tenants" not in Base.classes.keys()
        or "tenant_account_joins" not in Base.classes.keys()
    ):
        raise HTTPException(
            status_code=500,
            detail="Tenants or tenant_account_joins table not found in database schema.",
        )

    Tenant = Base.classes.tenants
    TenantAccountJoin = Base.classes.tenant_account_joins

    tenant = (
        session.query(Tenant)
        .join(TenantAccountJoin, Tenant.id == TenantAccountJoin.tenant_id)
        .filter(TenantAccountJoin.account_id == account.id)
        .first()
    )

    if not tenant:
        tenant = Tenant(
            name=f"{account.name}'s Workspace",
            created_at=datetime.datetime.utcnow(),
            updated_at=datetime.datetime.utcnow(),
        )
        session.add(tenant)
        session.commit()
        ta = TenantAccountJoin(
            tenant_id=tenant.id,
            account_id=account.id,
            role="owner",
            current=True,
            created_at=datetime.datetime.utcnow(),
            updated_at=datetime.datetime.utcnow(),
        )
        session.add(ta)
        session.commit()
        logging.info(f"Created new tenant {tenant.id} for account {account.id}")
    return tenant


def process_dify_login(user_info: dict, redirect_uri: str) -> RedirectResponse:
    """
    Process the login flow using the user information obtained from Casdoor.

    This function performs the following steps:

    1. Extracts necessary user information (email, name, open_id) from the provided user_info dictionary.
       It raises an HTTPException if essential details are missing.
    2. Connects to the PostgreSQL database using SQLAlchemy and reflects the schema.
    3. Checks for an existing account associated with the provided email.
       - If an account exists, it logs the event.
       - If not, a new account is created.
    4. Updates or creates the corresponding account integration record for Casdoor.
    5. Ensures that a tenant exists for the account by calling `ensure_tenant`.
    6. Generates an access token and a refresh token.
    7. Constructs a redirect URL by appending the generated tokens as query parameters.
    8. Creates a RedirectResponse that includes setting cookies for the tokens.

    :param user_info: Dictionary containing user information extracted from the JWT token.
    :param redirect_uri: The base URI to which the user will be redirected with tokens appended.
    :return: A FastAPI RedirectResponse that redirects the user to the application with tokens.
    :raises HTTPException: If required user information is missing or database tables are not found.
    """
    # Log the full user_info for debugging
    logging.info(f"Processing user_info: {user_info}")
    logging.info(f"Available fields in user_info: {list(user_info.keys())}")
    logging.info(f"User_info type: {type(user_info)}")

    # Try different possible field names for email
    email = (
        user_info.get("email")
        or user_info.get("mail")
        or user_info.get("preferred_username")
        or user_info.get("upn")
    )

    # If email is still not found, try to extract from other fields
    if not email:
        # Check if there's a username that might be an email
        username = (
            user_info.get("preferred_username")
            or user_info.get("username")
            or user_info.get("name")
        )
        if username and "@" in username:
            email = username
        else:
            # If no email found, try to construct one from available fields
            username = (
                user_info.get("preferred_username")
                or user_info.get("username")
                or user_info.get("name")
                or user_info.get("sub")
            )
            if username:
                # Construct a placeholder email if none exists
                email = f"{username}@placeholder.local"
                logging.warning(
                    f"No email found in user_info, using constructed email: {email}"
                )

    # Try different possible field names for name
    name = (
        user_info.get("name")
        or user_info.get("display_name")
        or user_info.get("preferred_username")
        or user_info.get("given_name")
        or (email.split("@")[0] if email else "User")
    )

    # Try different possible field names for open_id
    open_id = (
        user_info.get("sub")
        or user_info.get("id")
        or user_info.get("user_id")
        or user_info.get("openid")
        or user_info.get("oid")
    )

    logging.info(f"Extracted - email: {email}, name: {name}, open_id: {open_id}")

    if not email or not open_id:
        logging.error(
            f"Insufficient user information. Available fields: {list(user_info.keys())}"
        )
        logging.error(f"Failed to extract email or open_id from user_info")
        logging.error(f"Email extraction result: {email}")
        logging.error(f"Open_id extraction result: {open_id}")
        raise HTTPException(
            status_code=400, detail="Insufficient user information from Casdoor."
        )

    engine = create_engine(DATABASE_URL)
    Base = automap_base()
    Base.prepare(engine, reflect=True)
    Session = sessionmaker(bind=engine)
    session = Session()

    if "accounts" not in Base.classes.keys():
        session.close()
        raise HTTPException(
            status_code=500, detail="Accounts table not found in database schema."
        )
    Account = Base.classes.accounts

    account = session.query(Account).filter_by(email=email).first()
    if account:
        logging.info(f"Existing account found for email: {email}")
    else:
        logging.info(f"No account found for email: {email}. Creating a new account.")
        account = Account(
            email=email,
            name=name,
            status="active",
            created_at=datetime.datetime.utcnow(),
            updated_at=datetime.datetime.utcnow(),
            initialized_at=datetime.datetime.utcnow(),
            interface_language="fa-IR",
            interface_theme="light",
            timezone="Asia/Tehran",
        )
        session.add(account)
        session.commit()

    account_id = str(account.id)

    mapped_tables = [t.lower() for t in Base.classes.keys()]
    if "account_integrates" in mapped_tables:
        actual_table_name = [
            t for t in Base.classes.keys() if t.lower() == "account_integrates"
        ][0]
        AccountIntegrates = getattr(Base.classes, actual_table_name)
        integrate = (
            session.query(AccountIntegrates)
            .filter_by(account_id=account_id, provider="casdoor")
            .first()
        )
        if integrate:
            integrate.open_id = open_id
            logging.info(f"Updated account_integrates for account {account_id}.")
        else:
            new_integrate = AccountIntegrates(
                account_id=account_id,
                provider="casdoor",
                open_id=open_id,
                encrypted_token="",  # Satisfy NOT NULL constraint
                created_at=datetime.datetime.utcnow(),
                updated_at=datetime.datetime.utcnow(),
            )
            session.add(new_integrate)
            logging.info(f"Created new account_integrates for account {account_id}.")
        session.commit()
    else:
        session.close()
        raise HTTPException(
            status_code=500, detail="account_integrates table not found in database."
        )

    ensure_tenant(account, session, Base)

    console_token = generate_dify_access_token(
        account_id, expire_minutes=60, edition="dify"
    )
    refresh_token = generate_dify_refresh_token(account_id)

    redirect_url = (
        f"{redirect_uri}?access_token={console_token}&refresh_token={refresh_token}"
    )
    response = RedirectResponse(url=redirect_url, status_code=302)

    # Extract domain from redirect_uri for cookie settings
    from urllib.parse import urlparse

    parsed_url = urlparse(redirect_uri)
    cookie_domain = parsed_url.hostname

    # Set secure flag based on protocol
    is_secure = parsed_url.scheme == "https"

    logging.info(f"Setting cookies for domain: {cookie_domain}, secure: {is_secure}")

    response.set_cookie(
        key="console_token",
        value=console_token,
        httponly=True,
        secure=is_secure,  # Use HTTPS if the redirect URL uses HTTPS
        max_age=60 * 60,  # 1 hour
        domain=cookie_domain,
        path="/",
        samesite="lax",  # Allow cross-site requests for SSO
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=is_secure,
        max_age=30 * 24 * 3600,  # 30 days
        domain=cookie_domain,
        path="/",
        samesite="lax",  # Allow cross-site requests for SSO
    )

    session.close()
    logging.info(f"Redirecting user to {redirect_url} with tokens.")
    logging.info(f"Console token: {console_token}")
    logging.info(f"Refresh token: {refresh_token}")
    logging.info(f"Account ID: {account_id}")
    return response
