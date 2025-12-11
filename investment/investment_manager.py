"""
Investment Management Module for Finance Control Node
Provides portfolio tracking and investment analysis capabilities
"""

import sys
from pathlib import Path

# Add the project root to Python path
sys.path.append(str(Path(__file__).parent.parent))

import logging
from decimal import Decimal
from typing import List, Dict, Any, Optional
from datetime import datetime, date
from db.connection import DatabaseManager

logger = logging.getLogger(__name__)


class InvestmentManager:
    """Manages investment positions and portfolio tracking"""
    
    def __init__(self, db_manager: DatabaseManager):
        """
        Initialize investment manager
        
        Args:
            db_manager: Database manager instance
        """
        self.db_manager = db_manager
    
    def add_position(self, account_id: str, symbol: str, security_name: str, 
                    quantity: float, cost_basis: float, current_price: float = None) -> bool:
        """
        Add a new investment position
        
        Args:
            account_id: Account ID
            symbol: Stock symbol
            security_name: Full company name
            quantity: Number of shares
            cost_basis: Total cost basis
            current_price: Current market price (optional)
            
        Returns:
            True if successful
        """
        try:
            avg_cost_per_share = cost_basis / quantity if quantity > 0 else 0
            
            # Calculate current value if price provided
            current_value = quantity * current_price if current_price else None
            unrealized_pnl = (current_value - cost_basis) if current_value else None
            unrealized_pnl_pct = (unrealized_pnl / cost_basis * 100) if unrealized_pnl and cost_basis > 0 else None
            
            query = """
                INSERT INTO investment_positions 
                (account_id, symbol, security_name, security_type, quantity, cost_basis, 
                 avg_cost_per_share, current_price, current_value, unrealized_pnl, 
                 unrealized_pnl_pct, first_purchase_date, last_transaction_date, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
            
            today = date.today()
            self.db_manager.execute_update(query, (
                account_id, symbol, security_name, 'stock', quantity, cost_basis,
                avg_cost_per_share, current_price, current_value, unrealized_pnl,
                unrealized_pnl_pct, today, today, True
            ))
            
            logger.info(f"Added position: {symbol} ({quantity} shares)")
            return True
            
        except Exception as e:
            logger.error(f"Failed to add position: {e}")
            return False
    
    def add_investment_transaction(self, account_id: str, symbol: str, txn_type: str,
                                 txn_date: date, quantity: float, price_per_share: float,
                                 fees: float = 0, position_id: int = None) -> bool:
        """
        Add an investment transaction
        
        Args:
            account_id: Account ID
            symbol: Stock symbol
            txn_type: Transaction type (buy, sell, dividend, etc.)
            txn_date: Transaction date
            quantity: Number of shares
            price_per_share: Price per share
            fees: Transaction fees
            position_id: Position ID (optional)
            
        Returns:
            True if successful
        """
        try:
            total_amount = quantity * price_per_share
            net_amount = total_amount - fees if txn_type == 'buy' else total_amount + fees
            
            query = """
                INSERT INTO investment_transactions
                (account_id, position_id, txn_date, txn_type, symbol, quantity,
                 price_per_share, total_amount, fees, net_amount, source_file)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
            
            self.db_manager.execute_update(query, (
                account_id, position_id, txn_date, txn_type, symbol, quantity,
                price_per_share, total_amount, fees, net_amount, 'manual_entry'
            ))
            
            logger.info(f"Added transaction: {txn_type} {quantity} shares of {symbol}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to add transaction: {e}")
            return False
    
    def update_market_price(self, symbol: str, current_price: float, 
                          day_change: float = None, day_change_pct: float = None) -> bool:
        """
        Update market data for a symbol
        
        Args:
            symbol: Stock symbol
            current_price: Current market price
            day_change: Daily price change
            day_change_pct: Daily percentage change
            
        Returns:
            True if successful
        """
        try:
            query = """
                UPDATE market_data 
                SET current_price = ?, day_change = ?, day_change_pct = ?, 
                    last_updated = CURRENT_TIMESTAMP
                WHERE symbol = ?
            """
            
            self.db_manager.execute_update(query, (current_price, day_change, day_change_pct, symbol))
            
            # Update all positions with this symbol
            self._update_position_values(symbol, current_price)
            
            logger.info(f"Updated market price for {symbol}: ${current_price}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to update market price: {e}")
            return False
    
    def _update_position_values(self, symbol: str, current_price: float):
        """Update position values when market price changes"""
        try:
            query = """
                UPDATE investment_positions 
                SET current_price = ?, 
                    current_value = quantity * ?,
                    unrealized_pnl = (quantity * ?) - cost_basis,
                    unrealized_pnl_pct = CASE 
                        WHEN cost_basis > 0 THEN ((quantity * ?) - cost_basis) / cost_basis * 100 
                        ELSE 0 
                    END,
                    last_updated = CURRENT_TIMESTAMP
                WHERE symbol = ? AND is_active = TRUE
            """
            
            self.db_manager.execute_update(query, (current_price, current_price, current_price, current_price, symbol))
            
        except Exception as e:
            logger.error(f"Failed to update position values: {e}")
    
    def get_portfolio_summary(self, account_id: str = None) -> Dict[str, Any]:
        """
        Get portfolio summary
        
        Args:
            account_id: Account ID (optional, if None returns all accounts)
            
        Returns:
            Portfolio summary dictionary
        """
        try:
            if account_id:
                where_clause = "WHERE p.account_id = ?"
                params = (account_id,)
            else:
                where_clause = ""
                params = ()
            
            query = f"""
                SELECT 
                    p.account_id,
                    a.account_name,
                    COUNT(p.position_id) as total_positions,
                    SUM(p.quantity) as total_shares,
                    SUM(p.cost_basis) as total_cost_basis,
                    SUM(p.current_value) as total_current_value,
                    SUM(p.unrealized_pnl) as total_unrealized_pnl,
                    SUM(p.realized_pnl) as total_realized_pnl,
                    SUM(p.total_return) as total_return
                FROM investment_positions p
                JOIN accounts a ON p.account_id = a.account_id
                {where_clause}
                AND p.is_active = TRUE
                GROUP BY p.account_id, a.account_name
            """
            
            results = self.db_manager.execute_query(query, params)
            
            portfolio_summary = {
                'accounts': results,
                'total_accounts': len(results),
                'grand_total_cost_basis': sum(r['total_cost_basis'] or 0 for r in results),
                'grand_total_current_value': sum(r['total_current_value'] or 0 for r in results),
                'grand_total_unrealized_pnl': sum(r['total_unrealized_pnl'] or 0 for r in results),
                'grand_total_realized_pnl': sum(r['total_realized_pnl'] or 0 for r in results),
                'grand_total_return': sum(r['total_return'] or 0 for r in results)
            }
            
            return portfolio_summary
            
        except Exception as e:
            logger.error(f"Failed to get portfolio summary: {e}")
            return {}
    
    def get_position_details(self, account_id: str = None) -> List[Dict[str, Any]]:
        """
        Get detailed position information
        
        Args:
            account_id: Account ID (optional)
            
        Returns:
            List of position details
        """
        try:
            if account_id:
                where_clause = "WHERE p.account_id = ?"
                params = (account_id,)
            else:
                where_clause = ""
                params = ()
            
            query = f"""
                SELECT 
                    p.*,
                    a.account_name,
                    m.current_price as market_price,
                    m.day_change_pct
                FROM investment_positions p
                JOIN accounts a ON p.account_id = a.account_id
                LEFT JOIN market_data m ON p.symbol = m.symbol
                {where_clause}
                AND p.is_active = TRUE
                ORDER BY p.current_value DESC
            """
            
            return self.db_manager.execute_query(query, params)
            
        except Exception as e:
            logger.error(f"Failed to get position details: {e}")
            return []


def test_investment_module():
    """Test the investment module with sample data"""
    from db.connection import DatabaseManager
    
    db_manager = DatabaseManager()
    investment_manager = InvestmentManager(db_manager)
    
    print("🧪 Testing Investment Module")
    print("=" * 50)
    
    # Test adding positions
    print("📈 Adding sample positions...")
    
    # Add some sample positions
    investment_manager.add_position(
        account_id="robinhood_investment",
        symbol="AAPL",
        security_name="Apple Inc.",
        quantity=10,
        cost_basis=1500.00,
        current_price=150.00
    )
    
    investment_manager.add_position(
        account_id="robinhood_investment", 
        symbol="MSFT",
        security_name="Microsoft Corporation",
        quantity=5,
        cost_basis=1200.00,
        current_price=240.00
    )
    
    # Update market prices
    print("📊 Updating market prices...")
    investment_manager.update_market_price("AAPL", 155.00, 5.00, 3.33)
    investment_manager.update_market_price("MSFT", 245.00, 5.00, 2.08)
    
    # Get portfolio summary
    print("📋 Portfolio Summary:")
    summary = investment_manager.get_portfolio_summary()
    
    if summary:
        print(f"   Total Accounts: {summary['total_accounts']}")
        print(f"   Total Cost Basis: ${summary['grand_total_cost_basis']:.2f}")
        print(f"   Total Current Value: ${summary['grand_total_current_value']:.2f}")
        print(f"   Total Unrealized P&L: ${summary['grand_total_unrealized_pnl']:.2f}")
        
        for account in summary['accounts']:
            print(f"\n   Account: {account['account_name']}")
            print(f"     Positions: {account['total_positions']}")
            print(f"     Cost Basis: ${account['total_cost_basis']:.2f}")
            print(f"     Current Value: ${account['total_current_value']:.2f}")
            print(f"     Unrealized P&L: ${account['total_unrealized_pnl']:.2f}")
    
    # Get position details
    print("\n📊 Position Details:")
    positions = investment_manager.get_position_details()
    
    for position in positions:
        print(f"   {position['symbol']}: {position['quantity']} shares @ ${position['avg_cost_per_share']:.2f}")
        print(f"     Current: ${position['current_price']:.2f} (${position['current_value']:.2f})")
        print(f"     P&L: ${position['unrealized_pnl']:.2f} ({position['unrealized_pnl_pct']:.2f}%)")


if __name__ == "__main__":
    test_investment_module()
