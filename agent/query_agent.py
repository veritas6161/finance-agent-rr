#!/usr/bin/env python3
"""
Finance Query Agent
Maps natural language questions to verified SQL queries and returns formatted results
"""

import sys
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent))

from db.connection import DatabaseManager


class QueryAgent:
    """Maps questions to SQL queries and executes them"""
    
    def __init__(self, db_path: str = "finance_control.db"):
        """Initialize the query agent"""
        self.db_manager = DatabaseManager(db_path)
        self.query_map = self._build_query_map()
    
    def _build_query_map(self) -> Dict[str, Dict[str, Any]]:
        """Build a map of question patterns to SQL queries"""
        return {
            # Income queries
            'income_last_month': {
                'patterns': [
                    r'what.*income.*last month',
                    r'how much.*earn.*last month',
                    r'total income.*last month',
                    r'income.*last month',
                ],
                'sql': """
                    SELECT 
                        SUM(amount) as total_income,
                        COUNT(*) as transaction_count,
                        GROUP_CONCAT(DISTINCT c.category_name) as income_sources
                    FROM transactions t
                    JOIN categories c ON t.category_id = c.category_id
                    WHERE t.direction = 'inflow'
                      AND t.txn_date >= date('now', '-1 month')
                      AND t.txn_date < date('now');
                """,
                'description': 'Total income last month'
            },
            'income_trends': {
                'patterns': [
                    r'income.*trend',
                    r'income.*change.*6 months',
                    r'income.*change.*last.*months',
                    r'income.*increasing',
                    r'income.*decreasing',
                    r'average.*monthly.*income',
                ],
                'sql': """
                    SELECT 
                        strftime('%Y-%m', txn_date) as month,
                        SUM(amount) as monthly_income,
                        LAG(SUM(amount)) OVER (ORDER BY strftime('%Y-%m', txn_date)) as prev_month,
                        ROUND(((SUM(amount) - LAG(SUM(amount)) OVER (ORDER BY strftime('%Y-%m', txn_date))) / 
                               LAG(SUM(amount)) OVER (ORDER BY strftime('%Y-%m', txn_date))) * 100, 1) as change_pct
                    FROM transactions t
                    WHERE t.direction = 'inflow'
                      AND t.txn_date >= date('now', '-6 months')
                    GROUP BY strftime('%Y-%m', txn_date)
                    ORDER BY month;
                """,
                'description': 'Income trends over last 6 months'
            },
            # Spending queries
            'spending_by_category': {
                'patterns': [
                    r'biggest.*expense',
                    r'biggest.*spending',
                    r'spending.*category',
                    r'expense.*category',
                    r'where.*money.*go',
                    r'spending.*most',
                    r'break.*down.*expense',
                ],
                'sql': """
                    SELECT 
                        c.category_name,
                        c.is_fixed_cost,
                        c.is_discretionary,
                        SUM(t.amount) as total_spent,
                        COUNT(*) as transaction_count,
                        ROUND((SUM(t.amount) / (SELECT SUM(amount) FROM transactions WHERE direction='outflow' AND txn_date >= date('now', '-1 month'))) * 100, 1) as percentage
                    FROM transactions t
                    JOIN categories c ON t.category_id = c.category_id
                    WHERE t.direction = 'outflow'
                      AND t.txn_date >= date('now', '-1 month')
                    GROUP BY c.category_id, c.category_name, c.is_fixed_cost, c.is_discretionary
                    ORDER BY total_spent DESC;
                """,
                'description': 'Spending by category'
            },
            'credit_card_spending': {
                'patterns': [
                    r'credit card.*spending',
                    r'spend.*credit card',
                    r'credit card.*use',
                    r'which.*credit card',
                ],
                'sql': """
                    SELECT 
                        a.account_name,
                        a.institution,
                        SUM(t.amount) as total_spent,
                        COUNT(*) as transaction_count,
                        AVG(t.amount) as avg_transaction
                    FROM transactions t
                    JOIN accounts a ON t.account_id = a.account_id
                    WHERE t.direction = 'outflow'
                      AND a.account_type = 'credit'
                      AND t.txn_date >= date('now', '-1 month')
                    GROUP BY a.account_id, a.account_name, a.institution
                    ORDER BY total_spent DESC;
                """,
                'description': 'Credit card spending'
            },
            'recurring_expenses': {
                'patterns': [
                    r'recurring.*expense',
                    r'subscription',
                    r'fixed.*monthly.*cost',
                    r'monthly.*bill',
                    r'recurring.*payment',
                ],
                'sql': """
                    SELECT 
                        c.category_name,
                        cp.counterparty_name,
                        AVG(t.amount) as avg_amount,
                        COUNT(*) as frequency,
                        MIN(t.txn_date) as first_seen,
                        MAX(t.txn_date) as last_seen,
                        ROUND(COUNT(*) / 6.0, 1) as times_per_month
                    FROM transactions t
                    JOIN categories c ON t.category_id = c.category_id
                    JOIN counterparties cp ON t.counterparty_id = cp.counterparty_id
                    WHERE t.direction = 'outflow'
                      AND (c.is_fixed_cost = TRUE OR cp.is_recurring = TRUE)
                      AND t.txn_date >= date('now', '-6 months')
                    GROUP BY c.category_id, cp.counterparty_id, c.category_name, cp.counterparty_name
                    HAVING COUNT(*) >= 3
                    ORDER BY avg_amount DESC;
                """,
                'description': 'Recurring expenses'
            },
            # Financial health queries
            'savings_rate': {
                'patterns': [
                    r'savings.*rate',
                    r'percentage.*income.*saving',
                    r'how much.*saving',
                    r'am.*saving',
                ],
                'sql': """
                    WITH monthly_totals AS (
                        SELECT 
                            SUM(CASE WHEN direction = 'inflow' THEN amount ELSE 0 END) as total_income,
                            SUM(CASE WHEN direction = 'outflow' THEN amount ELSE 0 END) as total_expenses
                        FROM transactions
                        WHERE txn_date >= date('now', '-1 month')
                    )
                    SELECT 
                        total_income,
                        total_expenses,
                        (total_income - total_expenses) as net_savings,
                        ROUND(((total_income - total_expenses) / total_income) * 100, 1) as savings_rate_pct
                    FROM monthly_totals;
                """,
                'description': 'Monthly savings rate'
            },
            'cash_flow': {
                'patterns': [
                    r'discretionary.*money',
                    r'cash flow',
                    r'money.*left.*after.*bill',
                    r'available.*spending.*money',
                    r'discretionary.*cash',
                ],
                'sql': """
                    WITH monthly_analysis AS (
                        SELECT 
                            SUM(CASE WHEN direction = 'inflow' THEN amount ELSE 0 END) as total_income,
                            SUM(CASE WHEN direction = 'outflow' AND c.is_fixed_cost = TRUE THEN amount ELSE 0 END) as fixed_expenses,
                            SUM(CASE WHEN direction = 'outflow' AND c.is_discretionary = TRUE THEN amount ELSE 0 END) as discretionary_spent
                        FROM transactions t
                        JOIN categories c ON t.category_id = c.category_id
                        WHERE t.txn_date >= date('now', '-1 month')
                    )
                    SELECT 
                        total_income,
                        fixed_expenses,
                        discretionary_spent,
                        (total_income - fixed_expenses) as available_for_discretionary,
                        (total_income - fixed_expenses - discretionary_spent) as remaining_discretionary
                    FROM monthly_analysis;
                """,
                'description': 'Discretionary cash flow'
            },
            # Forecasting queries
            'cash_flow_forecast': {
                'patterns': [
                    r'cash flow.*forecast',
                    r'cash flow.*next.*month',
                    r'cash flow.*6 months',
                    r'project.*cash flow',
                    r'future.*cash flow',
                ],
                'sql': """
                    WITH historical_patterns AS (
                        SELECT 
                            strftime('%Y-%m', txn_date) as month,
                            SUM(CASE WHEN direction = 'inflow' THEN amount ELSE 0 END) as monthly_income,
                            SUM(CASE WHEN direction = 'outflow' THEN amount ELSE 0 END) as monthly_expenses
                        FROM transactions
                        WHERE txn_date >= date('now', '-6 months')
                        GROUP BY strftime('%Y-%m', txn_date)
                    ),
                    projections AS (
                        SELECT 
                            AVG(monthly_income) as avg_monthly_income,
                            AVG(monthly_expenses) as avg_monthly_expenses,
                            (SELECT CASE WHEN COUNT(*) > 1 THEN SQRT(MAX(0, AVG(monthly_income*monthly_income) - AVG(monthly_income)*AVG(monthly_income))) ELSE 0 END FROM historical_patterns) as income_volatility,
                            (SELECT CASE WHEN COUNT(*) > 1 THEN SQRT(MAX(0, AVG(monthly_expenses*monthly_expenses) - AVG(monthly_expenses)*AVG(monthly_expenses))) ELSE 0 END FROM historical_patterns) as expense_volatility
                        FROM historical_patterns
                    )
                    SELECT 
                        avg_monthly_income,
                        avg_monthly_expenses,
                        (avg_monthly_income - avg_monthly_expenses) as projected_monthly_savings,
                        income_volatility,
                        expense_volatility,
                        ROUND(((avg_monthly_income - avg_monthly_expenses) / avg_monthly_income) * 100, 1) as projected_savings_rate
                    FROM projections;
                """,
                'description': 'Cash flow forecast'
            },
            'income_projection': {
                'patterns': [
                    r'projected.*income',
                    r'income.*projection',
                    r'annual.*income',
                    r'expected.*yearly.*income',
                    r'how much.*earn.*year',
                ],
                'sql': """
                    WITH monthly_income AS (
                        SELECT 
                            strftime('%Y-%m', txn_date) as month,
                            SUM(amount) as monthly_income
                        FROM transactions
                        WHERE direction = 'inflow'
                          AND txn_date >= date('now', '-12 months')
                        GROUP BY strftime('%Y-%m', txn_date)
                    ),
                    income_stats AS (
                        SELECT 
                            AVG(monthly_income) as avg_monthly,
                            MIN(monthly_income) as min_monthly,
                            MAX(monthly_income) as max_monthly,
                            (SELECT CASE WHEN COUNT(*) > 1 THEN SQRT(MAX(0, AVG(monthly_income*monthly_income) - AVG(monthly_income)*AVG(monthly_income))) ELSE 0 END FROM monthly_income) as volatility
                        FROM monthly_income
                    )
                    SELECT 
                        avg_monthly,
                        (avg_monthly * 12) as projected_annual,
                        min_monthly,
                        max_monthly,
                        volatility,
                        ROUND((volatility / avg_monthly) * 100, 1) as income_stability_pct
                    FROM income_stats;
                """,
                'description': 'Income projection'
            },
            'goal_timeline': {
                'patterns': [
                    r'goal.*timeline',
                    r'when.*reach.*goal',
                    r'goal.*completion',
                    r'projected.*completion',
                    r'goal.*progress',
                ],
                'sql': """
                    WITH goal_analysis AS (
                        SELECT 
                            commitment_name,
                            target_amount,
                            current_amount,
                            (target_amount - current_amount) as remaining_amount,
                            progress_pct,
                            target_date,
                            CASE 
                                WHEN target_date IS NOT NULL THEN 
                                    ROUND((julianday(target_date) - julianday('now')) / 30.44, 1)
                                ELSE NULL 
                            END as months_to_target
                        FROM financial_commitments
                        WHERE is_active = TRUE AND commitment_type = 'goal'
                    ),
                    savings_pattern AS (
                        SELECT 
                            AVG(CASE WHEN direction = 'inflow' THEN amount ELSE 0 END) - 
                            AVG(CASE WHEN direction = 'outflow' THEN amount ELSE 0 END) as avg_monthly_savings
                        FROM transactions
                        WHERE txn_date >= date('now', '-6 months')
                    )
                    SELECT 
                        g.commitment_name,
                        g.target_amount,
                        g.current_amount,
                        g.remaining_amount,
                        g.progress_pct,
                        g.months_to_target,
                        s.avg_monthly_savings,
                        CASE 
                            WHEN s.avg_monthly_savings > 0 THEN 
                                ROUND(g.remaining_amount / s.avg_monthly_savings, 1)
                            ELSE NULL 
                        END as projected_months_to_complete,
                        CASE 
                            WHEN s.avg_monthly_savings > 0 THEN 
                                date('now', '+' || ROUND(g.remaining_amount / s.avg_monthly_savings) || ' months')
                            ELSE NULL 
                        END as projected_completion_date
                    FROM goal_analysis g
                    CROSS JOIN savings_pattern s;
                """,
                'description': 'Goal achievement timeline'
            },
            # Counterparty lookup queries
            'counterparty_info': {
                'patterns': [
                    r'what\s+is\s+(\w+)',
                    r'who\s+is\s+(\w+)',
                    r'tell.*me.*about\s+(\w+)',
                    r'info.*about\s+(\w+)',
                    r'(\w+).*info',
                ],
                'sql': """
                    SELECT 
                        cp.counterparty_name,
                        COUNT(DISTINCT t.transaction_id) as transaction_count,
                        SUM(CASE WHEN t.direction = 'outflow' THEN t.amount ELSE 0 END) as total_spent,
                        SUM(CASE WHEN t.direction = 'inflow' THEN t.amount ELSE 0 END) as total_received,
                        AVG(CASE WHEN t.direction = 'outflow' THEN t.amount ELSE NULL END) as avg_amount,
                        MIN(t.txn_date) as first_seen,
                        MAX(t.txn_date) as last_seen,
                        GROUP_CONCAT(DISTINCT c.category_name) as categories,
                        cp.is_recurring,
                        cp.is_merchant
                    FROM counterparties cp
                    LEFT JOIN transactions t ON cp.counterparty_id = t.counterparty_id
                    LEFT JOIN categories c ON t.category_id = c.category_id
                    WHERE LOWER(cp.counterparty_name) LIKE ?
                    GROUP BY cp.counterparty_id, cp.counterparty_name, cp.is_recurring, cp.is_merchant
                    ORDER BY transaction_count DESC
                    LIMIT 5;
                """,
                'description': 'Counterparty information',
                'requires_param': True
            },
            # Transaction detail queries
            'transaction_details_by_category': {
                'patterns': [
                    r'where.*(?:did.*)?(?:i.*)?(?:buy|spend).*?(?:groceries|grocery|food|shopping)',
                    r'transactions.*(?:groceries|grocery|food|shopping)',
                    r'show.*transactions.*(?:groceries|grocery|food|shopping)',
                    r'list.*transactions.*(?:groceries|grocery|food|shopping)',
                ],
                'sql': """
                    SELECT 
                        t.txn_date,
                        t.description_clean,
                        cp.counterparty_name,
                        t.amount,
                        c.category_name,
                        a.account_name,
                        a.institution
                    FROM transactions t
                    JOIN categories c ON t.category_id = c.category_id
                    LEFT JOIN counterparties cp ON t.counterparty_id = cp.counterparty_id
                    JOIN accounts a ON t.account_id = a.account_id
                    WHERE LOWER(c.category_name) = LOWER(?)
                      AND t.direction = 'outflow'
                      AND t.txn_date >= date('now', '-3 months')
                    ORDER BY t.txn_date DESC, t.amount DESC
                    LIMIT 20;
                """,
                'description': 'Transaction details by category',
                'requires_param': True
            },
            'transaction_details_by_amount': {
                'patterns': [
                    r'where.*(\d+).*groceries',
                    r'groceries.*(\d+)',
                    r'(\d+).*groceries',
                ],
                'sql': """
                    SELECT 
                        t.txn_date,
                        t.description_clean,
                        cp.counterparty_name,
                        t.amount,
                        c.category_name,
                        a.account_name,
                        a.institution
                    FROM transactions t
                    JOIN categories c ON t.category_id = c.category_id
                    LEFT JOIN counterparties cp ON t.counterparty_id = cp.counterparty_id
                    JOIN accounts a ON t.account_id = a.account_id
                    WHERE LOWER(c.category_name) = LOWER(?)
                      AND t.amount >= ?
                      AND t.direction = 'outflow'
                    ORDER BY t.txn_date DESC, t.amount DESC
                    LIMIT 20;
                """,
                'description': 'Transaction details by amount',
                'requires_param': True
            },
        }
    
    def find_query(self, question: str) -> Optional[Tuple[str, Dict[str, Any], Optional[str]]]:
        """
        Find the best matching query for a question
        
        Args:
            question: Natural language question
            
        Returns:
            Tuple of (query_key, query_info, param) or None if no match
        """
        question_lower = question.lower().strip()
        
        # Check for amount-based queries FIRST (before pattern matching)
        # This ensures they take priority over generic category queries
        amount_match = re.search(r'(\d+)\s*(?:k|thousand)', question_lower)
        if amount_match and ('where' in question_lower or 'buy' in question_lower or 'spend' in question_lower):
            category_word = None
            if 'groceries' in question_lower or 'grocery' in question_lower:
                category_word = 'Groceries'
            elif 'shopping' in question_lower:
                category_word = 'Shopping'
            
            if category_word:
                amount = float(amount_match.group(1)) * 1000
                for query_key, query_info in self.query_map.items():
                    if query_key == 'transaction_details_by_amount':
                        return (query_key, query_info, (category_word, amount))
        
        # Score each query by pattern matches
        best_match = None
        best_score = 0
        param_match = None
        
        for query_key, query_info in self.query_map.items():
            score = 0
            pattern_param = None
            
            for pattern in query_info['patterns']:
                match = re.search(pattern, question_lower)
                if match:
                    score += 1
                    # Extract parameter if pattern has capture groups
                    if match.groups() and query_info.get('requires_param'):
                        pattern_param = match.group(1)
                        break  # Use first matching pattern's parameter
            
            if score > best_score:
                best_score = score
                best_match = (query_key, query_info)
                if pattern_param:
                    param_match = pattern_param
        
        # Special handling for simple questions like "What is mobile?" or "what is mobile"
        if not best_match or best_score == 0:
            # Try to extract a single word that might be a counterparty
            words = question_lower.split()
            # Handle both "what is X" (3 words) and "what is X?" (could be 2-3 words)
            if len(words) >= 2 and words[0] in ['what', 'who'] and words[1] == 'is':
                # Get the name - could be words[2] or could be in words[1] if it's "what is X?"
                if len(words) >= 3:
                    potential_name = words[2].strip('?.,!')
                else:
                    # Handle "what is X?" where X might be in words[1]
                    potential_name = words[1].strip('?.,!')
                    if potential_name == 'is':
                        potential_name = None
                
                if potential_name and len(potential_name) > 1:
                    # Check if it matches counterparty_info pattern
                    for query_key, query_info in self.query_map.items():
                        if query_key == 'counterparty_info':
                            return (query_key, query_info, potential_name)
        
        # Handle "Where did I buy X" patterns (without amount)
        # Check if we matched transaction_details_by_category but didn't extract a param
        if best_match and best_score > 0:
            query_key, query_info = best_match
            if query_key == 'transaction_details_by_category' and not param_match:
                # Extract category from the question
                category_word = None
                if 'groceries' in question_lower or 'grocery' in question_lower or 'food' in question_lower:
                    category_word = 'Groceries'
                elif 'shopping' in question_lower or 'stuff' in question_lower:
                    category_word = 'Shopping'
                
                if category_word:
                    return (query_key, query_info, category_word)
        
        # Handle "Where did I buy X" patterns (fallback - if no match yet)
        if not best_match or best_score == 0:
            # Check for "where did I buy" pattern - but exclude if it has an amount
            if not re.search(r'(\d+)\s*(?:k|thousand)', question_lower):
                if 'where' in question_lower and ('buy' in question_lower or 'spend' in question_lower):
                    # Extract category from the question
                    category_word = None
                    if 'groceries' in question_lower or 'grocery' in question_lower or 'food' in question_lower:
                        category_word = 'Groceries'
                    elif 'shopping' in question_lower or 'stuff' in question_lower:
                        category_word = 'Shopping'
                    
                    if category_word:
                        for query_key, query_info in self.query_map.items():
                            if query_key == 'transaction_details_by_category':
                                return (query_key, query_info, category_word)
        
        return (best_match[0], best_match[1], param_match) if best_match and best_score > 0 else None
    
    def ask(self, question: str) -> Dict[str, Any]:
        """
        Ask a question and get formatted results
        
        Args:
            question: Natural language question
            
        Returns:
            Dictionary with query results and metadata
        """
        # Find matching query
        match = self.find_query(question)
        
        if not match:
            return {
                'success': False,
                'error': 'No matching query found. Try asking about income, spending, savings, or goals.',
                'suggestions': [
                    'What was my total income last month?',
                    'What are my biggest expense categories?',
                    'What percentage of my income am I saving?',
                    'How much discretionary money do I have each month?',
                    'When will I reach my financial goals?'
                ]
            }
        
        query_key, query_info, param = match if len(match) == 3 else (match[0], match[1], None)
        
        try:
            # Execute query with parameters if needed
            sql = query_info['sql'].strip()
            if query_info.get('requires_param'):
                if not param:
                    return {
                        'success': False,
                        'error': f'Query requires a parameter but none was provided.',
                        'query_key': query_key,
                        'description': query_info['description']
                    }
                if isinstance(param, tuple):
                    # Multiple parameters
                    results = self.db_manager.execute_query(sql, param)
                else:
                    # Single parameter - wrap in LIKE pattern if needed
                    if 'LIKE' in sql.upper():
                        like_param = f'%{param}%'.lower()
                        results = self.db_manager.execute_query(sql, (like_param,))
                    else:
                        results = self.db_manager.execute_query(sql, (param,))
            else:
                results = self.db_manager.execute_query(sql)
            
            return {
                'success': True,
                'question': question,
                'query_key': query_key,
                'description': query_info['description'],
                'results': results,
                'row_count': len(results),
                'timestamp': datetime.now().isoformat()
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'query_key': query_key,
                'description': query_info['description']
            }


class ResponseFormatter:
    """Formats query results into human-readable responses"""
    
    @staticmethod
    def format(response: Dict[str, Any]) -> str:
        """
        Format a response into human-readable text
        
        Args:
            response: Response dictionary from QueryAgent
            
        Returns:
            Formatted string
        """
        if not response.get('success'):
            error_msg = f"❌ {response.get('error', 'Unknown error')}"
            if 'suggestions' in response:
                error_msg += "\n\n💡 Try asking:\n"
                for suggestion in response['suggestions']:
                    error_msg += f"   • {suggestion}\n"
            return error_msg
        
        query_key = response['query_key']
        results = response['results']
        
        if not results:
            return f"📊 {response['description']}\n\nNo data found."
        
        # Format based on query type
        if query_key == 'income_last_month':
            return ResponseFormatter._format_income_last_month(results)
        elif query_key == 'income_trends':
            return ResponseFormatter._format_income_trends(results)
        elif query_key == 'spending_by_category':
            return ResponseFormatter._format_spending_by_category(results)
        elif query_key == 'credit_card_spending':
            return ResponseFormatter._format_credit_card_spending(results)
        elif query_key == 'recurring_expenses':
            return ResponseFormatter._format_recurring_expenses(results)
        elif query_key == 'savings_rate':
            return ResponseFormatter._format_savings_rate(results)
        elif query_key == 'cash_flow':
            return ResponseFormatter._format_cash_flow(results)
        elif query_key == 'cash_flow_forecast':
            return ResponseFormatter._format_cash_flow_forecast(results)
        elif query_key == 'income_projection':
            return ResponseFormatter._format_income_projection(results)
        elif query_key == 'goal_timeline':
            return ResponseFormatter._format_goal_timeline(results)
        elif query_key == 'counterparty_info':
            return ResponseFormatter._format_counterparty_info(results)
        elif query_key == 'transaction_details_by_category':
            return ResponseFormatter._format_transaction_details(results)
        elif query_key == 'transaction_details_by_amount':
            return ResponseFormatter._format_transaction_details(results)
        else:
            # Generic formatting
            return ResponseFormatter._format_generic(results, response['description'])
    
    @staticmethod
    def _format_income_last_month(results: List[Dict]) -> str:
        """Format income last month results"""
        if not results:
            return "📊 Income Last Month\n\nNo income data found."
        
        r = results[0]
        income = r.get('total_income', 0) or 0
        count = r.get('transaction_count', 0)
        sources = r.get('income_sources', 'N/A')
        
        return f"""📊 Income Last Month

💰 Total Income: ${income:,.2f}
📝 Transactions: {count}
📌 Sources: {sources}"""
    
    @staticmethod
    def _format_income_trends(results: List[Dict]) -> str:
        """Format income trends results"""
        if not results:
            return "📊 Income Trends\n\nNo income trend data found."
        
        output = "📊 Income Trends (Last 6 Months)\n\n"
        for r in results:
            month = r.get('month', 'N/A')
            income = r.get('monthly_income', 0) or 0
            change = r.get('change_pct')
            
            change_str = ""
            if change is not None:
                if change > 0:
                    change_str = f" (+{change:.1f}%)"
                elif change < 0:
                    change_str = f" ({change:.1f}%)"
            
            output += f"  {month}: ${income:,.2f}{change_str}\n"
        
        return output
    
    @staticmethod
    def _format_spending_by_category(results: List[Dict]) -> str:
        """Format spending by category results"""
        if not results:
            return "📊 Spending by Category\n\nNo spending data found."
        
        output = "📊 Spending by Category (Last Month)\n\n"
        total = sum(r.get('total_spent', 0) or 0 for r in results)
        
        for r in results:
            category = r.get('category_name', 'Unknown')
            spent = r.get('total_spent', 0) or 0
            pct = r.get('percentage', 0) or 0
            is_fixed = r.get('is_fixed_cost', False)
            is_disc = r.get('is_discretionary', False)
            
            type_label = "Fixed" if is_fixed else "Discretionary" if is_disc else "Essential"
            
            output += f"  {category} ({type_label}): ${spent:,.2f} ({pct:.1f}%)\n"
        
        output += f"\n💵 Total Spent: ${total:,.2f}"
        return output
    
    @staticmethod
    def _format_credit_card_spending(results: List[Dict]) -> str:
        """Format credit card spending results"""
        if not results:
            return "📊 Credit Card Spending\n\nNo credit card spending found."
        
        output = "📊 Credit Card Spending (Last Month)\n\n"
        for r in results:
            account = r.get('account_name', 'Unknown')
            institution = r.get('institution', '')
            spent = r.get('total_spent', 0) or 0
            count = r.get('transaction_count', 0)
            avg = r.get('avg_transaction', 0) or 0
            
            output += f"  {account} ({institution}):\n"
            output += f"    Total: ${spent:,.2f}\n"
            output += f"    Transactions: {count}\n"
            output += f"    Average: ${avg:,.2f}\n\n"
        
        return output.rstrip()
    
    @staticmethod
    def _format_recurring_expenses(results: List[Dict]) -> str:
        """Format recurring expenses results"""
        if not results:
            return "📊 Recurring Expenses\n\nNo recurring expenses found."
        
        output = "📊 Recurring Expenses\n\n"
        for r in results:
            category = r.get('category_name', 'Unknown')
            counterparty = r.get('counterparty_name', 'Unknown')
            avg_amount = r.get('avg_amount', 0) or 0
            frequency = r.get('frequency', 0)
            times_per_month = r.get('times_per_month', 0) or 0
            
            output += f"  {counterparty} ({category}):\n"
            output += f"    Average: ${avg_amount:,.2f}\n"
            output += f"    Frequency: {frequency} times in 6 months (~{times_per_month:.1f}/month)\n\n"
        
        return output.rstrip()
    
    @staticmethod
    def _format_savings_rate(results: List[Dict]) -> str:
        """Format savings rate results"""
        if not results:
            return "📊 Savings Rate\n\nNo data found."
        
        r = results[0]
        income = r.get('total_income', 0) or 0
        expenses = r.get('total_expenses', 0) or 0
        savings = r.get('net_savings', 0) or 0
        rate = r.get('savings_rate_pct', 0) or 0
        
        return f"""📊 Monthly Savings Rate

💰 Income: ${income:,.2f}
💸 Expenses: ${expenses:,.2f}
💵 Net Savings: ${savings:,.2f}
📈 Savings Rate: {rate:.1f}%"""
    
    @staticmethod
    def _format_cash_flow(results: List[Dict]) -> str:
        """Format cash flow results"""
        if not results:
            return "📊 Cash Flow\n\nNo data found."
        
        r = results[0]
        income = r.get('total_income', 0) or 0
        fixed = r.get('fixed_expenses', 0) or 0
        discretionary_spent = r.get('discretionary_spent', 0) or 0
        available = r.get('available_for_discretionary', 0) or 0
        remaining = r.get('remaining_discretionary', 0) or 0
        
        return f"""📊 Monthly Cash Flow

💰 Total Income: ${income:,.2f}
🏠 Fixed Expenses: ${fixed:,.2f}
💵 Available for Discretionary: ${available:,.2f}
💸 Discretionary Spent: ${discretionary_spent:,.2f}
💵 Remaining Discretionary: ${remaining:,.2f}"""
    
    @staticmethod
    def _format_cash_flow_forecast(results: List[Dict]) -> str:
        """Format cash flow forecast results"""
        if not results:
            return "📊 Cash Flow Forecast\n\nNo data found."
        
        r = results[0]
        avg_income = r.get('avg_monthly_income', 0) or 0
        avg_expenses = r.get('avg_monthly_expenses', 0) or 0
        projected_savings = r.get('projected_monthly_savings', 0) or 0
        savings_rate = r.get('projected_savings_rate', 0) or 0
        
        return f"""📊 Cash Flow Forecast (Based on 6-Month Average)

💰 Projected Monthly Income: ${avg_income:,.2f}
💸 Projected Monthly Expenses: ${avg_expenses:,.2f}
💵 Projected Monthly Savings: ${projected_savings:,.2f}
📈 Projected Savings Rate: {savings_rate:.1f}%"""
    
    @staticmethod
    def _format_income_projection(results: List[Dict]) -> str:
        """Format income projection results"""
        if not results:
            return "📊 Income Projection\n\nNo data found."
        
        r = results[0]
        avg_monthly = r.get('avg_monthly', 0) or 0
        projected_annual = r.get('projected_annual', 0) or 0
        min_monthly = r.get('min_monthly', 0) or 0
        max_monthly = r.get('max_monthly', 0) or 0
        stability = r.get('income_stability_pct', 0) or 0
        
        return f"""📊 Income Projection (Based on 12-Month Average)

💰 Average Monthly: ${avg_monthly:,.2f}
📅 Projected Annual: ${projected_annual:,.2f}
📉 Minimum Monthly: ${min_monthly:,.2f}
📈 Maximum Monthly: ${max_monthly:,.2f}
📊 Income Stability: {stability:.1f}%"""
    
    @staticmethod
    def _format_goal_timeline(results: List[Dict]) -> str:
        """Format goal timeline results"""
        if not results:
            return "📊 Goal Timeline\n\nNo goals found."
        
        output = "📊 Goal Achievement Timeline\n\n"
        for r in results:
            goal = r.get('commitment_name', 'Unknown')
            current = r.get('current_amount', 0) or 0
            target = r.get('target_amount', 0) or 0
            progress = r.get('progress_pct', 0) or 0
            projected_months = r.get('projected_months_to_complete')
            projected_date = r.get('projected_completion_date')
            
            output += f"🎯 {goal}\n"
            output += f"   Progress: ${current:,.2f} / ${target:,.2f} ({progress:.1f}%)\n"
            if projected_months:
                output += f"   Projected Time: {projected_months:.1f} months\n"
            if projected_date:
                output += f"   Projected Date: {projected_date}\n"
            output += "\n"
        
        return output.rstrip()
    
    @staticmethod
    def _format_counterparty_info(results: List[Dict]) -> str:
        """Format counterparty information results"""
        if not results:
            return "📊 Counterparty Information\n\nNo counterparty found."
        
        output = "📊 Counterparty Information\n\n"
        for r in results:
            name = r.get('counterparty_name', 'Unknown')
            tx_count = r.get('transaction_count', 0) or 0
            total_spent = r.get('total_spent', 0) or 0
            total_received = r.get('total_received', 0) or 0
            avg_amount = r.get('avg_amount', 0) or 0
            first_seen = r.get('first_seen', 'N/A')
            last_seen = r.get('last_seen', 'N/A')
            categories = r.get('categories', 'N/A')
            is_recurring = r.get('is_recurring', False)
            is_merchant = r.get('is_merchant', False)
            
            output += f"🏢 {name}\n"
            output += f"   Transactions: {tx_count}\n"
            if total_spent > 0:
                output += f"   Total Spent: ${total_spent:,.2f}\n"
            if total_received > 0:
                output += f"   Total Received: ${total_received:,.2f}\n"
            if avg_amount > 0:
                output += f"   Average Amount: ${avg_amount:,.2f}\n"
            output += f"   First Seen: {first_seen}\n"
            output += f"   Last Seen: {last_seen}\n"
            output += f"   Categories: {categories}\n"
            if is_recurring:
                output += f"   ⚠️  Recurring\n"
            if is_merchant:
                output += f"   🏪 Merchant\n"
            output += "\n"
        
        return output.rstrip()
    
    @staticmethod
    def _format_transaction_details(results: List[Dict]) -> str:
        """Format transaction detail results"""
        if not results:
            return "📊 Transaction Details\n\nNo transactions found."
        
        output = "📊 Transaction Details\n\n"
        for r in results:
            date = r.get('txn_date', 'N/A')
            description = r.get('description_clean', r.get('description_raw', 'N/A'))
            counterparty = r.get('counterparty_name', 'N/A')
            amount = r.get('amount', 0) or 0
            category = r.get('category_name', 'N/A')
            account = r.get('account_name', 'N/A')
            institution = r.get('institution', '')
            
            output += f"📅 {date} - ${amount:,.2f}\n"
            output += f"   {description}\n"
            if counterparty != 'N/A':
                output += f"   🏢 {counterparty}\n"
            output += f"   📂 {category}\n"
            if institution:
                output += f"   🏦 {account} ({institution})\n"
            else:
                output += f"   🏦 {account}\n"
            output += "\n"
        
        return output.rstrip()
    
    @staticmethod
    def _format_generic(results: List[Dict], description: str) -> str:
        """Generic formatting for unknown query types"""
        output = f"📊 {description}\n\n"
        if results:
            # Show first result as JSON-like structure
            for key, value in results[0].items():
                output += f"  {key}: {value}\n"
        return output


def main():
    """Interactive CLI for asking questions"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Finance Query Agent - Ask questions about your finances")
    parser.add_argument('question', nargs='?', help='Question to ask')
    parser.add_argument('--db-path', default='finance_control.db', help='Path to database')
    parser.add_argument('--interactive', '-i', action='store_true', help='Interactive mode')
    
    args = parser.parse_args()
    
    agent = QueryAgent(db_path=args.db_path)
    formatter = ResponseFormatter()
    
    if args.interactive or not args.question:
        # Interactive mode
        print("💬 Finance Query Agent - Interactive Mode")
        print("Type 'exit' or 'quit' to leave\n")
        
        while True:
            try:
                question = input("❓ Ask: ").strip()
                if not question:
                    continue
                
                if question.lower() in ['exit', 'quit', 'q']:
                    print("👋 Goodbye!")
                    break
                
                response = agent.ask(question)
                formatted = formatter.format(response)
                print(f"\n{formatted}\n")
                
            except KeyboardInterrupt:
                print("\n👋 Goodbye!")
                break
            except EOFError:
                break
    else:
        # Single question mode
        response = agent.ask(args.question)
        formatted = formatter.format(response)
        print(formatted)


if __name__ == "__main__":
    main()

