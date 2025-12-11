-- Migration: v2.1 - Investment & Portfolio Module
-- Description: Add comprehensive investment tracking tables
-- Date: 2025-10-26

-- Investment positions tracking
CREATE TABLE investment_positions (
    position_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id VARCHAR(50) NOT NULL REFERENCES accounts(account_id),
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
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Investment transactions (enhanced from base transactions)
CREATE TABLE investment_transactions (
    txn_id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id VARCHAR(50) NOT NULL REFERENCES accounts(account_id),
    position_id INTEGER REFERENCES investment_positions(position_id),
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
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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
    account_id VARCHAR(50) NOT NULL REFERENCES accounts(account_id),
    performance_date DATE NOT NULL,
    total_value DECIMAL(15,2) NOT NULL,
    total_cost_basis DECIMAL(15,2) NOT NULL,
    total_unrealized_pnl DECIMAL(15,2) NOT NULL,
    total_realized_pnl DECIMAL(15,2) DEFAULT 0,
    total_return DECIMAL(15,2) NOT NULL,
    total_return_pct DECIMAL(5,2) NOT NULL,
    daily_change DECIMAL(15,2),
    daily_change_pct DECIMAL(5,2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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
