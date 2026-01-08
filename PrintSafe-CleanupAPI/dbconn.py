import psycopg2
from urllib.parse import urlparse
from contextlib import contextmanager
import os
# ---------------------------
# NeonDB connection string
# ---------------------------
NEON_URI = os.environ.get("DB_URI")

@contextmanager
def get_conn():
    """
    Context manager to get a psycopg2 connection.
    Automatically closes the connection after use.
    """
    if not NEON_URI:
        raise ValueError("NEON_URI not set")

    # Parse the URI
    result = urlparse(NEON_URI)

    conn = psycopg2.connect(
        host=result.hostname,
        port=result.port or 5432,
        database=result.path.lstrip("/"),
        user=result.username,
        password=result.password,
        sslmode="require"
    )

    try:
        yield conn
    finally:
        conn.close()
