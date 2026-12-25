SELECT * FROM read_parquet('{{ var("bronze_lake_path") }}/events/**/*.parquet', union_by_name=true)
