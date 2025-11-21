import duckdb

conn = duckdb.connect('data/warehouse/warehouse.duckdb')

print('='*60)
print('COLUMN INFORMATION')
print('='*60)

# Get column names and types
columns_df = conn.execute("""
    SELECT 
        column_name,
        data_type,
        is_nullable
    FROM information_schema.columns 
    WHERE table_schema = 'bronze_bronze' 
      AND table_name = 'lam_raw'
    ORDER BY ordinal_position
""").fetchdf()

print('\nColumns:')
print(columns_df.to_string(index=False))

print('\n' + '='*60)
print('SAMPLE DATA')
print('='*60)
print(conn.execute('SELECT * FROM bronze_bronze.lam_raw LIMIT 5').fetchdf())

print('\n' + '='*60)
print('DATA STATISTICS')
print('='*60)
print(f'Total rows: {conn.execute("SELECT COUNT(*) FROM bronze_bronze.lam_raw").fetchone()[0]:,}')
print(f'Unique TMS points: {conn.execute("SELECT COUNT(DISTINCT tms_point_id) FROM bronze_bronze.lam_raw").fetchone()[0]}')
print(f'Date range: {conn.execute("SELECT MIN(year) as min_year, MAX(year) as max_year FROM bronze_bronze.lam_raw").fetchone()}')

print('\n' + '='*60)
print('COLUMN SUMMARY STATISTICS')
print('='*60)

# Get summary stats for each column
for col in columns_df['column_name']:
    print(f'\n{col}:')
    try:
        stats = conn.execute(f"""
            SELECT 
                COUNT(*) as count,
                COUNT(DISTINCT {col}) as unique_values,
                MIN({col}) as min_value,
                MAX({col}) as max_value
            FROM bronze_bronze.lam_raw
        """).fetchone()
        print(f'  Count: {stats[0]:,}')
        print(f'  Unique: {stats[1]:,}')
        print(f'  Min: {stats[2]}')
        print(f'  Max: {stats[3]}')
    except Exception as e:
        print(f'  Error: {e}')

conn.close()