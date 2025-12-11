# Finance Agent - System Architecture

## Overview

Finance Agent is built on a modular, agent-based architecture that separates concerns into distinct components. The system follows a pipeline pattern: **Ingestion → Storage → Analysis → Insights**.

## System Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                         USER INTERFACE                          │
│                                                                 │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │   File Drop  │  │   CLI Query  │  │  Web UI      │        │
│  │   Interface  │  │   Interface  │  │  (Future)    │        │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘        │
└─────────┼──────────────────┼──────────────────┼───────────────┘
          │                  │                  │
          └──────────────────┼──────────────────┘
                             │
          ┌──────────────────▼──────────────────┐
          │     INGESTION FRAMEWORK             │
          │                                     │
          │  • File Type Detection              │
          │  • SHA-256 Deduplication           │
          │  • Parser Routing                  │
          │  • Error Handling                  │
          └──────────────────┬──────────────────┘
                             │
          ┌──────────────────▼──────────────────┐
          │         PARSER LAYER                │
          │                                     │
          │  ┌────────────┐  ┌────────────┐    │
          │  │ CSV Parser │  │Excel Parser│    │
          │  └────────────┘  └────────────┘    │
          │                                     │
          │  ┌────────────┐  ┌────────────┐    │
          │  │ PDF Parser │  │PDF Parser  │    │
          │  │  (SoFi)    │  │ (Paystub)  │    │
          │  └────────────┘  └────────────┘    │
          │                                     │
          │  ┌────────────┐  ┌────────────┐    │
          │  │ PDF Parser │  │PDF Parser  │    │
          │  │  (Chase)   │  │(Robinhood) │    │
          │  └────────────┘  └────────────┘    │
          └──────────────────┬──────────────────┘
                             │
          ┌──────────────────▼──────────────────┐
          │      DATA NORMALIZATION              │
          │                                     │
          │  • Transaction Standardization      │
          │  • Account Mapping                  │
          │  • Counterparty Extraction          │
          │  • Category Assignment              │
          └──────────────────┬──────────────────┘
                             │
          ┌──────────────────▼──────────────────┐
          │      SQLITE DATABASE                │
          │                                     │
          │  ┌──────────────────────────────┐  │
          │  │  Core Business Tables        │  │
          │  │  • ACCOUNTS                  │  │
          │  │  • TRANSACTIONS              │  │
          │  │  • BALANCE_SNAPSHOT          │  │
          │  │  • INCOME                    │  │
          │  │  • INVESTMENT_POSITIONS      │  │
          │  └──────────────────────────────┘  │
          │                                     │
          │  ┌──────────────────────────────┐  │
          │  │  Supporting Tables           │  │
          │  │  • CATEGORIES                │  │
          │  │  • COUNTERPARTIES            │  │
          │  │  • FINANCIAL_COMMITMENTS     │  │
          │  └──────────────────────────────┘  │
          │                                     │
          │  ┌──────────────────────────────┐  │
          │  │  Audit Tables                │  │
          │  │  • INGESTION_LOG             │  │
          │  │  • SCHEMA_MIGRATIONS         │  │
          │  └──────────────────────────────┘  │
          └──────────────────┬──────────────────┘
                             │
          ┌──────────────────┼──────────────────┐
          │                  │                  │
    ┌─────▼─────┐    ┌───────▼──────┐   ┌──────▼──────┐
    │   Query   │    │  Regression  │   │  Automated  │
    │   Agent   │    │    Agent     │   │   Reports   │
    │           │    │   (Future)   │   │   (Future)  │
    │ NLP → SQL │    │              │   │             │
    │           │    │ • Anomaly    │   │ • Daily     │
    │           │    │   Detection  │   │   Emails    │
    │           │    │ • Patterns   │   │ • Weekly    │
    │           │    │ • Alerts     │   │   Summary   │
    └───────────┘    └──────────────┘   └─────────────┘
```

## Component Details

### 1. Ingestion Framework

**Location**: `ingest/ingestion_framework.py`

**Responsibilities**:
- Detect file type based on filename patterns
- Calculate SHA-256 file hashes for deduplication
- Route files to appropriate parsers
- Normalize parsed data
- Store data in database
- Log all ingestion attempts

**Key Classes**:
- `FileIngestionFramework` - Main orchestrator

**Design Patterns**:
- **Strategy Pattern** - Parser selection based on file type
- **Template Method** - Common ingestion flow with parser-specific steps

### 2. Parser Layer

**Location**: `parsers/*.py`

**Responsibilities**:
- Extract transactions/income from documents
- Handle institution-specific formats
- Normalize data to common schema
- Extract metadata (dates, balances, etc.)

**Parser Implementations**:
- `ChaseCSVParser` - CSV statement parsing
- `ChasePDFParser` - PDF credit card statements
- `AmexExcelParser` - Excel activity files
- `SoFiPDFParser` - PDF bank statements
- `RobinhoodPDFParser` - PDF brokerage statements
- `PaystubPDFParser` - PDF paystub parsing

**Parser Interface**:
```python
def parse_file(file_path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Returns:
        - List of normalized transactions/records
        - Metadata dictionary (status, records_processed, etc.)
    """
```

**Design Patterns**:
- **Factory Pattern** - Parser creation based on file type
- **Adapter Pattern** - Adapts various formats to common schema

### 3. Database Layer

**Location**: `db/`

**Components**:
- `connection.py` - Database connection management
- `schema.sql` - Base schema definition
- `migrations.py` - Schema versioning system
- `migrations/*.sql` - Versioned migration scripts

**Schema Design Principles**:
- **Normalization** - 3NF database design
- **Foreign Keys** - Referential integrity
- **Indexing** - Optimized for common queries
- **Migrations** - Version-controlled schema evolution

**Key Tables**:
- `ACCOUNTS` - Master account registry
- `TRANSACTIONS` - Normalized transaction data
- `BALANCE_SNAPSHOT` - Time-series balance tracking
- `CATEGORIES` - Hierarchical categorization
- `COUNTERPARTIES` - Merchant/vendor names
- `INCOME` - Structured paystub data
- `INVESTMENT_POSITIONS` - Portfolio holdings

### 4. Query Agent

**Location**: `agent/query_agent.py`

**Responsibilities**:
- Map natural language questions to SQL queries
- Execute queries against database
- Format results for human readability
- Handle query errors gracefully

**Key Classes**:
- `QueryAgent` - Main query processing engine
- `ResponseFormatter` - Result formatting

**Query Matching Strategy**:
1. Pattern-based regex matching
2. Score-based selection (best match wins)
3. Parameter extraction from questions
4. SQL execution with parameters
5. Result formatting

**Design Patterns**:
- **Chain of Responsibility** - Query pattern matching
- **Template Method** - Query execution flow

### 5. Regression Agent (Future)

**Location**: `agent/regression_agent.py` (planned)

**Responsibilities**:
- Detect transaction anomalies
- Identify pattern changes (spending, income)
- Alert on missing expected statements
- Generate proactive recommendations

**Planned Algorithms**:
- Statistical anomaly detection (Z-score, IQR)
- Time-series pattern analysis
- Regression analysis for trend detection
- Machine learning for categorization improvements

## Data Flow

### Ingestion Flow

```
1. User drops file
   ↓
2. IngestionFramework.detect_file_type()
   ↓
3. IngestionFramework.calculate_file_hash()
   ↓
4. Check INGESTION_LOG for existing hash
   ↓
5. If new: Route to appropriate parser
   ↓
6. Parser.parse_file() → (transactions, metadata)
   ↓
7. Normalize transactions (account mapping, categorization)
   ↓
8. Store in database (transactions, accounts, counterparties)
   ↓
9. Log ingestion attempt in INGESTION_LOG
```

### Query Flow

```
1. User asks natural language question
   ↓
2. QueryAgent.find_query() - Pattern matching
   ↓
3. Extract query parameters (if needed)
   ↓
4. Execute SQL query via DatabaseManager
   ↓
5. QueryAgent.ask() returns raw results
   ↓
6. ResponseFormatter.format() - Human-readable output
   ↓
7. Display formatted result to user
```

## Module Dependencies

```
finance_cli.py
    ├── db.connection (DatabaseManager)
    ├── db.migrations (MigrationManager)
    ├── ingest.ingestion_framework (FileIngestionFramework)
    └── agent.query_agent (QueryAgent)

ingestion_framework.py
    ├── db.connection (DatabaseManager)
    ├── db.seed_data (DataSeeder)
    └── parsers.* (All parsers)

query_agent.py
    └── db.connection (DatabaseManager)

parsers/*
    └── (No database dependencies - pure parsing)
```

## Design Decisions

### 1. SQLite for MVP

**Decision**: Use SQLite instead of PostgreSQL for initial version

**Rationale**:
- Zero configuration required
- Single-file database (easy backup/portability)
- Sufficient for personal use (<10M transactions)
- Easy migration path to PostgreSQL later

**Trade-offs**:
- Limited concurrent write performance
- No advanced features (full-text search, etc.)
- File-based limitations

### 2. Normalized Schema

**Decision**: Use 3NF normalized database schema

**Rationale**:
- Prevents data duplication
- Easier to maintain and update
- Supports complex queries efficiently
- Standard relational design

**Trade-offs**:
- More JOINs required in queries
- Slightly more complex schema

### 3. Parser-Based Architecture

**Decision**: Separate parser for each institution/format

**Rationale**:
- Each institution has unique format quirks
- Easier to maintain and debug
- Can version parsers independently
- Clear separation of concerns

**Trade-offs**:
- Code duplication across parsers
- More files to maintain

### 4. Pattern-Based Query Matching

**Decision**: Use regex patterns instead of NLP/LLM

**Rationale**:
- Fast and deterministic
- No external API dependencies
- Easy to debug and extend
- Predictable behavior

**Trade-offs**:
- Limited natural language understanding
- Requires explicit pattern definitions
- Less flexible than LLM-based approach

### 5. Local-First Architecture

**Decision**: No cloud dependencies for core functionality

**Rationale**:
- Privacy - all data stays local
- No subscription costs
- Works offline
- User owns their data

**Trade-offs**:
- No automatic sync across devices
- No cloud-based backup by default
- Manual update management

## Extensibility Points

### Adding a New Parser

1. Create `parsers/new_institution.py`
2. Implement `parse_file()` method
3. Add detection logic in `FileIngestionFramework.detect_file_type()`
4. Register parser in `FileIngestionFramework.__init__()`

### Adding a New Query Type

1. Add patterns to `QueryAgent._build_query_map()`
2. Write SQL query
3. Add formatter in `ResponseFormatter` class

### Adding a New Agent

1. Create `agent/new_agent.py`
2. Implement agent interface
3. Register in main application
4. Schedule execution (if automated)

## Performance Considerations

### Database Indexing

- **Date Indexes**: `txn_date`, `snapshot_date`, `check_date`
- **Account Indexes**: `account_id` on all relevant tables
- **Category Indexes**: `category_id` for filtering
- **Composite Indexes**: Common join patterns

### Query Optimization

- Use EXPLAIN QUERY PLAN for slow queries
- Avoid N+1 query patterns
- Batch operations where possible
- Cache frequently accessed data

### Parsing Performance

- Lazy loading of large files
- Streaming parsers for big files
- Parallel processing (future)

## Security Considerations

### Data Privacy

- All data stored locally
- No external API calls (by default)
- File hash-based deduplication (no content sharing)
- Optional encryption support

### Input Validation

- File type validation
- SQL injection prevention (parameterized queries)
- Path traversal prevention
- Size limits on file uploads

## Testing Strategy

### Unit Tests

- Parser tests with sample files
- Database operation tests
- Query agent pattern matching tests
- Utility function tests

### Integration Tests

- End-to-end ingestion flows
- Query execution tests
- Migration tests

### Manual Testing

- Real financial documents
- Edge case handling
- Error recovery

## Future Architecture Considerations

### Migration to PostgreSQL

When SQLite becomes limiting:
1. Use SQLAlchemy ORM for database abstraction
2. Switch connection strings
3. Benefit from advanced features (full-text search, JSON queries)

### Microservices Architecture

If scaling beyond single-user:
1. Separate ingestion service
2. Query service API
3. Background job service
4. Message queue for async processing

### Cloud Integration (Optional)

For users who want cloud sync:
1. Encrypted cloud storage
2. End-to-end encryption
3. Optional feature flag
4. User-controlled opt-in

---

**Architecture Owner**: Development Team  
**Last Reviewed**: 2025-01-XX
