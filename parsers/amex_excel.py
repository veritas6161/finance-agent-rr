"""
Amex Excel Parser for Finance Control Node
Parses Amex credit card Excel files and normalizes transaction data
"""

import logging
import pandas as pd
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

logger = logging.getLogger(__name__)


class AmexExcelParser:
    """Parser for Amex credit card Excel files"""
    
    def __init__(self):
        """Initialize Amex Excel parser"""
        self.account_id = "issuer_one_credit"  # Default account ID
        self.source_file = ""
        
    def parse_file(self, file_path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Parse Amex Excel file and return normalized transactions
        
        Args:
            file_path: Path to Amex Excel file
            
        Returns:
            Tuple of (transactions_list, metadata_dict)
        """
        try:
            self.source_file = Path(file_path).name
            logger.info(f"Parsing Amex Excel file: {self.source_file}")
            
            transactions = []
            metadata = {
                'file_name': self.source_file,
                'file_path': file_path,
                'parser_used': 'AmexExcelParser',
                'records_processed': 0,
                'status': 'success',
                'error_message': None
            }
            
            # Read Excel file
            df = self._read_excel_file(file_path)
            if df is None or df.empty:
                raise ValueError("Could not read Excel file or file is empty")
            
            # Parse transactions from DataFrame
            transactions = self._parse_transactions_from_dataframe(df)
            
            metadata['records_processed'] = len(transactions)
            logger.info(f"Successfully parsed {len(transactions)} transactions from {self.source_file}")
            
            return transactions, metadata
            
        except Exception as e:
            logger.error(f"Failed to parse Amex Excel file {file_path}: {e}")
            metadata = {
                'file_name': self.source_file,
                'file_path': file_path,
                'parser_used': 'AmexExcelParser',
                'records_processed': 0,
                'status': 'error',
                'error_message': str(e)
            }
            return [], metadata
    
    def _read_excel_file(self, file_path: str) -> Optional[pd.DataFrame]:
        """Read Excel file and extract transaction data"""
        try:
            # Read the Transaction Details sheet
            df = pd.read_excel(file_path, sheet_name='Transaction Details')
            
            # Based on debug output, the header row is at index 5
            # Look for the row that contains "Date" in the first column
            header_row_idx = None
            for idx, row in df.iterrows():
                if pd.notna(row.iloc[0]) and str(row.iloc[0]).strip() == 'Date':
                    header_row_idx = idx
                    break
            
            if header_row_idx is None:
                logger.error("Could not find transaction header row in Excel file")
                return None
            
            # Extract the header row and data rows
            header_row = df.iloc[header_row_idx]
            data_df = df.iloc[header_row_idx + 1:].copy()
            
            # Set proper column names based on the header row
            data_df.columns = [
                'date', 'description', 'card_member', 'account_number', 'amount',
                'extended_details', 'statement_description', 'address',
                'city_state', 'zip_code', 'country', 'reference', 'category'
            ]
            
            # Remove rows where description is NaN (empty rows)
            data_df = data_df.dropna(subset=['description'])
            
            # Reset index
            data_df = data_df.reset_index(drop=True)
            
            logger.info(f"Extracted {len(data_df)} transaction rows from Excel file")
            return data_df
            
        except Exception as e:
            logger.error(f"Failed to read Excel file: {e}")
            return None
    
    def _parse_transactions_from_dataframe(self, df: pd.DataFrame) -> List[Dict[str, Any]]:
        """Parse transactions from DataFrame"""
        transactions = []
        
        for idx, row in df.iterrows():
            try:
                transaction = self._parse_transaction_row(row, idx)
                if transaction:
                    transactions.append(transaction)
            except Exception as e:
                logger.warning(f"Error parsing transaction row {idx}: {e}")
                continue
        
        return transactions
    
    def _parse_transaction_row(self, row: pd.Series, row_index: int) -> Optional[Dict[str, Any]]:
        """Parse a single transaction row"""
        try:
            # Extract basic fields
            date_str = str(row['date']).strip() if pd.notna(row['date']) else ""
            description = str(row['description']).strip() if pd.notna(row['description']) else ""
            amount = row['amount']
            statement_description = str(row['statement_description']).strip() if pd.notna(row['statement_description']) else ""
            extended_details = str(row['extended_details']).strip() if pd.notna(row['extended_details']) else ""
            reference = str(row['reference']).strip() if pd.notna(row['reference']) else ""
            category = str(row['category']).strip() if pd.notna(row['category']) else ""
            
            # Validate required fields
            if not description or pd.isna(amount):
                return None
            
            # Parse date
            txn_date = self._parse_date(date_str)
            if not txn_date:
                logger.warning(f"Row {row_index}: Invalid date: {date_str}")
                return None
            
            # Parse amount
            try:
                amount = float(amount)
            except (ValueError, TypeError):
                logger.warning(f"Row {row_index}: Invalid amount: {amount}")
                return None
            
            # Determine direction - Amex amounts are typically negative for charges
            if amount < 0:
                direction = 'outflow'
                amount = abs(amount)  # Store as positive
            else:
                direction = 'inflow'  # Credits/payments
            
            # Clean description
            description_clean = self._clean_description(description)
            
            # Extract counterparty
            counterparty = self._extract_counterparty(description, statement_description)
            
            # Determine if it's recurring
            is_recurring = self._is_recurring_transaction(description, counterparty, category)
            
            # Determine if it's a transfer (unlikely for credit cards, but check)
            is_transfer = self._is_transfer(description)
            transfer_account_id = None
            if is_transfer:
                transfer_account_id = self._extract_transfer_account(description)
            
            # Create normalized transaction
            transaction = {
                'account_id': self.account_id,
                'txn_date': txn_date,
                'txn_time': None,  # Excel files typically don't include time
                'counterparty_name': counterparty,
                'description_raw': description,
                'description_clean': description_clean,
                'amount': amount,
                'direction': direction,
                'category_name': None,  # Will be determined later
                'subcategory': None,
                'is_recurring': is_recurring,
                'recurring_group_id': None,
                'is_transfer': is_transfer,
                'transfer_account_id': transfer_account_id,
                'reference_number': reference if reference else None,
                'source_file': self.source_file,
                'metadata': {
                    'statement_description': statement_description,
                    'extended_details': extended_details,
                    'amex_category': category,
                    'row_number': row_index
                }
            }
            
            return transaction
            
        except Exception as e:
            logger.error(f"Error parsing transaction row {row_index}: {e}")
            return None
    
    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Parse date string from Amex Excel format"""
        if not date_str:
            return None
        
        try:
            # Amex uses MM/DD/YYYY format
            return datetime.strptime(date_str, '%m/%d/%Y').date()
        except ValueError:
            try:
                # Try alternative format
                return datetime.strptime(date_str, '%m/%d/%y').date()
            except ValueError:
                return None
    
    def _extract_date_from_description(self, description: str, extended_details: str) -> Optional[datetime]:
        """Extract date from description or extended details"""
        # Look for date patterns in description
        date_patterns = [
            r'(\d{1,2}/\d{1,2}/\d{4})',  # MM/DD/YYYY
            r'(\d{1,2}/\d{1,2}/\d{2})',   # MM/DD/YY
            r'([A-Za-z]{3}\s+\d{1,2},\s+\d{4})',  # Sep 30, 2025
        ]
        
        text_to_search = f"{description} {extended_details}"
        
        for pattern in date_patterns:
            match = re.search(pattern, text_to_search)
            if match:
                date_str = match.group(1)
                try:
                    if '/' in date_str:
                        if len(date_str.split('/')[-1]) == 2:
                            # Convert YY to YYYY
                            year = int('20' + date_str.split('/')[-1])
                            month, day = date_str.split('/')[:2]
                            return datetime(year, int(month), int(day)).date()
                        else:
                            return datetime.strptime(date_str, '%m/%d/%Y').date()
                    else:
                        # Handle "Sep 30, 2025" format
                        return datetime.strptime(date_str, '%b %d, %Y').date()
                except ValueError:
                    continue
        
        return None
    
    def _clean_description(self, description: str) -> str:
        """Clean and normalize transaction description"""
        if not description:
            return ""
        
        # Remove common prefixes and suffixes
        cleaned = description.strip()
        
        # Remove extra whitespace
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        
        return cleaned
    
    def _extract_counterparty(self, description: str, statement_description: str) -> str:
        """Extract counterparty name from description"""
        if not description:
            return "Unknown"
        
        # Use statement description if available, otherwise use description
        source_text = statement_description if statement_description else description
        
        # Common Amex patterns
        patterns = [
            r'^([A-Z\s&]+?)\s+(?:AMZN\.COM|\.COM)',
            r'^([A-Z\s&]+?)\s+\d+',
            r'^([A-Z\s&]+?)\s+[A-Z]{2,}',
            r'^([A-Z\s&]+?)\s+',
        ]
        
        for pattern in patterns:
            match = re.match(pattern, source_text)
            if match:
                counterparty = match.group(1).strip()
                if len(counterparty) > 2:
                    return counterparty
        
        # Fallback: take first part before common separators
        fallback_patterns = [
            r'^([^,]+)',
            r'^([^#]+)',
            r'^([^:]+)',
        ]
        
        for pattern in fallback_patterns:
            match = re.match(pattern, source_text)
            if match:
                counterparty = match.group(1).strip()
                if len(counterparty) > 2:
                    return counterparty
        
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
    
    def _is_recurring_transaction(self, description: str, counterparty: str, category: str) -> bool:
        """Determine if transaction is likely recurring"""
        recurring_keywords = [
            'subscription', 'monthly', 'premium', 'insurance',
            'loan', 'mortgage', 'rent', 'utilities', 'phone', 'internet'
        ]
        
        description_lower = description.lower()
        counterparty_lower = counterparty.lower()
        category_lower = category.lower()
        
        # Check for recurring keywords
        for keyword in recurring_keywords:
            if keyword in description_lower or keyword in counterparty_lower or keyword in category_lower:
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


def test_excel_parser(file_path: str = None):
    """Test the Excel parser with sample data"""
    parser = AmexExcelParser()
    
    # Example: Use provided file path or prompt user
    if not file_path:
        file_path = input("Enter path to Excel file to test (or press Enter to skip): ").strip()
        if not file_path:
            print("No file path provided. Skipping test.")
            return [], {}
    
    if Path(file_path).exists():
        transactions, metadata = parser.parse_file(file_path)
        
        print(f"📊 Excel Parser Test Results:")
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
    test_amex_parser()
