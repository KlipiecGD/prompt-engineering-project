import psycopg2
from psycopg2 import sql
import os
from dotenv import load_dotenv

load_dotenv()

# Read your DDL file
ddl_file = input("Enter path to your DDL file: ")
with open(ddl_file, 'r') as f:
    ddl_schema = f.read()

print("\n--- DDL SCHEMA ---")
print(ddl_schema)

# Connect to DB
conn = psycopg2.connect(
    host=os.getenv("POSTGRES_HOST"),
    port=os.getenv("POSTGRES_PORT"),
    database=os.getenv("POSTGRES_DB"),
    user=os.getenv("POSTGRES_USER"),
    password=os.getenv("POSTGRES_PASSWORD")
)
cursor = conn.cursor()

# Drop existing tables
cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
tables = cursor.fetchall()
for table in tables:
    cursor.execute(sql.SQL("DROP TABLE IF EXISTS {} CASCADE").format(sql.Identifier(table[0])))
conn.commit()
print(f"\n✅ Dropped {len(tables)} existing tables")

# Execute DDL
statements = [stmt.strip() for stmt in ddl_schema.split(';') if stmt.strip()]
print(f"\n--- Executing {len(statements)} DDL statements ---")
for idx, stmt in enumerate(statements):
    print(f"Statement {idx+1}: {stmt[:80]}...")
    cursor.execute(stmt)
    conn.commit()

# Check what was created
cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
created = cursor.fetchall()
print(f"\n✅ Created tables: {[t[0] for t in created]}")

cursor.close()
conn.close()