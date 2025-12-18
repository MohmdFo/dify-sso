#!/bin/bash
# Setup script for Dify SSO Gateway with shared storage

set -e

echo "======================================================================"
echo "🚀 Dify SSO Gateway - Shared Storage Setup"
echo "======================================================================"
echo ""

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Check if we're in the right directory
if [ ! -f "docker-compose.yml" ]; then
    echo -e "${RED}❌ Error: docker-compose.yml not found${NC}"
    echo "Please run this script from the dify-sso-gateway directory"
    exit 1
fi

# Step 1: Check Dify storage directory exists
DIFY_STORAGE="../dify/docker/volumes/app/storage"
echo -e "${YELLOW}📁 Checking Dify storage directory...${NC}"

if [ -d "$DIFY_STORAGE" ]; then
    echo -e "${GREEN}✅ Found: $DIFY_STORAGE${NC}"
else
    echo -e "${YELLOW}⚠️  Dify storage not found at: $DIFY_STORAGE${NC}"
    echo "Creating storage directory..."
    mkdir -p "$DIFY_STORAGE/privkeys"
    chmod 700 "$DIFY_STORAGE/privkeys"
    echo -e "${GREEN}✅ Created storage directory${NC}"
fi

# Step 2: Check if pycryptodome is in requirements
echo ""
echo -e "${YELLOW}📦 Checking dependencies...${NC}"
if grep -q "pycryptodome" pyproject.toml; then
    echo -e "${GREEN}✅ pycryptodome found in dependencies${NC}"
else
    echo -e "${RED}❌ pycryptodome not found in dependencies${NC}"
    echo "Add it to pyproject.toml and run: poetry install"
    exit 1
fi

# Step 3: Check .env file exists
echo ""
echo -e "${YELLOW}🔧 Checking configuration...${NC}"
if [ -f ".env" ]; then
    echo -e "${GREEN}✅ .env file found${NC}"
    
    # Check STORAGE_PATH is set
    if grep -q "STORAGE_PATH" .env; then
        STORAGE_PATH=$(grep "STORAGE_PATH" .env | cut -d'=' -f2 | tr -d '"' | tr -d ' ')
        echo -e "${GREEN}✅ STORAGE_PATH configured: $STORAGE_PATH${NC}"
    else
        echo -e "${YELLOW}⚠️  STORAGE_PATH not set in .env${NC}"
        echo "Adding STORAGE_PATH=/app/storage to .env"
        echo "" >> .env
        echo "# Storage path for encryption keys" >> .env
        echo "STORAGE_PATH=/app/storage" >> .env
    fi
else
    echo -e "${RED}❌ .env file not found${NC}"
    echo "Copy .env.example to .env and configure it"
    exit 1
fi

# Step 4: Show docker-compose volume configuration
echo ""
echo -e "${YELLOW}🐳 Docker volume configuration:${NC}"
echo "The docker-compose.yml mounts:"
echo "  - Dify storage: ../dify/docker/volumes/app/storage → /app/storage"
echo ""
echo -e "${GREEN}This allows SSO Gateway to write encryption keys that Dify can read.${NC}"

# Step 5: Installation complete
echo ""
echo "======================================================================"
echo -e "${GREEN}✅ Setup Complete!${NC}"
echo "======================================================================"
echo ""
echo "Next steps:"
echo ""
echo "1. Install dependencies:"
echo -e "   ${YELLOW}pip install pycryptodome${NC}"
echo "   # or"
echo -e "   ${YELLOW}poetry install${NC}"
echo ""
echo "2. Start the SSO Gateway:"
echo -e "   ${YELLOW}docker compose up -d${NC}"
echo "   # or for development with hot reload:"
echo -e "   ${YELLOW}docker compose up${NC}"
echo ""
echo "3. Check logs:"
echo -e "   ${YELLOW}docker compose logs -f web${NC}"
echo ""
echo "4. Test encryption key generation:"
echo -e "   ${YELLOW}python3 test_key_generation.py${NC}"
echo ""
echo "5. After a user logs in, verify keys were created:"
echo -e "   ${YELLOW}ls -la $DIFY_STORAGE/privkeys/${NC}"
echo ""
echo "======================================================================"
echo -e "${GREEN}🎉 Ready to go!${NC}"
echo "======================================================================"
