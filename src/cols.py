import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv(".env")

engine = create_engine(
    f"postgresql+psycopg2://{os.getenv('DB_USER')}:{os.getenv('DB_PASS')}@"
    f"{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}"
)

TABLES = ["cliente_servico", "cliente_servico_endereco", "cidade", "bairro", "logradouro"]

q_cols = """
select column_name
from information_schema.columns
where table_schema='public' and table_name=:t
order by ordinal_position
"""

with engine.connect() as conn:
    for t in TABLES:
        rows = conn.execute(text(q_cols), {"t": t}).fetchall()
        print(f"\n=== {t} ({len(rows)} colunas) ===")
        for r in rows:
            print(" -", r[0])
