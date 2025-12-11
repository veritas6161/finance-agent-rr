"""
SoFi PDF Parser for Finance Control Node
Parses SoFi bank PDF statements and normalizes transaction data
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


class SoFiPDFParser:
    """Parser for SoFi bank PDF statements"""
    
    def __init__(self):
        """Initialize SoFi PDF parser"""
        self.account_id = "bank_two_checking"  # Default account ID
        self.source_file = ""
        
    def parse_file(self, file_path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Parse SoFi PDF file and return normalized transactions
        
        Args:
            file_path: Path to SoFi PDF file
            
        Returns:
            Tuple of (transactions_list, metadata_dict)
        """
        try:
            self.source_file = Path(file_path).name
            logger.info(f"Parsing SoFi PDF file: {self.source_file}")
            
            transactions = []
            metadata = {
                'file_name': self.source_file,
                'file_path': file_path,
                'parser_used': 'SoFiPDFParser',
                'records_processed': 0,
                'status': 'success',
                'error_message': None
            }
            
            # Extract text from PDF
            pdf_text = self._extract_pdf_text(file_path)
            if not pdf_text:
                raise ValueError("Could not extract text from PDF")
            
            # Parse transactions from text
            transactions = self._parse_transactions_from_text(pdf_text)
            
            metadata['records_processed'] = len(transactions)
            logger.info(f"Successfully parsed {len(transactions)} transactions from {self.source_file}")
            
            return transactions, metadata
            
        except Exception as e:
            logger.error(f"Failed to parse SoFi PDF file {file_path}: {e}")
            metadata = {
                'file_name': self.source_file,
                'file_path': file_path,
                'parser_used': 'SoFiPDFParser',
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
    
    def _parse_transactions_from_text(self, text: str) -> List[Dict[str, Any]]:
        """Parse transactions from extracted PDF text"""
        transactions = []
        
        # Split text into lines for processing
        lines = text.split('\n')
        
        # Look for transaction patterns
        for i, line in enumerate(lines):
            # Look for transaction lines
            transaction = self._parse_transaction_line(line, lines, i)
            if transaction:
                transactions.append(transaction)
        
        return transactions
    
    def _parse_transaction_line(self, line: str, all_lines: List[str], line_index: int) -> Optional[Dict[str, Any]]:
        """Parse a single transaction line"""
        try:
            # Clean the line
            line = line.strip()
            if not line:
                return None
            
            # SoFi format: "Sep 30, 2025Interest Earned Interest earnedTransaction ID: 1294-1$1.45$9,361.19"
            # Use a simpler approach - find date, then find amount after Transaction ID
            
            # Look for date pattern first
            date_match = re.search(r'([A-Za-z]{3}\s+\d{1,2},\s+\d{4})', line)
            if not date_match:
                return None
            
            date_str = date_match.group(1)
            
            # Parse date
            try:
                txn_date = datetime.strptime(date_str, '%b %d, %Y').date()
            except ValueError:
                return None
            
            # Find Transaction ID pattern
            txn_id_match = re.search(r'Transaction ID: ([^-]+-\d+)', line)
            if not txn_id_match:
                return None
            
            transaction_id = txn_id_match.group(1)
            
            # Find amount after Transaction ID - look for $X.XX pattern
            txn_id_end = txn_id_match.end()
            remaining_line = line[txn_id_end:]
            
            # Look for amount pattern: $X.XX or -$X.XX
            amount_match = re.search(r'(\$?(-?\d{1,3}(?:,\d{3})*(?:\.\d{2})?))', remaining_line)
            if not amount_match:
                return None
            
            amount_str = amount_match.group(1)
            
            # Parse amount
            amount_str_clean = amount_str.replace('$', '').replace(',', '')
            is_negative = amount_str_clean.startswith('-')
            if is_negative:
                amount_str_clean = amount_str_clean[1:]
            
            try:
                amount = Decimal(amount_str_clean)
                if is_negative:
                    amount = -amount
            except (ValueError, TypeError):
                return None
            
            # Extract description (between date and Transaction ID)
            date_end = date_match.end()
            txn_id_start = txn_id_match.start()
            description_part = line[date_end:txn_id_start].strip()
            
            # Determine direction
            description_lower = description_part.lower()
            if amount < 0:
                direction = 'outflow'
                amount = abs(amount)
            elif any(keyword in description_lower for keyword in ['deposit', 'interest earned', 'direct deposit']):
                direction = 'inflow'
            elif any(keyword in description_lower for keyword in ['payment', 'withdrawal', 'direct payment']):
                direction = 'outflow'
            else:
                direction = 'inflow' if amount > 0 else 'outflow'
            
            # Clean description
            description_clean = self._clean_description(description_part)
            
            # Extract counterparty
            counterparty = self._extract_counterparty(description_part)
            
            # Determine if it's a transfer
            is_transfer = self._is_transfer(description_part)
            transfer_account_id = None
            if is_transfer:
                transfer_account_id = self._extract_transfer_account(description_part)
            
            # Determine if it's recurring
            is_recurring = self._is_recurring_transaction(description_part, counterparty)
            
            # Create normalized transaction
            transaction = {
                'account_id': self.account_id,
                'txn_date': txn_date,
                'txn_time': None,  # PDFs typically don't include time
                'counterparty_name': counterparty,
                'description_raw': description_part,
                'description_clean': description_clean,
                'amount': float(amount),
                'direction': direction,
                'category_name': None,  # Will be determined later
                'subcategory': None,
                'is_recurring': is_recurring,
                'recurring_group_id': None,
                'is_transfer': is_transfer,
                'transfer_account_id': transfer_account_id,
                'reference_number': transaction_id,
                'source_file': self.source_file,
                'metadata': {
                    'original_line': line,
                    'line_number': line_index,
                    'transaction_id': transaction_id
                }
            }
            
            return transaction
            
        except Exception as e:
            logger.warning(f"Error parsing transaction line: {e}")
            return None
    
    def _clean_description(self, description: str) -> str:
        """Clean and normalize transaction description"""
        if not description:
            return ""
        
        # Remove common prefixes and suffixes
        cleaned = description.strip()
        
        # Remove extra whitespace
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        
        # Remove common PDF artifacts
        cleaned = re.sub(r'[^\w\s\-\.\/]', '', cleaned)
        
        return cleaned
    
    def _extract_counterparty(self, description: str) -> str:
        """Extract counterparty name from description"""
        if not description:
            return "Unknown"
        
        # SoFi descriptions often start with transaction type, then counterparty
            # Examples: "Direct Deposit EMPLOYER EDIPAYMENT", "Direct Payment ISSUER EPAYMENT"
        
        # Remove transaction type prefixes
        prefixes_to_remove = [
            'Direct Deposit',
            'Direct Payment', 
            'Interest Earned',
            'Withdrawal',
            'Deposit From Savings',
            'Deposit From Checking'
        ]
        
        cleaned_desc = description
        for prefix in prefixes_to_remove:
            if cleaned_desc.startswith(prefix):
                cleaned_desc = cleaned_desc[len(prefix):].strip()
                break
        
        # Extract counterparty (first meaningful part)
        words = cleaned_desc.split()
        if words:
            # Take first 1-3 words as counterparty
            if len(words) >= 3:
                counterparty = ' '.join(words[:2])  # First 2 words
            else:
                counterparty = words[0]
            
            # Clean up common suffixes
            suffixes_to_remove = ['EDIPAYMENT', 'ACHP', 'PMT', 'PAYMENT', 'ONLINE', 'AUTOPAY']
            for suffix in suffixes_to_remove:
                if counterparty.endswith(suffix):
                    counterparty = counterparty[:-len(suffix)].strip()
            
            return counterparty if counterparty else "Unknown"
        
        return "Unknown"
    
    def _is_transfer(self, description: str) -> bool:
        """Determine if transaction is an internal transfer"""
        transfer_keywords = ['transfer', 'internal transfer', 'account transfer']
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
                    return f"{match.group(2)}_savings"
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
            'discover', 'american express', 'progressive', 'sofi'
        ]
        
        for merchant in recurring_merchants:
            if merchant in counterparty_lower:
                return True
        
        return False


def test_pdf_parser(file_path: str = None):
    """Test the PDF parser with sample data"""
    parser = SoFiPDFParser()
    
    # Example: Use provided file path or prompt user
    if not file_path:
        file_path = input("Enter path to PDF file to test (or press Enter to skip): ").strip()
        if not file_path:
            print("No file path provided. Skipping test.")
            return [], {}
    
    if Path(file_path).exists():
        transactions, metadata = parser.parse_file(file_path)
        
        print(f"📊 PDF Parser Test Results:")
        print(f"   File: {metadata['file_name']}")
        print(f"   Status: {metadata['status']}")
        print(f"   Records Processed: {metadata['records_processed']}")
        
        if metadata['status'] == 'error':
            print(f"   Error: {metadata['error_message']}")
            return [], metadata
        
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
    test_sofi_parser()