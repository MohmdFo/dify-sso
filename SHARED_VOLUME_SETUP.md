# Shared Volume Setup - Quick Reference

## What Was Configured

✅ **docker-compose.yml** - Updated to mount Dify's storage directory
✅ **.env** - Added `STORAGE_PATH=/app/storage`
✅ **.env.example** - Added storage configuration documentation

## Architecture

```
Host Machine
│
├── dify/docker/volumes/app/storage/     ← Dify's storage
│   └── privkeys/                        ← Encryption keys directory
│       ├── {tenant-1-uuid}/
│       │   └── private.pem              ← Written by SSO, Read by Dify
│       └── {tenant-2-uuid}/
│           └── private.pem
│
├── dify-sso-gateway/
│   ├── docker-compose.yml               ← Mounts storage as volume
│   └── .env                             ← STORAGE_PATH=/app/storage

Docker Containers
│
├── dify-api:5001
│   └── /app/api/storage/                ← Mounted from host
│       └── privkeys/                    ← Reads keys
│
└── dify-sso-gateway:8001
    └── /app/storage/                    ← Same mount point!
        └── privkeys/                    ← Writes keys
```

## Quick Start

### 1. Run Setup Script

```bash
cd dify-sso-gateway
./setup-shared-storage.sh
```

This will verify:
- ✅ Dify storage directory exists
- ✅ Dependencies are configured
- ✅ .env is properly set up

### 2. Install Dependencies

```bash
pip install pycryptodome
# or
poetry install
```

### 3. Start Services

```bash
# Start SSO Gateway
docker compose up -d

# Check logs
docker compose logs -f web
```

### 4. Verify Setup

After a user logs in, check that keys were created:

```bash
# Check the storage directory
ls -la ../dify/docker/volumes/app/storage/privkeys/

# Should see directories like:
# drwx------ 2 user user 4096 Dec 17 10:00 a9d8ff75-36df-4630-92cb-dc5cb04c0779/

# Check a specific key
ls -la ../dify/docker/volumes/app/storage/privkeys/{tenant-id}/
# Should see: -rw------- 1 user user 1679 Dec 17 10:00 private.pem
```

## Testing

### Test Key Generation

```bash
python3 test_key_generation.py
```

Expected output:
```
🧪 Testing Tenant Encryption Key Generation
🔐 Generating encryption keys...
✅ Public key generated successfully!
✅ Private key file created: storage/privkeys/{uuid}/private.pem
✅ Correct permissions (owner read/write only)
✅ All tests passed!
```

### Test Full Login Flow

1. Navigate to your SSO Gateway: `http://localhost:8001/v1/auth/login`
2. Complete authentication via Casdoor
3. Check SSO Gateway logs:
   ```bash
   docker compose logs -f web | grep "encryption"
   ```
   Should see:
   ```
   🔐 Generating encryption keys for tenant {uuid}
   ✅ Successfully generated encryption keys for tenant {uuid}
   ```
4. Verify in Dify - try adding a model provider credential

## Troubleshooting

### Keys Not Being Created

**Check mount is correct:**
```bash
docker compose exec web ls -la /app/storage
# Should show the privkeys directory
```

**Check permissions:**
```bash
ls -ld ../dify/docker/volumes/app/storage/privkeys/
# Should show: drwx------ (700 permissions)
```

### Dify Can't Find Keys

**Verify both services use same storage:**
```bash
# In SSO Gateway container
docker compose exec web ls -la /app/storage/privkeys/

# In Dify API container
docker exec dify-api ls -la /app/api/storage/privkeys/

# Should show the same files!
```

### Permission Errors

```bash
# Fix ownership
sudo chown -R $(whoami):$(whoami) ../dify/docker/volumes/app/storage/

# Fix permissions
chmod 700 ../dify/docker/volumes/app/storage/privkeys/
chmod 600 ../dify/docker/volumes/app/storage/privkeys/*/private.pem
```

## Key Files

| File | Purpose |
|------|---------|
| `docker-compose.yml` | Mounts Dify storage as `/app/storage` |
| `.env` | Sets `STORAGE_PATH=/app/storage` |
| `apps/auth/services.py` | Generates keys to `{STORAGE_PATH}/privkeys/` |
| `setup-shared-storage.sh` | Automated setup verification |
| `test_key_generation.py` | Test key generation works |

## Environment Variables

```env
# Storage path inside container
STORAGE_PATH=/app/storage

# Other required variables
DB_HOST=localhost
DB_PORT=5439
DB_NAME=dify
DB_USER=postgres
DB_PASSWORD=difyai123456

REDIS_HOST=localhost
REDIS_PORT=6378
REDIS_PASSWORD=difyai123456

DIFY_DOMAIN=http://localhost
```

## Next Steps

1. ✅ Setup complete - keys will be generated automatically on user login
2. ✅ Users can now add model provider credentials in Dify
3. ✅ Private keys stored securely with 0600 permissions
4. ✅ Both SSO Gateway and Dify can access the keys

## Documentation

- Full setup guide: [STORAGE_CONFIGURATION.md](STORAGE_CONFIGURATION.md)
- Encryption architecture: [TENANT_ENCRYPTION_KEY_GENERATION.md](TENANT_ENCRYPTION_KEY_GENERATION.md)
- Main README: [README.md](README.md)

---

**Status**: ✅ Shared Volume Configuration Active
**Last Updated**: December 18, 2025
