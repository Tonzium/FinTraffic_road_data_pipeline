import duckdb
conn = duckdb.connect('data/warehouse/warehouse.duckdb')
print('Sample data from bronze_bronze.lam_raw:')
print(conn.execute('SELECT * FROM bronze_bronze.lam_raw LIMIT 5').fetchdf())
print('\n' + '='*60)
print(f'Total rows: {conn.execute("SELECT COUNT(*) FROM bronze_bronze.lam_raw").fetchone()[0]:,}')
print(f'Unique TMS points: {conn.execute("SELECT COUNT(DISTINCT tms_point_id) FROM bronze_bronze.lam_raw").fetchone()[0]}')
print(f'Date range: {conn.execute("SELECT MIN(year) as min_year, MAX(year) as max_year FROM bronze_bronze.lam_raw").fetchone()}')
conn.close()