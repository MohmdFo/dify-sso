#!/usr/bin/env python3
"""
Plugin Manager for Dify SSO Gateway

This module handles the automatic installation of default plugins
for new users after registration.
"""

import os
import logging
import requests
import jwt
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List


def _get_plugin_enabled() -> bool:
    """Get plugin installation enabled setting from environment."""
    return os.getenv("DEFAULT_PLUGIN_ENABLED", "false").lower() == "true"


def _get_plugin_path() -> str:
    """Get plugin file path from environment."""
    return os.getenv("DEFAULT_PLUGIN_PATH", "")


def _get_dify_domain() -> str:
    """Get Dify domain from environment."""
    domain = os.getenv("DIFY_DOMAIN", "http://localhost")
    # Ensure domain doesn't end with /
    return domain.rstrip('/')


def _read_plugin_file(plugin_path: str) -> Optional[bytes]:
    """
    Read plugin file (.difypkg) from source code.
    
    Args:
        plugin_path: Path to the plugin file
        
    Returns:
        File content as bytes or None if reading failed
    """
    try:
        # Handle both absolute and relative paths
        if not os.path.isabs(plugin_path):
            # If relative, try to resolve from project root
            project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            plugin_path = os.path.join(project_root, plugin_path)
        
        with open(plugin_path, 'rb') as f:
            content = f.read()
            logging.info(f"📦 Loaded plugin file: {plugin_path} ({len(content)} bytes)")
            return content
                
    except FileNotFoundError as e:
        logging.error(f"❌ Plugin file not found: {plugin_path}")
        return None
    except Exception as e:
        logging.error(f"❌ Error reading plugin file {plugin_path}: {e}")
        return None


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


def _has_plugin_installed(tenant_id: str, plugin_unique_identifier: str, 
                          console_token: Optional[str] = None,
                          account_id: Optional[str] = None) -> bool:
    """
    Check if plugin is already installed for the tenant.
    
    Args:
        tenant_id: The tenant ID
        plugin_unique_identifier: The plugin unique identifier to check
        console_token: Console token for API authentication
        account_id: The account ID for CSRF token generation
        
    Returns:
        True if plugin is installed, False otherwise
    """
    try:
        dify_domain = _get_dify_domain()
        api_url = f"{dify_domain}/console/api/workspaces/current/plugin/list"
        
        # Get tokens
        if not console_token:
            logging.warning("⚠️ No console_token provided, cannot check installed plugins")
            return False
        
        # Generate CSRF token - use account_id if available, otherwise tenant_id
        secret_key = os.getenv("SECRET_KEY", "your-secret-key")
        csrf_sub = account_id if account_id else tenant_id
        csrf_payload = {
            "exp": datetime.utcnow() + timedelta(hours=24),
            "sub": csrf_sub
        }
        csrf_token = jwt.encode(csrf_payload, secret_key, algorithm="HS256")
        
        headers = {
            "Authorization": f"Bearer {console_token}",
            "X-CSRF-Token": csrf_token,
            "Content-Type": "application/json"
        }
        
        cookies = {
            "access_token": console_token,
            "csrf_token": csrf_token,
            "console_token": console_token
        }
        
        logging.info(f"🔍 Checking if plugin {plugin_unique_identifier} is already installed...")
        
        response = requests.get(
            api_url,
            headers=headers,
            cookies=cookies,
            params={"page": 1, "page_size": 100},
            timeout=30
        )
        
        if response.status_code == 200:
            result = response.json()
            plugins = result.get("plugins", [])
            
            # Check if plugin_unique_identifier exists in installed plugins
            for plugin in plugins:
                if plugin.get("unique_identifier") == plugin_unique_identifier:
                    logging.info(f"✅ Plugin {plugin_unique_identifier} is already installed")
                    return True
            
            logging.info(f"ℹ️ Plugin {plugin_unique_identifier} is not installed")
            return False
        else:
            logging.warning(f"⚠️ Failed to check installed plugins: {response.status_code} - {response.text[:200]}")
            # If we can't check, assume not installed to allow installation attempt
            return False
            
    except Exception as e:
        logging.error(f"❌ Error checking if plugin is installed: {e}")
        # If we can't check, assume not installed to allow installation attempt
        return False


def _upload_plugin_package(plugin_content: bytes, console_token: str, account_id: str) -> Optional[str]:
    """
    Upload plugin package file to Dify and get unique identifier.
    
    Args:
        plugin_content: Plugin file content as bytes
        console_token: Console token for API authentication
        account_id: The account ID for CSRF token generation
        
    Returns:
        Plugin unique identifier or None if upload failed
    """
    try:
        dify_domain = _get_dify_domain()
        api_url = f"{dify_domain}/console/api/workspaces/current/plugin/upload/pkg"
        
        # Generate CSRF token - must use account_id
        secret_key = os.getenv("SECRET_KEY", "your-secret-key")
        csrf_payload = {
            "exp": datetime.utcnow() + timedelta(hours=24),
            "sub": account_id
        }
        csrf_token = jwt.encode(csrf_payload, secret_key, algorithm="HS256")
        
        headers = {
            "Authorization": f"Bearer {console_token}",
            "X-CSRF-Token": csrf_token,
        }
        
        cookies = {
            "access_token": console_token,
            "csrf_token": csrf_token,
            "console_token": console_token
        }
        
        # Prepare multipart form data
        files = {
            'pkg': ('plugin.difypkg', plugin_content, 'application/octet-stream')
        }
        
        logging.info(f"📤 Uploading plugin package to Dify...")
        logging.info(f"📦 Plugin size: {len(plugin_content)} bytes")
        
        response = requests.post(
            api_url,
            headers=headers,
            cookies=cookies,
            files=files,
            timeout=60  # Longer timeout for file upload
        )
        
        logging.info(f"📡 Upload response status: {response.status_code}")
        
        if response.status_code == 200:
            result = response.json()
            unique_identifier = result.get("unique_identifier")
            
            if unique_identifier:
                logging.info(f"✅ Successfully uploaded plugin, unique_identifier: {unique_identifier}")
                return unique_identifier
            else:
                logging.error(f"❌ Upload response missing unique_identifier: {result}")
                return None
        else:
            logging.error(f"❌ Plugin upload failed with status {response.status_code}: {response.text[:500]}")
            return None
            
    except requests.exceptions.RequestException as e:
        logging.error(f"❌ Network error during plugin upload: {e}")
        return None
    except Exception as e:
        logging.error(f"❌ Unexpected error during plugin upload: {e}")
        return None


def _install_plugin_via_api(plugin_unique_identifier: str, console_token: str, account_id: str) -> bool:
    """
    Install plugin using the unique identifier.
    
    Args:
        plugin_unique_identifier: The plugin unique identifier from upload
        console_token: Console token for API authentication
        account_id: The account ID for CSRF token generation
        
    Returns:
        True if installation was successful, False otherwise
    """
    try:
        dify_domain = _get_dify_domain()
        api_url = f"{dify_domain}/console/api/workspaces/current/plugin/install/pkg"
        
        # Generate CSRF token - must use account_id
        secret_key = os.getenv("SECRET_KEY", "your-secret-key")
        csrf_payload = {
            "exp": datetime.utcnow() + timedelta(hours=24),
            "sub": account_id
        }
        csrf_token = jwt.encode(csrf_payload, secret_key, algorithm="HS256")
        
        headers = {
            "Authorization": f"Bearer {console_token}",
            "X-CSRF-Token": csrf_token,
            "Content-Type": "application/json"
        }
        
        cookies = {
            "access_token": console_token,
            "csrf_token": csrf_token,
            "console_token": console_token
        }
        
        payload = {
            "plugin_unique_identifiers": [plugin_unique_identifier]
        }
        
        logging.info(f"🔧 Installing plugin {plugin_unique_identifier}...")
        
        response = requests.post(
            api_url,
            headers=headers,
            cookies=cookies,
            json=payload,
            timeout=60
        )
        
        logging.info(f"📡 Install response status: {response.status_code}")
        
        if response.status_code == 200:
            result = response.json()
            task_id = result.get("task_id")
            all_installed = result.get("all_installed", False)
            
            if all_installed:
                logging.info(f"✅ Plugin {plugin_unique_identifier} installed successfully")
                return True
            elif task_id:
                logging.info(f"⏳ Plugin installation started, task_id: {task_id}")
                # Installation is in progress, consider it successful initiation
                return True
            else:
                logging.warning(f"⚠️ Install response missing expected fields: {result}")
                return False
        else:
            logging.error(f"❌ Plugin installation failed with status {response.status_code}: {response.text[:500]}")
            return False
            
    except requests.exceptions.RequestException as e:
        logging.error(f"❌ Network error during plugin installation: {e}")
        return False
    except Exception as e:
        logging.error(f"❌ Unexpected error during plugin installation: {e}")
        return False


def install_default_plugin_for_user(account_id: str, tenant_id: str, 
                                    console_token: Optional[str] = None,
                                    refresh_token: Optional[str] = None) -> bool:
    """
    Install default plugin for a user.
    
    Args:
        account_id: The ID of the account
        tenant_id: The ID of the user's tenant
        console_token: Freshly generated console token (optional, will retrieve from Redis if not provided)
        refresh_token: Freshly generated refresh token (optional, will retrieve from Redis if not provided)
        
    Returns:
        True if plugin was installed successfully, False otherwise
    """
    plugin_enabled = _get_plugin_enabled()
    plugin_path = _get_plugin_path()
    
    logging.info(f"🔌 install_default_plugin_for_user called for account {account_id}, tenant {tenant_id}")
    logging.info(f"🔍 Plugin enabled: {plugin_enabled}, Plugin path: {plugin_path}")
    
    if not plugin_enabled:
        logging.info("Plugin installation is disabled")
        return False
    
    if not plugin_path:
        logging.warning("DEFAULT_PLUGIN_PATH not configured")
        return False
    
    # Check if plugin file exists
    if not os.path.isabs(plugin_path):
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        full_plugin_path = os.path.join(project_root, plugin_path)
    else:
        full_plugin_path = plugin_path
    
    if not os.path.exists(full_plugin_path):
        logging.warning(f"Plugin file not found: {full_plugin_path}")
        return False
    
    # Get console token if not provided
    if not console_token:
        logging.info("No console_token provided, retrieving from Redis...")
        tokens = _get_user_tokens_from_redis(account_id)
        if tokens:
            console_token = tokens.get("console_token")
        else:
            logging.error("❌ Could not retrieve console_token from Redis")
            return False
    
    try:
        # Step 1: Read plugin file
        logging.info(f"📖 Reading plugin file from {full_plugin_path}...")
        plugin_content = _read_plugin_file(plugin_path)
        if not plugin_content:
            logging.error("❌ Failed to read plugin file")
            return False
        
        # Step 2: Upload plugin package
        logging.info("📤 Uploading plugin package to Dify...")
        plugin_unique_identifier = _upload_plugin_package(plugin_content, console_token, account_id)
        if not plugin_unique_identifier:
            logging.error("❌ Failed to upload plugin package")
            return False
        
        # Step 3: Check if plugin is already installed
        logging.info(f"🔍 Checking if plugin {plugin_unique_identifier} is already installed...")
        if _has_plugin_installed(tenant_id, plugin_unique_identifier, console_token, account_id):
            logging.info(f"✅ Plugin {plugin_unique_identifier} is already installed, skipping installation")
            return True
        
        # Step 4: Install plugin
        logging.info(f"🔧 Installing plugin {plugin_unique_identifier}...")
        install_success = _install_plugin_via_api(plugin_unique_identifier, console_token, account_id)
        
        if install_success:
            logging.info(f"✅ Successfully installed default plugin for user {account_id}")
            return True
        else:
            logging.error(f"❌ Failed to install plugin for user {account_id}")
            return False
            
    except Exception as e:
        logging.error(f"❌ Error installing default plugin for user {account_id}: {e}")
        logging.exception(e)
        return False

