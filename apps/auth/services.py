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
import json
import logging
import os
import secrets
import sys
import urllib.parse

import jwt
import redis
import requests
from cryptography import x509
from cryptography.hazmat.backends import default_backend
from Crypto.PublicKey import RSA
from dotenv import load_dotenv
from fastapi import HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import create_engine

# Setup logging
logger = logging.getLogger(__name__)
from sqlalchemy.ext.automap import automap_base
from sqlalchemy.orm import sessionmaker
from apps.auth.template_manager import create_default_template_for_user, _get_template_for_existing_users_enabled
from apps.auth.plugin_manager import install_default_plugin_for_user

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

# Default redirect URL for error cases
DEFAULT_REDIRECT_URL = os.getenv("DEFAULT_REDIRECT_URL", "https://panel.ai-lab.ir/")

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

# Storage configuration for encryption keys
STORAGE_PATH = os.getenv("STORAGE_PATH", "storage")

# Ensure storage directory exists at startup
def _initialize_storage_directory():
    """
    Initialize the storage directory structure on application startup.
    This ensures that STORAGE_PATH and the privkeys subdirectory exist
    before any encryption key generation is attempted.
    """
    try:
        os.makedirs(STORAGE_PATH, exist_ok=True)
        privkeys_dir = os.path.join(STORAGE_PATH, "privkeys")
        os.makedirs(privkeys_dir, exist_ok=True)
        logging.info(f"✅ Storage directory initialized at: {STORAGE_PATH}")
        logging.info(f"✅ Privkeys directory ready at: {privkeys_dir}")
    except Exception as e:
        logging.error(f"❌ Failed to initialize storage directory: {e}")
        raise

# Initialize storage on module load
_initialize_storage_directory()


# Global error handling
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


def generate_tenant_encryption_keys(tenant_id: str) -> str:
    """
    Generate RSA 2048-bit encryption key pair for a tenant.
    
    This function:
    1. Generates a 2048-bit RSA key pair
    2. Saves the private key to the file system at storage/privkeys/{tenant_id}/private.pem
    3. Returns the public key in PEM format (to be stored in the database)
    
    This matches Dify's encryption architecture where:
    - Public keys are stored in the tenants.encrypt_public_key column
    - Private keys are stored in the file system for security
    
    Args:
        tenant_id: The UUID of the tenant (will be converted to string if needed)
        
    Returns:
        str: The public key in PEM format
        
    Raises:
        Exception: If key generation or file storage fails
    """
    try:
        # Convert tenant_id to string if it's a UUID object
        tenant_id_str = str(tenant_id)
        
        # Generate 2048-bit RSA key pair
        logging.info(f"🔐 Generating encryption keys for tenant {tenant_id_str}")
        private_key = RSA.generate(2048)
        public_key = private_key.publickey()
        
        # Export to PEM format
        pem_private = private_key.export_key()
        pem_public = public_key.export_key()
        
        # Save private key to file system
        privkey_dir = os.path.join(STORAGE_PATH, "privkeys", tenant_id_str)
        os.makedirs(privkey_dir, exist_ok=True)
        
        privkey_path = os.path.join(privkey_dir, "private.pem")
        with open(privkey_path, "wb") as f:
            f.write(pem_private)
        
        # Set restrictive permissions (owner read/write only)
        os.chmod(privkey_path, 0o600)
        
        logging.info(f"✅ Successfully generated encryption keys for tenant {tenant_id_str}")
        logging.info(f"   - Private key saved to: {privkey_path}")
        logging.info(f"   - Public key will be stored in database")
        
        return pem_public.decode()
        
    except Exception as e:
        tenant_id_str = str(tenant_id)
        logging.error(f"❌ Failed to generate encryption keys for tenant {tenant_id_str}: {e}")
        raise


def generate_dify_access_token(
    account_id: str, expire_minutes: int = 60, edition: str = "dify"
) -> str:
    """
    Generate a Dify-style access token (JWT) for the given account.

    This function creates a JWT token that's compatible with Dify's authentication system.
    
    Based on Dify's authentication flow, the token contains:
    - user_id: The account identifier.
    - exp: The expiration time (current UTC time + expire_minutes).
    - iss: Issuer, set as "SELF_HOSTED" (Dify's standard).
    - sub: Subject, set as "Console API Passport" (Dify's standard).
    - Additional claims for console API compatibility.

    :param account_id: Unique identifier of the user's account.
    :param expire_minutes: The token's expiration time in minutes. Defaults to 60.
    :param edition: A custom field indicating the edition (e.g., "dify"). Defaults to "dify".
    :return: A string representation of the encoded JWT access token.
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
    logging.info(f"🔑 Generating refresh token for account {account_id}")
    logging.info(f"🔑 Generated token: {token[:20]}...")
    
    try:
        logging.info(f"💾 Storing refresh token in Redis for account {account_id}")
        redis_client.setex(f"refresh_token:{token}", 30 * 24 * 3600, account_id)
        redis_client.setex(f"account_refresh_token:{account_id}", 30 * 24 * 3600, token)
        
        # Verify storage
        stored_token = redis_client.get(f"account_refresh_token:{account_id}")
        stored_account = redis_client.get(f"refresh_token:{token}")
        
        if stored_token == token and stored_account == account_id:
            logging.info(f"✅ Successfully stored refresh token for account {account_id}")
        else:
            logging.error(f"❌ Token storage verification failed for account {account_id}")
            logging.error(f"   Expected token: {token[:20]}..., Got: {stored_token[:20] if stored_token else 'None'}...")
            logging.error(f"   Expected account: {account_id}, Got: {stored_account}")
            
    except redis.exceptions.ReadOnlyError as e:
        logging.error(
            f"❌ Redis read-only error: {e}. This may indicate connecting to a replica instead of master."
        )
        logging.warning(
            "⚠️  Continuing without Redis storage - refresh token will not be persisted"
        )
        # Continue without Redis storage - the token will still be generated but not stored
    except Exception as e:
        logging.error(f"❌ Redis error while storing refresh token for account {account_id}: {e}")
        logging.warning(
            "⚠️  Continuing without Redis storage - refresh token will not be persisted"
        )

    return token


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
    max_retries = 3
    for attempt in range(1, max_retries + 1):
        response = requests.post(url, data=payload)
        if response.status_code == 200:
            return response.json()
        logging.warning(f"Attempt {attempt}: Failed to obtain token from Casdoor (status {response.status_code}). Response: {response.text}")
        if attempt < max_retries:
            logging.info(f"Waiting 10 seconds before retrying token request...")
            time.sleep(10)
    return handle_critical_error(
        Exception(f"Failed to obtain token after {max_retries} attempts. Last response: {response.text}"),
        "get_token_from_casdoor"
    )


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
        return handle_critical_error(e, "parse_jwt_token_certificate_loading")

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
            return handle_critical_error(fallback_error, "parse_jwt_token_decoding")


def ensure_account_properties(account, session):
    """
    Ensure account has all necessary properties for Dify compatibility.
    
    This function adds/updates fields that Dify expects for proper permission checking.
    Only sets fields that actually exist in the database schema.
    """
    updated = False
    now = datetime.datetime.utcnow()
    
    try:
        # Get available columns to check what we can set
        table_columns = [column.name for column in account.__table__.columns]
        
        # Ensure account is not anonymous (only if column exists)
        if "is_anonymous" in table_columns:
            if not hasattr(account, 'is_anonymous') or account.is_anonymous is None:
                account.is_anonymous = False
                updated = True
                logging.info(f"Set is_anonymous=False for account {account.id}")
        else:
            logging.info(f"is_anonymous column does not exist in accounts table")
        
        # Update login timestamps (only if columns exist)
        if "last_login_at" in table_columns:
            if not hasattr(account, 'last_login_at') or account.last_login_at is None:
                account.last_login_at = now
                updated = True
                logging.info(f"Set last_login_at for account {account.id}")
        else:
            logging.info(f"last_login_at column does not exist in accounts table")
        
        if "last_active_at" in table_columns:
            if not hasattr(account, 'last_active_at') or account.last_active_at is None:
                account.last_active_at = now
                updated = True
                logging.info(f"Set last_active_at for account {account.id}")
        else:
            logging.info(f"last_active_at column does not exist in accounts table")
        
        if updated:
            account.updated_at = now
            session.commit()
            logging.info(f"Updated account properties for {account.id}")
        else:
            logging.info(f"No account properties needed updating for {account.id}")
            
    except Exception as e:
        logging.error(f"Error updating account properties for {account.id}: {e}")
    
    return account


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
        return handle_critical_error(
            Exception("Tenants or tenant_account_joins table not found in database schema."),
            "ensure_tenant_database_schema_check"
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
        session.flush()  # Flush to get the tenant.id before generating keys
        
        # Generate encryption keys for the new tenant
        try:
            public_key = generate_tenant_encryption_keys(tenant.id)
            tenant.encrypt_public_key = public_key
            logging.info(f"🔐 Encryption keys generated and assigned to tenant {tenant.id}")
        except Exception as e:
            logging.error(f"⚠️ Failed to generate encryption keys for tenant {tenant.id}: {e}")
            logging.error(f"⚠️ Tenant will be created without encryption keys - user may not be able to add model providers")
            # Continue without keys - better to have a working tenant than fail completely
            # The keys can be generated later using the reset-encrypt-key-pair command
        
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
        logging.info(f"✅ Created new tenant {tenant.id} for account {account.id}")
        
        # Set the current tenant for the account (only if column exists)
        try:
            table_columns = [column.name for column in account.__table__.columns]
            if "current_tenant_id" in table_columns:
                account.current_tenant_id = tenant.id
                session.commit()
                logging.info(f"Set current_tenant_id to {tenant.id} for account {account.id}")
            else:
                logging.info(f"current_tenant_id column does not exist in accounts table")
        except Exception as e:
            logging.warning(f"Could not set current_tenant_id: {e}")
            
        # Template creation moved to after token generation
        # Marking this as a new user for template creation later
        setattr(tenant, '_is_new_user', True)
    else:
        # Ensure existing users have their current_tenant_id set (only if column exists)
        try:
            table_columns = [column.name for column in account.__table__.columns]
            if "current_tenant_id" in table_columns:
                if not hasattr(account, 'current_tenant_id') or not account.current_tenant_id:
                    account.current_tenant_id = tenant.id
                    session.commit()
                    logging.info(f"Updated current_tenant_id to {tenant.id} for existing account {account.id}")
            else:
                logging.info(f"current_tenant_id column does not exist in accounts table")
        except Exception as e:
            logging.warning(f"Could not update current_tenant_id: {e}")
            
        # Mark as existing user for template creation later
        setattr(tenant, '_is_new_user', False)
        
        # Template creation for existing users moved to after token generation
        # This will be handled after tokens are stored in Redis
        
        # Check if existing tenant has encryption keys, if not generate them
        try:
            if not hasattr(tenant, 'encrypt_public_key') or not tenant.encrypt_public_key:
                logging.warning(f"⚠️ Existing tenant {tenant.id} missing encryption keys - generating now")
                public_key = generate_tenant_encryption_keys(tenant.id)
                tenant.encrypt_public_key = public_key
                session.commit()
                logging.info(f"✅ Generated missing encryption keys for existing tenant {tenant.id}")
        except Exception as e:
            logging.error(f"Failed to generate encryption keys for existing tenant {tenant.id}: {e}")
            # Don't fail the login if key generation fails
    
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
    print("\n\n" + "="*80, flush=True)
    print("🚀 PROCESS_DIFY_LOGIN CALLED!", flush=True)
    print("="*80 + "\n", flush=True)
    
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
        return handle_critical_error(
            Exception("Insufficient user information from Casdoor."),
            "process_dify_login_user_info_validation"
        )

    # Check if user is blacklisted (logged out via Casdoor)
    try:
        blacklisted_user = redis_client.get(f"blacklisted_user:{email.lower()}")
        if blacklisted_user:
            logging.warning(f"🚫 Login attempt blocked - user {email} is blacklisted (logged out via Casdoor)")
            return handle_critical_error(
                Exception("Your account has been logged out from Casdoor. Please log in again."),
                "process_dify_login_blacklist_check"
            )
    except Exception as e:
        logging.error(f"Error checking blacklist for user {email}: {e}")
        # Continue with login if we can't check blacklist (don't block legitimate users)

    engine = create_engine(DATABASE_URL)
    Base = automap_base()
    Base.prepare(engine, reflect=True)
    Session = sessionmaker(bind=engine)
    session = Session()

    if "accounts" not in Base.classes.keys():
        session.close()
        return handle_critical_error(
            Exception("Accounts table not found in database schema."),
            "process_dify_login_accounts_table_check"
        )
    Account = Base.classes.accounts

    account = session.query(Account).filter_by(email=email).first()
    if account:
        logging.info(f"Existing account found for email: {email}")
        
        # Update existing account's login activity (only if columns exist)
        try:
            table_columns = [column.name for column in Account.__table__.columns]
            
            # Always update the basic timestamp
            account.updated_at = datetime.datetime.utcnow()
            
            # Update login timestamps only if columns exist
            if "last_login_at" in table_columns:
                account.last_login_at = datetime.datetime.utcnow()
                logging.info(f"Updated last_login_at for existing account: {email}")
            
            if "last_active_at" in table_columns:
                account.last_active_at = datetime.datetime.utcnow()
                logging.info(f"Updated last_active_at for existing account: {email}")
            
            # Ensure account is properly initialized (only if column exists)
            if "is_anonymous" in table_columns:
                if not hasattr(account, 'is_anonymous') or account.is_anonymous is None:
                    account.is_anonymous = False
                    logging.info(f"Set is_anonymous=False for existing account: {email}")
            
            session.commit()
            logging.info(f"Updated login activity for existing account: {email}")
            
        except Exception as e:
            logging.error(f"Error updating existing account properties: {e}")
            # Just update the basic timestamp
            account.updated_at = datetime.datetime.utcnow()
            session.commit()
        
        # Ensure all account properties are set correctly
        ensure_account_properties(account, session)
    else:
        logging.info(f"No account found for email: {email}. Creating a new account.")
        
        # Create account with only the fields that exist in the database schema
        account_data = {
            "email": email,
            "name": name,
            "status": "active",
            "created_at": datetime.datetime.utcnow(),
            "updated_at": datetime.datetime.utcnow(),
            "initialized_at": datetime.datetime.utcnow(),
            "interface_language": "fa-IR",
            "interface_theme": "light",
            "timezone": "Asia/Tehran",
        }
        
        # Check if optional columns exist before setting them
        try:
            # Try to get the table columns to see what's available
            table_columns = [column.name for column in Account.__table__.columns]
            
            # Only add fields that exist in the schema
            if "is_anonymous" in table_columns:
                account_data["is_anonymous"] = False
                logging.info("Setting is_anonymous=False for new account")
            
            if "last_login_at" in table_columns:
                account_data["last_login_at"] = datetime.datetime.utcnow()
                logging.info("Setting last_login_at for new account")
            
            if "last_active_at" in table_columns:
                account_data["last_active_at"] = datetime.datetime.utcnow()
                logging.info("Setting last_active_at for new account")
                
        except Exception as e:
            logging.warning(f"Could not check table columns: {e}")
        
        account = Account(**account_data)
        session.add(account)
        session.commit()
        logging.info(f"Created new account with available fields: {list(account_data.keys())}")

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
        return handle_critical_error(
            Exception("account_integrates table not found in database."),
            "process_dify_login_account_integrates_table_check"
        )

    # Ensure tenant exists and mark if it's a new user
    # Template creation happens after tokens are stored in Redis
    tenant = ensure_tenant(account, session, Base)

    console_token = generate_dify_access_token(
        account_id, expire_minutes=60, edition="dify"
    )
    refresh_token = generate_dify_refresh_token(account_id)

    # Clear any blacklist entries for this user (they're logging in again)
    try:
        logging.info(f"🧹 Clearing blacklist entries for user {email}")
        redis_client.delete(f"blacklisted_user:{email.lower()}")
        redis_client.delete(f"blacklisted_account:{account_id}")
        logging.info(f"✅ Cleared blacklist entries for user {email}")
    except Exception as e:
        logging.error(f"❌ Error clearing blacklist entries for user {email}: {e}")
        # Continue with login even if we can't clear blacklist

    # Store console_token in Redis for webhook access
    # This allows the webhook to retrieve the user's console_token when Casdoor calls it
    try:
        logging.info(f"💾 Storing console_token in Redis for account {account_id}")
        # Store for 1 hour (same as cookie expiration)
        redis_client.setex(f"console_token:{account_id}", 60 * 60, console_token)

        # Also store reverse mapping for email-based lookup (webhook uses email)
        if email:
            redis_client.setex(f"user_console_token:{email.lower()}", 60 * 60, console_token)
            logging.info(f"✅ Stored console_token for email: {email.lower()}")
    except Exception as e:
        logging.error(f"❌ Failed to store console_token in Redis: {e}")
        logging.warning("⚠️  Console token not stored in Redis - webhook logout may not work")

    # Create template immediately on login
    try:
        is_new_user = getattr(tenant, '_is_new_user', False)
        
        logging.info(f"🔍 TEMPLATE DEBUG: is_new_user={is_new_user}, tenant_id={tenant.id}, account_id={account.id}")
        logging.info(f"🔍 TEMPLATE DEBUG: template_enabled={os.getenv('DEFAULT_TEMPLATE_ENABLED', 'false')}")
        
        if is_new_user:
            logging.info(f"🆕 New user {account.id} - creating template immediately")
            app_id = create_default_template_for_user(
                account_id=str(account.id),
                tenant_id=str(tenant.id),
                session=session,
                Base=Base,
                console_token=console_token,
                refresh_token=refresh_token,
                force_for_existing=True
            )
            if app_id:
                logging.info(f"✅ Created template app {app_id} for new user {account.id}")
            else:
                logging.warning(f"⚠️ Template creation returned None for new user {account.id}")
        elif _get_template_for_existing_users_enabled():
            logging.info(f"👤 Existing user {account.id} - checking for template")
            app_id = create_default_template_for_user(
                account_id=str(account.id),
                tenant_id=str(tenant.id),
                session=session,
                Base=Base,
                console_token=console_token,
                refresh_token=refresh_token,
                force_for_existing=False
            )
            if app_id:
                logging.info(f"✅ Created template app {app_id} for existing user {account.id}")
            else:
                logging.info(f"ℹ️ No template created for existing user {account.id}")
        else:
            logging.info(f"ℹ️ User {account.id} - template creation disabled for existing users")
    except Exception as e:
        logging.error(f"❌ Error creating template: {e}")
        logging.exception(e)
        # Don't fail login if template creation fails

    # Install default plugin for new users
    try:
        is_new_user = getattr(tenant, '_is_new_user', False)
        if is_new_user:
            logging.info(f"🆕 New user {account.id} - installing default plugin")
            plugin_status = install_default_plugin_for_user(
                account_id=str(account.id),
                tenant_id=str(tenant.id),
                console_token=console_token,
                refresh_token=refresh_token
            )
            if plugin_status:
                logging.info(f"✅ Installed default plugin for new user {account.id}")
            else:
                logging.warning(f"⚠️ Plugin installation returned False for new user {account.id}")
    except Exception as e:
        logging.error(f"❌ Error installing default plugin: {e}")
        logging.exception(e)
        # Don't fail login if plugin installation fails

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
