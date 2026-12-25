SELECT * FROM read_parquet('{{ var("bronze_lake_path") }}/carts/**/*.parquet', union_by_name=true)
