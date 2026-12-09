with recursive readers(schema_name, view_name) as (
    select view_schema::text, view_name::text
    from information_schema.view_column_usage
    where table_schema = %(schema)s and table_name = %(table)s and column_name = %(column)s
    union
    select u.view_schema::text, u.view_name::text
    from information_schema.view_table_usage u
    join readers r on u.table_schema = r.schema_name and u.table_name = r.view_name
)
select schema_name || '.' || view_name from readers
