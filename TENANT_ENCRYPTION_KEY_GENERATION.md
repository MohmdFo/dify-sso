# Tenant Encryption Key Generation in SSO Gateway

## Overview

This document describes how the Dify SSO Gateway now automatically generates encryption keys for tenants, fixing the critical issue where users couldn't add model provider credentials.

## The Problem

Previously, the SSO Gateway created tenants using direct database operations (SQLAlchemy automap), which bypassed Dify's service layer. This meant tenants were created **without encryption keys**, causing this error when users tried to add model provider credentials:

```python
AssertionError: tenant.encrypt_public_key is not None
```

**Impact**: Users couldn't configure external AI model providers (OpenRouter, OpenAI, Claude, etc.), breaking core Dify functionality.

---

## The Solution

The SSO Gateway now **generates RSA encryption keys automatically** when creating new tenants, matching Dify's encryption architecture exactly.

### What Was Changed

**File**: [apps/auth/services.py](apps/auth/services.py)

1. **Added RSA key generation function** (`generate_tenant_encryption_keys`)
2. **Integrated key generation into tenant creation** (`ensure_tenant`)
3. **Added recovery for existing tenants** (generates keys if missing)

### Architecture Alignment

The implementation follows Dify's encryption architecture:

| Component | Location | Handled By |
|-----------|----------|------------|
| **Public Key** | `tenants.encrypt_public_key` (PostgreSQL) | SSO Gateway (stored in DB) |
| **Private Key** | `storage/privkeys/{tenant_id}/private.pem` | SSO Gateway (written to file system) |
| **Key Algorithm** | RSA 2048-bit | Same as Dify core |

---

## How It Works

### 1. New Tenant Creation Flow

```
User logs in via Casdoor → SSO Gateway
    ↓
process_dify_login() called
    ↓
ensure_tenant() checks for existing tenant
    ↓
If tenant doesn't exist:
    1. Create tenant record (without keys)
    2. session.flush() to get tenant.id
    3. generate_tenant_encryption_keys(tenant.id)
       ├─ Generate 2048-bit RSA key pair
       ├─ Save private key → storage/privkeys/{tenant_id}/private.pem
       ├─ Set file permissions → 0600 (owner read/write only)
       └─ Return public key (PEM format)
    4. tenant.encrypt_public_key = public_key
    5. session.commit()
    6. Create tenant_account_join record
    ↓
✅ Tenant created WITH encryption keys
```

### 2. Existing Tenant Recovery

For tenants that already exist but are missing keys:

```python
if not tenant.encrypt_public_key:
    logging.warning("Existing tenant missing encryption keys - generating now")
    public_key = generate_tenant_encryption_keys(tenant.id)
    tenant.encrypt_public_key = public_key
    session.commit()
```

This ensures **all tenants** have encryption keys, even if they were created before this fix.

---

## Key Generation Details

### Function: `generate_tenant_encryption_keys(tenant_id: str)`

**Location**: [apps/auth/services.py#L125-L175](apps/auth/services.py)

**Steps**:

1. **Generate RSA key pair** (2048-bit)
   ```python
   from Crypto.PublicKey import RSA
   private_key = RSA.generate(2048)
   public_key = private_key.publickey()
   ```

2. **Export to PEM format**
   ```python
   pem_private = private_key.export_key()  # PKCS#1 format
   pem_public = public_key.export_key()    # PKCS#1 format
   ```

3. **Save private key to file system**
   ```python
   privkey_dir = os.path.join(STORAGE_PATH, "privkeys", tenant_id)
   os.makedirs(privkey_dir, exist_ok=True)
   
   privkey_path = os.path.join(privkey_dir, "private.pem")
   with open(privkey_path, "wb") as f:
       f.write(pem_private)
   
   # Set restrictive permissions
   os.chmod(privkey_path, 0o600)
   ```

4. **Return public key** (stored in database)
   ```python
   return pem_public.decode()
   ```

### Security Considerations

- **File Permissions**: Private keys have `0600` permissions (owner read/write only)
- **Directory Structure**: `storage/privkeys/{tenant_id}/private.pem` matches Dify's layout
- **Error Handling**: If key generation fails, tenant is still created (keys can be regenerated later)

---

## Configuration

### Environment Variables

**New Variable** (optional):

```env
STORAGE_PATH=storage  # Default: "storage"
```

This specifies where private keys are stored. The path structure will be:
```
{STORAGE_PATH}/
  └── privkeys/
      ├── {tenant_id_1}/
      │   └── private.pem
      ├── {tenant_id_2}/
      │   └── private.pem
      └── ...
```

### Existing Variables (still required):

```env
DB_USER=postgres
DB_PASSWORD=your_password
DB_HOST=localhost
DB_PORT=5432
DB_NAME=dify
SECRET_KEY=your_secret_key
```

---

## Installation & Deployment

### 1. Update Dependencies

The fix requires `pycryptodome` for RSA key generation:

**pyproject.toml**:
```toml
dependencies = [
    # ... existing dependencies ...
    "pycryptodome (>=3.20.0,<4.0.0)",
]
```

**Install**:
```bash
pip install pycryptodome
# or
poetry install
```

### 2. Create Storage Directory

Ensure the storage directory exists and is writable:

```bash
mkdir -p storage/privkeys
chmod 700 storage/privkeys
```

### 3. Restart SSO Gateway

```bash
# Docker
docker compose restart dify-sso-gateway

# Local
python manage.py runserver
```

---

## Verification

### 1. Check New Tenant Creation

When a new user logs in:

```bash
# Check logs for key generation
docker compose logs dify-sso-gateway | grep "Generating encryption keys"

# Expected output:
🔐 Generating encryption keys for tenant {tenant_id}
✅ Successfully generated encryption keys for tenant {tenant_id}
   - Private key saved to: storage/privkeys/{tenant_id}/private.pem
   - Public key will be stored in database
✅ Encryption keys generated and assigned to tenant {tenant_id}
✅ Created new tenant {tenant_id} for account {account_id}
```

### 2. Verify Database

```bash
docker compose exec db_postgres psql -U postgres -d dify << 'EOF'
SELECT 
    id, 
    name, 
    encrypt_public_key IS NOT NULL as has_public_key,
    LENGTH(encrypt_public_key) as key_length
FROM tenants
ORDER BY created_at DESC
LIMIT 5;
EOF
```

**Expected output**:
| id | name | has_public_key | key_length |
|----|------|----------------|------------|
| {uuid} | User's Workspace | t | 451 |

### 3. Verify File System

```bash
# List private keys
ls -la storage/privkeys/

# Check a specific tenant's key
ls -l storage/privkeys/{tenant_id}/private.pem

# Expected output:
# -rw------- 1 user group 1679 Dec 17 10:30 private.pem
```

### 4. Test Model Provider Setup

1. Log in to Dify via SSO Gateway
2. Navigate to **Settings → Model Providers**
3. Add a model provider (e.g., OpenRouter)
4. Enter API key
5. **Expected**: Credentials save successfully ✅
6. **Previously**: AssertionError crash ❌

---

## Troubleshooting

### Issue 1: "Permission denied" when writing private key

**Symptom**:
```
Failed to generate encryption keys: [Errno 13] Permission denied
```

**Solution**:
```bash
# Create directory with proper permissions
mkdir -p storage/privkeys
chmod 700 storage/privkeys
chown -R <sso_gateway_user>:<sso_gateway_group> storage
```

### Issue 2: Existing tenants still missing keys

**Symptom**: Users created before the fix can't add model providers.

**Solution**: The SSO Gateway now auto-generates keys on next login. Alternatively, manually regenerate:

```bash
# Use Dify's command
docker compose exec api flask --app app.py reset-encrypt-key-pair
```

### Issue 3: Keys not generated (error in logs)

**Symptom**:
```
⚠️ Failed to generate encryption keys for tenant {id}
⚠️ Tenant will be created without encryption keys
```

**Cause**: File system issues, permissions, or disk space.

**Solution**:
1. Check disk space: `df -h`
2. Check permissions: `ls -ld storage/privkeys`
3. Check logs for detailed error: `docker compose logs dify-sso-gateway | grep "Failed to generate"`
4. Manual recovery:
   ```python
   from apps.auth.services import generate_tenant_encryption_keys
   public_key = generate_tenant_encryption_keys("tenant_id_here")
   # Then update database manually
   ```

---

## Compatibility

### With Dify Core

✅ **Fully Compatible**: Keys generated by SSO Gateway are identical to Dify core:
- Same RSA algorithm (2048-bit)
- Same PEM format (PKCS#1)
- Same storage location (`storage/privkeys/{tenant_id}/private.pem`)
- Same database schema (`tenants.encrypt_public_key`)

### Backward Compatibility

✅ **Existing tenants**: Automatically recovered on next login
✅ **Existing SSO flow**: No breaking changes
✅ **Existing tokens**: Work unchanged

---

## Performance Impact

### Key Generation Time

- **RSA 2048-bit generation**: ~100-200ms per tenant
- **File system write**: ~10-20ms
- **Total overhead**: ~120-220ms on **first login only**
- **Subsequent logins**: No overhead (keys already exist)

### Disk Usage

- **Per tenant**: ~1.7KB (1679 bytes for private key)
- **1000 tenants**: ~1.7MB
- **Negligible impact** on storage

---

## Migration from Old SSO Gateway

If you're upgrading from an SSO Gateway without encryption key generation:

### Step 1: Backup

```bash
# Backup database
docker compose exec db_postgres pg_dump -U postgres dify > dify_backup.sql

# Backup existing storage (if any)
cp -r storage storage.backup
```

### Step 2: Update Code

```bash
git pull origin main
```

### Step 3: Install Dependencies

```bash
pip install pycryptodome
# or
poetry install
```

### Step 4: Restart Services

```bash
docker compose down
docker compose up -d
```

### Step 5: Verify

```bash
# Check that new tenants get keys
docker compose logs -f dify-sso-gateway | grep "encryption keys"
```

### Step 6: Fix Existing Tenants (if needed)

For tenants created before the fix:

**Option A**: Wait for users to log in again (automatic recovery)

**Option B**: Regenerate all keys manually:
```bash
docker compose exec api flask --app app.py reset-encrypt-key-pair
```

---

## Related Documentation

- [Dify Encryption Key Storage Architecture](../dify/ENCRYPTION_KEY_STORAGE_ARCHITECTURE.md)
- [Tenant Encryption Key Fix Guide](../dify/TENANT_ENCRYPTION_KEY_FIX.md)
- [SSO Gateway README](README.md)
- [Webhook Implementation](WEBHOOK_IMPLEMENTATION.md)

---

## Support

For issues related to encryption key generation:

1. **Check logs**: `docker compose logs dify-sso-gateway | grep "encryption"`
2. **Verify file permissions**: `ls -la storage/privkeys/`
3. **Test manually**: Use the `generate_tenant_encryption_keys()` function directly
4. **Contact**: Open an issue with full logs and error details

---

## Changelog

### v0.1.0 - December 17, 2025

**Added**:
- ✅ Automatic RSA encryption key generation for new tenants
- ✅ Recovery mechanism for existing tenants without keys
- ✅ File system storage for private keys with secure permissions
- ✅ Comprehensive error handling and logging
- ✅ Full compatibility with Dify core encryption architecture

**Fixed**:
- ✅ AssertionError when adding model provider credentials
- ✅ Tenants created without encryption keys

**Security**:
- ✅ Private keys stored with 0600 permissions
- ✅ Separate file storage (not in database)
- ✅ RSA 2048-bit key strength
