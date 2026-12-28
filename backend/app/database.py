from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import DATABASE_URL, TIMEZONE

if not DATABASE_URL.startswith("sqlite"):
    raise RuntimeError("IntelliDocs needs SQLite, because search inside PDFs uses its FTS5 index.")

# timeout: wait for the background worker's short writes instead of failing
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False, "timeout": 30})


@event.listens_for(engine, "connect")
def enforce_foreign_keys(connection, _record):
    # SQLite ignores foreign keys (and ON DELETE CASCADE) unless asked
    connection.execute("PRAGMA foreign_keys = ON")


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def today() -> date:
    return datetime.now(ZoneInfo(TIMEZONE)).date()


# Search index over the passages table. It stores only the index, not a second
# copy of the text; the triggers keep it in step, also when rows are cascaded.
SETUP = [
    "CREATE INDEX IF NOT EXISTS documents_by_user ON documents(user_id, id)",
    """CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(
        text, content='passages', content_rowid='id', tokenize='porter unicode61')""",
    """CREATE TRIGGER IF NOT EXISTS passages_added AFTER INSERT ON passages BEGIN
        INSERT INTO passages_fts(rowid, text) VALUES (new.id, new.text);
    END""",
    """CREATE TRIGGER IF NOT EXISTS passages_removed AFTER DELETE ON passages BEGIN
        INSERT INTO passages_fts(passages_fts, rowid, text) VALUES ('delete', old.id, old.text);
    END""",
]


def set_up_database():
    """Create anything missing. Existing tables and data are left alone."""
    import app.models  # noqa: F401  (registers the tables)

    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        for sql in SETUP:
            connection.exec_driver_sql(sql)
