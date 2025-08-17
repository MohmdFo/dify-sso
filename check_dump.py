import os
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "dify")
DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

engine = create_engine(DATABASE_URL, future=True)

with engine.connect() as conn:
    print("\n== Accounts ==")
    rows = conn.execute(text("SELECT * FROM accounts ORDER BY id")).mappings().all()
    for r in rows:
        print(dict(r))

    print("\n== Tenants ==")
    rows = conn.execute(text("SELECT * FROM tenants ORDER BY id")).mappings().all()
    for r in rows:
        print(dict(r))

    print("\n== Tenant Account Joins ==")
    rows = conn.execute(text("SELECT * FROM tenant_account_joins ORDER BY id")).mappings().all()
    for r in rows:
        print(dict(r))
