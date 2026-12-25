SELECT * FROM read_parquet('{{ var("bronze_lake_path") }}/users/**/*.parquet', union_by_name=true)
