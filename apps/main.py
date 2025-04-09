# apps/main.py

import logging
from fastapi import FastAPI
from fastapi_pagination import add_pagination
from fastapi_versioning import VersionedFastAPI

from apps.core.routers.health import router as health_router
from apps.auth.routers import router as dify_auth_router

app = FastAPI(
    title="Dify SSO Gateway",
    description="SSO Gateway for Dify using Casdoor integration",
    version="v1.0.0",
)

# Include the dify_auth endpoints with a prefix and tag
app.include_router(dify_auth_router, prefix="/auth", tags=["Authentication"])
app.include_router(health_router, tags=["Health"])

# Add any middleware, exception handlers, etc. here
add_pagination(app)

# API Versioning: endpoints will be available under /v1, /v2, etc.
app = VersionedFastAPI(app,
                       version_format="{major}",
                       prefix_format="/v{major}",
                       enable_latest=True,
                       default_version=(1, 0))
