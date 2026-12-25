SELECT * FROM read_parquet('{{ var("bronze_lake_path") }}/payments/**/*.parquet', union_by_name=true)
