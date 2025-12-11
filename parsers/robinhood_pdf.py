"""
Robinhood PDF Parser for Finance Control Node
Parses Robinhood brokerage PDF statements and normalizes transaction data
"""

import logging
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import PyPDF2
import io

logger = logging.getLogger(__name__)


class RobinhoodPDFParser:
    """Parser for Robinhood brokerage PDF statements"""
    
    def __init__(self):
        """Initialize Robinhood PDF parser"""
        self.account_id = "brokerage_one"  # Default account ID
        self.source_file = ""
        self.statement_period = None
        
    def parse_file(self, file_path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Parse Robinhood PDF file and return normalized transactions
        
        Args:
            file_path: Path to Robinhood PDF file
            
        Returns:
            Tuple of (transactions_list, metadata_dict)
        """
        try:
            self.source_file = Path(file_path).name
            logger.info(f"Parsing Robinhood PDF file: {self.source_file}")
            
            transactions = []
            metadata = {
                'file_name': self.source_file,
                'file_path': file_path,
                'parser_used': 'RobinhoodPDFParser',
                'records_processed': 0,
                'status': 'success',
                'error_message': None
            }
            
            # Extract text from PDF
            pdf_text = self._extract_pdf_text(file_path)
            if not pdf_text:
                raise ValueError("Could not extract text from PDF")
            
            # Extract statement period
            self.statement_period = self._extract_statement_period(pdf_text)
            
            # Parse transactions from text
            transactions = self._parse_transactions_from_text(pdf_text)
            
            metadata['records_processed'] = len(transactions)
            metadata['statement_period'] = self.statement_period
            logger.info(f"Successfully parsed {len(transactions)} transactions from {self.source_file}")
            
            return transactions, metadata
            
        except Exception as e:
            logger.error(f"Failed to parse Robinhood PDF file {file_path}: {e}")
            metadata = {
                'file_name': self.source_file,
                'file_path': file_path,
                'parser_used': 'RobinhoodPDFParser',
                'records_processed': 0,
                'status': 'error',
                'error_message': str(e)
            }
            return [], metadata
    
    def _extract_pdf_text(self, file_path: str) -> str:
        """Extract text from PDF file"""
        try:
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                text = ""
                
                for page_num in range(len(pdf_reader.pages)):
                    page = pdf_reader.pages[page_num]
                    text += page.extract_text() + "\n"
                
                return text
                
        except Exception as e:
            logger.error(f"Failed to extract text from PDF: {e}")
            return ""
    
    def _extract_statement_period(self, text: str) -> Optional[Dict[str, str]]:
        """Extract statement period from PDF text"""
        # Look for date range like "11/01/2024 to 11/30/2024"
        pattern = r'(\d{2}/\d{2}/\d{4})\s+to\s+(\d{2}/\d{2}/\d{4})'
        match = re.search(pattern, text)
        
        if match:
            return {
                'start_date': match.group(1),
                'end_date': match.group(2)
            }
        
        return None
    
    def _parse_transactions_from_text(self, text: str) -> List[Dict[str, Any]]:
        """Parse transactions from extracted PDF text"""
        transactions = []
        
        # Split text into lines for processing
        lines = text.split('\n')
        
        # Find the account activity section
        account_activity_start = self._find_account_activity_section(lines)
        if account_activity_start is None:
            logger.warning("Could not find Account Activity section")
            return transactions
        
        # Parse transactions from the Account Activity section
        for i in range(account_activity_start, len(lines)):
            transaction = self._parse_transaction_line(lines[i], lines, i)
            if transaction:
                transactions.append(transaction)
        
        return transactions
    
    def _find_account_activity_section(self, lines: List[str]) -> Optional[int]:
        """Find the start of the Account Activity section"""
        for i, line in enumerate(lines):
            if 'Account Activity' in line:
                # Look for the header row with 'Transaction Date'
                for j in range(i, min(i + 5, len(lines))):
                    if 'Transaction Date' in lines[j]:
                        # The data starts after the header row
                        return j + 1
        return None
    
    def _parse_transaction_line(self, line: str, all_lines: List[str], line_index: int) -> Optional[Dict[str, Any]]:
        """Parse a single transaction line"""
        try:
            # Clean the line
            line = line.strip()
            if not line:
                return None
            
            # Skip header rows and totals
            if any(skip in line for skip in ['Transaction Date', 'Description', 'Total Funds', '---', 'Page ']):
                return None
            
            # Robinhood transaction format:
            # CUSIP: 67066G104 NVDA Margin Buy 11/25/2024 10 $136.9850 $1,369.85
            # Interest Payment Sweep INT 11/29/2024 $0.27
            
            # First, try to find a date in the line
            date_match = re.search(r'(\d{2}/\d{2}/\d{4})', line)
            if not date_match:
                return None
            
            txn_date_str = date_match.group(1)
            
            # Parse date
            try:
                txn_date = datetime.strptime(txn_date_str, '%m/%d/%Y').date()
            except ValueError:
                return None
            
            # Extract transaction details
            parts = line.split()
            
            # Look for Buy/Sell indicator
            transaction_type = None
            for i, part in enumerate(parts):
                if part.upper() in ['BUY', 'SELL']:
                    transaction_type = part.upper()
                    # The date should be after the transaction type
                    if i + 1 < len(parts):
                        # Next part might be the date
                        if re.match(r'\d{2}/\d{2}/\d{4}', parts[i + 1]):
                            break
                    break
            
            # If no explicit Buy/Sell, check for other transaction types
            if not transaction_type:
                # Check for interest, dividend, etc.
                if 'Interest' in line:
                    transaction_type = 'INTEREST'
                elif 'Dividend' in line:
                    transaction_type = 'DIVIDEND'
                elif 'Deposit' in line:
                    transaction_type = 'DEPOSIT'
                elif 'Withdrawal' in line:
                    transaction_type = 'WITHDRAWAL'
                elif 'Fee' in line:
                    transaction_type = 'FEE'
                else:
                    return None  # Unknown transaction type
            
            # Extract symbol (usually before the account type)
            symbol = None
            for i, part in enumerate(parts):
                # Skip CUSIP lines
                if part.startswith('CUSIP:'):
                    continue
                # Symbols are typically all caps and 1-5 characters
                if re.match(r'^[A-Z]{1,5}$', part) and part not in ['INT', 'Margin', 'Buy', 'Sell', 'Cost']:
                    symbol = part
                    break
            
            # Extract quantity (numbers before date)
            quantity = None
            for part in parts:
                if re.match(r'^\d+\.?\d*$', part):
                    try:
                        qty = float(part)
                        # Quantities are typically reasonable (not years or amounts)
                        if 0 < qty < 1000000:
                            quantity = qty
                            break
                    except ValueError:
                        continue
            
            # Extract price (dollar amount with decimals, typically after quantity or date)
            price = None
            price_pattern = r'\$(\d+\.\d{4})'  # Robinhood prices have 4 decimal places
            price_match = re.search(price_pattern, line)
            if price_match:
                try:
                    price = float(price_match.group(1))
                except ValueError:
                    pass
            
            # Extract amount (total amount, typically at the end)
            amount_pattern = r'\$([\d,]+\.\d{2})'
            amount_matches = re.findall(amount_pattern, line)
            if amount_matches:
                try:
                    # Take the last amount as the total
                    amount_str = amount_matches[-1].replace(',', '')
                    amount = float(amount_str)
                except ValueError:
                    amount = None
            else:
                amount = None
            
            # For interest and dividends, the amount is the credit
            if transaction_type in ['INTEREST', 'DIVIDEND']:
                amount = amount if amount else 0.01  # Minimum amount if not found
                direction = 'inflow'
                description = f"{transaction_type.title()} Payment"
            elif transaction_type == 'BUY':
                direction = 'outflow'
                description = f"Buy {quantity or 1} {symbol or 'shares'}"
                amount = abs(amount) if amount else None
            elif transaction_type == 'SELL':
                direction = 'inflow'
                description = f"Sell {quantity or 1} {symbol or 'shares'}"
                amount = abs(amount) if amount else None
            elif transaction_type == 'FEE':
                direction = 'outflow'
                description = "Transaction Fee"
                amount = abs(amount) if amount else 0.01
            else:
                # Default based on amount sign
                direction = 'inflow' if amount and amount > 0 else 'outflow'
                description = f"{transaction_type.title()} Transaction"
                amount = abs(amount) if amount else None
            
            if amount is None:
                return None
            
            # Create normalized transaction
            transaction = {
                'account_id': self.account_id,
                'txn_date': txn_date,
                'txn_time': None,  # PDFs typically don't include time
                'counterparty_name': 'Brokerage One' if transaction_type in ['INTEREST', 'DIVIDEND', 'FEE'] else symbol or 'Unknown',
                'description_raw': line,
                'description_clean': description,
                'amount': amount,
                'direction': direction,
                'category_name': 'Investment Returns' if transaction_type in ['INTEREST', 'DIVIDEND'] else 'Investment Transactions',
                'subcategory': transaction_type.lower(),
                'is_recurring': False,
                'recurring_group_id': None,
                'is_transfer': False,
                'transfer_account_id': None,
                'reference_number': None,
                'source_file': self.source_file,
                'metadata': {
                    'original_line': line,
                    'line_number': line_index,
                    'transaction_type': transaction_type,
                    'symbol': symbol,
                    'quantity': quantity,
                    'price': price
                }
            }
            
            return transaction
            
        except Exception as e:
            logger.warning(f"Error parsing transaction line: {e}")
            return None


def test_brokerage_parser(file_path: str = None):
    """Test the brokerage PDF parser with sample data"""
    parser = RobinhoodPDFParser()
    
    # Example: Use provided file path or prompt user
    if not file_path:
        file_path = input("Enter path to brokerage PDF file to test (or press Enter to skip): ").strip()
        if not file_path:
            print("No file path provided. Skipping test.")
            return [], {}
    
    if Path(file_path).exists():
        transactions, metadata = parser.parse_file(file_path)
        
        print(f"📊 Brokerage PDF Parser Test Results:")
        print(f"   File: {metadata['file_name']}")
        print(f"   Status: {metadata['status']}")
        print(f"   Records Processed: {metadata['records_processed']}")
        if metadata.get('statement_period'):
            print(f"   Period: {metadata['statement_period']['start_date']} to {metadata['statement_period']['end_date']}")
        
        if metadata['status'] == 'error':
            print(f"   Error: {metadata['error_message']}")
            return [], metadata
        
        if transactions:
            print(f"\n📋 Sample Transactions:")
            for i, txn in enumerate(transactions[:10]):
                direction_symbol = "📈" if txn['direction'] == 'inflow' else "📉"
                print(f"   {i+1}. {direction_symbol} {txn['txn_date']} | {txn['counterparty_name']} | ${txn['amount']:.2f}")
                print(f"      Description: {txn['description_clean']}")
                if txn.get('metadata', {}).get('symbol'):
                    print(f"      Symbol: {txn['metadata']['symbol']}")
                print()
        
        return transactions, metadata
    else:
        print(f"❌ File not found: {file_path}")
        return [], {}


if __name__ == "__main__":
    test_robinhood_parser()
