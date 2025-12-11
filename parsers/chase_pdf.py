"""
Chase Freedom Credit Card PDF Parser for Finance Control Node
Parses Chase Freedom credit card PDF statements and normalizes transaction data
"""

import logging
import re
from datetime import datetime, date
from decimal import Decimal
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

import PyPDF2

# Reuse Chase CSV helper logic for description, counterparty, transfers, recurring, etc.
from chase_csv import ChaseCSVParser

logger = logging.getLogger(__name__)


class ChasePDFParser:
    """Parser for Chase Freedom credit card PDF statements"""

    def __init__(self):
        """Initialize Chase PDF parser"""
        # Treat this as a dedicated credit card account
        self.account_id = "trade_card_one"
        self.source_file = ""

        # Helper instance to reuse cleaning / extraction logic
        self._csv_helper = ChaseCSVParser()

    def parse_file(self, file_path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Parse Chase Freedom PDF file and return normalized transactions

        Args:
            file_path: Path to Chase Freedom PDF file

        Returns:
            Tuple of (transactions_list, metadata_dict)
        """
        try:
            self.source_file = Path(file_path).name
            logger.info(f"Parsing Chase Freedom PDF file: {self.source_file}")

            metadata: Dict[str, Any] = {
                "file_name": self.source_file,
                "file_path": file_path,
                "parser_used": "ChasePDFParser",
                "records_processed": 0,
                "status": "success",
                "error_message": None,
            }

            pdf_text = self._extract_pdf_text(file_path)
            if not pdf_text:
                raise ValueError("Could not extract text from PDF")

            # Infer statement year from header (e.g. Statement Date: 08/13/25)
            statement_year = self._extract_statement_year(pdf_text)

            transactions = self._parse_transactions_from_text(pdf_text, statement_year)
            metadata["records_processed"] = len(transactions)

            logger.info(
                f"Successfully parsed {len(transactions)} transactions from {self.source_file}"
            )
            return transactions, metadata

        except Exception as e:
            logger.error(f"Failed to parse Chase Freedom PDF file {file_path}: {e}")
            metadata = {
                "file_name": self.source_file,
                "file_path": file_path,
                "parser_used": "ChasePDFParser",
                "records_processed": 0,
                "status": "error",
                "error_message": str(e),
            }
            return [], metadata

    def _extract_pdf_text(self, file_path: str) -> str:
        """Extract text from PDF file, tolerating minor parse errors"""
        try:
            text_chunks: List[str] = []
            with open(file_path, "rb") as file:
                reader = PyPDF2.PdfReader(file, strict=False)
                for page_num, page in enumerate(reader.pages):
                    try:
                        page_text = page.extract_text() or ""
                    except PyPDF2.errors.PdfReadError as e:
                        logger.warning(
                            f"PdfReadError extracting text from page {page_num + 1}: {e}"
                        )
                        page_text = ""
                    text_chunks.append(page_text)
            return "\n".join(text_chunks)
        except Exception as e:
            logger.error(f"Failed to extract text from Chase PDF: {e}")
            return ""

    def _extract_statement_year(self, text: str) -> Optional[int]:
        """
        Extract statement year from header text.

        Examples in sample PDF text:
        - 'Opening/Closing Date 07/14/25 - 08/13/25'
        - 'Statement Date: 08/13/25'
        """
        # Prefer explicit "Statement Date"
        match = re.search(r"Statement Date:\s*(\d{2})/(\d{2})/(\d{2})", text)
        if not match:
            match = re.search(
                r"Opening/Closing Date\s*\d{2}/\d{2}/(\d{2})\s*-\s*\d{2}/\d{2}/(\d{2})",
                text,
            )

        if match:
            # Use the last two-digit year and convert to 2000-based
            year_2 = match.groups()[-1]
            try:
                year_full = 2000 + int(year_2)
                return year_full
            except ValueError:
                return None

        return None

    def _parse_transactions_from_text(
        self, text: str, statement_year: Optional[int]
    ) -> List[Dict[str, Any]]:
        """Parse transactions from extracted PDF text"""
        transactions: List[Dict[str, Any]] = []

        # Narrow down around ACCOUNT ACTIVITY section if present
        # This reduces the chance of false positives.
        activity_idx = text.find("ACCOUNT ACTIVITY")
        if activity_idx != -1:
            # Use a generous window after the header
            text_segment = text[activity_idx:]
        else:
            text_segment = text

        lines = text_segment.split("\n")

        for i, line in enumerate(lines):
            txn = self._parse_transaction_line(
                line=line, line_index=i, statement_year=statement_year
            )
            if txn:
                transactions.append(txn)

        return transactions

    def _parse_transaction_line(
        self, line: str, line_index: int, statement_year: Optional[int]
    ) -> Optional[Dict[str, Any]]:
        """
        Parse a single transaction line.

        Examples (from sample PDF text):
        - '08/01     Payment Thank You-Mobile -743.81'
        - '07/13     COSTCO WHSE #0106 SEATTLE WA 63.15'
        """
        try:
            raw_line = line.strip()
            if not raw_line:
                return None

            # Match MM/DD at start and numeric amount at end
            match = re.match(
                r"^(?P<date>\d{2}/\d{2})\s+"
                r"(?P<desc>.+?)\s+"
                r"(?P<amount>-?\$?\d{1,3}(?:,\d{3})*(?:\.\d{2})?)\s*$",
                raw_line,
            )
            if not match:
                return None

            date_str_mmdd = match.group("date")
            desc = match.group("desc").strip()
            amount_str = match.group("amount").replace("$", "").replace(",", "")

            # Infer full date using statement year if available
            txn_date: date
            if statement_year:
                month, day = map(int, date_str_mmdd.split("/"))
                txn_date = date(statement_year, month, day)
            else:
                # Fallback: try current year; this is unlikely in your workflow but safe
                current_year = datetime.utcnow().year
                txn_date = datetime.strptime(
                    f"{date_str_mmdd}/{current_year}", "%m/%d/%Y"
                ).date()

            # Parse amount
            try:
                amount_dec = Decimal(amount_str)
            except (ValueError, TypeError):
                logger.warning(
                    f"Invalid amount format in Chase PDF line {line_index}: {amount_str}"
                )
                return None

            # Direction: Chase statements show payments as negative numbers
            if amount_dec < 0:
                direction = "inflow"  # payments / credits
                amount_dec = abs(amount_dec)
            else:
                direction = "outflow"  # purchases

            # Use Chase CSV helper methods to keep behavior consistent
            description_raw = desc
            description_clean = self._csv_helper._clean_description(desc)
            counterparty = self._csv_helper._extract_counterparty(desc)
            is_transfer = self._csv_helper._is_transfer("", desc)
            transfer_account_id = (
                self._csv_helper._extract_transfer_account(desc) if is_transfer else None
            )
            is_recurring = self._csv_helper._is_recurring_transaction(
                desc, counterparty
            )

            transaction: Dict[str, Any] = {
                "account_id": self.account_id,
                "txn_date": txn_date,
                "txn_time": None,
                "counterparty_name": counterparty,
                "description_raw": description_raw,
                "description_clean": description_clean,
                "amount": float(amount_dec),
                "direction": direction,
                "category_name": None,
                "subcategory": None,
                "is_recurring": is_recurring,
                "recurring_group_id": None,
                "is_transfer": is_transfer,
                "transfer_account_id": transfer_account_id,
                "reference_number": None,
                "source_file": self.source_file,
                "metadata": {
                    "original_line": raw_line,
                    "line_number": line_index,
                },
            }

            return transaction

        except Exception as e:
            logger.warning(f"Error parsing Chase PDF transaction line: {e}")
            return None


def test_trade_card_pdf_parser(file_path: str = None):
    """Test the trade card PDF parser with sample data"""
    parser = ChasePDFParser()
    
    # Example: Use provided file path or prompt user
    if not file_path:
        file_path = input("Enter path to trade card PDF file to test (or press Enter to skip): ").strip()
        if not file_path:
            print("No file path provided. Skipping test.")
            return [], {}
    
    path = Path(file_path)
    if not path.exists():
        print(f"❌ File not found: {file_path}")
        return [], {}

    transactions, metadata = parser.parse_file(file_path)

    print("📊 Trade Card PDF Parser Test Results:")
    print(f"   File: {metadata['file_name']}")
    print(f"   Status: {metadata['status']}")
    print(f"   Records Processed: {metadata['records_processed']}")

    if metadata["status"] == "error":
        print(f"   Error: {metadata['error_message']}")
        return transactions, metadata

    if transactions:
        print("\n📋 Sample Transactions:")
        for i, txn in enumerate(transactions[:10]):
            symbol = "📈" if txn["direction"] == "inflow" else "📉"
            print(
                f"   {i+1}. {symbol} {txn['txn_date']} | "
                f"{txn['counterparty_name']} | ${txn['amount']:.2f}"
            )
            print(f"      Description: {txn['description_clean']}")
            if txn["is_recurring"]:
                print("      🔄 Recurring transaction")
            if txn["is_transfer"]:
                print(f"      🔄 Transfer to: {txn['transfer_account_id']}")
            print()

    return transactions, metadata


if __name__ == "__main__":
    test_trade_card_pdf_parser()


