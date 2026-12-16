"""SQL that leaves no copy of deleted rows in the database files (ADR 0063, lyrveil.services.erasure).

`optimize_search` works on a connection the caller owns and never commits; `checkpoint` takes its own connection,
because a checkpoint cannot run inside a transaction.
"""

from sqlalchemy import Connection, Engine, text

# Every FTS5 table. A deleted row leaves its words in the table's index segments until they are merged.
SEARCH_TABLES = ("message_fts", "conversation_fts", "memory_fts", "episode_fts")


def optimize_search(connection: Connection) -> None:
    """Merges the index of every full-text table into one segment, which drops the words of deleted rows; the freed
    pages are zeroed by `secure_delete`. Run it in a write transaction."""
    for table in SEARCH_TABLES:
        connection.execute(text(f"INSERT INTO {table} ({table}) VALUES ('optimize')"))


def checkpoint(engine: Engine) -> bool:
    """Copies the write-ahead log into the database file and truncates it to zero bytes, so no frame of a page as it
    was before a purge stays in it. Returns False when a reader or a writer kept part of the log; the next automatic
    checkpoint then overwrites it."""
    with engine.connect() as connection:
        # The driver connection is in autocommit mode (lyrveil.persistence.database), so the pragma runs outside the
        # transaction that SQLAlchemy would otherwise begin.
        driver = connection.connection.driver_connection
        assert driver is not None, "an open connection has a driver connection"
        row = driver.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
    return row is not None and row[0] == 0
