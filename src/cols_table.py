import sys
from sqlalchemy import text
from db import get_engine

engine = get_engine()

table = sys.argv[1] if len(sys.argv) > 1 else "endereco_numero"
schema = sys.argv[2] if len(sys.argv) > 2 else "public"

q = """
select column_name
from information_schema.columns
where table_schema = :schema
  and table_name = :table
order by ordinal_position;
"""

with engine.connect() as conn:
    rows = conn.execute(text(q), {"schema": schema, "table": table}).fetchall()

print(f"\n=== {schema}.{table} ({len(rows)} colunas) ===")
for (col,) in rows:
    print(f" - {col}")