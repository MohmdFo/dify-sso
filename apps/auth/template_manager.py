#!/usr/bin/env python3
"""
Template Manager for Dify SSO Gateway

This module handles the automatic creation of default workflow templates
for new users after registration.
"""

import os
import json
import yaml
import logging
import uuid
import requests
import jwt
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError


def _get_template_enabled() -> bool:
    """Get template enabled setting from environment."""
    return os.getenv("DEFAULT_TEMPLATE_ENABLED", "false").lower() == "true"


def _get_template_path() -> str:
    """Get template path from environment."""
    return os.getenv("DEFAULT_TEMPLATE_PATH", "")


def _get_template_for_existing_users_enabled() -> bool:
    """Get template for existing users setting from environment."""
    return os.getenv("DEFAULT_TEMPLATE_FOR_EXISTING_USERS", "false").lower() == "true"


def _has_default_template(account_id: str, tenant_id: str, session: Session, Base,
                         console_token: Optional[str] = None,
                         refresh_token: Optional[str] = None) -> bool:
    """
    Check if a user already has a default template app using direct database query.
    
    Args:
        account_id: The ID of the account to check
        tenant_id: The ID of the user's tenant
        session: SQLAlchemy session
        Base: Automap base
        console_token: Not used in database approach (kept for compatibility)
        refresh_token: Not used in database approach (kept for compatibility)
        
    Returns:
        True if user already has a default template app, False otherwise
    """
    try:
        print(f"🔍 _has_default_template: Checking tenant_id={tenant_id} for account_id={account_id}", flush=True)
        
        # Check if apps table exists
        if 'apps' not in Base.classes.keys():
            logging.warning("⚠️ Apps table not found in database")
            return False
        
        App = Base.classes.apps
        
        # Query for apps with default template names
        default_template_names = [
            'DeepResearch Template',
            'Default Template',
            'Deep Research',
            'DeepResearch'
        ]
        
        print(f"🔍 Querying apps table for tenant_id={tenant_id} with names={default_template_names}", flush=True)
        
        existing_app = session.query(App).filter(
            App.tenant_id == tenant_id,
            App.name.in_(default_template_names)
        ).first()
        
        if existing_app:
            print(f"✅ Found existing app: {existing_app.id} ({existing_app.name}) in tenant {tenant_id}", flush=True)
            logging.info(f"✅ User {account_id} already has default template app: {existing_app.id} ({existing_app.name})")
            return True
        else:
            print(f"❌ No existing template found for tenant {tenant_id}", flush=True)
            logging.info(f"ℹ️ User {account_id} does not have a default template app")
            return False
            
    except Exception as e:
        logging.error(f"❌ Error checking for existing default template for user {account_id}: {e}")
        # If we can't check properly, err on the side of caution and assume they have one
        return True


def create_default_template_for_user(account_id: str, tenant_id: str, session: Session, Base, 
                                    console_token: Optional[str] = None, 
                                    refresh_token: Optional[str] = None,
                                    force_for_existing: bool = False) -> Optional[str]:
    """
    Create a default workflow template for a user.

    Args:
        account_id: The ID of the account
        tenant_id: The ID of the user's tenant
        session: SQLAlchemy session
        Base: Automap base with database schema
        console_token: Freshly generated console token (optional, will retrieve from Redis if not provided)
        refresh_token: Freshly generated refresh token (optional, will retrieve from Redis if not provided)
        force_for_existing: Whether to force creation for existing users (overrides env setting)

    Returns:
        The ID of the created app, or None if creation failed/disabled/already exists
    """
    template_enabled = _get_template_enabled()
    template_path = _get_template_path()
    template_for_existing_enabled = _get_template_for_existing_users_enabled()

    print(f"\n\n===== TEMPLATE CREATION DEBUG =====", flush=True)
    print(f"📥 create_default_template_for_user called for {account_id}", flush=True)
    print(f"🔍 Received tokens: console_token={'Yes (' + console_token[:30] + '...)' if console_token else 'NO'}, refresh_token={'Yes' if refresh_token else 'NO'}", flush=True)
    
    # Decode the JWT to see what's inside
    if console_token:
        try:
            import jwt as pyjwt
            # Decode without verification to see the payload
            decoded = pyjwt.decode(console_token, options={"verify_signature": False})
            print(f"🔓 Decoded JWT payload: {decoded}", flush=True)
            import datetime
            now = datetime.datetime.utcnow().timestamp()
            exp = decoded.get('exp', 0)
            print(f"⏰ Current time: {now}, Token exp: {exp}, Difference: {exp - now} seconds", flush=True)
        except Exception as e:
            print(f"❌ Failed to decode JWT: {e}", flush=True)
    
    print(f"===================================\n\n", flush=True)
    
    logging.info(f"📥 create_default_template_for_user called for {account_id}")
    logging.info(f"🔍 Received tokens: console_token={'Yes' if console_token else 'No'}, refresh_token={'Yes' if refresh_token else 'No'}")
    if console_token:
        logging.info(f"🔑 Console token preview: {console_token[:30]}...")

    print(f"🔍 Checking template_enabled: {template_enabled}", flush=True)
    if not template_enabled:
        print(f"❌ Template creation is DISABLED", flush=True)
        logging.info("Default template creation is disabled")
        return None

    print(f"🔍 Checking template_path: {template_path}", flush=True)
    print(f"🔍 Path exists: {os.path.exists(template_path) if template_path else False}", flush=True)
    if not template_path or not os.path.exists(template_path):
        print(f"❌ Template path not found or invalid", flush=True)
        logging.warning(f"Default template path not found: {template_path}")
        return None

    print(f"✅ Template checks passed, proceeding to duplicate check...", flush=True)
    # Check if user already has a default template (prevent duplicates)
    logging.info(f"🔍 Checking if user {account_id} (tenant {tenant_id}) already has template...")
    has_template = _has_default_template(account_id, tenant_id, session, Base, console_token, refresh_token)
    logging.info(f"🔍 Template check result: has_template={has_template}")
    print(f"🔍 Template check result: has_template={has_template}", flush=True)
    
    if has_template:
        print(f"⚠️  User already has template - SKIPPING", flush=True)
        logging.info(f"User {account_id} already has a default template - skipping creation")
        return None

    # For existing users, check if template creation is enabled
    if not force_for_existing and not template_for_existing_enabled:
        # This means we're being called for an existing user without explicit force
        # We need to determine if this is a new user or existing user context
        # For now, let's allow creation and let the calling code decide
        pass

    try:
        # Load template from file
        template_content = load_template_file(template_path)
        if not template_content:
            logging.error("Failed to load template content")
            return None

        # Create app via Dify API
        app_id = create_app_from_template(
            template_content, 
            account_id, 
            tenant_id, 
            session, 
            Base,
            console_token,
            refresh_token
        )

        if app_id:
            logging.info(f"✅ Created default template app {app_id} for user {account_id}")
        else:
            logging.error(f"❌ Failed to create default template for user {account_id}")

        return app_id
        
    except Exception as e:
        logging.error(f"Error creating default template for user {account_id}: {e}")
        return None


def _get_dify_domain() -> str:
    """Get Dify domain from environment."""
    domain = os.getenv("DIFY_DOMAIN", "http://localhost")
    # Ensure domain doesn't end with /
    return domain.rstrip('/')


def _get_user_tokens_from_redis(account_id: str) -> Optional[Dict[str, str]]:
    """
    Retrieve user's existing tokens from Redis.
    
    Args:
        account_id: The user's account ID
        
    Returns:
        Dictionary with tokens or None if not found
    """
    try:
        import redis
        
        # Connect to Redis
        redis_host = os.getenv("REDIS_HOST", "localhost")
        redis_port = int(os.getenv("REDIS_PORT", "6379"))
        redis_password = os.getenv("REDIS_PASSWORD", "")
        redis_db = int(os.getenv("REDIS_DB", "0"))
        
        redis_client = redis.Redis(
            host=redis_host,
            port=redis_port,
            password=redis_password if redis_password else None,
            db=redis_db,
            decode_responses=True
        )
        
        # Retrieve console_token from Redis
        console_token = redis_client.get(f"console_token:{account_id}")
        
        # Retrieve refresh_token from Redis
        refresh_token = redis_client.get(f"account_refresh_token:{account_id}")
        
        if not console_token:
            logging.warning(f"⚠️ No console_token found in Redis for account {account_id}")
            return None
            
        # Generate CSRF token using the same logic as in services.py
        csrf_payload = {
            "exp": datetime.utcnow() + timedelta(hours=24),
            "sub": account_id
        }
        secret_key = os.getenv("SECRET_KEY", "your-secret-key")
        csrf_token = jwt.encode(csrf_payload, secret_key, algorithm="HS256")
        
        return {
            "access_token": console_token,
            "csrf_token": csrf_token,
            "console_token": console_token,
            "refresh_token": refresh_token
        }
        
    except Exception as e:
        logging.error(f"❌ Error retrieving tokens from Redis: {e}")
        return None


def _generate_dify_tokens(account_id: str) -> Dict[str, str]:
    """
    Generate Dify API tokens (access token, CSRF token, console token) for the user.
    
    Returns:
        Dictionary with 'access_token', 'csrf_token', and 'console_token'
    """
    secret_key = os.getenv("SECRET_KEY", "your-secret-key")
    
    # Generate access token
    access_payload = {
        "user_id": account_id,
        "exp": datetime.utcnow() + timedelta(hours=24),
        "iss": "SELF_HOSTED",
        "sub": "Console API Passport"
    }
    access_token = jwt.encode(access_payload, secret_key, algorithm="HS256")
    
    # Generate CSRF token
    csrf_payload = {
        "exp": datetime.utcnow() + timedelta(hours=24),
        "sub": account_id
    }
    csrf_token = jwt.encode(csrf_payload, secret_key, algorithm="HS256")
    
    # Generate console token (same format as access token)
    console_payload = {
        "user_id": account_id,
        "exp": datetime.utcnow() + timedelta(hours=24),
        "iss": "SELF_HOSTED",
        "sub": "Console API Passport"
    }
    console_token = jwt.encode(console_payload, secret_key, algorithm="HS256")
    
    return {
        "access_token": access_token,
        "csrf_token": csrf_token,
        "console_token": console_token
    }


def create_app_via_api(template_content: str, account_id: str, template_name: str = "DeepResearch Template",
                      console_token: Optional[str] = None,
                      refresh_token: Optional[str] = None) -> Optional[str]:
    """
    Create an app in Dify using the /console/api/apps/imports API endpoint.
    
    Args:
        template_content: The YAML/JSON content of the template
        account_id: The ID of the account to create the app for
        template_name: Name for the created template
        console_token: Freshly generated console token (optional, will retrieve from Redis if not provided)
        refresh_token: Freshly generated refresh token (optional, will retrieve from Redis if not provided)
        
    Returns:
        The ID of the created app, or None if creation failed
    """
    try:
        dify_domain = _get_dify_domain()
        api_url = f"{dify_domain}/console/api/apps/imports"
        
        # Use provided tokens if available (freshly generated), otherwise retrieve from Redis
        if console_token and refresh_token:
            logging.info(f"✅ [CREATE_APP] Using freshly generated tokens for user {account_id}")
            logging.info(f"🔑 [CREATE_APP] Console token preview: {console_token[:30]}...")
            # Generate CSRF token
            csrf_payload = {
                "exp": datetime.utcnow() + timedelta(hours=24),
                "sub": account_id
            }
            secret_key = os.getenv("SECRET_KEY", "your-secret-key")
            csrf_token = jwt.encode(csrf_payload, secret_key, algorithm="HS256")
            
            tokens = {
                "access_token": console_token,
                "csrf_token": csrf_token,
                "console_token": console_token,
                "refresh_token": refresh_token
            }
        else:
            logging.warning(f"⚠️ [CREATE_APP] No fresh tokens provided (console_token={console_token is not None}, refresh_token={refresh_token is not None})")
            logging.warning(f"⚠️ [CREATE_APP] Falling back to Redis retrieval for user {account_id}")
            # Fall back to Redis retrieval
            tokens = _get_user_tokens_from_redis(account_id)
            
            # Last resort: generate new tokens
            if not tokens:
                logging.warning(f"⚠️ Tokens not found in Redis, generating new ones for user {account_id}")
                tokens = _generate_dify_tokens(account_id)
        
        headers = {
            "Authorization": f"Bearer {tokens['access_token']}",
            "X-CSRF-Token": tokens['csrf_token'],
            "Content-Type": "application/json"
        }
        
        # Use cookies for authentication as well (Dify expects this)
        cookies = {
            "access_token": tokens['access_token'],
            "csrf_token": tokens['csrf_token'],
            "console_token": tokens['console_token']  # Add console_token
        }
        
        # The API expects the raw YAML content as a JSON-encoded string
        # Looking at browser example: Content-Type is application/json but body is the YAML string
        logging.info(f"🚀 Creating app via Dify API: {api_url}")
        logging.info(f"📦 Sending template content ({len(template_content)} chars)")
        logging.info(f"🔍 Template preview: {template_content[:200]}...")
        
        # Send the YAML string as JSON (wrap it in quotes to make it a valid JSON string)
        response = requests.post(
            api_url, 
            headers=headers, 
            cookies=cookies, 
            json=template_content,  # This will JSON-encode the string properly
            timeout=30
        )
        
        logging.info(f"📡 Response status: {response.status_code}")
        if response.status_code != 200:
            logging.error(f"📡 Response body: {response.text[:500]}")
        
        if response.status_code == 200:
            result = response.json()
            app_id = result.get("app_id")
            
            if app_id:
                logging.info(f"✅ Successfully created app via API: {app_id}")
                return app_id
            else:
                logging.error(f"❌ API response missing app_id: {result}")
                return None
        else:
            logging.error(f"❌ API call failed with status {response.status_code}: {response.text}")
            return None
            
    except requests.exceptions.RequestException as e:
        logging.error(f"❌ Network error during API call: {e}")
        return None
    except Exception as e:
        logging.error(f"❌ Unexpected error during API app creation: {e}")
        return None


def load_template_file(template_path: str) -> Optional[str]:
    """
    Load template file content as raw string for API import.
    
    Args:
        template_path: Path to the template file
        
    Returns:
        Raw file content as string or None if loading failed
    """
    try:
        with open(template_path, 'r', encoding='utf-8') as f:
            content = f.read()
            logging.info(f"📄 Loaded template file: {template_path} ({len(content)} chars)")
            return content
                
    except FileNotFoundError as e:
        logging.error(f"❌ Template file not found: {template_path}")
        return None
    except Exception as e:
        logging.error(f"❌ Error loading template file {template_path}: {e}")
        return None


def create_app_from_template(template_content: str, account_id: str, tenant_id: str, session: Session, Base,
                           console_token: Optional[str] = None,
                           refresh_token: Optional[str] = None) -> Optional[str]:
    """
    Create a Dify app from template content using direct database insertion.
    
    This approach bypasses the Dify API and creates the app directly in the database,
    avoiding authentication issues with API tokens.
    
    Args:
        template_content: Raw template content (YAML/JSON string)
        account_id: ID of the account creating the app
        tenant_id: ID of the tenant (workspace)
        session: SQLAlchemy session
        Base: Automap base with database schema
        console_token: Not used in database approach (kept for compatibility)
        refresh_token: Not used in database approach (kept for compatibility)
        
    Returns:
        The ID of the created app or None if creation failed
    """
    try:
        import uuid
        import yaml
        import json
        from datetime import datetime
        
        logging.info(f"🎨 Creating app via DATABASE for user {account_id}")
        
        # Parse the template
        try:
            template_data = yaml.safe_load(template_content)
        except yaml.YAMLError:
            try:
                template_data = json.loads(template_content)
            except json.JSONDecodeError as e:
                logging.error(f"❌ Failed to parse template: {e}")
                return None
        
        # Extract app and workflow data
        app_data = template_data.get('app', {})
        workflow_data = template_data.get('workflow', {})
        
        # Check if required tables exist
        if 'apps' not in Base.classes.keys() or 'workflows' not in Base.classes.keys():
            logging.error("❌ Required tables (apps, workflows) not found in database")
            return None
        
        App = Base.classes.apps
        Workflow = Base.classes.workflows
        
        # Generate UUIDs
        app_id = str(uuid.uuid4())
        workflow_id = str(uuid.uuid4())
        now = datetime.utcnow()
        
        # Create app record
        new_app = App(
            id=app_id,
            tenant_id=tenant_id,
            name=app_data.get('name', 'DeepResearch Template'),
            mode=app_data.get('mode', 'advanced-chat'),
            icon=app_data.get('icon', '🔬'),
            icon_background=app_data.get('icon_background', '#FFEAD5'),
            status='normal',
            enable_site=app_data.get('enable_site', True),
            enable_api=app_data.get('enable_api', True),
            api_rpm=0,
            api_rph=0,
            is_demo=False,
            is_public=False,
            created_at=now,
            updated_at=now,
            is_universal=False,
            workflow_id=workflow_id,
            description=app_data.get('description', 'Default research workflow template'),
            tracing=None
        )
        
        # Create workflow record
        new_workflow = Workflow(
            id=workflow_id,
            tenant_id=tenant_id,
            app_id=app_id,
            type='workflow',
            version='draft',
            graph=json.dumps(workflow_data.get('graph', {})),
            features=json.dumps(workflow_data.get('features', {})),
            created_by=account_id,
            created_at=now,
            updated_by=account_id,
            updated_at=now,
            environment_variables=json.dumps(workflow_data.get('environment_variables', [])),
            conversation_variables=json.dumps(workflow_data.get('conversation_variables', []))
        )
        
        # Insert into database
        session.add(new_app)
        session.add(new_workflow)
        session.commit()
        
        logging.info(f"✅ Successfully created app {app_id} via DATABASE for user {account_id}")
        return app_id
        
    except Exception as e:
        logging.error(f"❌ Error creating app via DATABASE for user {account_id}: {e}")
        logging.exception(e)
        try:
            session.rollback()
        except:
            pass
        return None


def get_default_template_info() -> Dict[str, Any]:
    """
    Get information about the default template configuration.
    
    Returns:
        Dictionary with template configuration details
    """
    template_enabled = _get_template_enabled()
    template_path = _get_template_path()
    
    return {
        'enabled': template_enabled,
        'template_path': template_path,
        'template_exists': os.path.exists(template_path) if template_path else False,
        'template_format': get_template_format(template_path) if template_path else None
    }


def get_template_format(template_path: str) -> Optional[str]:
    """
    Determine the format of the template file.
    
    Args:
        template_path: Path to the template file
        
    Returns:
        'yaml', 'json', or None if format cannot be determined
    """
    if not os.path.exists(template_path):
        return None
        
    if template_path.lower().endswith(('.yml', '.yaml')):
        return 'yaml'
    elif template_path.lower().endswith('.json'):
        return 'json'
    else:
        return None


def validate_template_file(template_path: str) -> Dict[str, Any]:
    """
    Validate a template file and return validation results.
    
    Args:
        template_path: Path to the template file to validate
        
    Returns:
        Dictionary with validation results
    """
    result = {
        'valid': False,
        'errors': [],
        'warnings': [],
        'app_info': None,
        'workflow_info': None
    }
    
    try:
        if not os.path.exists(template_path):
            result['errors'].append(f"Template file not found: {template_path}")
            return result
            
        # Load the template
        template_data = load_template_file(template_path)
        if not template_data:
            result['errors'].append("Failed to parse template file")
            return result
            
        # Validate structure
        if 'app' not in template_data:
            result['errors'].append("Template missing 'app' section")
        else:
            result['app_info'] = template_data['app']
            
        if 'workflow' not in template_data:
            result['errors'].append("Template missing 'workflow' section")
        else:
            result['workflow_info'] = template_data['workflow']
            
        # Validate app section
        if 'app' in template_data:
            app = template_data['app']
            if not app.get('name'):
                result['warnings'].append("App name not specified, will use default")
            if not app.get('mode'):
                result['warnings'].append("App mode not specified, will use 'workflow'")
                
        # Validate workflow section
        if 'workflow' in template_data:
            workflow = template_data['workflow']
            if not workflow.get('graph'):
                result['warnings'].append("Workflow graph is empty")
                
        # If no errors, mark as valid
        if not result['errors']:
            result['valid'] = True
            
    except Exception as e:
        result['errors'].append(f"Error validating template: {str(e)}")
        
    return result