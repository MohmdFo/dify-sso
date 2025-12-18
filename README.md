# Dify SSO Gateway

Dify SSO Gateway is a FastAPI-based Single Sign-On (SSO) service that integrates with [Casdoor](https://casdoor.org/) to provide OAuth-based authentication and token management in a Dify-like format. The gateway handles user login, signup, and callback flows while dynamically constructing callback URLs and generating both access and refresh tokens. It also includes health-check endpoints, API versioning, and logging to ensure a scalable and maintainable authentication solution.

**🚀 NEW in v0.1.0: Automatic Tenant Encryption Key Generation** - The gateway now automatically generates RSA encryption keys for tenants, fixing the critical issue where users couldn't add model provider credentials. See [TENANT_ENCRYPTION_KEY_GENERATION.md](TENANT_ENCRYPTION_KEY_GENERATION.md) for details.

**🚀 NEW in v0.0.0-rc.30: Complete Session Invalidation System** - Users are now properly logged out from Dify when logging out from Casdoor, with comprehensive token blacklisting and middleware protection.

---

## Table of Contents

- [Dify SSO Gateway](#dify-sso-gateway)
  - [Table of Contents](#table-of-contents)
  - [Overview](#overview)
  - [Purpose and Issues Addressed](#purpose-and-issues-addressed)
    - [What Problems Are Solved?](#what-problems-are-solved)
  - [Architecture and Project Structure](#architecture-and-project-structure)
    - [Description of Key Components](#description-of-key-components)
  - [Features](#features)
  - [Complete Session Invalidation System](#complete-session-invalidation-system)
    - [How Session Invalidation Works](#how-session-invalidation-works)
    - [Token Blacklisting Mechanism](#token-blacklisting-mechanism)
    - [Authentication Middleware](#authentication-middleware)
    - [Webhook Logout Process](#webhook-logout-process)
  - [Installation and Setup](#installation-and-setup)
    - [Prerequisites](#prerequisites)
    - [Dependencies](#dependencies)
  - [Environment Configuration](#environment-configuration)
  - [Usage](#usage)
    - [Running in Development Mode](#running-in-development-mode)
    - [Running in Production Mode](#running-in-production-mode)
    - [CLI Commands](#cli-commands)
  - [How It Works](#how-it-works)
  - [Logging and Error Handling](#logging-and-error-handling)
  - [API Endpoints](#api-endpoints)
    - [Authentication Endpoints (`/v1/auth/`)](#authentication-endpoints-v1auth)
    - [Core Endpoints (`/v1/`)](#core-endpoints-v1)
  - [Testing and Debugging](#testing-and-debugging)
  - [Troubleshooting](#troubleshooting)
  - [Additional Considerations](#additional-considerations)
  - [License](#license)

---

## Overview

The **Dify SSO Gateway** is built using FastAPI and modularizes authentication into distinct components. It leverages:

- **OAuth and Casdoor Integration:** Authenticate users via Casdoor with dynamic callback URL generation.
- **Dify-like Token Generation:** Custom JWT-based access and refresh tokens.
- **Complete Session Invalidation:** Comprehensive logout mechanism with token blacklisting and middleware protection.
- **API Versioning and Pagination:** Built-in support for API versioning (e.g., `/v1/`) and pagination.
- **Structured Logging:** Syslog-ready JSON logging using Loguru for production-grade logging.
- **CLI Operations:** A command-line interface (via Typer) to run the application in development or production and manage migrations.

---

## Purpose and Issues Addressed

### What Problems Are Solved?

- **Centralized Authentication:** Consolidates user authentication via Casdoor, reducing complexity across applications.
- **Seamless SSO Integration:** Provides a uniform SSO flow (login, signup, callback) ensuring consistency across deployments.
- **Token Management:** Implements token generation (access and refresh tokens) in a Dify-like style, making it easier to integrate with existing Dify services.
- **Complete Session Termination:** **NEW** - Ensures users are properly logged out from Dify when logging out from Casdoor, preventing unauthorized access.
- **Dynamic URL Handling:** Dynamically creates callback URLs based on the incoming request, reducing hardcoded endpoints and easing deployment across environments.
- **Maintainability and Scalability:** Splits functionality into modular components (e.g., core health checks, auth services) for easier maintenance and potential future extensions.

---

## Architecture and Project Structure

```
dify-sso-gateway/
├── apps/
│   ├── auth/                         # Authentication module (SSO with Casdoor integration)
│   │   ├── __init__.py
│   │   ├── routers.py                # Contains endpoints: /login, /signup, /callback
│   │   ├── services.py               # Business logic: token generation, OAuth interactions, database handling
│   │   ├── webhooks.py               # Webhook handlers for Casdoor events and logout processing
│   │   └── middleware.py             # Authentication middleware for blacklist checking
│   ├── core/                         # Core utilities and endpoints
│   │   ├── routers/
│   │   │   └── health.py             # Health and version endpoints
│   │   └── cli.py                   # CLI commands to run server/migrations
│   ├── metrics/                      # Metrics and monitoring
│   │   ├── base.py
│   │   ├── middleware.py
│   │   └── routers.py
│   └── main.py                      # Aggregates routers, applies middleware, and configures API versioning
├── conf/
│   ├── logging.py                    # Logging configuration (syslog JSON sink using Loguru)
│   └── settings.py                   # Application settings (environment variables and .env file parsing)
├── manage.py                        # CLI entry point (Typer-based command runner)
├── requirements.txt                 # Python dependencies
├── pyproject.toml                   # Project configuration
└── README.md                        # This file
```

### Description of Key Components

- **apps/auth/routers.py:**  
  Contains the endpoints for login (`/login`), signup (`/signup`), and callback (`/callback`). Uses FastAPI's dynamic URL generation (`request.url_for`) to construct callback URLs.

- **apps/auth/services.py:**  
  Implements all business logic such as:
  - Building Casdoor OAuth URLs.
  - Exchanging code for token via OAuth.
  - Parsing JWT tokens using a provided certificate.
  - Handling database interactions to upsert accounts, link integrates, and ensure tenant creation.
  - Generating access and refresh tokens using JWT and Redis.
  - **NEW:** Blacklist checking during login and blacklist clearing.

- **apps/auth/webhooks.py:**  
  **NEW:** Handles webhook events from Casdoor, particularly logout events:
  - Processes Casdoor logout webhooks.
  - Implements complete session invalidation.
  - Manages token blacklisting in Redis.
  - Provides debug and testing endpoints.

- **apps/auth/middleware.py:**  
  **NEW:** Authentication middleware that:
  - Intercepts all requests before they reach Dify.
  - Checks for blacklisted tokens, users, and accounts.
  - Returns 401 Unauthorized for blacklisted sessions.
  - Prevents access even with valid browser cookies.

- **apps/core/routers/health.py:**  
  Provides a basic health-check endpoint to monitor the status and version of the gateway.

- **apps/main.py:**  
  The central application file where routers from the authentication and core modules are aggregated. API versioning is applied here, so endpoints are organized under routes like `/v1/`. **NEW:** Includes blacklist middleware.

- **conf/settings.py:**  
  Manages environment configurations using Pydantic and dotenv. This makes sure the application parameters (database URLs, secret keys, etc.) are set up correctly.

- **conf/logging.py:**  
  Customizes log output in a JSON syslog format using Loguru, aiding in production logging and monitoring.

- **manage.py & apps/core/cli.py:**  
  Provide a command-line interface to run the server in development (`runserver`) or production (`runprod`) mode and to handle migrations if needed.

---

## Features

- **OAuth with Casdoor:** Easily integrate SSO using Casdoor's OAuth endpoints.
- **JWT Token Generation:** Creates secure access and refresh tokens mimicking the Dify implementation.
- **Complete Session Invalidation:** **NEW** - Comprehensive logout mechanism with token blacklisting.
- **Authentication Middleware:** **NEW** - Intercepts and blocks blacklisted requests.
- **Webhook Support:** Handles Casdoor webhooks to synchronize logout events with Dify.
- **Dynamic Callback URLs:** Automatically builds callback URLs dynamically from the request context.
- **Versioned APIs:** Uses `fastapi_versioning` to neatly structure endpoints by version.
- **Pagination Support:** Integrated pagination support using `fastapi_pagination`.
- **Structured JSON Logging:** Logs output in a JSON format suitable for Syslog/centralized logging infrastructures.
- **CLI Management:** Provides commands to run the development server, production server, and perform migrations.

---

## Complete Session Invalidation System

### How Session Invalidation Works

The complete session invalidation system ensures that when a user logs out from Casdoor, they are also properly logged out from Dify. This addresses the core issue where users remained logged in to Dify despite logging out from Casdoor.

#### The Problem We Solved

**Before v0.0.0-rc.30:**
- Users logged out from Casdoor → Webhook called Dify's logout API
- Dify's logout API returned 200 OK (server-side logout successful)
- **BUT** browser cookies (`console_token`, `refresh_token`) remained valid
- Users could still access Dify with valid browser cookies
- Session was not truly terminated

**After v0.0.0-rc.30:**
- Users logged out from Casdoor → Webhook triggers complete session invalidation
- Dify's logout API is called (server-side logout)
- Tokens are blacklisted in Redis (prevents reuse)
- All Redis tokens are cleaned up
- Authentication middleware blocks blacklisted requests
- **Result:** Users are completely logged out and cannot access Dify

### Token Blacklisting Mechanism

The system implements a comprehensive blacklisting mechanism using Redis:

#### Blacklist Entries

1. **Token Blacklist:** `blacklisted_token:{console_token}`
   - Prevents specific tokens from being used
   - Expires after 24 hours

2. **User Blacklist:** `blacklisted_user:{email}`
   - Prevents specific users from logging in
   - Expires after 24 hours

3. **Account Blacklist:** `blacklisted_account:{account_id}`
   - Prevents specific accounts from accessing the system
   - Expires after 24 hours

#### Blacklist Lifecycle

```
┌─────────────────────────────────────────────────────────────────┐
│                    Session Invalidation Flow                    │
└─────────────────────────────────────────────────────────────────┘

1. User Logs Out from Casdoor
   ↓
2. Webhook Triggered (/v1/auth/webhook)
   ↓
3. Call Dify Logout API (server-side logout)
   ↓
4. Blacklist Tokens in Redis
   ├── blacklisted_token:{console_token}
   ├── blacklisted_user:{email}
   └── blacklisted_account:{account_id}
   ↓
5. Clean Up Redis Tokens
   ├── console_token:{account_id}
   ├── user_console_token:{email}
   └── refresh_token:{token_hash}
   ↓
6. User Tries to Access Dify
   ↓
7. Middleware Check (check_blacklisted_tokens_middleware)
   ├── Check token blacklist
   ├── Check user blacklist
   └── Check account blacklist
   ↓
8. Decision
   ├── If Blacklisted → Return 401 Unauthorized
   └── If Not Blacklisted → Allow Access
   ↓
9. User Logs In Again
   ↓
10. Clear Blacklist Entries
    ↓
11. Allow Normal Access
```

### Authentication Middleware

The authentication middleware (`apps/auth/middleware.py`) runs early in the request pipeline and performs the following checks:

#### Middleware Flow

1. **Extract Token:** Gets `console_token` from Authorization header or cookies
2. **Check Token Blacklist:** Verifies if the token is blacklisted
3. **Check User Blacklist:** Verifies if the user is blacklisted
4. **Check Account Blacklist:** Verifies if the account is blacklisted
5. **Decision:** 
   - If any blacklist entry found → Return 401 Unauthorized
   - If no blacklist entries → Continue to next middleware/handler

#### Middleware Configuration

The middleware is configured in `apps/main.py`:

```python
# Add middleware (order matters - blacklist check should be early)
app.middleware("http")(check_blacklisted_tokens_middleware)
app.add_middleware(PrometheusMetricsMiddleware, app_name="dify-sso-gateway")
app.add_middleware(MetricsContextMiddleware)
```

### Webhook Logout Process

The webhook logout process (`apps/auth/webhooks.py`) handles Casdoor logout events:

#### Complete Session Invalidation Function

```python
def invalidate_dify_session_completely(account_id: str, console_token: str, user_email: str) -> bool:
    """
    Completely invalidate a Dify session by:
    1. Calling Dify's logout API (server-side)
    2. Blacklisting tokens in Redis (prevents reuse)
    3. Cleaning up all related tokens
    """
```

#### Process Steps

1. **Server-Side Logout:** Call Dify's `/console/api/logout` endpoint
2. **Token Blacklisting:** Create blacklist entries in Redis
3. **Token Cleanup:** Remove all related tokens from Redis
4. **Verification:** Ensure all cleanup operations completed successfully

#### Webhook Endpoints

- **POST/GET `/v1/auth/webhook`** - Main webhook handler for Casdoor events
- **GET `/v1/auth/webhook/test-complete-logout/{email}`** - Test complete logout functionality
- **GET `/v1/auth/webhook/debug/redis`** - Debug Redis state
- **GET `/v1/auth/webhook/debug/user/{email}`** - Debug specific user tokens

---

## Installation and Setup

### Prerequisites

- Python 3.7 or higher
- A PostgreSQL database (for account and tenant management)
- Redis (for storing refresh tokens and blacklist entries)
- [Uvicorn](https://www.uvicorn.org/) installed (check PATH)
- Environment variables setup via a `.env` file (see below)

### Dependencies

Create a `requirements.txt` file with the following (or similar) packages:

```
fastapi
uvicorn
loguru
sqlalchemy
redis
python-dotenv
requests
cryptography
pyjwt
fastapi_pagination
fastapi_versioning
typer
```

Install dependencies using:

```bash
pip install -r requirements.txt
```

---

## Environment Configuration

Create a `.env` file at the root of your project with the following sample contents:

```dotenv
# Server Configuration
BASE_URL=http://127.0.0.1:8000
DEBUG=true

# Database Configuration
DATABASE_URL=postgresql://username:password@hostname:5432/databasename
DB_USER=postgres
DB_PASSWORD=yourpassword
DB_HOST=localhost
DB_PORT=5432
DB_NAME=yourdb

# Casdoor Credentials
CASDOOR_ENDPOINT=https://casdoor.example.com
CASDOOR_CLIENT_ID=your_client_id
CASDOOR_CLIENT_SECRET=your_client_secret
CASDOOR_ORG_NAME=your_org
CASDOOR_APP_NAME=your_app
CASDOOR_CERT_PATH=/path/to/casdoor/certificate.pem

# Security
SECRET_KEY=your_secret_key

# Redis Configuration
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=your_redis_password
REDIS_DB=0

# Dify Configuration
DIFY_DOMAIN=dify.ai-lab.ir
```

Adjust the values according to your environment and deployment details.

---

## Usage

### Running in Development Mode

For development with auto-reload enabled, run:

```bash
python manage.py runserver
```

This command invokes Uvicorn, serving the FastAPI application with hot reload enabled.

### Running in Production Mode

For production, run with multiple workers:

```bash
python manage.py runprod --host 0.0.0.0 --port 8000 --workers 4
```

This starts the application in production mode with the specified host, port, and number of workers.

### CLI Commands

The following commands are available via the CLI entry point (`manage.py`):

- **Development Server:**  
  `python manage.py runserver`

- **Production Server:**  
  `python manage.py runprod --host 0.0.0.0 --port 8000 --workers 4`

- **Migrations (if using Alembic):**  
  - Create Migration:  
    `python manage.py makemigrations "Your migration message"`  
  - Apply Migrations:  
    `python manage.py migrate`

---

## How It Works

### Authentication Flow

1. **User Initiates OAuth Flow:**  
   A user visits `/auth/login` or `/auth/signup`. Using FastAPI's `request.url_for("callback")`, the application dynamically constructs the callback URL to be used by Casdoor.

2. **Redirection to Casdoor:**  
   The corresponding service function builds the Casdoor OAuth URL. The user is then redirected to Casdoor for authentication.

3. **Callback Handling:**  
   After successful authentication, Casdoor redirects back to `/auth/callback` with an authorization code.  
   - The callback endpoint extracts this code and exchanges it for an access token.
   - The returned token is parsed using a public key extracted from a certificate.
   - The application then checks (or creates) the user's account and associates any necessary integrations in the database.
   - **NEW:** Checks if the user is blacklisted before allowing login.
   - **NEW:** Clears any existing blacklist entries for the user.
   - Finally, it generates a Dify-style access token and refresh token. These tokens are sent back (and set as cookies) via a redirect response.

4. **Token Management:**  
   The access token (JWT) and refresh token (stored in Redis) allow the authenticated user to interact with protected endpoints.

5. **API Versioning and Pagination:**  
   The gateway uses API versioning so endpoints are available under paths like `/v1/`, and integrates pagination support for any endpoints that might need it.

### Logout Flow

1. **User Logs Out from Casdoor:**  
   User initiates logout from Casdoor interface.

2. **Webhook Triggered:**  
   Casdoor sends a webhook to `/v1/auth/webhook` with logout event.

3. **Complete Session Invalidation:**  
   The webhook handler:
   - Calls Dify's logout API (server-side logout)
   - Blacklists tokens in Redis (prevents reuse)
   - Cleans up all related tokens from Redis

4. **Middleware Protection:**  
   When user tries to access Dify:
   - Middleware checks for blacklisted tokens/users/accounts
   - If blacklisted → Returns 401 Unauthorized
   - If not blacklisted → Allows access

5. **Re-login Process:**  
   When user logs in again:
   - Blacklist entries are cleared
   - New tokens are generated
   - Normal access is restored

---

## Logging and Error Handling

- **Structured Logging:**  
  Using Loguru, the application outputs logs in a JSON format suitable for syslog integration. The configuration is centralized in `conf/logging.py`.
  
- **Error Handling:**  
  Custom exception handling is implemented for token validation, database schema validation, and OAuth errors. HTTP exceptions are raised with detailed messages.

- **Session Invalidation Logging:**  
  **NEW:** Comprehensive logging for session invalidation process:
  - Webhook event processing
  - Token blacklisting operations
  - Middleware blacklist checks
  - Complete session invalidation steps

---

## API Endpoints

### Authentication Endpoints (`/v1/auth/`)

#### Core Authentication
- **GET /auth/login**  
  Initiates the Casdoor login flow. Dynamically generates the callback URL.

- **GET /auth/signup**  
  Initiates the Casdoor signup flow. Uses dynamic callback URL generation.

- **GET /auth/callback**  
  Handles the OAuth callback from Casdoor, exchanges the code for tokens, processes user login, and redirects with token parameters.

#### Status Endpoints
- **GET /auth/status**  
  Check authentication status (public endpoint).

- **GET /auth/status/protected**  
  Check authentication status (protected endpoint).

#### Webhook Endpoints
- **POST /auth/webhook**  
  Handles webhook events from Casdoor (e.g., logout events) and synchronizes them with Dify.

- **GET /auth/webhook**  
  Alternative webhook handler for GET requests (for testing).

#### Debug and Testing Endpoints
- **GET /auth/webhook/debug/redis**  
  Debug endpoint to inspect all Redis keys and values.

- **GET /auth/webhook/debug/user/{email}**  
  Debug endpoint to check Redis data for a specific user.

- **GET /auth/webhook/test-complete-logout/{email}**  
  **NEW:** Test complete logout functionality for a specific user.

- **POST /auth/webhook/test-logout**  
  Test endpoint to verify webhook functionality and system health.

- **GET /auth/webhook/force-logout/{email}**  
  Manual test endpoint to trigger logout flow for testing purposes.

### Core Endpoints (`/v1/`)

- **GET /** (Health Check)  
  Returns a welcome message, available versions, and system status.

- **GET /version**  
  Returns API version information.

---

## Testing and Debugging

### Testing Session Invalidation

#### 1. Test Complete Logout
```bash
# Test complete logout for a specific user
curl -X GET "http://localhost:8000/v1/auth/webhook/test-complete-logout/nima.test@ai-lab.ir"
```

#### 2. Check Redis State
```bash
# Check all Redis keys and their values
curl -X GET "http://localhost:8000/v1/auth/webhook/debug/redis"
```

#### 3. Check User-Specific Tokens
```bash
# Check Redis data for a specific user
curl -X GET "http://localhost:8000/v1/auth/webhook/debug/user/nima.test@ai-lab.ir"
```

#### 4. Force Logout Test
```bash
# Force logout a specific user
curl -X GET "http://localhost:8000/v1/auth/webhook/force-logout/nima.test@ai-lab.ir"
```

### Debugging Session Issues

#### Check Blacklist Status
```bash
# Check if a user is blacklisted
redis-cli GET "blacklisted_user:nima.test@ai-lab.ir"

# Check if a token is blacklisted
redis-cli GET "blacklisted_token:your_console_token_here"

# Check if an account is blacklisted
redis-cli GET "blacklisted_account:your_account_id_here"
```

#### Monitor Logs
```bash
# Watch logs for session invalidation events
tail -f server.log | grep -E "(🚪|🚫|🧹|✅|❌)"
```

### Testing Webhook Integration

#### 1. Simulate Casdoor Logout Webhook
```bash
# POST webhook (JSON payload)
curl -X POST "http://localhost:8000/v1/auth/webhook" \
  -H "Content-Type: application/json" \
  -d '{
    "id": 1,
    "owner": "admin",
    "name": "logout_event",
    "createdTime": "2025-01-07T12:00:00Z",
    "organization": "your_org",
    "clientIp": "127.0.0.1",
    "user": "nima.test@ai-lab.ir",
    "method": "POST",
    "requestUri": "/logout",
    "action": "logout",
    "isTriggered": true,
    "object": "user",
    "extendedUser": {
      "email": "nima.test@ai-lab.ir",
      "name": "Nima Test",
      "displayName": "Nima Test"
    }
  }'
```

#### 2. Test GET Webhook
```bash
# GET webhook (query parameters)
curl -X GET "http://localhost:8000/v1/auth/webhook?action=logout&user=nima.test@ai-lab.ir&extendedUser.email=nima.test@ai-lab.ir"
```

---

## Troubleshooting

### Common Issues

#### 1. User Remains Logged In After Logout

**Symptoms:**
- User logs out from Casdoor
- Webhook is triggered and returns success
- User can still access Dify

**Solutions:**
1. Check if blacklist entries were created:
   ```bash
   redis-cli KEYS "blacklisted_*"
   ```

2. Verify middleware is working:
   ```bash
   # Check if middleware is blocking requests
   curl -H "Authorization: Bearer your_token" "http://localhost:8000/v1/auth/status/protected"
   ```

3. Check webhook logs:
   ```bash
   tail -f server.log | grep "complete session invalidation"
   ```

#### 2. Blacklisted User Cannot Log In

**Symptoms:**
- User is blacklisted but tries to log in
- Login fails with 403 error

**Solutions:**
1. Clear blacklist entries manually:
   ```bash
   redis-cli DEL "blacklisted_user:user@example.com"
   redis-cli DEL "blacklisted_account:account_id"
   ```

2. Wait for automatic expiration (24 hours)

3. Check if blacklist clearing is working in login process

#### 3. Webhook Not Triggering

**Symptoms:**
- User logs out from Casdoor
- No webhook is received
- User remains logged in

**Solutions:**
1. Check Casdoor webhook configuration
2. Verify webhook URL is correct
3. Check network connectivity between Casdoor and your service
4. Test webhook endpoint manually

#### 4. Redis Connection Issues

**Symptoms:**
- Errors in logs about Redis connection
- Blacklist not working
- Token storage issues

**Solutions:**
1. Check Redis connection:
   ```bash
   redis-cli PING
   ```

2. Verify Redis configuration in `.env` file
3. Check Redis server status
4. Verify network connectivity to Redis

### Debug Commands

#### Check System Health
```bash
# Check overall system health
curl -X GET "http://localhost:8000/v1/"

# Check Redis debug info
curl -X GET "http://localhost:8000/v1/auth/webhook/debug/redis"
```

#### Monitor Session Invalidation
```bash
# Watch for session invalidation events
tail -f server.log | grep -E "(🚪|🚫|🧹|✅|❌|complete session invalidation)"
```

#### Check Blacklist Status
```bash
# List all blacklist entries
redis-cli KEYS "blacklisted_*"

# Check specific user blacklist
redis-cli GET "blacklisted_user:user@example.com"
```

---

## Additional Considerations

### Security

- **Environment Variables:** Ensure that environment variables (especially credentials and secret keys) are properly secured and not exposed in production.
- **Redis Security:** Secure your Redis instance with authentication and network restrictions.
- **Certificate Management:** Keep Casdoor certificates secure and up-to-date.
- **Blacklist Expiration:** Blacklist entries expire after 24 hours to prevent permanent lockouts.

### Performance

- **Redis Performance:** Monitor Redis performance as blacklist checking happens on every request.
- **Middleware Overhead:** The blacklist middleware adds minimal overhead but should be monitored.
- **Token Cleanup:** Regular cleanup of expired tokens and blacklist entries.

### Monitoring

- **Log Monitoring:** Monitor logs for session invalidation events and errors.
- **Redis Monitoring:** Monitor Redis memory usage and performance.
- **Webhook Monitoring:** Monitor webhook delivery and processing success rates.

### Webhook Configuration

For detailed instructions on configuring Casdoor webhooks to synchronize logout events with Dify, see [WEBHOOK_CONFIG.md](WEBHOOK_CONFIG.md).

### Deployment Considerations

- **Load Balancing:** Ensure Redis is accessible from all application instances.
- **Session Affinity:** Not required as session state is stored in Redis.
- **Health Checks:** Use the health check endpoints for load balancer health checks.

---

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## Changelog

### v0.0.0-rc.30 (Latest)
- **NEW:** Complete session invalidation system
- **NEW:** Token blacklisting mechanism
- **NEW:** Authentication middleware for blacklist checking
- **NEW:** Enhanced webhook handlers with comprehensive cleanup
- **NEW:** Debug and testing endpoints
- **FIXED:** Users remaining logged in after Casdoor logout
- **IMPROVED:** Session management and token cleanup

### Previous Versions
- v0.0.0-rc.29 and earlier: Basic SSO functionality with Casdoor integration