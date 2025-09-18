#!/usr/bin/env python3
"""
Database migration script to add missing columns for Dify compatibility.

This script adds the following columns to the accounts table:
- is_anonymous (BOOLEAN) - To distinguish authenticated users
- last_login_at (TIMESTAMP) - For session management
- last_active_at (TIMESTAMP) - For activity tracking
- current_tenant_id (UUID) - For workspace access

Run this script before running fix_existing_users.py for full compatibility.
"""

import os
import logging
from sqlalchemy import create_engine, text, MetaData, Table, Column, Boolean, DateTime, String
from sqlalchemy.dialects.postgresql import UUID
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Load environment variables
load_dotenv()

# Database configuration
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "dify")
DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

def check_column_exists(engine, table_name, column_name):
    """Check if a column exists in a table."""
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = :table_name AND column_name = :column_name
        """), {"table_name": table_name, "column_name": column_name})
        return result.fetchone() is not None

def add_missing_columns():
    """Add missing columns to the accounts table."""
    engine = create_engine(DATABASE_URL)
    
    # Columns to add
    columns_to_add = [
        {
            "name": "is_anonymous",
            "sql": "ALTER TABLE accounts ADD COLUMN is_anonymous BOOLEAN DEFAULT FALSE",
            "description": "Distinguish authenticated users from anonymous ones"
        },
        {
            "name": "last_login_at", 
            "sql": "ALTER TABLE accounts ADD COLUMN last_login_at TIMESTAMP",
            "description": "Track user login activity"
        },
        {
            "name": "last_active_at",
            "sql": "ALTER TABLE accounts ADD COLUMN last_active_at TIMESTAMP", 
            "description": "Track user activity"
        },
        {
            "name": "current_tenant_id",
            "sql": "ALTER TABLE accounts ADD COLUMN current_tenant_id UUID",
            "description": "Link users to their current workspace"
        }
    ]
    
    logging.info("🔄 Starting database migration...")
    
    with engine.connect() as conn:
        # Start transaction
        trans = conn.begin()
        
        try:
            for column in columns_to_add:
                column_name = column["name"]
                
                if check_column_exists(engine, "accounts", column_name):
                    logging.info(f"✓ Column '{column_name}' already exists - skipping")
                    continue
                
                logging.info(f"➕ Adding column '{column_name}': {column['description']}")
                conn.execute(text(column["sql"]))
                logging.info(f"✅ Successfully added column '{column_name}'")
            
            # Add foreign key constraint for current_tenant_id if it was added
            if not check_column_exists(engine, "accounts", "current_tenant_id"):
                logging.info("➕ Adding foreign key constraint for current_tenant_id")
                conn.execute(text("""
                    ALTER TABLE accounts 
                    ADD CONSTRAINT fk_accounts_current_tenant 
                    FOREIGN KEY (current_tenant_id) REFERENCES tenants(id)
                """))
                logging.info("✅ Successfully added foreign key constraint")
            
            # Commit transaction
            trans.commit()
            logging.info("✅ Database migration completed successfully!")
            
        except Exception as e:
            # Rollback on error
            trans.rollback()
            logging.error(f"❌ Migration failed: {e}")
            raise

def update_existing_data():
    """Update existing accounts with default values for new columns."""
    engine = create_engine(DATABASE_URL)
    
    logging.info("🔄 Updating existing user data...")
    
    with engine.connect() as conn:
        trans = conn.begin()
        
        try:
            # Update is_anonymous to FALSE for all existing users
            if check_column_exists(engine, "accounts", "is_anonymous"):
                result = conn.execute(text("""
                    UPDATE accounts 
                    SET is_anonymous = FALSE 
                    WHERE is_anonymous IS NULL
                """))
                logging.info(f"✅ Updated is_anonymous for {result.rowcount} accounts")
            
            # Set current_tenant_id based on tenant_account_joins
            if check_column_exists(engine, "accounts", "current_tenant_id"):
                result = conn.execute(text("""
                    UPDATE accounts 
                    SET current_tenant_id = (
                        SELECT tenant_id 
                        FROM tenant_account_joins 
                        WHERE tenant_account_joins.account_id = accounts.id
                        AND tenant_account_joins.current = TRUE
                        LIMIT 1
                    )
                    WHERE current_tenant_id IS NULL
                """))
                logging.info(f"✅ Updated current_tenant_id for {result.rowcount} accounts")
            
            trans.commit()
            logging.info("✅ Existing data update completed!")
            
        except Exception as e:
            trans.rollback()
            logging.error(f"❌ Data update failed: {e}")
            raise

def verify_migration():
    """Verify that the migration was successful."""
    engine = create_engine(DATABASE_URL)
    
    logging.info("🔍 Verifying migration...")
    
    with engine.connect() as conn:
        # Check table structure
        result = conn.execute(text("""
            SELECT column_name, data_type, is_nullable, column_default
            FROM information_schema.columns 
            WHERE table_name = 'accounts'
            ORDER BY ordinal_position
        """))
        
        columns = result.fetchall()
        logging.info("📋 Current accounts table structure:")
        for col in columns:
            logging.info(f"  - {col[0]} ({col[1]}) {'NULL' if col[2] == 'YES' else 'NOT NULL'} {col[3] or ''}")
        
        # Count users with the new fields
        if check_column_exists(engine, "accounts", "is_anonymous"):
            result = conn.execute(text("SELECT COUNT(*) FROM accounts WHERE is_anonymous = FALSE"))
            count = result.scalar()
            logging.info(f"📊 {count} accounts have is_anonymous = FALSE")
        
        if check_column_exists(engine, "accounts", "current_tenant_id"):
            result = conn.execute(text("SELECT COUNT(*) FROM accounts WHERE current_tenant_id IS NOT NULL"))
            count = result.scalar()
            logging.info(f"📊 {count} accounts have current_tenant_id set")

def main():
    """Main migration function."""
    try:
        logging.info("🚀 Starting Dify SSO Gateway database migration...")
        
        # Add missing columns
        add_missing_columns()
        
        # Update existing data
        update_existing_data()
        
        # Verify migration
        verify_migration()
        
        logging.info("🎉 Migration completed successfully!")
        logging.info("📋 Next steps:")
        logging.info("  1. Run 'python fix_existing_users.py' to update user properties")
        logging.info("  2. Test user authentication and permissions")
        logging.info("  3. Deploy the updated SSO gateway code")
        
    except Exception as e:
        logging.error(f"❌ Migration failed: {e}")
        return 1
    
    return 0

if __name__ == "__main__":
    exit(main())
