"""
Webhook handlers for Casdoor events.

This module handles webhooks from Casdoor, particularly logout events,
and provides HTML cleanup pages to clear browser state.
"""

import logging
import os
import requests
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

router = APIRouter()


@router.post("/webhook", summary="Handle Casdoor webhooks (POST)")
@router.get("/webhook", summary="Handle Casdoor webhooks (GET)")
async def handle_casdoor_webhook(request: Request):
    """
    Handle incoming webhooks from Casdoor.
    
    When a user logs out from Casdoor, this webhook returns an HTML page
    that clears all cookies and localStorage/sessionStorage for the Dify domain,
    then redirects to the login page.
    """
    try:
        # Handle both GET and POST requests
        if request.method == "GET":
            query_params = dict(request.query_params)
            logging.info(f"🔔 Received Casdoor webhook (GET): {query_params}")
            
            action = query_params.get("action", "")
            user_email = (
                query_params.get("extendedUser.email") or
                query_params.get("user", "")
            )
        else:
            payload_data = await request.json()
            logging.info(f"🔔 Received Casdoor webhook (POST): {payload_data}")
            
            action = payload_data.get("action", "")
            extended_user = payload_data.get("extendedUser", {})
            user_email = (
                extended_user.get("email") if extended_user else "" or
                payload_data.get("user", "")
            )
        
        logging.info(f"🔍 Webhook action: '{action}', user: '{user_email}'")
        
        # Check if this is a logout action
        if action.lower() != "logout":
            logging.info(f"⏭️  Ignoring non-logout action: {action}")
            return {"status": "ignored", "reason": f"Action {action} not handled"}
        
        logging.info(f"🚪 Processing logout webhook for user: {user_email}")
        
        # Get environment variables
        dify_domain = os.getenv("DIFY_DOMAIN", "dify.ai-lab.ir")
        
        # Extract domain without protocol for cookie clearing
        if "://" in dify_domain:
            dify_domain_clean = dify_domain.split("://")[1]
        else:
            dify_domain_clean = dify_domain
        
        # Construct login URL
        current_url = str(request.url)
        base_url = current_url.split("/auth/")[0]  # Get the base URL
        login_url = f"{base_url}/auth/login"
        
        cleanup_html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Logging out...</title>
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
                    border-top: 4px solid #e74c3c;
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
                <h3>Logging you out...</h3>
                <p>Clearing session data for {user_email}</p>
                <p>You will be redirected to login shortly.</p>
            </div>
            
            <script>
                console.log('🚪 Casdoor logout webhook triggered');
                console.log('👤 User: {user_email}');
                console.log('🧹 Clearing all cookies and storage for Dify domain');
                
                // Clear all cookies for the current domain
                document.cookie.split(";").forEach(function(c) {{ 
                    document.cookie = c.replace(/^ +/, "").replace(/=.*/, "=;expires=" + new Date().toUTCString() + ";path=/"); 
                }});
                
                // Clear localStorage
                try {{
                    localStorage.clear();
                    console.log('✅ localStorage cleared');
                }} catch(e) {{
                    console.log('❌ Could not clear localStorage:', e);
                }}
                
                // Clear sessionStorage
                try {{
                    sessionStorage.clear();
                    console.log('✅ sessionStorage cleared');
                }} catch(e) {{
                    console.log('❌ Could not clear sessionStorage:', e);
                }}
                
                // Clear specific cookies for Dify domain
                var difyDomain = '{dify_domain_clean}';
                var cookiesToClear = [
                    'console_token', 
                    'session', 
                    'auth', 
                    'user', 
                    'token',
                    'access_token',
                    'refresh_token',
                    'dify_session',
                    'JSESSIONID'
                ];
                
                console.log('🎯 Clearing specific cookies for domain:', difyDomain);
                
                cookiesToClear.forEach(function(cookieName) {{
                    // Clear for current domain
                    document.cookie = cookieName + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/";
                    document.cookie = cookieName + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/;domain=" + window.location.hostname;
                    
                    // Clear for Dify domain
                    document.cookie = cookieName + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/;domain=" + difyDomain;
                    document.cookie = cookieName + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/;domain=." + difyDomain;
                    
                    // Also try with different paths
                    document.cookie = cookieName + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/console;domain=" + difyDomain;
                    document.cookie = cookieName + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/api;domain=" + difyDomain;
                }});
                
                // Clear any IndexedDB data
                try {{
                    if ('indexedDB' in window) {{
                        indexedDB.databases().then(databases => {{
                            databases.forEach(db => {{
                                indexedDB.deleteDatabase(db.name);
                                console.log('✅ Cleared IndexedDB:', db.name);
                            }});
                        }});
                    }}
                }} catch(e) {{
                    console.log('❌ Could not clear IndexedDB:', e);
                }}
                
                console.log('✅ Cleanup complete, redirecting to login...');
                
                // Redirect to login after cleanup
                setTimeout(function() {{
                    window.location.href = '{login_url}';
                }}, 3000);
            </script>
        </body>
        </html>
        """
        
        logging.info(f"🎯 Returning cleanup HTML for user {user_email}")
        return HTMLResponse(content=cleanup_html)
        
    except Exception as e:
        logging.error(f"❌ Error in webhook handler: {str(e)}")
        
        # Return a simple cleanup page even if there's an error
        cleanup_html = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Logged out</title>
            <meta charset="utf-8">
        </head>
        <body>
            <h3>You have been logged out</h3>
            <p>Clearing session data...</p>
            <script>
                // Clear all storage
                try {
                    localStorage.clear();
                    sessionStorage.clear();
                    document.cookie.split(";").forEach(function(c) { 
                        document.cookie = c.replace(/^ +/, "").replace(/=.*/, "=;expires=" + new Date().toUTCString() + ";path=/"); 
                    });
                } catch(e) {
                    console.log('Error during cleanup:', e);
                }
                
                // Redirect to login
                setTimeout(function() {
                    window.location.href = '/auth/login';
                }, 2000);
            </script>
        </body>
        </html>
        """
        
        return HTMLResponse(content=cleanup_html)
