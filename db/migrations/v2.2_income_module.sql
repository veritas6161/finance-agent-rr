-- Migration: v2.2 - Income Module
-- Description: Add income tracking table for paystub data
-- Date: 2025-10-26

-- Income table for structured paystub data
CREATE TABLE income (
    income_id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_name VARCHAR(200),
    employee_id VARCHAR(50),
    employer_name VARCHAR(200) NOT NULL,
    pay_period_start DATE NOT NULL,
    pay_period_end DATE NOT NULL,
    check_date DATE NOT NULL,
    check_number VARCHAR(50),
    pay_frequency VARCHAR(20), -- Semi-monthly, Monthly, Bi-weekly, Weekly
    gross_pay DECIMAL(15,2) NOT NULL,
    pre_tax_deductions DECIMAL(15,2) DEFAULT 0, -- HSA, FSA, insurance, etc.
    taxable_earnings DECIMAL(15,2) NOT NULL,
    federal_tax DECIMAL(15,2) DEFAULT 0,
    state_tax DECIMAL(15,2) DEFAULT 0,
    social_security_tax DECIMAL(15,2) DEFAULT 0,
    medicare_tax DECIMAL(15,2) DEFAULT 0,
    other_taxes DECIMAL(15,2) DEFAULT 0,
    total_taxes DECIMAL(15,2) DEFAULT 0,
    after_tax_deductions DECIMAL(15,2) DEFAULT 0, -- ESPP, legal plan, etc.
    net_pay DECIMAL(15,2) NOT NULL,
    currency VARCHAR(3) DEFAULT 'USD',
    tax_status VARCHAR(50), -- Single, Married, etc.
    state_tax_code VARCHAR(10), -- State abbreviation
    year_to_date_gross DECIMAL(15,2),
    year_to_date_net DECIMAL(15,2),
    direct_deposits JSON, -- Array of direct deposit details
    deductions_detail JSON, -- Detailed breakdown of deductions
    source_file VARCHAR(500),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for income table
CREATE INDEX idx_income_employer ON income(employer_name);
CREATE INDEX idx_income_check_date ON income(check_date);
CREATE INDEX idx_income_pay_period ON income(pay_period_start, pay_period_end);
CREATE INDEX idx_income_source ON income(source_file);

-- Trigger to update timestamp
CREATE TRIGGER update_income_timestamp 
    AFTER UPDATE ON income
    FOR EACH ROW
BEGIN
    UPDATE income SET updated_at = CURRENT_TIMESTAMP WHERE income_id = NEW.income_id;
END;

