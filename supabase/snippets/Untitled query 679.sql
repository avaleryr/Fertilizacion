WITH cols AS (
    SELECT
        c.column_name,
        pg_catalog.format_type(a.atttypid, a.atttypmod) AS data_type,
        CASE WHEN c.is_nullable = 'NO' THEN 'NOT NULL' ELSE 'NULL' END AS nullable,
        CASE WHEN c.column_default IS NOT NULL THEN 'DEFAULT ' || c.column_default ELSE '' END AS default_val
    FROM information_schema.columns c
    JOIN pg_attribute a
      ON a.attname = c.column_name
     AND a.attrelid = ('public.' || c.table_name)::regclass
    WHERE c.table_schema = 'public'
      AND c.table_name = 'ref_cultivos_necesidades'
      AND a.attnum > 0
      AND NOT a.attisdropped
    ORDER BY c.ordinal_position
)
SELECT
    'CREATE TABLE IF NOT EXISTS public.ref_cultivos_necesidades (' || E'\n  ' ||
    string_agg(
        format('%I %s %s %s', column_name, data_type, nullable, default_val),
        ',' || E'\n  '
    ) || E'\n);' AS sql_create
FROM cols;