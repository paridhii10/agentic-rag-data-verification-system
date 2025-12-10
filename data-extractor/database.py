# database.py
# Handles database connection and session management.
# UPDATED to be aware of the new DomainCache model.

from sqlmodel import SQLModel, create_engine, Session
from contextlib import contextmanager

# Import ALL our models so SQLModel knows about them
# This line is the only one that changed:
from models import Variants, SpecJob, Evidence, DomainCache

# Define the database URL (we'll use a simple SQLite file)
DATABASE_FILE = "specs.db"
DATABASE_URL = f"sqlite:///{DATABASE_FILE}"

# Create the engine
engine = create_engine(DATABASE_URL, echo=True, connect_args={"check_same_thread": False})


def create_db_and_tables():
    """
    Initializes the database and creates all tables
    defined by our SQLModel models.
    """
    print("Creating database and tables...")
    SQLModel.metadata.create_all(engine)
    print("Database and tables created successfully.")


@contextmanager
def get_session():
    """
    Provides a database session using a context manager.
    This ensures the session is always closed and transactions
    are handled correctly.
    """
    session = Session(engine)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    # This allows us to run `python database.py` from the
    # terminal to initialize the database for the first time.
    create_db_and_tables()