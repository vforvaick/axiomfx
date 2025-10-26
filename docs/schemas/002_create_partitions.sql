-- AxiomFX Partition Creation Script
-- Creates monthly partitions for all partitioned tables
-- Run this script to create initial partitions and schedule for automatic creation

-- ============================================================================
-- PARTITION MANAGEMENT FUNCTIONS
-- ============================================================================

-- Generic function to create monthly partitions
CREATE OR REPLACE FUNCTION create_monthly_partition(
    table_name TEXT,
    partition_date DATE
) RETURNS TEXT AS $$
DECLARE
    partition_name TEXT;
    start_date DATE;
    end_date DATE;
    partition_sql TEXT;
BEGIN
    -- Calculate partition boundaries
    start_date := DATE_TRUNC('month', partition_date)::DATE;
    end_date := (DATE_TRUNC('month', partition_date) + INTERVAL '1 month')::DATE;
    
    -- Generate partition name: tablename_YYYY_MM
    partition_name := table_name || '_' || TO_CHAR(start_date, 'YYYY_MM');
    
    -- Check if partition already exists
    IF EXISTS (
        SELECT 1 FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relname = partition_name
    ) THEN
        RETURN 'Partition ' || partition_name || ' already exists';
    END IF;
    
    -- Create partition
    partition_sql := format(
        'CREATE TABLE %I PARTITION OF %I FOR VALUES FROM (%L) TO (%L)',
        partition_name, table_name, start_date, end_date
    );
    
    EXECUTE partition_sql;
    
    RETURN 'Created partition: ' || partition_name || ' (' || start_date || ' to ' || end_date || ')';
END;
$$ LANGUAGE plpgsql;

-- Function to create partitions for next N months
CREATE OR REPLACE FUNCTION create_future_partitions(
    table_name TEXT,
    months_ahead INTEGER DEFAULT 3
) RETURNS SETOF TEXT AS $$
DECLARE
    current_month DATE;
    result TEXT;
BEGIN
    -- Start from current month
    current_month := DATE_TRUNC('month', CURRENT_DATE)::DATE;
    
    -- Create partitions for next N months
    FOR i IN 0..months_ahead LOOP
        result := create_monthly_partition(table_name, current_month + (i || ' months')::INTERVAL);
        RETURN NEXT result;
    END LOOP;
END;
$$ LANGUAGE plpgsql;

-- Function to create weekly partitions (for logs)
CREATE OR REPLACE FUNCTION create_weekly_partition(
    table_name TEXT,
    partition_date DATE
) RETURNS TEXT AS $$
DECLARE
    partition_name TEXT;
    start_date DATE;
    end_date DATE;
    week_num TEXT;
BEGIN
    -- Calculate week boundaries (Monday to Monday)
    start_date := DATE_TRUNC('week', partition_date)::DATE;
    end_date := start_date + INTERVAL '7 days';
    
    -- Generate partition name: tablename_YYYY_wWW
    week_num := 'w' || LPAD(EXTRACT(WEEK FROM start_date)::TEXT, 2, '0');
    partition_name := table_name || '_' || TO_CHAR(start_date, 'YYYY') || '_' || week_num;
    
    -- Check if partition already exists
    IF EXISTS (
        SELECT 1 FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relname = partition_name
    ) THEN
        RETURN 'Partition ' || partition_name || ' already exists';
    END IF;
    
    -- Create partition
    EXECUTE format(
        'CREATE TABLE %I PARTITION OF %I FOR VALUES FROM (%L) TO (%L)',
        partition_name, table_name, start_date, end_date
    );
    
    RETURN 'Created partition: ' || partition_name;
END;
$$ LANGUAGE plpgsql;

-- Function to create quarterly partitions (for performance_metrics)
CREATE OR REPLACE FUNCTION create_quarterly_partition(
    table_name TEXT,
    partition_date DATE
) RETURNS TEXT AS $$
DECLARE
    partition_name TEXT;
    start_date DATE;
    end_date DATE;
    quarter_num INTEGER;
BEGIN
    -- Calculate quarter boundaries
    quarter_num := EXTRACT(QUARTER FROM partition_date);
    start_date := DATE_TRUNC('quarter', partition_date)::DATE;
    end_date := start_date + INTERVAL '3 months';
    
    -- Generate partition name: tablename_YYYY_qQ
    partition_name := table_name || '_' || TO_CHAR(start_date, 'YYYY') || '_q' || quarter_num;
    
    -- Check if partition already exists
    IF EXISTS (
        SELECT 1 FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relname = partition_name
    ) THEN
        RETURN 'Partition ' || partition_name || ' already exists';
    END IF;
    
    -- Create partition
    EXECUTE format(
        'CREATE TABLE %I PARTITION OF %I FOR VALUES FROM (%L) TO (%L)',
        partition_name, table_name, start_date, end_date
    );
    
    RETURN 'Created partition: ' || partition_name;
END;
$$ LANGUAGE plpgsql;

-- ============================================================================
-- DROP OLD PARTITIONS (for data retention)
-- ============================================================================

CREATE OR REPLACE FUNCTION drop_old_partitions(
    table_name TEXT,
    retention_months INTEGER
) RETURNS SETOF TEXT AS $$
DECLARE
    partition_record RECORD;
    cutoff_date DATE;
BEGIN
    cutoff_date := DATE_TRUNC('month', CURRENT_DATE - (retention_months || ' months')::INTERVAL);
    
    FOR partition_record IN
        SELECT 
            c.relname as partition_name
        FROM pg_class c
        JOIN pg_inherits i ON i.inhrelid = c.oid
        JOIN pg_class p ON p.oid = i.inhparent
        WHERE p.relname = table_name
        AND c.relname ~ '_\d{4}_\d{2}$'
    LOOP
        -- Extract date from partition name and compare
        DECLARE
            partition_date DATE;
            date_part TEXT;
        BEGIN
            date_part := SUBSTRING(partition_record.partition_name FROM '_(\d{4}_\d{2})$');
            partition_date := TO_DATE(date_part, 'YYYY_MM');
            
            IF partition_date < cutoff_date THEN
                EXECUTE 'DROP TABLE IF EXISTS ' || partition_record.partition_name;
                RETURN NEXT 'Dropped partition: ' || partition_record.partition_name;
            END IF;
        END;
    END LOOP;
END;
$$ LANGUAGE plpgsql;

-- ============================================================================
-- CREATE INITIAL PARTITIONS (2024-2026)
-- ============================================================================

-- TRADES TABLE (monthly partitions)
-- Create partitions from October 2024 to December 2025 (15 months)
DO $$
DECLARE
    start_date DATE := '2024-10-01';
    month_count INTEGER := 15;
BEGIN
    FOR i IN 0..month_count-1 LOOP
        PERFORM create_monthly_partition('trades', start_date + (i || ' months')::INTERVAL);
    END LOOP;
END $$;

-- SIGNALS TABLE (monthly partitions)
DO $$
DECLARE
    start_date DATE := '2024-10-01';
    month_count INTEGER := 15;
BEGIN
    FOR i IN 0..month_count-1 LOOP
        PERFORM create_monthly_partition('signals', start_date + (i || ' months')::INTERVAL);
    END LOOP;
END $$;

-- ORDERS TABLE (monthly partitions)
DO $$
DECLARE
    start_date DATE := '2024-10-01';
    month_count INTEGER := 15;
BEGIN
    FOR i IN 0..month_count-1 LOOP
        PERFORM create_monthly_partition('orders', start_date + (i || ' months')::INTERVAL);
    END LOOP;
END $$;

-- EQUITY_CURVE TABLE (monthly partitions)
DO $$
DECLARE
    start_date DATE := '2024-10-01';
    month_count INTEGER := 15;
BEGIN
    FOR i IN 0..month_count-1 LOOP
        PERFORM create_monthly_partition('equity_curve', start_date + (i || ' months')::INTERVAL);
    END LOOP;
END $$;

-- PERFORMANCE_METRICS TABLE (quarterly partitions)
DO $$
DECLARE
    quarters TEXT[] := ARRAY['2024-10-01', '2025-01-01', '2025-04-01', '2025-07-01', '2025-10-01'];
    quarter_date DATE;
BEGIN
    FOREACH quarter_date IN ARRAY quarters::DATE[] LOOP
        PERFORM create_quarterly_partition('performance_metrics', quarter_date);
    END LOOP;
END $$;

-- SYSTEM_LOGS TABLE (weekly partitions - 12 weeks ahead)
DO $$
DECLARE
    start_date DATE := DATE_TRUNC('week', CURRENT_DATE);
    week_count INTEGER := 12;
BEGIN
    FOR i IN 0..week_count-1 LOOP
        PERFORM create_weekly_partition('system_logs', start_date + (i || ' weeks')::INTERVAL);
    END LOOP;
END $$;

-- ============================================================================
-- AUTOMATED PARTITION MAINTENANCE
-- ============================================================================

-- Create a maintenance function to be called by cron
CREATE OR REPLACE FUNCTION maintain_partitions()
RETURNS TEXT AS $$
DECLARE
    result TEXT := '';
BEGIN
    -- Create future partitions (3 months ahead for monthly tables)
    result := result || 'Trades: ' || string_agg(create_future_partitions('trades', 3), ', ') || E'\n';
    result := result || 'Signals: ' || string_agg(create_future_partitions('signals', 3), ', ') || E'\n';
    result := result || 'Orders: ' || string_agg(create_future_partitions('orders', 3), ', ') || E'\n';
    result := result || 'Equity Curve: ' || string_agg(create_future_partitions('equity_curve', 3), ', ') || E'\n';
    
    -- Create weekly partitions for logs (4 weeks ahead)
    FOR i IN 0..3 LOOP
        result := result || create_weekly_partition('system_logs', 
            DATE_TRUNC('week', CURRENT_DATE) + (i || ' weeks')::INTERVAL) || E'\n';
    END LOOP;
    
    -- Drop old partitions (optional - uncomment to enable auto-cleanup)
    -- result := result || E'\nCleaning old partitions:\n';
    -- result := result || 'Signals: ' || string_agg(drop_old_partitions('signals', 6), ', ') || E'\n';
    -- result := result || 'Logs: ' || string_agg(drop_old_partitions('system_logs', 3), ', ') || E'\n';
    
    RETURN result;
END;
$$ LANGUAGE plpgsql;

COMMENT ON FUNCTION maintain_partitions IS 'Automated partition maintenance - run monthly via cron';

-- ============================================================================
-- PARTITION MONITORING VIEWS
-- ============================================================================

-- View to monitor partition sizes
CREATE OR REPLACE VIEW v_partition_info AS
SELECT 
    schemaname,
    tablename as partition_name,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size,
    pg_total_relation_size(schemaname||'.'||tablename) AS size_bytes,
    (SELECT count(*) FROM information_schema.columns 
     WHERE table_schema = schemaname AND table_name = tablename) as column_count,
    -- Extract parent table name
    (SELECT p.relname 
     FROM pg_class c
     JOIN pg_inherits i ON i.inhrelid = c.oid
     JOIN pg_class p ON p.oid = i.inhparent
     WHERE c.relname = tablename
     LIMIT 1) as parent_table
FROM pg_tables
WHERE tablename ~ '_(20\d{2}_\d{2}|20\d{2}_[wq]\d{1,2})$'
ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;

COMMENT ON VIEW v_partition_info IS 'Monitor partition sizes and metadata';

-- View to list partitions by parent table
CREATE OR REPLACE VIEW v_partitions_by_table AS
SELECT 
    p.relname as parent_table,
    c.relname as partition_name,
    pg_get_expr(c.relpartbound, c.oid) as partition_bounds,
    pg_size_pretty(pg_total_relation_size(c.oid)) as size
FROM pg_class p
JOIN pg_inherits i ON i.inhparent = p.oid
JOIN pg_class c ON c.oid = i.inhrelid
WHERE p.relkind = 'p'  -- partitioned table
ORDER BY p.relname, c.relname;

COMMENT ON VIEW v_partitions_by_table IS 'List all partitions grouped by parent table';

-- ============================================================================
-- USAGE EXAMPLES
-- ============================================================================

-- Example 1: Manually create a partition for a specific month
-- SELECT create_monthly_partition('trades', '2026-01-01');

-- Example 2: Create partitions for next 6 months
-- SELECT create_future_partitions('trades', 6);

-- Example 3: Create weekly partition for logs
-- SELECT create_weekly_partition('system_logs', '2024-11-01');

-- Example 4: Run maintenance (creates future partitions)
-- SELECT maintain_partitions();

-- Example 5: Check partition sizes
-- SELECT * FROM v_partition_info ORDER BY size_bytes DESC LIMIT 10;

-- Example 6: Drop old partitions (older than 24 months)
-- SELECT drop_old_partitions('trades', 24);

-- ============================================================================
-- CRON SETUP INSTRUCTIONS
-- ============================================================================
-- To automate partition creation, add to system cron (or use pg_cron extension):
--
-- Option 1: System cron (recommended for simplicity)
-- Add to /etc/crontab or crontab -e:
--   0 0 1 * * psql -U axiomfx_app -d axiomfx_prod -c "SELECT maintain_partitions();"
--   This runs at midnight on the 1st of every month
--
-- Option 2: pg_cron extension (requires installation)
--   CREATE EXTENSION pg_cron;
--   SELECT cron.schedule('maintain-partitions', '0 0 1 * *', 
--     'SELECT maintain_partitions();');
--
-- Verify partitions are created:
--   SELECT * FROM v_partitions_by_table;
-- ============================================================================

-- Display current partitions
SELECT 
    parent_table,
    COUNT(*) as partition_count,
    pg_size_pretty(SUM(pg_total_relation_size(partition_name::regclass))) as total_size
FROM v_partitions_by_table
GROUP BY parent_table
ORDER BY parent_table;

COMMENT ON SCHEMA public IS 'AxiomFX Partition Management - Auto-create and maintain table partitions';
