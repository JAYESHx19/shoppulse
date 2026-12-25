SELECT * FROM read_parquet('{{ var("bronze_lake_path") }}/orders/**/*.parquet', union_by_name=true)
