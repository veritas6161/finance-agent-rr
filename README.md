# Finance Agent

**An AI-Powered Personal Finance Observability System**

A scalable agent-based architecture for personal finance management that transforms raw financial documents into actionable insights, reducing cognitive load and enabling data-driven decision making.

## 🎯 Vision

As personal finances become more complex, individuals face a choice: hire a financial consultant or spend significant time managing their finances. Finance Agent provides a third option: **scale personal finance management through intelligent automation**.

Finance Agent creates an **observability system** where:
- Users simply drop files from different financial institutions
- Built-in parsers automatically process and normalize data
- Query agents provide insights through natural language
- Automated reporting keeps users informed
- Regression agents proactively detect anomalies and pattern changes

**The decision-making remains with the human**, while the system handles the heavy lifting of data collection, processing, and analysis.

## 🏗️ Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    Front End (Future)                        │
│              File Drop Interface / Web UI                    │
└────────────────────┬────────────────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────────────────┐
│              Ingestion Framework                             │
│  • File Type Detection                                       │
│  • Deduplication (SHA-256)                                   │
│  • Parser Routing                                            │
│  • Data Normalization                                        │
└────────────────────┬────────────────────────────────────────┘
                     │
         ┌───────────┴───────────┐
         │                       │
┌────────▼────────┐    ┌────────▼────────┐
│   Document      │    │   Transaction   │
│   Parsers       │    │   Parsers       │
│                 │    │                 │
│ • Paystub PDF   │    │ • CSV parser    │
│ • Bank PDFs     │    │   (Bank One)    │
│ • Statements    │    │ • Excel parser  │
│                 │    │   (Issuer One)  │
│                 │    │ • PDF parser    │
│                 │    │   (Bank Two)    │
│                 │    │ • PDF parser    │
│                 │    │   (Brokerage One)│
│                 │    │ • PDF parser    │
│                 │    │   (Trade Card One)│
└────────┬────────┘    └────────┬────────┘
         │                      │
         └──────────┬───────────┘
                    │
         ┌──────────▼───────────┐
         │   Normalized Data    │
         │   (Transactions,     │
         │    Income, etc.)     │
         └──────────┬───────────┘
                    │
         ┌──────────▼───────────┐
         │   SQLite Database    │
         │   • Transactions     │
         │   • Accounts         │
         │   • Income           │
         │   • Investments      │
         │   • Categories       │
         └──────────┬───────────┘
                    │
    ┌───────────────┼───────────────┐
    │               │               │
┌───▼────┐  ┌──────▼──────┐  ┌─────▼─────┐
│ Query  │  │ Regression  │  │ Automated │
│ Agent  │  │ Agent       │  │ Reports   │
│        │  │ (Future)    │  │ (Future)  │
│ NLP →  │  │ • Anomaly   │  │ • Daily   │
│ SQL    │  │   Detection │  │   Emails  │
│        │  │ • Pattern   │  │ • Weekly  │
│        │  │   Changes   │  │   Summary │
│        │  │ • Alerts    │  │           │
└────────┘  └─────────────┘  └───────────┘
```

## 📦 Core Components

### 1. Document Parsers (`parsers/`)

Custom-built parsers for each financial institution and document type:

- **`bank_one_csv.py`** - Bank One CSV statement parser
- **`trade_card_one_pdf.py`** - Trade Card One credit card PDF parser
- **`issuer_one_excel.py`** - Issuer One Excel activity parser
- **`bank_two_pdf.py`** - Bank Two PDF statement parser
- **`brokerage_one_pdf.py`** - Brokerage One PDF statement parser
- **`paystub_pdf.py`** - Employee paystub PDF parser

Each parser:
- Extracts transactions, balances, and metadata
- Normalizes data to a common format
- Handles institution-specific formats and quirks
- Returns structured data ready for database storage

### 2. Ingestion Framework (`ingest/`)

- **File Type Detection** - Automatically routes files to appropriate parsers
- **Deduplication** - SHA-256 hash-based prevents re-processing
- **Data Normalization** - Standardizes transaction formats
- **Error Handling** - Comprehensive logging and recovery
- **Audit Trail** - Complete ingestion history in database

### 3. Query Agent (`agent/`)

Natural language to SQL query engine:

- **Pattern Matching** - Maps questions to pre-verified SQL queries
- **15+ Query Templates** - Income, spending, savings, goals, investments
- **Formatted Results** - Human-readable output with context
- **Extensible** - Easy to add new question types

Example queries:
- "What was my total income last month?"
- "What are my biggest expense categories?"
- "How much discretionary money do I have?"
- "When will I reach my financial goals?"

### 4. Database Schema (`db/`)

Normalized SQLite schema with 11+ tables:

**Core Tables:**
- `ACCOUNTS` - Financial account registry
- `TRANSACTIONS` - Normalized transaction data
- `BALANCE_SNAPSHOT` - Time-series balance tracking
- `CATEGORIES` - Transaction categorization (fixed/discretionary)
- `COUNTERPARTIES` - Normalized merchant names
- `INCOME` - Structured paystub data
- `INVESTMENT_POSITIONS` - Portfolio holdings

**Supporting Tables:**
- `FINANCIAL_COMMITMENTS` - Goals and obligations
- `ALLOCATIONS` - Surplus management rules
- `INGESTION_LOG` - File processing audit trail
- `SCHEMA_MIGRATIONS` - Version-controlled schema changes

## 🚀 Quick Start

### Prerequisites

```bash
pip install pandas numpy openpyxl PyPDF2 python-dateutil click rich tabulate
```

### Initialize Database

```bash
# Initialize database with schema and migrations
python -c "from db.connection import DatabaseManager; from db.migrations import MigrationManager; \
db = DatabaseManager('finance.db'); db.initialize_database(); \
MigrationManager(db).apply_all_migrations()"
```

### Parse Files

```python
from ingest.ingestion_framework import FileIngestionFramework
from db.connection import DatabaseManager

db = DatabaseManager('finance.db')
framework = FileIngestionFramework(db)

# Drop any supported file - it's automatically routed
result = framework.ingest_file('statements/bank_one_statement.csv')
print(f"Processed {result['records_stored']} transactions")
```

### Ask Questions

```python
from agent.query_agent import QueryAgent, ResponseFormatter

agent = QueryAgent('finance.db')
formatter = ResponseFormatter()

response = agent.ask("What was my total income last month?")
print(formatter.format(response))
```

## 🔮 Future Roadmap

### Phase 2: Regression Agent (Proactive Monitoring)
- **Anomaly Detection** - Identify unusual transactions or patterns
- **Pattern Change Detection** - Alert when spending/income patterns shift
- **Missing Data Alerts** - Proactively notify if expected statements are missing
- **Proactive Recommendations** - Suggest optimizations based on historical data

### Phase 3: Automated Reporting
- **Daily Email Reports** - Summary of financial activity
- **Weekly Analysis** - Spending trends and insights
- **Monthly Summaries** - Comprehensive financial overview
- **Goal Progress Updates** - Regular goal achievement tracking

### Phase 4: Advanced Agents
- **Expense Management Agent** - Automated categorization and optimization
- **Investment Growth Agent** - Portfolio analysis and recommendations
- **Tax Optimization Agent** - Identify tax-saving opportunities
- **Cash Flow Agent** - Forecasting and liquidity management

### Phase 5: Live Interface
- **Web Dashboard** - Real-time financial visualization
- **Mobile App** - On-the-go financial insights
- **API Access** - Programmatic access to financial data
- **Integration Hub** - Connect with other financial tools

## 🧩 Design Principles

1. **Local-First** - All data stays on your machine by default
2. **Privacy-Focused** - No cloud dependencies for core functionality
3. **Extensible** - Easy to add new parsers and query types
4. **Schema-First** - Database design drives parser implementation
5. **Agent-Based** - Modular agents for different capabilities
6. **Human-in-the-Loop** - Automation assists, human decides

## 📊 Supported File Formats

- **CSV**: Bank statements (example: Bank One)
- **Excel**: Credit card activity files (example: Issuer One) (.xlsx)
- **PDF**: Bank statements, credit card statements, brokerage statements, paystubs (examples: Bank Two, Trade Card One, Brokerage One)

Each parser handles:
- Multiple date formats
- Institution-specific quirks
- Encoding issues
- Partial data extraction (graceful degradation)

## 🔧 Extending the System

### Adding a New Parser

1. Create `parsers/institution_name_format.py` (e.g., `bank_three_csv.py`)
2. Implement `parse_file(file_path) -> (transactions, metadata)`
3. Add detection logic in `ingestion_framework.py`
4. Register parser in `FileIngestionFramework.__init__()`

### Adding a New Query Type

1. Add question patterns to `query_map` in `agent/query_agent.py`
2. Write verified SQL query
3. Add result formatter in `ResponseFormatter` class

## 🤝 Contributing

This is a personal finance tool designed to be:
- **Extensible** - Easy to add new parsers and features
- **Maintainable** - Clear separation of concerns
- **Documented** - Comprehensive inline comments and documentation

## 📄 License

MIT License - Use freely for personal financial management.

---

**Built for personal financial empowerment through intelligent automation**

*Transform your financial documents into actionable insights, reduce cognitive load, and make better financial decisions - all while keeping your data local and private.*
