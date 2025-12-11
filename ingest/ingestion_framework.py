"""
File Ingestion Framework for Finance Control Node
Routes files to appropriate parsers and stores results in database
"""

import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
import hashlib
import time

# Import database components
import sys
sys.path.append(str(Path(__file__).parent.parent))
from db.connection import DatabaseManager
from db.seed_data import DataSeeder

# Import parsers
sys.path.append(str(Path(__file__).parent.parent / "parsers"))
from chase_csv import ChaseCSVParser
from sofi_pdf import SoFiPDFParser
from amex_excel import AmexExcelParser
from robinhood_pdf import RobinhoodPDFParser
from paystub_pdf import PaystubPDFParser
from chase_pdf import ChasePDFParser

logger = logging.getLogger(__name__)


class FileIngestionFramework:
    """Framework for ingesting and processing financial files"""
    
    def __init__(self, db_manager: DatabaseManager):
        """
        Initialize ingestion framework
        
        Args:
            db_manager: Database manager instance
        """
        self.db_manager = db_manager
        self.parsers = {
            'chase_csv': ChaseCSVParser(),
            'sofi_pdf': SoFiPDFParser(),
            'amex_excel': AmexExcelParser(),
            'robinhood_pdf': RobinhoodPDFParser(),
            'paystub_pdf': PaystubPDFParser(),
            'chase_pdf': ChasePDFParser(),
            # Future parsers will be added here
        }
        
    def detect_file_type(self, file_path: str) -> Optional[str]:
        """
        Detect file type and return appropriate parser name
        
        Args:
            file_path: Path to file
            
        Returns:
            Parser name or None if unsupported
        """
        file_path = Path(file_path)
        file_name = file_path.name.lower()
        
        # CSV bank statement detection (generic pattern)
        if file_name.endswith('.csv') and ('bank' in file_name or 'statement' in file_name or 'activity' in file_name):
            return 'chase_csv'
        
        # PDF bank statement detection (generic pattern)
        if file_name.endswith('.pdf') and ('bank' in file_name or 'checking' in file_name or 'statement' in file_name):
            return 'sofi_pdf'

        # Trade card PDF detection (generic pattern for credit card statements)
        if file_name.endswith('.pdf') and ('credit' in file_name or 'card' in file_name or 'trade' in file_name):
            return 'chase_pdf'
        
        # Excel credit card activity detection (generic pattern)
        if file_name.endswith('.xlsx') and ('activity' in file_name or 'transaction' in file_name or 'credit' in file_name):
            return 'amex_excel'
        
        # Brokerage PDF detection (generic pattern)
        if file_name.endswith('.pdf') and ('brokerage' in file_name or 'investment' in file_name or 'portfolio' in file_name):
            return 'robinhood_pdf'
        
        # Paystub PDF detection
        if file_name.endswith('.pdf') and ('paystub' in file_name.lower() or 'pay stub' in file_name.lower()):
            return 'paystub_pdf'
        
        # Future file type detections
        # if file_name.endswith('.xlsx') and 'other_bank' in file_name:
        #     return 'other_excel'
        
        return None
    
    def calculate_file_hash(self, file_path: str) -> str:
        """Calculate SHA-256 hash of file"""
        hash_sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_sha256.update(chunk)
        return hash_sha256.hexdigest()
    
    def is_file_already_processed(self, file_hash: str) -> bool:
        """Check if file has already been processed"""
        query = "SELECT log_id FROM ingestion_log WHERE file_hash = ? AND status = 'success'"
        result = self.db_manager.execute_query(query, (file_hash,))
        return len(result) > 0
    
    def log_ingestion(self, metadata: Dict[str, Any]) -> int:
        """
        Log ingestion attempt to database
        
        Args:
            metadata: Ingestion metadata
            
        Returns:
            Log ID
        """
        query = """
            INSERT INTO ingestion_log 
            (file_name, file_path, file_hash, parser_used, status, records_processed, 
             error_message, processing_time_ms, archived_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        
        log_id = self.db_manager.execute_update(query, (
            metadata['file_name'],
            metadata['file_path'],
            metadata.get('file_hash', ''),
            metadata['parser_used'],
            metadata['status'],
            metadata['records_processed'],
            metadata.get('error_message'),
            metadata.get('processing_time_ms'),
            metadata.get('archived_path')
        ))
        
        return log_id
    
    def store_transactions(self, transactions: List[Dict[str, Any]]) -> int:
        """
        Store transactions in database
        
        Args:
            transactions: List of normalized transactions
            
        Returns:
            Number of transactions stored
        """
        if not transactions:
            return 0
        
        stored_count = 0
        
        for transaction in transactions:
            try:
                # First, ensure account exists
                self._ensure_account(transaction['account_id'])
                
                # Then, ensure counterparty exists
                counterparty_id = self._ensure_counterparty(transaction['counterparty_name'])
                
                # Determine category (basic categorization for now)
                category_id = self._determine_category(transaction)
                
                # Insert transaction
                query = """
                    INSERT INTO transactions 
                    (account_id, txn_date, txn_time, counterparty_id, description_raw, 
                     description_clean, amount, direction, category_id, subcategory,
                     is_recurring, recurring_group_id, is_transfer, transfer_account_id,
                     reference_number, source_file)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                
                self.db_manager.execute_update(query, (
                    transaction['account_id'],
                    transaction['txn_date'],
                    transaction['txn_time'],
                    counterparty_id,
                    transaction['description_raw'],
                    transaction['description_clean'],
                    transaction['amount'],
                    transaction['direction'],
                    category_id,
                    transaction.get('subcategory'),
                    transaction['is_recurring'],
                    transaction.get('recurring_group_id'),
                    transaction['is_transfer'],
                    transaction.get('transfer_account_id'),
                    transaction.get('reference_number'),
                    transaction['source_file']
                ))
                
                stored_count += 1
                
            except Exception as e:
                logger.error(f"Failed to store transaction: {e}")
                continue
        
        return stored_count
    
    def _ensure_account(self, account_id: str) -> bool:
        """Ensure account exists in database, create if not"""
        # Check if account exists
        query = "SELECT account_id FROM accounts WHERE account_id = ?"
        result = self.db_manager.execute_query(query, (account_id,))
        
        if result:
            return True
        
        # Create new account based on account_id patterns
        lower_id = account_id.lower()
        
        # Determine account type and institution from account_id pattern
        if 'credit' in lower_id or 'card' in lower_id or 'trade' in lower_id:
            account_type = 'credit'
            institution = 'Issuer One' if 'issuer' in lower_id else 'Credit Card Issuer'
            account_name = f"{institution} Credit Card"
        elif 'brokerage' in lower_id or 'investment' in lower_id:
            account_type = 'investment'
            institution = 'Brokerage One' if 'brokerage' in lower_id else 'Investment Firm'
            account_name = f"{institution} Brokerage Account"
        elif 'checking' in lower_id:
            account_type = 'checking'
            institution = 'Bank One' if 'bank_one' in lower_id else ('Bank Two' if 'bank_two' in lower_id else 'Bank')
            account_name = f"{institution} Checking Account"
        elif 'savings' in lower_id:
            account_type = 'savings'
            institution = 'Bank One' if 'bank_one' in lower_id else ('Bank Two' if 'bank_two' in lower_id else 'Bank')
            account_name = f"{institution} Savings Account"
        else:
            # Generic fallback - infer from account_id format
            institution = 'Unknown'
            account_type = 'checking'
            account_name = f'{account_id.replace("_", " ").title()}'
        
        query = """
            INSERT INTO accounts (account_id, institution, account_number, account_name, account_type, currency, is_joint, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        
        self.db_manager.execute_update(query, (
            account_id,
            institution,
            '****',  # Masked account number
            account_name,
            account_type,
            'USD',
            'joint' in account_id.lower(),
            True
        ))
        
        logger.info(f"Created account: {account_id}")
        return True
    
    def _ensure_counterparty(self, counterparty_name: str) -> int:
        """Ensure counterparty exists in database, create if not"""
        # Check if counterparty exists
        query = "SELECT counterparty_id FROM counterparties WHERE counterparty_name = ?"
        result = self.db_manager.execute_query(query, (counterparty_name,))
        
        if result:
            return result[0]['counterparty_id']
        
        # Create new counterparty
        query = """
            INSERT INTO counterparties (counterparty_name, is_merchant, is_recurring)
            VALUES (?, ?, ?)
        """
        
        # Basic heuristics for recurring transactions
        is_recurring = any(keyword in counterparty_name.lower() for keyword in [
            'payment', 'subscription', 'monthly', 'premium', 'insurance'
        ])
        
        counterparty_id = self.db_manager.execute_update(query, (
            counterparty_name,
            True,  # Assume most are merchants
            is_recurring
        ))
        
        return counterparty_id
    
    def _determine_category(self, transaction: Dict[str, Any]) -> Optional[int]:
        """Determine transaction category based on description and counterparty"""
        description = transaction.get('description_clean', '').lower()
        counterparty = transaction.get('counterparty_name', '').lower()
        direction = transaction['direction']
        
        # Combine description and counterparty for matching
        combined_text = f"{description} {counterparty}".lower()
        
        # Income categories
        if direction == 'inflow':
            if 'salary' in combined_text or 'payroll' in combined_text:
                return self._get_category_id('Salary')
            elif 'freelance' in combined_text or 'contract' in combined_text:
                return self._get_category_id('Freelance')
            elif 'investment' in combined_text or 'dividend' in combined_text:
                return self._get_category_id('Investment Returns')
            else:
                return self._get_category_id('Other Income')
        
        # Expense categories
        else:
            # Check for loan payments FIRST (before other categories)
            # Check counterparty names for loan-related entities
            loan_counterparties = ['finance', 'loan', 'lender', 'creditor', 'payment', 'ach pmt']
            loan_keywords = ['loan', 'payment', 'pmt', 'ach pmt', 'online pmt', 'credit card payment', 
                           'finance', 'prodigy', 'student loan', 'auto loan', 'mortgage payment']
            
            if any(keyword in counterparty for keyword in loan_counterparties) or \
               any(keyword in combined_text for keyword in loan_keywords):
                return self._get_category_id('Loan Payments')
            
            # Fixed expenses
            if any(keyword in combined_text for keyword in ['rent', 'mortgage', 'housing']):
                return self._get_category_id('Rent/Mortgage')
            elif any(keyword in combined_text for keyword in ['utilities', 'electric', 'gas', 'water']):
                return self._get_category_id('Utilities')
            elif any(keyword in combined_text for keyword in ['insurance', 'premium']):
                return self._get_category_id('Insurance')
            elif any(keyword in combined_text for keyword in ['subscription', 'netflix', 'spotify']):
                return self._get_category_id('Subscriptions')
            
            # Discretionary expenses
            elif any(keyword in combined_text for keyword in ['restaurant', 'dining', 'coffee']):
                return self._get_category_id('Dining Out')
            elif any(keyword in combined_text for keyword in ['entertainment', 'movie', 'game']):
                return self._get_category_id('Entertainment')
            elif any(keyword in combined_text for keyword in ['shopping', 'amazon', 'store']):
                return self._get_category_id('Shopping')
            elif any(keyword in combined_text for keyword in ['travel', 'hotel', 'flight']):
                return self._get_category_id('Travel')
            
            # Essential expenses
            elif any(keyword in combined_text for keyword in ['grocery', 'supermarket']):
                return self._get_category_id('Groceries')
            elif any(keyword in combined_text for keyword in ['gas', 'fuel', 'gasoline']) and 'gas' not in combined_text[:50]:  # Avoid matching "gas" in "gas company"
                return self._get_category_id('Gas')
            elif any(keyword in combined_text for keyword in ['transportation', 'uber', 'lyft', 'bus']):
                return self._get_category_id('Transportation')
            elif any(keyword in combined_text for keyword in ['healthcare', 'medical', 'doctor']):
                return self._get_category_id('Healthcare')
            
            # Check for transfers
            elif any(keyword in combined_text for keyword in ['transfer', 'online transfer', 'internal transfer']):
                return self._get_category_id('Internal Transfer')
            
            # Default to Shopping (more appropriate than Groceries for unknown expenses)
            else:
                return self._get_category_id('Shopping')  # Default category for unknown expenses
    
    def _get_category_id(self, category_name: str) -> Optional[int]:
        """Get category ID by name"""
        query = "SELECT category_id FROM categories WHERE category_name = ?"
        result = self.db_manager.execute_query(query, (category_name,))
        return result[0]['category_id'] if result else None
    
    def store_income_records(self, income_records: List[Dict[str, Any]]) -> int:
        """
        Store income records in database
        
        Args:
            income_records: List of normalized income records
            
        Returns:
            Number of income records stored
        """
        if not income_records:
            return 0
        
        stored_count = 0
        
        for record in income_records:
            try:
                # Check if this paystub already exists (by check_date and employer)
                query = """
                    SELECT income_id FROM income 
                    WHERE employer_name = ? AND check_date = ? AND check_number = ?
                """
                existing = self.db_manager.execute_query(query, (
                    record['employer_name'],
                    record['check_date'],
                    record.get('check_number', '')
                ))
                
                if existing:
                    logger.info(f"Income record already exists for {record['employer_name']} on {record['check_date']}")
                    continue
                
                # Insert income record
                query = """
                    INSERT INTO income 
                    (employee_name, employee_id, employer_name, pay_period_start, pay_period_end,
                     check_date, check_number, pay_frequency, gross_pay, pre_tax_deductions,
                     taxable_earnings, federal_tax, state_tax, social_security_tax, medicare_tax,
                     other_taxes, total_taxes, after_tax_deductions, net_pay, currency,
                     tax_status, state_tax_code, year_to_date_gross, year_to_date_net,
                     direct_deposits, deductions_detail, source_file)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                
                self.db_manager.execute_update(query, (
                    record.get('employee_name'),
                    record.get('employee_id'),
                    record['employer_name'],
                    record['pay_period_start'],
                    record['pay_period_end'],
                    record['check_date'],
                    record.get('check_number'),
                    record.get('pay_frequency'),
                    record['gross_pay'],
                    record.get('pre_tax_deductions', 0.0),
                    record.get('taxable_earnings', record['gross_pay']),
                    record.get('federal_tax', 0.0),
                    record.get('state_tax', 0.0),
                    record.get('social_security_tax', 0.0),
                    record.get('medicare_tax', 0.0),
                    record.get('other_taxes', 0.0),
                    record.get('total_taxes', 0.0),
                    record.get('after_tax_deductions', 0.0),
                    record['net_pay'],
                    record.get('currency', 'USD'),
                    record.get('tax_status'),
                    record.get('state_tax_code'),
                    record.get('year_to_date_gross'),
                    record.get('year_to_date_net'),
                    record.get('direct_deposits'),
                    record.get('deductions_detail'),
                    record['source_file']
                ))
                
                stored_count += 1
                
            except Exception as e:
                logger.error(f"Failed to store income record: {e}")
                continue
        
        return stored_count
    
    def ingest_file(self, file_path: str) -> Dict[str, Any]:
        """
        Ingest a single file
        
        Args:
            file_path: Path to file to ingest
            
        Returns:
            Ingestion result dictionary
        """
        start_time = time.time()
        
        try:
            # Calculate file hash
            file_hash = self.calculate_file_hash(file_path)
            
            # Check if already processed
            if self.is_file_already_processed(file_hash):
                logger.info(f"File already processed: {Path(file_path).name}")
                return {
                    'status': 'skipped',
                    'message': 'File already processed',
                    'file_hash': file_hash
                }
            
            # Detect file type
            parser_name = self.detect_file_type(file_path)
            if not parser_name:
                raise ValueError(f"Unsupported file type: {Path(file_path).name}")
            
            # Parse file
            parser = self.parsers[parser_name]
            parsed_data, metadata = parser.parse_file(file_path)
            
            # Add file hash to metadata
            metadata['file_hash'] = file_hash
            
            # Handle different parser types
            if parser_name == 'paystub_pdf':
                # Store income records
                stored_count = self.store_income_records(parsed_data)
                metadata['records_processed'] = stored_count
            else:
                # Store transactions
                stored_count = self.store_transactions(parsed_data)
                metadata['records_processed'] = stored_count
            
            # Update metadata
            metadata['processing_time_ms'] = int((time.time() - start_time) * 1000)
            
            # Log ingestion
            log_id = self.log_ingestion(metadata)
            
            record_type = 'income records' if parser_name == 'paystub_pdf' else 'transactions'
            logger.info(f"Successfully ingested {stored_count} {record_type} from {Path(file_path).name}")
            
            result = {
                'status': 'success',
                'log_id': log_id,
                'records_stored': stored_count,
                'file_hash': file_hash,
                'processing_time_ms': metadata['processing_time_ms']
            }

            # Backwards-compatible key expected by CLI import command
            if parser_name != 'paystub_pdf':
                result['transactions_stored'] = stored_count

            return result
            
        except Exception as e:
            logger.error(f"Failed to ingest file {file_path}: {e}")
            
            # Log failed ingestion
            metadata = {
                'file_name': Path(file_path).name,
                'file_path': file_path,
                'file_hash': self.calculate_file_hash(file_path),
                'parser_used': 'unknown',
                'status': 'error',
                'records_processed': 0,
                'error_message': str(e),
                'processing_time_ms': int((time.time() - start_time) * 1000)
            }
            
            self.log_ingestion(metadata)
            
            return {
                'status': 'error',
                'error': str(e),
                'file_hash': metadata['file_hash']
            }


def test_ingestion_framework(file_path: str = None):
    """Test the ingestion framework with a sample file"""
    from db.connection import DatabaseManager
    
    print("🧪 Testing Ingestion Framework...")
    
    # Example: Use provided file path or prompt user
    if not file_path:
        file_path = input("Enter path to financial document to test (or press Enter to skip): ").strip()
        if not file_path:
            print("No file path provided. Skipping test.")
            return
    
    # Initialize database
    db_manager = DatabaseManager("test_ingestion.db")
    if not db_manager.initialize_database(force_recreate=True):
        print("❌ Failed to initialize database")
        return
    
    # Seed with categories
    seeder = DataSeeder(db_manager)
    seeder.seed_categories()
    
    # Test ingestion
    framework = FileIngestionFramework(db_manager)
    
    if Path(file_path).exists():
        result = framework.ingest_file(file_path)
        
        print(f"\n📊 Ingestion Test Results:")
        print(f"   Status: {result['status']}")
        if result['status'] == 'success':
            print(f"   Transactions Stored: {result['transactions_stored']}")
            print(f"   Processing Time: {result['processing_time_ms']}ms")
            print(f"   File Hash: {result['file_hash'][:16]}...")
            
            # Verify data in database
            transactions_count = db_manager.execute_query("SELECT COUNT(*) as count FROM transactions")
            counterparties_count = db_manager.execute_query("SELECT COUNT(*) as count FROM counterparties")
            
            print(f"\n📋 Database Verification:")
            print(f"   Transactions: {transactions_count[0]['count']}")
            print(f"   Counterparties: {counterparties_count[0]['count']}")
            
            # Show sample transactions
            sample_txns = db_manager.execute_query("""
                SELECT t.txn_date, t.description_clean, t.amount, t.direction,
                       c.counterparty_name, cat.category_name
                FROM transactions t
                LEFT JOIN counterparties c ON t.counterparty_id = c.counterparty_id
                LEFT JOIN categories cat ON t.category_id = cat.category_id
                ORDER BY t.txn_date DESC
                LIMIT 5
            """)
            
            print(f"\n📋 Sample Stored Transactions:")
            for txn in sample_txns:
                direction_symbol = "📈" if txn['direction'] == 'inflow' else "📉"
                print(f"   {direction_symbol} {txn['txn_date']} | {txn['counterparty_name']} | ${txn['amount']:.2f} | {txn['category_name']}")
        
        else:
            print(f"   Error: {result.get('error', 'Unknown error')}")
    
    else:
        print(f"❌ File not found: {file_path}")


if __name__ == "__main__":
    test_ingestion_framework()
