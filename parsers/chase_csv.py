"""
Chase CSV Parser for Finance Control Node
Parses Chase bank CSV files and normalizes transaction data
"""

import csv
import logging
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import re

logger = logging.getLogger(__name__)


class ChaseCSVParser:
    """Parser for Chase bank CSV files"""
    
    def __init__(self):
        """Initialize Chase CSV parser"""
        self.account_id = "bank_one_checking"  # Default account ID
        self.source_file = ""
        
    def parse_file(self, file_path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Parse Chase CSV file and return normalized transactions
        
        Args:
            file_path: Path to Chase CSV file
            
        Returns:
            Tuple of (transactions_list, metadata_dict)
        """
        try:
            self.source_file = Path(file_path).name
            logger.info(f"Parsing Chase CSV file: {self.source_file}")
            
            transactions = []
            metadata = {
                'file_name': self.source_file,
                'file_path': file_path,
                'parser_used': 'ChaseCSVParser',
                'records_processed': 0,
                'status': 'success',
                'error_message': None
            }
            
            with open(file_path, 'r', encoding='utf-8') as file:
                # Detect delimiter
                sample = file.read(1024)
                file.seek(0)
                sniffer = csv.Sniffer()
                delimiter = sniffer.sniff(sample).delimiter
                
                reader = csv.DictReader(file, delimiter=delimiter)
                
                for row_num, row in enumerate(reader, start=2):  # Start at 2 for header
                    try:
                        transaction = self._parse_transaction_row(row, row_num)
                        if transaction:
                            transactions.append(transaction)
                            metadata['records_processed'] += 1
                    except Exception as e:
                        logger.warning(f"Error parsing row {row_num}: {e}")
                        continue
            
            logger.info(f"Successfully parsed {len(transactions)} transactions from {self.source_file}")
            return transactions, metadata
            
        except Exception as e:
            logger.error(f"Failed to parse Chase CSV file {file_path}: {e}")
            metadata = {
                'file_name': self.source_file,
                'file_path': file_path,
                'parser_used': 'ChaseCSVParser',
                'records_processed': 0,
                'status': 'error',
                'error_message': str(e)
            }
            return [], metadata
    
    def _parse_transaction_row(self, row: Dict[str, str], row_num: int) -> Optional[Dict[str, Any]]:
        """
        Parse a single transaction row
        
        Args:
            row: CSV row as dictionary
            row_num: Row number for error reporting
            
        Returns:
            Normalized transaction dictionary or None if invalid
        """
        try:
            # Extract basic fields
            details = row.get('Details', '').strip()
            posting_date = row.get('Posting Date', '').strip()
            description = row.get('Description', '').strip()
            amount_str = row.get('Amount', '').strip()
            transaction_type = row.get('Type', '').strip()
            balance_str = row.get('Balance', '').strip()
            check_number = row.get('Check or Slip #', '').strip()
            
            # Validate required fields
            if not all([posting_date, description, amount_str]):
                logger.warning(f"Row {row_num}: Missing required fields")
                return None
            
            # Parse date
            try:
                txn_date = datetime.strptime(posting_date, '%m/%d/%Y').date()
            except ValueError:
                logger.warning(f"Row {row_num}: Invalid date format: {posting_date}")
                return None
            
            # Parse amount
            try:
                amount = Decimal(amount_str.replace(',', ''))
            except (ValueError, TypeError):
                logger.warning(f"Row {row_num}: Invalid amount format: {amount_str}")
                return None
            
            # Determine direction based on amount and details
            if amount < 0:
                direction = 'outflow'
                amount = abs(amount)  # Store as positive
            else:
                direction = 'inflow'
            
            # Clean description
            description_clean = self._clean_description(description)
            
            # Determine counterparty
            counterparty = self._extract_counterparty(description)
            
            # Determine if it's a transfer
            is_transfer = self._is_transfer(transaction_type, description)
            transfer_account_id = None
            if is_transfer:
                transfer_account_id = self._extract_transfer_account(description)
            
            # Determine if it's recurring
            is_recurring = self._is_recurring_transaction(description, counterparty)
            
            # Create normalized transaction
            transaction = {
                'account_id': self.account_id,
                'txn_date': txn_date,
                'txn_time': None,  # Chase CSV doesn't include time
                'counterparty_name': counterparty,
                'description_raw': description,
                'description_clean': description_clean,
                'amount': float(amount),
                'direction': direction,
                'category_name': None,  # Will be determined later
                'subcategory': None,
                'is_recurring': is_recurring,
                'recurring_group_id': None,
                'is_transfer': is_transfer,
                'transfer_account_id': transfer_account_id,
                'reference_number': check_number if check_number else None,
                'source_file': self.source_file,
                'metadata': {
                    'original_details': details,
                    'original_type': transaction_type,
                    'original_balance': balance_str,
                    'row_number': row_num
                }
            }
            
            return transaction
            
        except Exception as e:
            logger.error(f"Error parsing transaction row {row_num}: {e}")
            return None
    
    def _clean_description(self, description: str) -> str:
        """Clean and normalize transaction description"""
        if not description:
            return ""
        
        # Remove common prefixes and suffixes
        cleaned = description.strip()
        
        # Remove WEB ID patterns
        cleaned = re.sub(r'WEB ID: \d+', '', cleaned)
        cleaned = re.sub(r'PPD ID: \d+', '', cleaned)
        
        # Remove transaction IDs
        cleaned = re.sub(r'transaction #: \d+', '', cleaned)
        
        # Clean up extra whitespace
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        
        return cleaned
    
    def _extract_counterparty(self, description: str) -> str:
        """Extract counterparty name from description"""
        if not description:
            return "Unknown"
        
        # Common patterns for counterparties
        patterns = [
            r'^([A-Z\s&]+?)\s+(?:PAYMENT|ONLINE|WEB|ACH|DEBIT|CREDIT)',
            r'^([A-Z\s&]+?)\s+\d+',
            r'^([A-Z\s&]+?)\s+[A-Z]{2,}',
            r'^([A-Z\s&]+?)\s+',
        ]
        
        for pattern in patterns:
            match = re.match(pattern, description)
            if match:
                counterparty = match.group(1).strip()
                # Clean up the counterparty name
                counterparty = re.sub(r'\s+', ' ', counterparty).strip()
                if len(counterparty) > 2:  # Avoid very short matches
                    return counterparty
        
        # Fallback: take first part before common separators
        fallback_patterns = [
            r'^([^,]+)',
            r'^([^#]+)',
            r'^([^:]+)',
        ]
        
        for pattern in fallback_patterns:
            match = re.match(pattern, description)
            if match:
                counterparty = match.group(1).strip()
                if len(counterparty) > 2:
                    return counterparty
        
        return "Unknown"
    
    def _is_transfer(self, transaction_type: str, description: str) -> bool:
        """Determine if transaction is an internal transfer"""
        transfer_types = ['ACCT_XFER', 'TRANSFER']
        transfer_keywords = ['transfer', 'online transfer', 'mobile transfer']
        
        if transaction_type in transfer_types:
            return True
        
        description_lower = description.lower()
        return any(keyword in description_lower for keyword in transfer_keywords)
    
    def _extract_transfer_account(self, description: str) -> Optional[str]:
        """Extract destination account for transfers"""
        # Look for account patterns in transfer descriptions
        patterns = [
            r'to\s+(\w+)\s+savings',
            r'to\s+(\w+)\s+checking',
            r'from\s+(\w+)\s+to\s+(\w+)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, description.lower())
            if match:
                if len(match.groups()) == 2:
                    return f"{match.group(2)}_savings"  # Default to savings
                else:
                    account_type = "savings" if "savings" in description.lower() else "checking"
                    return f"{match.group(1)}_{account_type}"
        
        return None
    
    def _is_recurring_transaction(self, description: str, counterparty: str) -> bool:
        """Determine if transaction is likely recurring"""
        recurring_keywords = [
            'payment', 'subscription', 'monthly', 'premium', 'insurance',
            'loan', 'mortgage', 'rent', 'utilities', 'phone', 'internet'
        ]
        
        description_lower = description.lower()
        counterparty_lower = counterparty.lower()
        
        # Check for recurring keywords
        for keyword in recurring_keywords:
            if keyword in description_lower or keyword in counterparty_lower:
                return True
        
        # Check for common recurring merchants
        recurring_merchants = [
            'netflix', 'spotify', 'amazon', 'microsoft', 'apple',
            'discover', 'american express', 'progressive', 'td bank'
        ]
        
        for merchant in recurring_merchants:
            if merchant in counterparty_lower:
                return True
        
        return False


def test_chase_parser(file_path: str = None):
    """Test the CSV parser with sample data"""
    parser = ChaseCSVParser()
    
    # Example: Use provided file path or prompt user
    if not file_path:
        file_path = input("Enter path to CSV file to test (or press Enter to skip): ").strip()
        if not file_path:
            print("No file path provided. Skipping test.")
            return [], {}
    
    if Path(file_path).exists():
        transactions, metadata = parser.parse_file(file_path)
        
        print(f"📊 CSV Parser Test Results:")
        print(f"   File: {metadata['file_name']}")
        print(f"   Status: {metadata['status']}")
        print(f"   Records Processed: {metadata['records_processed']}")
        
        if transactions:
            print(f"\n📋 Sample Transactions:")
            for i, txn in enumerate(transactions[:5]):
                direction_symbol = "📈" if txn['direction'] == 'inflow' else "📉"
                print(f"   {i+1}. {direction_symbol} {txn['txn_date']} | {txn['counterparty_name']} | ${txn['amount']:.2f}")
                print(f"      Description: {txn['description_clean']}")
                if txn['is_recurring']:
                    print(f"      🔄 Recurring transaction")
                if txn['is_transfer']:
                    print(f"      🔄 Transfer to: {txn['transfer_account_id']}")
                print()
        
        return transactions, metadata
    else:
        print(f"❌ File not found: {file_path}")
        return [], {}


if __name__ == "__main__":
    test_chase_parser()
