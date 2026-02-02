import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

engine = create_engine(
    f"postgresql+psycopg2://{os.getenv('DB_USER')}:{os.getenv('DB_PASS')}@"
    f"{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}/{os.getenv('DB_NAME')}"
)

# 1) listar schemas que você consegue ver
q_schemas = """
select schema_name
from information_schema.schemata
order by 1;
"""

# 2) procurar tabelas que tenham cara de endereço/cidade
q_tables = """
select table_schema, table_name
from information_schema.tables
where table_type='BASE TABLE'
  and (
    lower(table_name) like '%endere%'
    or lower(table_name) like '%cidad%'
    or lower(table_name) like '%bairro%'
    or lower(table_name) like '%logradouro%'
  )
order by table_schema, table_name
limit 200;
"""

with engine.connect() as conn:
    print("=== Schemas visíveis ===")
    for r in conn.execute(text(q_schemas)).fetchall():
        print(r[0])

    print("\n=== Tabelas prováveis (endereco/cidade/bairro/logradouro) ===")
    for r in conn.execute(text(q_tables)).fetchall():
        print(f"{r[0]}.{r[1]}")
