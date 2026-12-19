"""Schema v4 (additive product tables) and the explicit, idempotent v3 -> v4 migration.

An existing v3 database is never migrated by just opening it: run
`python -m edu.db migrate --db <copy.sqlite3>` (a consistent backup is written first).
A brand-new database is created directly at v4 by storage.Storage.
"""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
import shutil
from pathlib import Path
import sqlite3

SCHEMA_VERSION = 4
LOCAL_USER = "local"
OLD_TABLES = (
    "subjects",
    "documents",
    "document_subjects",
    "document_versions",
    "ingestion_artifacts",
    "version_reviews",
    "snapshots",
    "snapshot_versions",
    "corpus_state",
    "document_withdrawals",
    "query_runs",
    "feedback",
)
SOURCE_REF = """snapshot_id TEXT NOT NULL REFERENCES snapshots(snapshot_id),
 version_id TEXT NOT NULL REFERENCES document_versions(version_id),
 version_sha256 TEXT NOT NULL, document_id TEXT NOT NULL, source_file TEXT NOT NULL,
 page INTEGER NOT NULL,
 chunk_id TEXT NOT NULL, char_start INTEGER, char_end INTEGER, quote TEXT NOT NULL"""
# A list, not one script: executescript() would COMMIT and break the single transaction.
V4_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS users (
 user_id TEXT PRIMARY KEY, role TEXT NOT NULL CHECK(role IN ('student','admin')),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    f"INSERT OR IGNORE INTO users(user_id,role) VALUES('{LOCAL_USER}','admin')",
    """CREATE TABLE IF NOT EXISTS conversations (
 conversation_id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(user_id),
 title TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS messages (
 message_id TEXT PRIMARY KEY,
 conversation_id TEXT NOT NULL REFERENCES conversations(conversation_id),
 seq INTEGER NOT NULL, question TEXT NOT NULL, scope_json TEXT NOT NULL,
 answer_mode TEXT, run_id TEXT, status TEXT NOT NULL, result_json TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(conversation_id, seq))""",
    """CREATE TABLE IF NOT EXISTS quiz_sets (
 quiz_id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(user_id),
 title TEXT NOT NULL, origin TEXT NOT NULL CHECK(origin IN ('document','chat')),
 scope_json TEXT NOT NULL, snapshot_id TEXT NOT NULL REFERENCES snapshots(snapshot_id),
 generator_json TEXT NOT NULL, requested_n INTEGER NOT NULL, accepted_n INTEGER NOT NULL,
 report_json TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS quiz_items (
 item_id TEXT PRIMARY KEY, quiz_id TEXT NOT NULL REFERENCES quiz_sets(quiz_id),
 position INTEGER NOT NULL, UNIQUE(quiz_id, position))""",
    f"""CREATE TABLE IF NOT EXISTS quiz_item_versions (
 item_version_id TEXT PRIMARY KEY, item_id TEXT NOT NULL REFERENCES quiz_items(item_id),
 version_no INTEGER NOT NULL, {SOURCE_REF},
 question TEXT NOT NULL, options_json TEXT NOT NULL, answer_index INTEGER NOT NULL,
 explanation TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('accepted_structural','reviewed_automatic','rejected')),
 checks_json TEXT NOT NULL, schema_version TEXT NOT NULL, generator_json TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(item_id, version_no))""",
    # Immutable: a changed item is a new version; 'stale' is derived from the active snapshot.
    """CREATE TRIGGER IF NOT EXISTS quiz_item_versions_immutable
 BEFORE UPDATE ON quiz_item_versions
 BEGIN SELECT RAISE(ABORT, 'quiz_item_versions is immutable'); END""",
    """CREATE TABLE IF NOT EXISTS attempts (
 attempt_id TEXT PRIMARY KEY, quiz_id TEXT NOT NULL REFERENCES quiz_sets(quiz_id),
 user_id TEXT NOT NULL REFERENCES users(user_id), submission_token TEXT NOT NULL UNIQUE,
 score INTEGER NOT NULL, total INTEGER NOT NULL,
 submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS attempt_answers (
 attempt_id TEXT NOT NULL REFERENCES attempts(attempt_id),
 item_version_id TEXT NOT NULL REFERENCES quiz_item_versions(item_version_id),
 chosen_index INTEGER, correct INTEGER NOT NULL CHECK(correct IN (0,1)),
 PRIMARY KEY(attempt_id, item_version_id))""",
    f"""CREATE TABLE IF NOT EXISTS flashcards (
 card_id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(user_id),
 deck TEXT NOT NULL, term TEXT NOT NULL, definition TEXT NOT NULL, {SOURCE_REF},
 schema_version TEXT NOT NULL, generator_json TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS review_state (
 user_id TEXT NOT NULL REFERENCES users(user_id),
 item_kind TEXT NOT NULL CHECK(item_kind IN ('quiz_item','flashcard')), item_ref TEXT NOT NULL,
 box INTEGER NOT NULL CHECK(box BETWEEN 1 AND 5), due_at TEXT NOT NULL,
 updated_at TEXT NOT NULL, PRIMARY KEY(user_id, item_kind, item_ref))""",
    """CREATE TABLE IF NOT EXISTS review_events (
 event_key TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(user_id),
 item_kind TEXT NOT NULL, item_ref TEXT NOT NULL, correct INTEGER NOT NULL,
 box_before INTEGER, box_after INTEGER NOT NULL, at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS notes (
 note_id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(user_id),
 kind TEXT NOT NULL CHECK(kind IN ('manual','ai_answer','summary')),
 title TEXT NOT NULL, body TEXT NOT NULL, source_json TEXT NOT NULL DEFAULT '[]',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS summaries (
 summary_id TEXT PRIMARY KEY, cache_key TEXT NOT NULL UNIQUE,
 snapshot_id TEXT NOT NULL REFERENCES snapshots(snapshot_id),
 version_id TEXT NOT NULL REFERENCES document_versions(version_id),
 version_sha256 TEXT NOT NULL, page_start INTEGER NOT NULL, page_end INTEGER NOT NULL,
 generator_json TEXT NOT NULL, content_json TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS usage_daily (
 date_utc TEXT NOT NULL, channel TEXT NOT NULL,
 reserved_tokens INTEGER NOT NULL DEFAULT 0, settled_tokens INTEGER NOT NULL DEFAULT 0,
 requests INTEGER NOT NULL DEFAULT 0, unknown_usage_count INTEGER NOT NULL DEFAULT 0,
 stopped_count INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(date_utc, channel))""",
    """CREATE TABLE IF NOT EXISTS audit_log (
 audit_id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 actor TEXT NOT NULL, action TEXT NOT NULL, object TEXT NOT NULL,
 detail_json TEXT NOT NULL DEFAULT '{}')""",
    "CREATE INDEX IF NOT EXISTS messages_conversation ON messages(conversation_id, seq)",
    "CREATE INDEX IF NOT EXISTS review_due ON review_state(user_id, due_at)",
    "CREATE INDEX IF NOT EXISTS qiv_version ON quiz_item_versions(version_id, page)",
]
V4_TABLES = (
    "users",
    "conversations",
    "messages",
    "quiz_sets",
    "quiz_items",
    "quiz_item_versions",
    "attempts",
    "attempt_answers",
    "flashcards",
    "review_state",
    "review_events",
    "notes",
    "summaries",
    "usage_daily",
    "audit_log",
)


def apply_v4(connection):
    """Create the v4 tables inside the caller's open transaction."""
    for statement in V4_STATEMENTS:
        connection.execute(statement)
    connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def schema_version(connection):
    return connection.execute("PRAGMA user_version").fetchone()[0]


def is_v4(store):
    return schema_version(store.connection) >= SCHEMA_VERSION


def _counts(connection, tables):
    return {t: connection.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}


def _active(connection):
    return connection.execute("SELECT active_snapshot FROM corpus_state").fetchone()[0]


LOCK_TIMEOUT = 10  # seconds to wait for other sessions before refusing


def migrate(db_path, backup_dir=None):
    """v3 -> v4 in one transaction; additive, idempotent, verified, backup first."""
    db_path = Path(db_path).resolve()
    if not db_path.is_file():
        raise FileNotFoundError(db_path)
    with closing(sqlite3.connect(db_path, timeout=LOCK_TIMEOUT, isolation_level=None)) as con:
        con.execute("PRAGMA foreign_keys = ON")
        version = schema_version(con)
        present = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if version == SCHEMA_VERSION and present.issuperset(V4_TABLES):
            return dict(status="already_v4", db=str(db_path))
        if version != 3 or not present.issuperset(OLD_TABLES):
            raise ValueError(f"Chi migrate tu schema v3 day du (hien tai v{version})")
        before = _counts(con, OLD_TABLES)
        active = _active(con)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_dir = Path(backup_dir or db_path.parent / "backups").resolve()
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = backup_dir / f"{db_path.stem}_before_v4_{stamp}.sqlite3"
        if backup.exists():
            raise FileExistsError(backup)
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # no-op unless the DB uses WAL
        try:  # exclusive first: no other session can write between the backup and the change
            con.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as error:
            raise RuntimeError(
                "DB dang duoc phien khac su dung; dong ung dung roi chay lai migration"
            ) from error
        try:
            # The file is consistent while we hold the exclusive lock and have written nothing.
            shutil.copyfile(db_path, backup)
            apply_v4(con)
            con.execute(
                "INSERT INTO audit_log(actor,action,object,detail_json) VALUES(?,?,?,?)",
                ("migration", "schema_v3_to_v4", str(db_path.name), json.dumps(before)),
            )
            if _counts(con, OLD_TABLES) != before or _active(con) != active:
                raise RuntimeError("Migration lam thay doi du lieu cu")
            if con.execute("PRAGMA foreign_key_check").fetchall():
                raise RuntimeError("Vi pham khoa ngoai sau migration")
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("integrity_check that bai; khoi phuc tu " + str(backup))
        return dict(
            status="migrated",
            db=str(db_path),
            backup=str(backup),
            counts=before,
            active_snapshot=active,
        )


def restore_from(backup, db_path):
    """Rollback path: replace a migrated copy by its pre-migration backup."""
    with closing(sqlite3.connect(backup)) as source, closing(sqlite3.connect(db_path)) as target:
        source.backup(target)


def main():
    parser = argparse.ArgumentParser(description="EduRAG schema v4 migration (chi tren ban sao)")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("migrate")
    run.add_argument("--db", required=True)
    run.add_argument("--backup-dir")
    copy = sub.add_parser("copy", help="tao ban sao DB nhat quan de thu nghiem")
    copy.add_argument("--source", required=True)
    copy.add_argument("--dest", required=True)
    args = parser.parse_args()
    if args.command == "copy":
        dest = Path(args.dest)
        if dest.exists():
            raise SystemExit("Khong ghi de ban sao da co")
        dest.parent.mkdir(parents=True, exist_ok=True)
        restore_from(args.source, dest)
        print(json.dumps(dict(status="copied", dest=str(dest.resolve()))))
    else:
        print(json.dumps(migrate(args.db, args.backup_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
