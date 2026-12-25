SELECT * FROM read_parquet('{{ var("bronze_lake_path") }}/order_items/**/*.parquet', union_by_name=true)
