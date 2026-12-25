SELECT * FROM read_parquet('{{ var("bronze_lake_path") }}/categories/**/*.parquet', union_by_name=true)
