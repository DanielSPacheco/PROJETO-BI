import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from urllib.parse import quote_plus

load_dotenv()

def get_engine():
    host = os.getenv("DB_HOST")
    port = os.getenv("DB_PORT", "5432")
    db   = os.getenv("DB_NAME")
    user = os.getenv("DB_USER")
    pw   = quote_plus(os.getenv("DB_PASS", ""))

    return create_engine(f"postgresql+psycopg2://{user}:{pw}@{host}:{port}/{db}")
