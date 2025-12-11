"""
Schema migration system for Finance Control Node
Handles database versioning and schema updates
"""

import sqlite3
import hashlib
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
from .connection import DatabaseManager

logger = logging.getLogger(__name__)


class MigrationManager:
    """Manages database schema migrations"""
    
    def __init__(self, db_manager: DatabaseManager):
        """
        Initialize migration manager
        
        Args:
            db_manager: Database manager instance
        """
        self.db_manager = db_manager
        self.migrations_dir = Path(__file__).parent / "migrations"
        
    def create_migration(self, version: str, description: str, sql_script: str) -> bool:
        """
        Create a new migration record
        
        Args:
            version: Migration version (e.g., 'v2.1')
            description: Description of the migration
            sql_script: SQL script to execute
            
        Returns:
            True if successful
        """
        try:
            # Calculate checksum
            checksum = hashlib.sha256(sql_script.encode()).hexdigest()
            
            # Insert migration record
            query = """
                INSERT INTO schema_migrations (version, description, sql_script, checksum)
                VALUES (?, ?, ?, ?)
            """
            
            self.db_manager.execute_update(query, (version, description, sql_script, checksum))
            logger.info(f"Created migration: {version} - {description}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to create migration {version}: {e}")
            return False
    
    def apply_migration(self, version: str) -> bool:
        """
        Apply a specific migration
        
        Args:
            version: Migration version to apply
            
        Returns:
            True if successful
        """
        try:
            # Get migration details
            query = "SELECT sql_script, checksum FROM schema_migrations WHERE version = ?"
            result = self.db_manager.execute_query(query, (version,))
            
            if not result:
                logger.error(f"Migration {version} not found")
                return False
            
            migration = result[0]
            sql_script = migration['sql_script']
            expected_checksum = migration['checksum']
            
            # Verify checksum
            actual_checksum = hashlib.sha256(sql_script.encode()).hexdigest()
            if actual_checksum != expected_checksum:
                logger.error(f"Checksum mismatch for migration {version}")
                return False
            
            # Apply migration
            with self.db_manager.get_connection() as conn:
                conn.executescript(sql_script)
                conn.commit()
            
            logger.info(f"Applied migration: {version}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to apply migration {version}: {e}")
            return False
    
    def get_applied_migrations(self) -> List[Dict[str, Any]]:
        """
        Get list of applied migrations
        
        Returns:
            List of migration records
        """
        query = """
            SELECT version, description, applied_at, checksum
            FROM schema_migrations
            ORDER BY applied_at
        """
        return self.db_manager.execute_query(query)
    
    def get_current_version(self) -> Optional[str]:
        """
        Get current database version
        
        Returns:
            Current version string or None
        """
        migrations = self.get_applied_migrations()
        if migrations:
            return migrations[-1]['version']
        return None
    
    def get_pending_migrations(self) -> List[str]:
        """
        Get list of pending migrations (not yet applied)
        
        Returns:
            List of pending migration versions
        """
        # This would be implemented based on your migration files
        # For now, return empty list as we only have the initial migration
        return []
    
    def migrate_to_latest(self) -> bool:
        """
        Apply all pending migrations
        
        Returns:
            True if successful
        """
        pending = self.get_pending_migrations()
        
        for version in pending:
            if not self.apply_migration(version):
                logger.error(f"Failed to apply migration {version}")
                return False
        
        logger.info(f"Applied {len(pending)} migrations")
        return True
    
    def rollback_migration(self, version: str) -> bool:
        """
        Rollback a specific migration (if supported)
        
        Args:
            version: Migration version to rollback
            
        Returns:
            True if successful
        """
        logger.warning(f"Rollback not implemented for migration {version}")
        return False
    
    def validate_migrations(self) -> bool:
        """
        Validate that all migrations are properly recorded
        
        Returns:
            True if valid
        """
        try:
            migrations = self.get_applied_migrations()
            
            for migration in migrations:
                # For the initial migration, we don't validate checksum since it's embedded in schema
                if migration['version'] == 'v2.0':
                    logger.info(f"Skipping checksum validation for initial migration {migration['version']}")
                    continue
                
                # Verify checksum for other migrations
                sql_script = migration.get('sql_script', '')
                expected_checksum = migration['checksum']
                actual_checksum = hashlib.sha256(sql_script.encode()).hexdigest()
                
                if actual_checksum != expected_checksum:
                    logger.error(f"Checksum validation failed for migration {migration['version']}")
                    return False
            
            logger.info("Migration validation passed")
            return True
            
        except Exception as e:
            logger.error(f"Migration validation failed: {e}")
            return False


class MigrationBuilder:
    """Helper class for building migration scripts"""
    
    @staticmethod
    def add_column(table: str, column: str, definition: str) -> str:
        """
        Generate SQL to add a column
        
        Args:
            table: Table name
            column: Column name
            definition: Column definition (e.g., 'VARCHAR(100) NOT NULL')
            
        Returns:
            SQL statement
        """
        return f"ALTER TABLE {table} ADD COLUMN {column} {definition};"
    
    @staticmethod
    def create_index(table: str, columns: List[str], index_name: Optional[str] = None) -> str:
        """
        Generate SQL to create an index
        
        Args:
            table: Table name
            columns: List of column names
            index_name: Optional index name
            
        Returns:
            SQL statement
        """
        if not index_name:
            index_name = f"idx_{table}_{'_'.join(columns)}"
        
        columns_str = ', '.join(columns)
        return f"CREATE INDEX {index_name} ON {table}({columns_str});"
    
    @staticmethod
    def create_table(table_name: str, columns: Dict[str, str]) -> str:
        """
        Generate SQL to create a table
        
        Args:
            table_name: Table name
            columns: Dictionary of column_name: definition
            
        Returns:
            SQL statement
        """
        column_definitions = []
        for col_name, definition in columns.items():
            column_definitions.append(f"{col_name} {definition}")
        
        columns_str = ', '.join(column_definitions)
        return f"CREATE TABLE {table_name} ({columns_str});"


# Example migration scripts
MIGRATION_V2_1 = """
-- Migration v2.1: Add transaction tags
-- Date: 2025-10-26

-- Add tags column to transactions table
ALTER TABLE transactions ADD COLUMN tags JSON;

-- Create index for tag queries
CREATE INDEX idx_txn_tags ON transactions(tags);
"""

MIGRATION_V2_2 = """
-- Migration v2.2: Add account metadata
-- Date: 2025-10-26

-- Add additional metadata fields to accounts
ALTER TABLE accounts ADD COLUMN interest_rate DECIMAL(5,4);
ALTER TABLE accounts ADD COLUMN minimum_balance DECIMAL(15,2);
ALTER TABLE accounts ADD COLUMN fee_structure JSON;
"""


def create_initial_migration(db_manager: DatabaseManager) -> bool:
    """
    Create the initial migration record for v2.0
    
    Args:
        db_manager: Database manager instance
        
    Returns:
        True if successful
    """
    migration_manager = MigrationManager(db_manager)
    
    # Read the initial schema
    schema_path = Path(__file__).parent / "schema.sql"
    with open(schema_path, 'r') as f:
        schema_sql = f.read()
    
    return migration_manager.create_migration(
        version="v2.0",
        description="Initial schema creation with all core tables",
        sql_script=schema_sql
    )


if __name__ == "__main__":
    # Test migration system
    from .connection import DatabaseManager
    
    print("Testing Migration System...")
    
    db_manager = DatabaseManager("test_migration.db")
    
    if db_manager.initialize_database(force_recreate=True):
        print("✅ Database initialized")
        
        migration_manager = MigrationManager(db_manager)
        
        # Test migration operations
        current_version = migration_manager.get_current_version()
        print(f"📊 Current version: {current_version}")
        
        applied_migrations = migration_manager.get_applied_migrations()
        print(f"📊 Applied migrations: {len(applied_migrations)}")
        
        if migration_manager.validate_migrations():
            print("✅ Migration validation passed")
        else:
            print("❌ Migration validation failed")
            
    else:
        print("❌ Database initialization failed")
