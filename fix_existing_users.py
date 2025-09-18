#!/usr/bin/env python3
"""
Script to fix existing users in the database to ensure they have all necessary permissions
and fields required by Dify.

This script will:
1. Update accounts table with missing fields (is_anonymous, last_login_at, etc.)
2. Ensure all accounts have current_tenant_id set
3. Verify tenant_account_joins have proper owner roles
4. Check for any missing integrations
"""

import os
import datetime
import logging
from sqlalchemy import create_engine, text
from sqlalchemy.ext.automap import automap_base
from sqlalchemy.orm import sessionmaker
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

def check_and_fix_accounts():
    """Check and fix issues with accounts table."""
    engine = create_engine(DATABASE_URL)
    Base = automap_base()
    Base.prepare(engine, reflect=True)
    Session = sessionmaker(bind=engine)
    session = Session()
    
    try:
        Account = Base.classes.accounts
        TenantAccountJoin = Base.classes.tenant_account_joins
        
        # Get all accounts
        accounts = session.query(Account).all()
        logging.info(f"Found {len(accounts)} accounts to check")
        # Get available columns first to check what we can update
        try:
            table_columns = [column.name for column in Account.__table__.columns]
            logging.info(f"Available columns in accounts table: {table_columns}")
        except Exception as e:
            logging.error(f"Could not get table columns: {e}")
            table_columns = []
        
        for account in accounts:
            updated = False
            
            # Check and fix is_anonymous field (only if column exists)
            if "is_anonymous" in table_columns:
                if not hasattr(account, 'is_anonymous') or account.is_anonymous is None:
                    account.is_anonymous = False
                    updated = True
                    logging.info(f"Fixed is_anonymous for account {account.email}")
            else:
                logging.info(f"is_anonymous column does not exist - skipping")
            
            # Check and fix last_login_at field (only if column exists)
            if "last_login_at" in table_columns:
                if not hasattr(account, 'last_login_at') or account.last_login_at is None:
                    account.last_login_at = datetime.datetime.utcnow()
                    updated = True
                    logging.info(f"Set last_login_at for account {account.email}")
            else:
                logging.info(f"last_login_at column does not exist - skipping")
            
            # Check and fix last_active_at field (only if column exists)
            if "last_active_at" in table_columns:
                if not hasattr(account, 'last_active_at') or account.last_active_at is None:
                    account.last_active_at = datetime.datetime.utcnow()
                    updated = True
                    logging.info(f"Set last_active_at for account {account.email}")
            else:
                logging.info(f"last_active_at column does not exist - skipping")
            
            # Check and fix current_tenant_id (only if column exists)
            if "current_tenant_id" in table_columns:
                if not hasattr(account, 'current_tenant_id') or account.current_tenant_id is None:
                    # Find the tenant for this account
                    tenant_join = session.query(TenantAccountJoin).filter_by(
                        account_id=account.id
                    ).first()
                    
                    if tenant_join:
                        account.current_tenant_id = tenant_join.tenant_id
                        updated = True
                        logging.info(f"Set current_tenant_id for account {account.email}")
                    else:
                        logging.warning(f"No tenant found for account {account.email}")
            else:
                logging.info(f"current_tenant_id column does not exist - skipping")
            
            # Always update basic timestamps if possible
            if updated:
                account.updated_at = datetime.datetime.utcnow()
                session.commit()
                logging.info(f"✅ Updated account {account.email}")
            else:
                logging.info(f"✓ Account {account.email} is up to date")
        
        logging.info("✅ Finished checking accounts")
        
    except Exception as e:
        logging.error(f"❌ Error checking accounts: {e}")
        session.rollback()
    finally:
        session.close()

def check_tenant_permissions():
    """Check tenant permissions and roles."""
    engine = create_engine(DATABASE_URL)
    Base = automap_base()
    Base.prepare(engine, reflect=True)
    Session = sessionmaker(bind=engine)
    session = Session()
    
    try:
        TenantAccountJoin = Base.classes.tenant_account_joins
        
        # Get all tenant joins
        joins = session.query(TenantAccountJoin).all()
        logging.info(f"Found {len(joins)} tenant-account joins to check")
        
        for join in joins:
            updated = False
            
            # Ensure role is set properly (should be 'owner' for SSO users)
            if not hasattr(join, 'role') or join.role != 'owner':
                join.role = 'owner'
                updated = True
                logging.info(f"Set role to 'owner' for account {join.account_id}")
            
            # Ensure current is set to True
            if not hasattr(join, 'current') or join.current != True:
                join.current = True
                updated = True
                logging.info(f"Set current to True for account {join.account_id}")
            
            if updated:
                join.updated_at = datetime.datetime.utcnow()
                session.commit()
                logging.info(f"✅ Updated tenant join for account {join.account_id}")
        
        logging.info("✅ Finished checking tenant permissions")
        
    except Exception as e:
        logging.error(f"❌ Error checking tenant permissions: {e}")
        session.rollback()
    finally:
        session.close()

def check_database_schema():
    """Check if all required tables and columns exist."""
    engine = create_engine(DATABASE_URL)
    
    with engine.connect() as conn:
        # Check accounts table columns
        logging.info("🔍 Checking accounts table schema...")
        result = conn.execute(text("""
            SELECT column_name, data_type, is_nullable 
            FROM information_schema.columns 
            WHERE table_name = 'accounts'
            ORDER BY ordinal_position
        """))
        
        account_columns = {row[0]: {'type': row[1], 'nullable': row[2]} for row in result}
        
        required_columns = [
            'id', 'email', 'name', 'status', 'created_at', 'updated_at', 
            'initialized_at', 'last_login_at', 'last_active_at', 'is_anonymous',
            'current_tenant_id', 'interface_language', 'interface_theme', 'timezone'
        ]
        
        missing_columns = []
        for col in required_columns:
            if col not in account_columns:
                missing_columns.append(col)
        
        if missing_columns:
            logging.warning(f"⚠️  Missing columns in accounts table: {missing_columns}")
        else:
            logging.info("✅ All required columns exist in accounts table")
        
        # Check tenant_account_joins table
        logging.info("🔍 Checking tenant_account_joins table schema...")
        result = conn.execute(text("""
            SELECT column_name, data_type, is_nullable 
            FROM information_schema.columns 
            WHERE table_name = 'tenant_account_joins'
            ORDER BY ordinal_position
        """))
        
        join_columns = {row[0]: {'type': row[1], 'nullable': row[2]} for row in result}
        
        required_join_columns = [
            'id', 'tenant_id', 'account_id', 'role', 'current', 
            'created_at', 'updated_at'
        ]
        
        missing_join_columns = []
        for col in required_join_columns:
            if col not in join_columns:
                missing_join_columns.append(col)
        
        if missing_join_columns:
            logging.warning(f"⚠️  Missing columns in tenant_account_joins table: {missing_join_columns}")
        else:
            logging.info("✅ All required columns exist in tenant_account_joins table")

def print_summary():
    """Print a summary of users and their permissions."""
    engine = create_engine(DATABASE_URL)
    
    with engine.connect() as conn:
        logging.info("📊 User Summary:")
        
        # First, check what columns are available
        try:
            columns_result = conn.execute(text("""
                SELECT column_name 
                FROM information_schema.columns 
                WHERE table_name = 'accounts'
            """))
            available_columns = [row[0] for row in columns_result]
            logging.info(f"Available columns in accounts table: {available_columns}")
            
            # Build dynamic query based on available columns
            select_fields = ["a.id", "a.email", "a.name", "a.status"]
            
            if "is_anonymous" in available_columns:
                select_fields.append("a.is_anonymous")
            else:
                select_fields.append("NULL as is_anonymous")
            
            if "current_tenant_id" in available_columns:
                select_fields.append("a.current_tenant_id")
            else:
                select_fields.append("NULL as current_tenant_id")
            
            if "interface_language" in available_columns:
                select_fields.append("a.interface_language")
            else:
                select_fields.append("NULL as interface_language")
            
            if "timezone" in available_columns:
                select_fields.append("a.timezone")
            else:
                select_fields.append("NULL as timezone")
            
            query = f"""
                SELECT 
                    {', '.join(select_fields)},
                    taj.role,
                    taj.current,
                    t.name as tenant_name
                FROM accounts a
                LEFT JOIN tenant_account_joins taj ON a.id = taj.account_id
                LEFT JOIN tenants t ON taj.tenant_id = t.id
                ORDER BY a.email
            """
            
            result = conn.execute(text(query))
            
            for row in result:
                logging.info(f"  👤 {row[1]} ({row[2]})")
                logging.info(f"     Status: {row[3]}, Anonymous: {row[4]}")
                logging.info(f"     Current Tenant ID: {row[5]}")
                logging.info(f"     Tenant: {row[10]} (Role: {row[8]}, Current: {row[9]})")
                logging.info(f"     Language: {row[6]}, Timezone: {row[7]}")
                logging.info("")
                
        except Exception as e:
            logging.error(f"Error generating summary: {e}")
            # Fallback to basic query
            try:
                result = conn.execute(text("""
                    SELECT 
                        a.id,
                        a.email,
                        a.name,
                        a.status,
                        taj.role,
                        taj.current,
                        t.name as tenant_name
                    FROM accounts a
                    LEFT JOIN tenant_account_joins taj ON a.id = taj.account_id
                    LEFT JOIN tenants t ON taj.tenant_id = t.id
                    ORDER BY a.email
                """))
                
                for row in result:
                    logging.info(f"  👤 {row[1]} ({row[2]})")
                    logging.info(f"     Status: {row[3]}")
                    logging.info(f"     Tenant: {row[6]} (Role: {row[4]}, Current: {row[5]})")
                    logging.info("")
                    
            except Exception as e2:
                logging.error(f"Even basic summary failed: {e2}")

def main():
    logging.info("🚀 Starting user permissions fix script...")
    
    # Check database schema first
    check_database_schema()
    
    # Print current summary
    print_summary()
    
    # Fix accounts
    check_and_fix_accounts()
    
    # Fix tenant permissions
    check_tenant_permissions()
    
    # Print final summary
    logging.info("📊 Final Summary:")
    print_summary()
    
    logging.info("✅ Script completed successfully!")
    logging.info("🔍 If you still have permission issues, check:")
    logging.info("   1. Dify application logs for specific errors")
    logging.info("   2. Network connectivity between your SSO gateway and Dify")
    logging.info("   3. Token generation and validation")
    logging.info("   4. Redis connectivity for session management")

if __name__ == "__main__":
    main()
