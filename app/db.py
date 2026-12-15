import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

load_dotenv()


def get_url(database=None) -> URL:
    """Build the connection URL from environment variables."""
    return URL.create(
        "postgresql+psycopg",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        database=database or os.environ["POSTGRES_DB"],
    )


def get_engine(database=None):
    """Engine for POSTGRES_DB, or for the database name you pass in."""
    return create_engine(get_url(database))