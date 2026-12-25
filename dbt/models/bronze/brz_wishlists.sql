SELECT * FROM read_parquet('{{ var("bronze_lake_path") }}/wishlists/**/*.parquet', union_by_name=true)
