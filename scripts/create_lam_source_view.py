"""
Create DuckDB source view for LAM traffic data.

This script creates a view that reads CSV files from lam_history staging area
and makes them available as a queryable source for dbt.
"""

import duckdb

# Connect to warehouse
conn = duckdb.connect('data/warehouse/warehouse.duckdb')

# Ensure schema exists
conn.execute('CREATE SCHEMA IF NOT EXISTS bronze_sources')

# Drop view if exists (for recreation)
conn.execute('DROP VIEW IF EXISTS bronze_sources.lam_raw_source')

# Create view that reads CSV files
query = """
CREATE VIEW bronze_sources.lam_raw_source AS
SELECT
    column00, column01, column02, column03,
    column04, column05, column06, column07,
    column08, column09, column10, column11,
    column12, column13, column14, column15
FROM read_csv_auto('data/staging/lam_history/**/*.csv',
                   delim=';',
                   header=false,
                   names=['column00', 'column01', 'column02', 'column03',
                          'column04', 'column05', 'column06', 'column07',
                          'column08', 'column09', 'column10', 'column11',
                          'column12', 'column13', 'column14', 'column15'])
"""

conn.execute(query)

# Verify view creation
result = conn.execute("SELECT COUNT(*) as row_count FROM bronze_sources.lam_raw_source").fetchone()
print(f"[OK] Source view created successfully")
print(f"[OK] Total rows in view: {result[0]:,}")

# Show sample data
print("\n[OK] Sample data (first 3 rows):")
sample = conn.execute("""
    SELECT column00, column01, column02, column03, column04, column05
    FROM bronze_sources.lam_raw_source
    LIMIT 3
""").fetchdf()
print(sample)

# Show schema
print("\n[OK] View schema:")
schema = conn.execute("DESCRIBE bronze_sources.lam_raw_source").fetchdf()
print(schema)

conn.close()
print("\n[OK] LAM source view setup complete!")
