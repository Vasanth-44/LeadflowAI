import sys

from app.database import engine, verify_database_connection
from app.models import Base


def initialize_database() -> None:
    """Verify database connectivity and create any missing SQLAlchemy tables."""
    check_value = verify_database_connection()
    print("Database connection:", check_value)

    Base.metadata.create_all(bind=engine)
    print("Database tables created successfully!")


if __name__ == "__main__":
    try:
        initialize_database()
    except Exception as exc:
        print(f"Database initialization failed: {exc}", file=sys.stderr)
        sys.exit(1)
