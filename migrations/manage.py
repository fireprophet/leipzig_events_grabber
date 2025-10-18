#!/usr/bin/env python3
"""Database migration management script."""

import asyncio
import os
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from alembic.config import Config
from alembic import command
from sqlalchemy.ext.asyncio import create_async_engine

from src.infrastructure.database.models import Base


async def create_database_if_not_exists(database_url: str):
    """Creates database if it doesn't exist."""
    
    # Extract database name from URL
    from urllib.parse import urlparse
    parsed = urlparse(database_url)
    database_name = parsed.path.lstrip('/')
    
    # Connect to postgres database to create our database
    postgres_url = database_url.replace(f"/{database_name}", "/postgres")
    
    try:
        engine = create_async_engine(postgres_url)
        async with engine.connect() as conn:
            # Check if database exists
            result = await conn.execute(
                "SELECT 1 FROM pg_database WHERE datname = %(db_name)s",
                {"db_name": database_name}
            )
            
            if not result.fetchone():
                # Create database
                await conn.execute(f"CREATE DATABASE {database_name}")
                print(f"Database '{database_name}' created successfully")
            else:
                print(f"Database '{database_name}' already exists")
        
        await engine.dispose()
        
    except Exception as e:
        print(f"Error creating database: {e}")
        sys.exit(1)


def get_alembic_config():
    """Get Alembic configuration."""
    
    # Get database URL from environment
    database_url = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://user:password@localhost:5433/leipzig_events"
    )
    
    # Setup Alembic config
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", database_url)
    
    return alembic_cfg, database_url


async def init_db():
    """Initialize database with current schema."""
    print("Initializing database...")
    
    alembic_cfg, database_url = get_alembic_config()
    
    # Create database if needed
    await create_database_if_not_exists(database_url)
    
    # Run migrations
    command.upgrade(alembic_cfg, "head")
    print("Database initialized successfully!")


async def create_tables_directly():
    """Create tables directly using SQLAlchemy (alternative to migrations)."""
    print("Creating tables directly...")
    
    _, database_url = get_alembic_config()
    
    # Create database if needed
    await create_database_if_not_exists(database_url)
    
    # Create tables
    engine = create_async_engine(database_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    await engine.dispose()
    print("Tables created successfully!")


def create_migration(message: str):
    """Create a new migration."""
    print(f"Creating migration: {message}")
    
    alembic_cfg, _ = get_alembic_config()
    command.revision(alembic_cfg, message=message, autogenerate=True)
    
    print("Migration created successfully!")


def upgrade_db():
    """Upgrade database to latest migration."""
    print("Upgrading database...")
    
    alembic_cfg, _ = get_alembic_config()
    command.upgrade(alembic_cfg, "head")
    
    print("Database upgraded successfully!")


def downgrade_db(revision="base"):
    """Downgrade database to specific revision."""
    print(f"Downgrading database to: {revision}")
    
    alembic_cfg, _ = get_alembic_config()
    command.downgrade(alembic_cfg, revision)
    
    print("Database downgraded successfully!")


def show_current_revision():
    """Show current database revision."""
    alembic_cfg, _ = get_alembic_config()
    command.current(alembic_cfg)


def show_migration_history():
    """Show migration history."""
    alembic_cfg, _ = get_alembic_config()
    command.history(alembic_cfg)


async def main():
    """Main CLI function."""
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python migrations/manage.py init          - Initialize database")
        print("  python migrations/manage.py create-tables - Create tables directly")
        print("  python migrations/manage.py create <msg>  - Create new migration")
        print("  python migrations/manage.py upgrade       - Upgrade to latest")
        print("  python migrations/manage.py downgrade [rev] - Downgrade to revision")
        print("  python migrations/manage.py current       - Show current revision")
        print("  python migrations/manage.py history       - Show migration history")
        sys.exit(1)
    
    command_name = sys.argv[1]
    
    if command_name == "init":
        await init_db()
    elif command_name == "create-tables":
        await create_tables_directly()
    elif command_name == "create":
        if len(sys.argv) < 3:
            print("Please provide migration message")
            sys.exit(1)
        create_migration(sys.argv[2])
    elif command_name == "upgrade":
        upgrade_db()
    elif command_name == "downgrade":
        revision = sys.argv[2] if len(sys.argv) > 2 else "base"
        downgrade_db(revision)
    elif command_name == "current":
        show_current_revision()
    elif command_name == "history":
        show_migration_history()
    else:
        print(f"Unknown command: {command_name}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())