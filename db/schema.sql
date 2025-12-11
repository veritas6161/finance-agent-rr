-- Finance Control Node Database Schema
-- Version: v2.0
-- Date: 2025-10-26
-- Database: SQLite (MVP) → Postgres (future)

-- Enable foreign key constraints
PRAGMA foreign_keys = ON;

-- =============================================================================
-- CORE BUSINESS TABLES
-- =============================================================================

-- 1. ACCOUNTS Table - Master account registry
CREATE TABLE accounts (
    account_id VARCHAR(50) PRIMARY KEY,
    institution VARCHAR(100) NOT NULL,
    account_number VARCHAR(50) NOT NULL,
    account_name VARCHAR(200) NOT NULL,
    account_type VARCHAR(50) NOT NULL CHECK (account_type IN ('checking', 'savings', 'credit', 'investment', 'loan', 'mortgage', 'other')),
    currency VARCHAR(3) DEFAULT 'USD',
    is_joint BOOLEAN DEFAULT FALSE,
    is_active BOOLEAN DEFAULT TRUE,
    opening_date DATE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    metadata JSON
);

-- Indexes for ACCOUNTS
CREATE INDEX idx_accounts_institution ON accounts(institution);
CREATE INDEX idx_accounts_type ON accounts(account_type);
CREATE INDEX idx_accounts_active ON accounts(is_active);

-- =============================================================================

-- 2. BALANCE_SNAPSHOT Table - Time-series balance tracking
CREATE TABLE balance_snapshot (
    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id VARCHAR(50) NOT NULL,
    snapshot_date DATE NOT NULL,
    snapshot_time TIMESTAMP,
    balance_amount DECIMAL(15,2) NOT NULL,
    balance_currency VARCHAR(3) DEFAULT 'USD',
    balance_type VARCHAR(20) DEFAULT 'available' CHECK (balance_type IN ('available', 'pending', 'ledger', 'current', 'minimum')),
    source_file VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id) ON DELETE CASCADE
);

-- Indexes for BALANCE_SNAPSHOT
CREATE INDEX idx_balance_account_date ON balance_snapshot(account_id, snapshot_date);
CREATE INDEX idx_balance_date ON balance_snapshot(snapshot_date);
CREATE INDEX idx_balance_source ON balance_snapshot(source_file);

-- =============================================================================

-- 3. CATEGORIES Table - Transaction categorization system with hierarchy
CREATE TABLE categories (
    category_id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_name VARCHAR(100) NOT NULL UNIQUE,
    parent_category_id INTEGER,
    category_type VARCHAR(20) NOT NULL CHECK (category_type IN ('income', 'expense', 'transfer')),
    is_fixed_cost BOOLEAN DEFAULT FALSE,
    is_discretionary BOOLEAN DEFAULT FALSE,
    is_default BOOLEAN DEFAULT FALSE,
    sort_order INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (parent_category_id) REFERENCES categories(category_id) ON DELETE SET NULL
);

-- Indexes for CATEGORIES
CREATE INDEX idx_category_parent ON categories(parent_category_id);
CREATE INDEX idx_category_type ON categories(category_type);
CREATE INDEX idx_category_fixed ON categories(is_fixed_cost);
CREATE INDEX idx_category_discretionary ON categories(is_discretionary);

-- =============================================================================

-- 4. COUNTERPARTIES Table - Normalized merchant/vendor names
CREATE TABLE counterparties (
    counterparty_id INTEGER PRIMARY KEY AUTOINCREMENT,
    counterparty_name VARCHAR(200) NOT NULL,
    aliases JSON,
    category_id INTEGER,
    is_merchant BOOLEAN DEFAULT TRUE,
    is_recurring BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (category_id) REFERENCES categories(category_id) ON DELETE SET NULL
);

-- Indexes for COUNTERPARTIES
CREATE INDEX idx_counterparty_name ON counterparties(counterparty_name);
CREATE INDEX idx_counterparty_category ON counterparties(category_id);
CREATE INDEX idx_counterparty_recurring ON counterparties(is_recurring);

-- =============================================================================

-- 5. TRANSACTIONS Table - Normalized transaction data
CREATE TABLE transactions (
    transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id VARCHAR(50) NOT NULL,
    txn_date DATE NOT NULL,
    txn_time TIMESTAMP,
    counterparty_id INTEGER,
    description_raw TEXT NOT NULL,
    description_clean VARCHAR(500),
    amount DECIMAL(15,2) NOT NULL,
    direction VARCHAR(10) NOT NULL CHECK (direction IN ('inflow', 'outflow')),
    category_id INTEGER,
    subcategory VARCHAR(100),
    is_recurring BOOLEAN DEFAULT FALSE,
    recurring_group_id INTEGER,
    is_transfer BOOLEAN DEFAULT FALSE,
    transfer_account_id VARCHAR(50),
    reference_number VARCHAR(100),
    source_file VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id) ON DELETE CASCADE,
    FOREIGN KEY (counterparty_id) REFERENCES counterparties(counterparty_id) ON DELETE SET NULL,
    FOREIGN KEY (category_id) REFERENCES categories(category_id) ON DELETE SET NULL,
    FOREIGN KEY (transfer_account_id) REFERENCES accounts(account_id) ON DELETE SET NULL
);

-- Indexes for TRANSACTIONS
CREATE INDEX idx_txn_account_date ON transactions(account_id, txn_date);
CREATE INDEX idx_txn_date ON transactions(txn_date);
CREATE INDEX idx_txn_counterparty ON transactions(counterparty_id);
CREATE INDEX idx_txn_category ON transactions(category_id);
CREATE INDEX idx_txn_recurring ON transactions(is_recurring, recurring_group_id);
CREATE INDEX idx_txn_amount ON transactions(amount);

-- =============================================================================

-- 6. FINANCIAL_COMMITMENTS Table - Unified goals, obligations, and allocation rules
CREATE TABLE financial_commitments (
    commitment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    commitment_name VARCHAR(200) NOT NULL,
    commitment_type VARCHAR(20) NOT NULL CHECK (commitment_type IN ('obligation', 'goal', 'allocation_rule')),
    target_amount DECIMAL(15,2) NOT NULL,
    current_amount DECIMAL(15,2) DEFAULT 0,
    currency VARCHAR(3) DEFAULT 'USD',
    start_date DATE NOT NULL,
    target_date DATE,
    frequency VARCHAR(20) CHECK (frequency IN ('monthly', 'quarterly', 'annual', 'one-time')),
    primary_account_id VARCHAR(50),
    linked_account_ids JSON,
    is_fixed_amount BOOLEAN DEFAULT TRUE,
    is_mandatory BOOLEAN DEFAULT TRUE,
    priority_level INTEGER DEFAULT 5 CHECK (priority_level BETWEEN 1 AND 10),
    progress_pct DECIMAL(5,2) GENERATED ALWAYS AS (
        CASE 
            WHEN target_amount > 0 THEN (current_amount / target_amount) * 100 
            ELSE 0 
        END
    ) STORED,
    category_id INTEGER,
    notes TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (primary_account_id) REFERENCES accounts(account_id) ON DELETE SET NULL,
    FOREIGN KEY (category_id) REFERENCES categories(category_id) ON DELETE SET NULL
);

-- Indexes for FINANCIAL_COMMITMENTS
CREATE INDEX idx_commitment_type ON financial_commitments(commitment_type);
CREATE INDEX idx_commitment_account ON financial_commitments(primary_account_id);
CREATE INDEX idx_commitment_target_date ON financial_commitments(target_date);
CREATE INDEX idx_commitment_priority ON financial_commitments(priority_level);
CREATE INDEX idx_commitment_active ON financial_commitments(is_active);

-- =============================================================================

-- 7. ALLOCATIONS Table - Surplus management and deployment rules
CREATE TABLE allocations (
    allocation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    allocation_name VARCHAR(200) NOT NULL,
    category VARCHAR(50) NOT NULL CHECK (category IN ('savings', 'investments', 'debt_payment', 'travel', 'education', 'emergency', 'other')),
    target_pct DECIMAL(5,2) NOT NULL CHECK (target_pct BETWEEN 0 AND 100),
    actual_pct DECIMAL(5,2) DEFAULT 0,
    target_account_id VARCHAR(50),
    is_active BOOLEAN DEFAULT TRUE,
    priority_order INTEGER DEFAULT 0,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (target_account_id) REFERENCES accounts(account_id) ON DELETE SET NULL
);

-- Indexes for ALLOCATIONS
CREATE INDEX idx_allocation_category ON allocations(category);
CREATE INDEX idx_allocation_account ON allocations(target_account_id);
CREATE INDEX idx_allocation_priority ON allocations(priority_order);
CREATE INDEX idx_allocation_active ON allocations(is_active);

-- =============================================================================
-- AUDIT TABLES
-- =============================================================================

-- 8. INGESTION_LOG Table - Audit trail for file processing
CREATE TABLE ingestion_log (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name VARCHAR(500) NOT NULL,
    file_path VARCHAR(1000) NOT NULL,
    file_hash VARCHAR(64) NOT NULL,
    parser_used VARCHAR(100) NOT NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN ('success', 'error', 'partial')),
    records_processed INTEGER DEFAULT 0,
    error_message TEXT,
    processing_time_ms INTEGER,
    processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    archived_path VARCHAR(1000)
);

-- Indexes for INGESTION_LOG
CREATE INDEX idx_ingestion_file_hash ON ingestion_log(file_hash);
CREATE INDEX idx_ingestion_status ON ingestion_log(status);
CREATE INDEX idx_ingestion_processed_at ON ingestion_log(processed_at);

-- =============================================================================

-- 9. SCHEMA_MIGRATIONS Table - Database version control
CREATE TABLE schema_migrations (
    migration_id INTEGER PRIMARY KEY AUTOINCREMENT,
    version VARCHAR(20) NOT NULL UNIQUE,
    description VARCHAR(500) NOT NULL,
    sql_script TEXT NOT NULL,
    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    checksum VARCHAR(64) NOT NULL
);

-- Indexes for SCHEMA_MIGRATIONS
CREATE INDEX idx_migrations_version ON schema_migrations(version);

-- =============================================================================
-- TRIGGERS FOR AUTOMATIC UPDATES
-- =============================================================================

-- Update timestamp trigger for accounts
CREATE TRIGGER update_accounts_timestamp 
    AFTER UPDATE ON accounts
    FOR EACH ROW
BEGIN
    UPDATE accounts SET updated_at = CURRENT_TIMESTAMP WHERE account_id = NEW.account_id;
END;

-- Update timestamp trigger for counterparties
CREATE TRIGGER update_counterparties_timestamp 
    AFTER UPDATE ON counterparties
    FOR EACH ROW
BEGIN
    UPDATE counterparties SET updated_at = CURRENT_TIMESTAMP WHERE counterparty_id = NEW.counterparty_id;
END;

-- Update timestamp trigger for financial_commitments
CREATE TRIGGER update_financial_commitments_timestamp 
    AFTER UPDATE ON financial_commitments
    FOR EACH ROW
BEGIN
    UPDATE financial_commitments SET updated_at = CURRENT_TIMESTAMP WHERE commitment_id = NEW.commitment_id;
END;

-- Update timestamp trigger for allocations
CREATE TRIGGER update_allocations_timestamp 
    AFTER UPDATE ON allocations
    FOR EACH ROW
BEGIN
    UPDATE allocations SET updated_at = CURRENT_TIMESTAMP WHERE allocation_id = NEW.allocation_id;
END;

-- =============================================================================
-- VIEWS FOR COMMON QUERIES
-- =============================================================================

-- View for account balances with latest snapshot
CREATE VIEW account_balances AS
SELECT 
    a.account_id,
    a.institution,
    a.account_name,
    a.account_type,
    a.currency,
    a.is_active,
    bs.balance_amount,
    bs.snapshot_date,
    bs.balance_type
FROM accounts a
LEFT JOIN balance_snapshot bs ON a.account_id = bs.account_id
WHERE bs.snapshot_date = (
    SELECT MAX(snapshot_date) 
    FROM balance_snapshot bs2 
    WHERE bs2.account_id = a.account_id
);

-- View for monthly spending summary
CREATE VIEW monthly_spending AS
SELECT 
    strftime('%Y-%m', txn_date) as month,
    c.category_name,
    c.is_fixed_cost,
    c.is_discretionary,
    SUM(CASE WHEN direction = 'outflow' THEN amount ELSE 0 END) as total_outflow,
    SUM(CASE WHEN direction = 'inflow' THEN amount ELSE 0 END) as total_inflow,
    COUNT(*) as transaction_count
FROM transactions t
JOIN categories c ON t.category_id = c.category_id
GROUP BY strftime('%Y-%m', txn_date), c.category_id, c.category_name, c.is_fixed_cost, c.is_discretionary;

-- View for goal progress tracking
CREATE VIEW goal_progress AS
SELECT 
    commitment_id,
    commitment_name,
    commitment_type,
    target_amount,
    current_amount,
    progress_pct,
    target_date,
    CASE 
        WHEN progress_pct > 0 AND target_date IS NOT NULL THEN
            date(target_date, '-' || CAST((target_amount - current_amount) / (current_amount / (julianday(target_date) - julianday(start_date))) AS INTEGER) || ' days')
        ELSE target_date 
    END as projected_completion_date
FROM financial_commitments 
WHERE commitment_type = 'goal' AND is_active = TRUE;

-- =============================================================================
-- INITIAL DATA SEEDING
-- =============================================================================

-- Insert default categories
INSERT INTO categories (category_name, category_type, is_fixed_cost, is_discretionary, is_default, sort_order) VALUES
-- Income categories
('Salary', 'income', FALSE, FALSE, TRUE, 1),
('Freelance', 'income', FALSE, FALSE, TRUE, 2),
('Investment Returns', 'income', FALSE, FALSE, TRUE, 3),
('Other Income', 'income', FALSE, FALSE, TRUE, 4),

-- Fixed expense categories
('Rent/Mortgage', 'expense', TRUE, FALSE, TRUE, 10),
('Utilities', 'expense', TRUE, FALSE, TRUE, 11),
('Insurance', 'expense', TRUE, FALSE, TRUE, 12),
('Loan Payments', 'expense', TRUE, FALSE, TRUE, 13),
('Subscriptions', 'expense', TRUE, FALSE, TRUE, 14),

-- Discretionary expense categories
('Dining Out', 'expense', FALSE, TRUE, TRUE, 20),
('Entertainment', 'expense', FALSE, TRUE, TRUE, 21),
('Shopping', 'expense', FALSE, TRUE, TRUE, 22),
('Travel', 'expense', FALSE, TRUE, TRUE, 23),
('Hobbies', 'expense', FALSE, TRUE, TRUE, 24),

-- Other expense categories
('Groceries', 'expense', FALSE, FALSE, TRUE, 30),
('Transportation', 'expense', FALSE, FALSE, TRUE, 31),
('Healthcare', 'expense', FALSE, FALSE, TRUE, 32),
('Education', 'expense', FALSE, FALSE, TRUE, 33),
('Charity', 'expense', FALSE, FALSE, TRUE, 34),

-- Transfer categories
('Internal Transfer', 'transfer', FALSE, FALSE, TRUE, 40),
('Savings Transfer', 'transfer', FALSE, FALSE, TRUE, 41),
('Investment Transfer', 'transfer', FALSE, FALSE, TRUE, 42);

-- =============================================================================
-- INVESTMENT & PORTFOLIO MODULE (v2.1)
-- =============================================================================

-- Investment positions tracking
CREATE TABLE investment_positions (
    position_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id VARCHAR(50) NOT NULL,
    symbol VARCHAR(10) NOT NULL, -- AAPL, MSFT, etc.
    security_name VARCHAR(200), -- Full company name
    security_type VARCHAR(20) DEFAULT 'stock', -- stock, bond, etf, mutual_fund, etc.
    quantity DECIMAL(15,4) NOT NULL, -- Shares/units owned
    cost_basis DECIMAL(15,2) NOT NULL, -- Total cost basis
    avg_cost_per_share DECIMAL(15,2) NOT NULL, -- Cost basis per share
    current_price DECIMAL(15,2), -- Latest market price
    current_value DECIMAL(15,2), -- quantity * current_price
    unrealized_pnl DECIMAL(15,2), -- current_value - cost_basis
    unrealized_pnl_pct DECIMAL(5,2), -- (unrealized_pnl / cost_basis) * 100
    realized_pnl DECIMAL(15,2) DEFAULT 0, -- Total realized gains/losses
    total_return DECIMAL(15,2), -- unrealized_pnl + realized_pnl
    total_return_pct DECIMAL(5,2), -- (total_return / cost_basis) * 100
    first_purchase_date DATE, -- When position was first opened
    last_transaction_date DATE, -- Last buy/sell activity
    is_active BOOLEAN DEFAULT TRUE, -- Whether position is still held
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id) ON DELETE CASCADE
);

-- Investment transactions (enhanced from base transactions)
CREATE TABLE investment_transactions (
    txn_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id VARCHAR(50) NOT NULL,
    position_id INTEGER,
    txn_date DATE NOT NULL,
    txn_type VARCHAR(20) NOT NULL CHECK (txn_type IN ('buy', 'sell', 'dividend', 'split', 'merger', 'spinoff')),
    symbol VARCHAR(10) NOT NULL,
    quantity DECIMAL(15,4) NOT NULL,
    price_per_share DECIMAL(15,2) NOT NULL,
    total_amount DECIMAL(15,2) NOT NULL, -- quantity * price_per_share
    fees DECIMAL(15,2) DEFAULT 0, -- Transaction fees
    net_amount DECIMAL(15,2), -- total_amount +/- fees
    realized_pnl DECIMAL(15,2), -- For sell transactions
    holding_period_days INTEGER, -- Days held (for tax purposes)
    is_long_term BOOLEAN, -- Long-term vs short-term capital gains
    source_file VARCHAR(500), -- Original statement file
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id) ON DELETE CASCADE,
    FOREIGN KEY (position_id) REFERENCES investment_positions(position_id) ON DELETE SET NULL
);

-- Market data cache (for performance)
CREATE TABLE market_data (
    symbol VARCHAR(10) PRIMARY KEY,
    current_price DECIMAL(15,2),
    day_change DECIMAL(15,2),
    day_change_pct DECIMAL(5,2),
    market_cap DECIMAL(20,2),
    pe_ratio DECIMAL(8,2),
    dividend_yield DECIMAL(5,2),
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Portfolio performance tracking
CREATE TABLE portfolio_performance (
    performance_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id VARCHAR(50) NOT NULL,
    performance_date DATE NOT NULL,
    total_value DECIMAL(15,2) NOT NULL,
    total_cost_basis DECIMAL(15,2) NOT NULL,
    total_unrealized_pnl DECIMAL(15,2) NOT NULL,
    total_realized_pnl DECIMAL(15,2) DEFAULT 0,
    total_return DECIMAL(15,2) NOT NULL,
    total_return_pct DECIMAL(5,2) NOT NULL,
    daily_change DECIMAL(15,2),
    daily_change_pct DECIMAL(5,2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id) ON DELETE CASCADE
);

-- Indexes for investment_positions
CREATE INDEX idx_positions_account ON investment_positions(account_id);
CREATE INDEX idx_positions_symbol ON investment_positions(symbol);
CREATE INDEX idx_positions_active ON investment_positions(is_active);
CREATE INDEX idx_positions_last_txn ON investment_positions(last_transaction_date);

-- Indexes for investment_transactions
CREATE INDEX idx_inv_txn_account ON investment_transactions(account_id);
CREATE INDEX idx_inv_txn_position ON investment_transactions(position_id);
CREATE INDEX idx_inv_txn_date ON investment_transactions(txn_date);
CREATE INDEX idx_inv_txn_symbol ON investment_transactions(symbol);
CREATE INDEX idx_inv_txn_type ON investment_transactions(txn_type);

-- Indexes for portfolio_performance
CREATE INDEX idx_perf_account ON portfolio_performance(account_id);
CREATE INDEX idx_perf_date ON portfolio_performance(performance_date);
CREATE INDEX idx_perf_account_date ON portfolio_performance(account_id, performance_date);

-- Insert initial market data for common symbols
INSERT INTO market_data (symbol, current_price, day_change, day_change_pct, last_updated) VALUES
('AAPL', 0, 0, 0, CURRENT_TIMESTAMP),
('MSFT', 0, 0, 0, CURRENT_TIMESTAMP),
('GOOGL', 0, 0, 0, CURRENT_TIMESTAMP),
('AMZN', 0, 0, 0, CURRENT_TIMESTAMP),
('TSLA', 0, 0, 0, CURRENT_TIMESTAMP),
('NVDA', 0, 0, 0, CURRENT_TIMESTAMP),
('META', 0, 0, 0, CURRENT_TIMESTAMP),
('NFLX', 0, 0, 0, CURRENT_TIMESTAMP),
('SPY', 0, 0, 0, CURRENT_TIMESTAMP),
('QQQ', 0, 0, 0, CURRENT_TIMESTAMP);

-- Insert initial migration record
INSERT INTO schema_migrations (version, description, sql_script, checksum) VALUES
('v2.0', 'Initial schema creation with all core tables', 'schema.sql', 'initial_schema_v2_0'),
('v2.1', 'Investment & Portfolio Module - Added investment tracking tables', 'v2.1_investment_module.sql', 'investment_module_v2_1');

-- =============================================================================
-- END OF SCHEMA
-- =============================================================================
