import os
import datetime
from sqlalchemy.ext.automap import automap_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy import create_engine

# Load environment variables from .env
from dotenv import load_dotenv
load_dotenv()

DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "dify")
DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# Example user data to load
users = [
    {
        "email": "user1@example.com",
        "name": "User One",
        "status": "active"
    },
    {
        "email": "user2@example.com",
        "name": "User Two",
        "status": "active"
    }
    # Add more users as needed
]

def main():
    engine = create_engine(DATABASE_URL)
    Base = automap_base()
    Base.prepare(engine, reflect=True)
    Session = sessionmaker(bind=engine)
    session = Session()

    Account = Base.classes.accounts
    Tenant = Base.classes.tenants
    TenantAccountJoin = Base.classes.tenant_account_joins

    for user in users:
        # Check if account exists
        account = session.query(Account).filter_by(email=user["email"]).first()
        if not account:
            account = Account(
                email=user["email"],
                name=user["name"],
                status=user["status"],
                created_at=datetime.datetime.utcnow(),
                updated_at=datetime.datetime.utcnow(),
                initialized_at=datetime.datetime.utcnow()
            )
            session.add(account)
            session.commit()
            print(f"Created account for {user['email']}")
        else:
            print(f"Account already exists for {user['email']}")

        # Check if tenant exists for this account
        tenant = session.query(Tenant).join(
            TenantAccountJoin,
            Tenant.id == TenantAccountJoin.tenant_id
        ).filter(TenantAccountJoin.account_id == account.id).first()

        if not tenant:
            tenant = Tenant(
                name=f"{user['name']}'s Workspace",
                created_at=datetime.datetime.utcnow(),
                updated_at=datetime.datetime.utcnow()
            )
            session.add(tenant)
            session.commit()
            ta = TenantAccountJoin(
                tenant_id=tenant.id,
                account_id=account.id,
                role="owner",
                current=True,
                created_at=datetime.datetime.utcnow(),
                updated_at=datetime.datetime.utcnow()
            )
            session.add(ta)
            session.commit()
            print(f"Created tenant and join for {user['email']}")
        else:
            print(f"Tenant already exists for {user['email']}")

    session.close()

if __name__ == "__main__":
    main()