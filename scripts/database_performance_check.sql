-- Database Performance Check for Arqe Project
-- Run this to identify potential performance issues

-- 1. Check table sizes and row counts
SELECT
    schemaname,
    tablename,
    attname as column_name,
    n_distinct,
    correlation
FROM pg_stats
WHERE schemaname = 'public'
  AND tablename IN ('time_series_data', 'emission_factors', 'locations', 'metering_points')
ORDER BY tablename, attname;

-- 2. Check for missing indexes on time-series queries
SELECT
    t.schemaname,
    t.tablename,
    t.attname,
    t.n_distinct,
    t.correlation,
    CASE
        WHEN i.indexname IS NULL THEN 'NO INDEX'
        ELSE 'INDEXED'
    END as index_status
FROM pg_stats t
LEFT JOIN pg_indexes i ON t.tablename = i.tablename
    AND (i.indexdef LIKE '%' || t.attname || '%')
WHERE t.schemaname = 'public'
  AND t.tablename IN ('time_series_data', 'emission_factors')
  AND t.attname IN ('starttime', 'timestamp_utc', 'location_id', 'metering_point_id')
ORDER BY t.tablename, t.attname;

-- 3. Check time_series_data table size and distribution
SELECT
    'time_series_data' as table_name,
    COUNT(*) as total_rows,
    COUNT(DISTINCT location_id) as unique_locations,
    COUNT(DISTINCT metering_point_id) as unique_metering_points,
    MIN(starttime) as earliest_data,
    MAX(starttime) as latest_data,
    DATE_PART('days', MAX(starttime) - MIN(starttime)) as days_of_data
FROM time_series_data;

-- 4. Check emission_factors table
SELECT
    'emission_factors' as table_name,
    COUNT(*) as total_rows,
    COUNT(DISTINCT data_source) as unique_sources,
    MIN(timestamp_utc) as earliest_factor,
    MAX(timestamp_utc) as latest_factor,
    DATE_PART('days', MAX(timestamp_utc) - MIN(timestamp_utc)) as days_of_factors
FROM emission_factors;

-- 5. Check for large queries by finding locations with lots of data
SELECT
    l.name as location_name,
    l.id as location_id,
    COUNT(tsd.id) as data_points,
    MIN(tsd.starttime) as earliest,
    MAX(tsd.starttime) as latest,
    COUNT(DISTINCT DATE(tsd.starttime)) as days_with_data
FROM locations l
JOIN time_series_data tsd ON l.id = tsd.location_id
GROUP BY l.id, l.name
ORDER BY data_points DESC
LIMIT 10;

-- 6. Check for tables without primary keys or indexes
SELECT
    t.table_name,
    CASE
        WHEN tc.constraint_name IS NULL THEN 'NO PRIMARY KEY'
        ELSE 'HAS PRIMARY KEY'
    END as pk_status,
    COUNT(i.indexname) as index_count
FROM information_schema.tables t
LEFT JOIN information_schema.table_constraints tc
    ON t.table_name = tc.table_name
    AND tc.constraint_type = 'PRIMARY KEY'
LEFT JOIN pg_indexes i
    ON t.table_name = i.tablename
WHERE t.table_schema = 'public'
  AND t.table_type = 'BASE TABLE'
GROUP BY t.table_name, tc.constraint_name
ORDER BY index_count ASC;

-- 7. Check for slow query patterns - recent pg_stat_statements if available
-- (This will only work if pg_stat_statements extension is installed)
-- SELECT
--     query,
--     calls,
--     total_time,
--     mean_time,
--     rows
-- FROM pg_stat_statements
-- WHERE query LIKE '%emission%' OR query LIKE '%time_series%'
-- ORDER BY mean_time DESC
-- LIMIT 10;

-- 8. Check current database connections and activity
SELECT
    datname,
    usename,
    application_name,
    state,
    query_start,
    state_change,
    EXTRACT(EPOCH FROM (now() - query_start)) as query_duration_seconds
FROM pg_stat_activity
WHERE state != 'idle'
  AND datname = current_database()
ORDER BY query_start;

-- 9. Show current indexes on key tables
SELECT
    schemaname,
    tablename,
    indexname,
    indexdef
FROM pg_indexes
WHERE schemaname = 'public'
  AND tablename IN ('time_series_data', 'emission_factors', 'locations', 'metering_points')
ORDER BY tablename, indexname;
