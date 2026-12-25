SELECT * FROM read_parquet('{{ var("bronze_lake_path") }}/products/**/*.parquet', union_by_name=true)
