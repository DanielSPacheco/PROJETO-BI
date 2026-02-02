import os
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import create_engine

load_dotenv()

def get_engine():
    host = os.getenv("DB_HOST")
    port = os.getenv("DB_PORT", "5432")
    db   = os.getenv("DB_NAME")
    user = os.getenv("DB_USER")
    pwd  = quote_plus(os.getenv("DB_PASS", ""))

    if not all([host, db, user]):
        raise ValueError("Faltando variáveis na .env: DB_HOST, DB_NAME, DB_USER (e DB_PASS se tiver).")

    db_url = f"postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{db}"
    return create_engine(db_url, pool_pre_ping=True)
