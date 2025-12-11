"""
Database connection management for Finance Control Node
Handles SQLite database initialization, connections, and basic operations
"""

import sqlite3
import os
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List
from contextlib import contextmanager
import json

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages database connections and operations for the Finance Control Node"""
    
    def __init__(self, db_path: str = "finance_control.db"):
        """
        Initialize database manager
        
        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = Path(db_path)
        self.schema_path = Path(__file__).parent / "schema.sql"
        
    def initialize_database(self, force_recreate: bool = False) -> bool:
        """
        Initialize the database with schema
        
        Args:
            force_recreate: If True, drop existing database and recreate
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Remove existing database if force recreate
            if force_recreate and self.db_path.exists():
                self.db_path.unlink()
                logger.info(f"Removed existing database: {self.db_path}")
            
            # Create database directory if it doesn't exist
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Read and execute schema
            if not self.schema_path.exists():
                logger.error(f"Schema file not found: {self.schema_path}")
                return False
                
            with open(self.schema_path, 'r') as f:
                schema_sql = f.read()
            
            # Execute schema
            with self.get_connection() as conn:
                conn.executescript(schema_sql)
                conn.commit()
                
            logger.info(f"Database initialized successfully: {self.db_path}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            return False
    
    @contextmanager
    def get_connection(self):
        """
        Context manager for database connections
        
        Yields:
            sqlite3.Connection: Database connection
        """
        conn = None
        try:
            conn = sqlite3.connect(str(self.db_path))
            conn.row_factory = sqlite3.Row  # Enable dict-like access
            conn.execute("PRAGMA foreign_keys = ON")  # Enable foreign key constraints
            yield conn
        except Exception as e:
            if conn:
                conn.rollback()
            logger.error(f"Database connection error: {e}")
            raise
        finally:
            if conn:
                conn.close()
    
    def execute_query(self, query: str, params: tuple = ()) -> List[Dict[str, Any]]:
        """
        Execute a SELECT query and return results
        
        Args:
            query: SQL query string
            params: Query parameters
            
        Returns:
            List of dictionaries representing rows
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(query, params)
                return [dict(row) for row in cursor.fetchall()]
        except Exception as e:
            logger.error(f"Query execution error: {e}")
            raise
    
    def execute_update(self, query: str, params: tuple = ()) -> int:
        """
        Execute an INSERT/UPDATE/DELETE query
        
        Args:
            query: SQL query string
            params: Query parameters
            
        Returns:
            Number of affected rows
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(query, params)
                conn.commit()
                return cursor.rowcount
        except Exception as e:
            logger.error(f"Update execution error: {e}")
            raise
    
    def execute_many(self, query: str, params_list: List[tuple]) -> int:
        """
        Execute a query multiple times with different parameters
        
        Args:
            query: SQL query string
            params_list: List of parameter tuples
            
        Returns:
            Total number of affected rows
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.executemany(query, params_list)
                conn.commit()
                return cursor.rowcount
        except Exception as e:
            logger.error(f"Batch execution error: {e}")
            raise
    
    def get_table_info(self, table_name: str) -> List[Dict[str, Any]]:
        """
        Get table schema information
        
        Args:
            table_name: Name of the table
            
        Returns:
            List of column information dictionaries
        """
        query = f"PRAGMA table_info({table_name})"
        return self.execute_query(query)
    
    def get_database_stats(self) -> Dict[str, Any]:
        """
        Get basic database statistics
        
        Returns:
            Dictionary with database statistics
        """
        stats = {
            'database_path': str(self.db_path),
            'database_size_mb': 0,
            'table_counts': {},
            'total_records': 0
        }
        
        try:
            # Get database size
            if self.db_path.exists():
                stats['database_size_mb'] = round(self.db_path.stat().st_size / (1024 * 1024), 2)
            
            # Get table counts
            tables = ['accounts', 'balance_snapshot', 'transactions', 'categories', 
                     'counterparties', 'financial_commitments', 'allocations', 
                     'ingestion_log', 'schema_migrations']
            
            for table in tables:
                try:
                    result = self.execute_query(f"SELECT COUNT(*) as count FROM {table}")
                    count = result[0]['count'] if result else 0
                    stats['table_counts'][table] = count
                    stats['total_records'] += count
                except Exception:
                    stats['table_counts'][table] = 0
            
        except Exception as e:
            logger.error(f"Error getting database stats: {e}")
        
        return stats
    
    def backup_database(self, backup_path: Optional[str] = None) -> bool:
        """
        Create a backup of the database
        
        Args:
            backup_path: Path for backup file (optional)
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if not backup_path:
                backup_path = f"{self.db_path.stem}_backup_{int(time.time())}.db"
            
            backup_path = Path(backup_path)
            
            with self.get_connection() as conn:
                backup_conn = sqlite3.connect(str(backup_path))
                conn.backup(backup_conn)
                backup_conn.close()
            
            logger.info(f"Database backed up to: {backup_path}")
            return True
            
        except Exception as e:
            logger.error(f"Backup failed: {e}")
            return False
    
    def validate_schema(self) -> bool:
        """
        Validate that the database schema is correct
        
        Returns:
            True if schema is valid, False otherwise
        """
        try:
            required_tables = [
                'accounts', 'balance_snapshot', 'transactions', 'categories',
                'counterparties', 'financial_commitments', 'allocations',
                'ingestion_log', 'schema_migrations'
            ]
            
            with self.get_connection() as conn:
                cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
                existing_tables = [row[0] for row in cursor.fetchall()]
                
                missing_tables = set(required_tables) - set(existing_tables)
                if missing_tables:
                    logger.error(f"Missing tables: {missing_tables}")
                    return False
                
                # Check if we have the initial migration
                migration_result = self.execute_query(
                    "SELECT version FROM schema_migrations WHERE version = 'v2.0'"
                )
                if not migration_result:
                    logger.error("Initial migration record not found")
                    return False
            
            logger.info("Schema validation passed")
            return True
            
        except Exception as e:
            logger.error(f"Schema validation failed: {e}")
            return False


# Convenience functions for common operations
def get_db_manager(db_path: str = "finance_control.db") -> DatabaseManager:
    """Get a database manager instance"""
    return DatabaseManager(db_path)


def initialize_finance_database(db_path: str = "finance_control.db", force_recreate: bool = False) -> bool:
    """
    Initialize the finance database with schema
    
    Args:
        db_path: Path to database file
        force_recreate: Whether to recreate existing database
        
    Returns:
        True if successful
    """
    db_manager = DatabaseManager(db_path)
    return db_manager.initialize_database(force_recreate)


if __name__ == "__main__":
    # Test database initialization
    import time
    
    print("Initializing Finance Control Node Database...")
    
    db_manager = DatabaseManager("test_finance.db")
    
    if db_manager.initialize_database(force_recreate=True):
        print("✅ Database initialized successfully")
        
        # Get database stats
        stats = db_manager.get_database_stats()
        print(f"📊 Database Stats:")
        print(f"   Size: {stats['database_size_mb']} MB")
        print(f"   Total Records: {stats['total_records']}")
        print(f"   Tables: {len(stats['table_counts'])}")
        
        # Validate schema
        if db_manager.validate_schema():
            print("✅ Schema validation passed")
        else:
            print("❌ Schema validation failed")
            
    else:
        print("❌ Database initialization failed")
