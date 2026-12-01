SELECT table_schema, table_name
FROM information_schema.tables
WHERE table_name LIKE '%cultivos%' OR table_name LIKE '%fertiliz%' OR table_name LIKE '%suelos%'
ORDER BY table_schema, table_name;