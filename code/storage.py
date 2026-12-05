"""SQLite metadata foundation. Processed files are not active retrieval snapshots."""

import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import shutil
import tempfile
import uuid
import zipfile
from pathlib import PurePosixPath
from contextlib import closing

DEFAULT_DB = Path(__file__).resolve().parents[1] / "runtime" / "app.sqlite3"
# Reason prefix written by the native-text gate; anything else accepted is a manual review.
AUTOMATED_REVIEW_PREFIX = "Automated development review"
SCHEMA = """
CREATE TABLE IF NOT EXISTS subjects (
 subject_id TEXT PRIMARY KEY, name TEXT NOT NULL, course_code TEXT,
 aliases TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS documents (
 document_id TEXT PRIMARY KEY, title TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS document_subjects (
 document_id TEXT NOT NULL REFERENCES documents(document_id),
 subject_id TEXT NOT NULL REFERENCES subjects(subject_id),
 PRIMARY KEY(document_id, subject_id)
);
CREATE TABLE IF NOT EXISTS document_versions (
 version_id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(document_id),
 checksum TEXT NOT NULL UNIQUE, source_path TEXT NOT NULL,
 source_url TEXT, usage_permission TEXT NOT NULL DEFAULT 'unconfirmed',
 status TEXT NOT NULL DEFAULT 'registered'
   CHECK(status IN ('registered','processing','processed','needs_review','failed')),
 error TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS version_document ON document_versions(document_id);
CREATE TABLE IF NOT EXISTS ingestion_artifacts (
 version_id TEXT NOT NULL REFERENCES document_versions(version_id),
 artifact_path TEXT NOT NULL, config_json TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(version_id, artifact_path)
);
CREATE TABLE IF NOT EXISTS version_reviews (
 review_id TEXT PRIMARY KEY, version_id TEXT NOT NULL REFERENCES document_versions(version_id),
 accepted INTEGER NOT NULL CHECK(accepted IN (0,1)), reason TEXT NOT NULL,
 artifact_path TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS snapshots (
 snapshot_id TEXT PRIMARY KEY, artifact_path TEXT NOT NULL UNIQUE,
 chunks_sha256 TEXT NOT NULL, config_json TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS snapshot_versions (
 snapshot_id TEXT NOT NULL REFERENCES snapshots(snapshot_id),
 version_id TEXT NOT NULL REFERENCES document_versions(version_id),
 artifact_path TEXT NOT NULL, PRIMARY KEY(snapshot_id,version_id)
);
CREATE TABLE IF NOT EXISTS corpus_state (
 singleton INTEGER PRIMARY KEY CHECK(singleton=1),
 active_snapshot TEXT REFERENCES snapshots(snapshot_id)
);
INSERT OR IGNORE INTO corpus_state(singleton,active_snapshot) VALUES(1,NULL);
CREATE TABLE IF NOT EXISTS document_withdrawals (
 document_id TEXT PRIMARY KEY REFERENCES documents(document_id), reason TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS query_runs (
 run_id TEXT PRIMARY KEY, snapshot_id TEXT REFERENCES snapshots(snapshot_id),
 query TEXT NOT NULL, scope_json TEXT NOT NULL, config_json TEXT NOT NULL,
 result_json TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS feedback (
 feedback_id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES query_runs(run_id),
 category TEXT NOT NULL, comment TEXT NOT NULL, evidence TEXT NOT NULL DEFAULT '',
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','accepted','rejected')),
 decision_reason TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, reviewed_at TEXT
);
"""


class Storage:
    def __init__(self, path=DEFAULT_DB):
        path = Path(path)
        self.path = path.resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, timeout=10)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        version = self.connection.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1, 2, 3, 4):
            self.connection.close()
            raise ValueError("Phien ban schema SQLite chua duoc ho tro")
        self.connection.executescript(SCHEMA)
        columns = {
            r["name"] for r in self.connection.execute("PRAGMA table_info(document_versions)")
        }
        if "immutable_path" not in columns:
            self.connection.execute("ALTER TABLE document_versions ADD COLUMN immutable_path TEXT")
        if version == 0:
            # A new database starts at v4; an existing v3 one is only upgraded by edu.db migrate.
            from edu.db import apply_v4

            apply_v4(self.connection)
        elif version < 4:
            self.connection.execute("PRAGMA user_version = 3")
        self.connection.commit()

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def add_subject(self, name, subject_id=None, course_code=None, aliases=()):
        if not name.strip():
            raise ValueError("Ten mon khong duoc rong")
        subject_id = subject_id or uuid.uuid4().hex
        if not subject_id.strip():
            raise ValueError("subject_id khong duoc rong")
        if isinstance(aliases, str) or not all(isinstance(alias, str) for alias in aliases):
            raise ValueError("aliases phai la danh sach chuoi")
        with self.connection:
            self.connection.execute(
                "INSERT INTO subjects(subject_id,name,course_code,aliases) VALUES (?,?,?,?)",
                (
                    subject_id,
                    name.strip(),
                    course_code,
                    json.dumps(list(aliases), ensure_ascii=False),
                ),
            )
        return subject_id

    def list_subjects(self):
        rows = self.connection.execute("""
            SELECT s.*, COUNT(DISTINCT ds.document_id) AS document_count
            FROM subjects s LEFT JOIN document_subjects ds USING(subject_id)
            GROUP BY s.subject_id ORDER BY s.name, s.subject_id
        """).fetchall()
        return [dict(row, aliases=json.loads(row["aliases"])) for row in rows]

    def register_document(
        self, source, subject_ids, document_id=None, source_url=None, usage_permission="unconfirmed"
    ):
        """Register metadata only; do not copy, parse or activate a source.

        Exact duplicate content reuses its existing document/version and adds
        subject links. Use document_id to register a changed version of a document.
        """
        if isinstance(subject_ids, str):
            raise ValueError("subject_ids phai la danh sach")
        subject_ids = set(subject_ids)
        if not subject_ids:
            raise ValueError("Can it nhat mot subject_id")
        path = Path(source).resolve()
        if not path.is_file() or path.suffix.lower() != ".pdf":
            raise ValueError("Can duong dan file PDF ton tai")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        checksum = digest.hexdigest()
        with self.connection:
            known = {row[0] for row in self.connection.execute("SELECT subject_id FROM subjects")}
            if not subject_ids <= known:
                raise ValueError("subject_id chua co trong danh muc")
            if (
                document_id is not None
                and not self.connection.execute(
                    "SELECT 1 FROM documents WHERE document_id=?", (document_id,)
                ).fetchone()
            ):
                raise ValueError("document_id khong ton tai")
            existing = self.connection.execute(
                "SELECT * FROM document_versions WHERE checksum=?", (checksum,)
            ).fetchone()
            if existing:
                if document_id is not None and existing["document_id"] != document_id:
                    raise ValueError(
                        "Noi dung da thuoc tai lieu khac; lien ket tai lieu do thay vi nhan doi"
                    )
                document_id, version_id = existing["document_id"], existing["version_id"]
            else:
                if document_id is None:
                    document_id = uuid.uuid4().hex
                    self.connection.execute(
                        "INSERT INTO documents(document_id,title) VALUES (?,?)",
                        (document_id, path.name),
                    )
                version_id = uuid.uuid4().hex
                self.connection.execute(
                    """
                    INSERT INTO document_versions
                    (version_id,document_id,checksum,source_path,source_url,usage_permission)
                    VALUES (?,?,?,?,?,?)
                """,
                    (version_id, document_id, checksum, str(path), source_url, usage_permission),
                )
            self.connection.executemany(
                "INSERT OR IGNORE INTO document_subjects(document_id,subject_id) VALUES (?,?)",
                [(document_id, subject_id) for subject_id in sorted(subject_ids)],
            )
        return dict(document_id=document_id, version_id=version_id, duplicate=existing is not None)

    def set_version_status(self, version_id, status, error=None):
        transitions = {
            "registered": {"processing"},
            "processing": {"processed", "needs_review", "failed"},
            "needs_review": {"processing"},
            "failed": {"processing"},
            "processed": set(),
        }
        with self.connection:
            row = self.connection.execute(
                "SELECT status FROM document_versions WHERE version_id=?", (version_id,)
            ).fetchone()
            if row is None:
                raise ValueError("version_id khong ton tai")
            if status not in transitions[row["status"]]:
                raise ValueError("Chuyen trang thai khong hop le")
            if status == "failed" and (not error or not error.strip()):
                raise ValueError("Can ly do loi")
            self.connection.execute(
                """
                UPDATE document_versions SET status=?, error=?, updated_at=CURRENT_TIMESTAMP
                WHERE version_id=?
            """,
                (status, error, version_id),
            )

    def list_versions(self):
        return [
            dict(row)
            for row in self.connection.execute(
                "SELECT * FROM document_versions ORDER BY created_at, version_id"
            )
        ]

    def get_version(self, version_id):
        row = self.connection.execute(
            "SELECT * FROM document_versions WHERE version_id=?", (version_id,)
        ).fetchone()
        if row is None:
            raise ValueError("version_id khong ton tai")
        return dict(row)

    def document_subject_ids(self, document_id):
        return [
            row[0]
            for row in self.connection.execute(
                "SELECT subject_id FROM document_subjects WHERE document_id=? ORDER BY subject_id",
                (document_id,),
            )
        ]

    def begin_processing(self, version_id):
        """Claim a version in one write; processed versions are preserved on rebuild."""
        with self.connection:
            cursor = self.connection.execute(
                """
                UPDATE document_versions SET status='processing', error=NULL,
                updated_at=CURRENT_TIMESTAMP
                WHERE version_id=? AND status IN ('registered','needs_review','failed')
            """,
                (version_id,),
            )
            if cursor.rowcount:
                return True
            if self.get_version(version_id)["status"] != "processed":
                raise ValueError("Phien ban dang duoc xu ly")
            return False

    def record_artifact(self, version_id, artifact_path, config):
        # Called inside the caller's transaction with final status updates.
        self.connection.execute(
            """
            INSERT INTO ingestion_artifacts(version_id,artifact_path,config_json)
            VALUES (?,?,?)
        """,
            (version_id, str(Path(artifact_path).resolve()), json.dumps(config)),
        )

    def freeze_source(self, version_id):
        """Keep a content-addressed local copy so replacement cannot break old citations."""
        row = self.get_version(version_id)
        directory = self.path.parent / "sources"
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / f"{row['checksum']}.pdf"
        if not target.exists():
            with tempfile.NamedTemporaryFile(dir=directory, suffix=".stage", delete=False) as f:
                temporary = Path(f.name)
            try:
                shutil.copyfile(row["source_path"], temporary)
                if hashlib.sha256(temporary.read_bytes()).hexdigest() != row["checksum"]:
                    raise ValueError("Nguon da thay doi; khong the luu phien ban bat bien")
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
        if hashlib.sha256(target.read_bytes()).hexdigest() != row["checksum"]:
            raise ValueError("Ban nguon bat bien khong khop checksum")
        with self.connection:
            self.connection.execute(
                "UPDATE document_versions SET immutable_path=? WHERE version_id=?",
                (str(target.resolve()), version_id),
            )
        return target.resolve()

    def artifact_for(self, version_id):
        row = self.connection.execute(
            """
            SELECT artifact_path FROM ingestion_artifacts WHERE version_id=?
            ORDER BY rowid DESC LIMIT 1
        """,
            (version_id,),
        ).fetchone()
        if row is None:
            raise ValueError("Phien ban chua co artifact")
        return Path(row[0])

    def artifact_approved(self, version_id, artifact_path):
        row = self.connection.execute(
            """
            SELECT accepted FROM version_reviews WHERE version_id=? AND artifact_path=?
            ORDER BY rowid DESC LIMIT 1
        """,
            (version_id, str(Path(artifact_path).resolve())),
        ).fetchone()
        return bool(row and row[0])

    def review_version(self, version_id, accepted, reason):
        if not reason.strip():
            raise ValueError("Can ly do duyet")
        version = self.get_version(version_id)
        if version["status"] not in ("needs_review", "processed"):
            raise ValueError("Chi duyet phien ban da xu ly xong")
        artifact = self.artifact_for(version_id)
        if accepted:
            # Validate actual chunks, offsets, source copies and hashes before approval.
            from ingestion import validate_artifact

            check = validate_artifact(artifact)
            if check["errors"] or check["chunks_by_version"].get(version_id, 0) == 0:
                raise ValueError("Artifact khong hop le hoac khong co chunk cho phien ban")
            with (artifact / "regions.jsonl").open(encoding="utf-8") as stream:
                if any(
                    (row := json.loads(line)).get("review_status") == "pending"
                    and row.get("version_id") == version_id
                    for line in stream
                ):
                    raise ValueError("Con vung OCR can doi chieu truoc khi duyet")
        with self.connection:
            self.connection.execute("BEGIN IMMEDIATE")
            # Repeat lifecycle checks under the write lock, so publication cannot race rejection.
            if self.get_version(version_id)["status"] not in ("needs_review", "processed"):
                raise ValueError("Trang thai phien ban da thay doi")
            if self.artifact_for(version_id) != artifact:
                raise ValueError("Artifact da thay doi; can kiem tra lai")
            if (
                not accepted
                and self.connection.execute(
                    "SELECT 1 FROM snapshot_versions WHERE version_id=? AND snapshot_id=?",
                    (version_id, self.active_snapshot_id()),
                ).fetchone()
            ):
                raise ValueError("Can rut tai lieu khoi snapshot truoc khi bo duyet")
            self.connection.execute(
                "INSERT INTO version_reviews VALUES(?,?,?,?,?,CURRENT_TIMESTAMP)",
                (uuid.uuid4().hex, version_id, int(bool(accepted)), reason.strip(), str(artifact)),
            )
            self.connection.execute(
                "UPDATE document_versions SET status=?,updated_at=CURRENT_TIMESTAMP WHERE version_id=?",
                ("processed" if accepted else "needs_review", version_id),
            )

    def review_methods(self):
        """Latest review per version: 'automatic' gate, 'manual' acceptance or 'rejected'."""
        methods = {}
        for version_id, accepted, reason in self.connection.execute(
            "SELECT version_id, accepted, reason FROM version_reviews ORDER BY rowid"
        ):
            if not accepted:
                methods[version_id] = "rejected"
            elif reason.startswith(AUTOMATED_REVIEW_PREFIX):
                methods[version_id] = "automatic"
            else:
                methods[version_id] = "manual"
        return methods

    def active_snapshot_id(self):
        return self.connection.execute(
            "SELECT active_snapshot FROM corpus_state WHERE singleton=1"
        ).fetchone()[0]

    def get_snapshot(self, snapshot_id=None):
        snapshot_id = snapshot_id or self.active_snapshot_id()
        if snapshot_id is None:
            return None
        row = self.connection.execute(
            "SELECT * FROM snapshots WHERE snapshot_id=?", (snapshot_id,)
        ).fetchone()
        if row is None:
            raise ValueError("Snapshot khong ton tai")
        versions = [
            dict(r)
            for r in self.connection.execute(
                """
            SELECT sv.*,v.document_id FROM snapshot_versions sv
            JOIN document_versions v USING(version_id) WHERE snapshot_id=? ORDER BY version_id
        """,
                (snapshot_id,),
            )
        ]
        return dict(row, config=json.loads(row["config_json"]), versions=versions)

    def publish_snapshot(
        self,
        snapshot_id,
        artifact_path,
        checksum,
        config,
        versions,
        expected_active,
        withdrawal=None,
    ):
        """Commit the active pointer last, rejecting a concurrent corpus update."""
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            if self.active_snapshot_id() != expected_active:
                raise ValueError("Corpus da thay doi trong luc dung snapshot; thu lai tren ban moi")
            if len({self.get_version(v)["document_id"] for v in versions}) != len(versions):
                raise ValueError("Snapshot chi nhan mot phien ban moi tai lieu")
            for version_id in versions:
                if self.get_version(version_id)["status"] != "processed":
                    raise ValueError("Phien ban chua duoc duyet")
                if not self.artifact_approved(version_id, versions[version_id]):
                    raise ValueError(
                        "Artifact hien tai chua duoc duyet; khong dung quyet dinh duyet cua lan xu ly cu"
                    )
                if self.connection.execute(
                    "SELECT 1 FROM document_withdrawals WHERE document_id=?",
                    (self.get_version(version_id)["document_id"],),
                ).fetchone():
                    raise ValueError("Tai lieu da rut khoi corpus")
            self.connection.execute(
                "INSERT INTO snapshots(snapshot_id,artifact_path,chunks_sha256,config_json) VALUES(?,?,?,?)",
                (snapshot_id, str(Path(artifact_path).resolve()), checksum, json.dumps(config)),
            )
            self.connection.executemany(
                "INSERT INTO snapshot_versions VALUES(?,?,?)",
                [(snapshot_id, v, str(Path(a).resolve())) for v, a in versions.items()],
            )
            if withdrawal:
                self.connection.execute(
                    "INSERT OR REPLACE INTO document_withdrawals(document_id,reason) VALUES(?,?)",
                    withdrawal,
                )
            self.connection.execute(
                "UPDATE corpus_state SET active_snapshot=? WHERE singleton=1", (snapshot_id,)
            )
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise

    def save_run(self, query, subjects, snapshot_id, config, result):
        run_id = uuid.uuid4().hex
        with self.connection:
            self.connection.execute(
                """INSERT INTO query_runs
                (run_id,snapshot_id,query,scope_json,config_json,result_json) VALUES(?,?,?,?,?,?)""",
                (
                    run_id,
                    snapshot_id,
                    query,
                    json.dumps(subjects),
                    json.dumps(config),
                    json.dumps(result, ensure_ascii=False),
                ),
            )
        return run_id

    def get_run(self, run_id):
        row = self.connection.execute(
            "SELECT * FROM query_runs WHERE run_id=?", (run_id,)
        ).fetchone()
        if row is None:
            raise ValueError("Luot hoi khong ton tai")
        return dict(row, result=json.loads(row["result_json"]))

    def submit_feedback(self, run_id, category, comment, evidence=""):
        categories = {
            "helpful",
            "wrong_answer",
            "missing_source",
            "citation",
            "scope",
            "missing_document",
            "other",
        }
        if category not in categories or not comment.strip():
            raise ValueError("Loai phan hoi hoac noi dung khong hop le")
        self.get_run(run_id)
        feedback_id = uuid.uuid4().hex
        with self.connection:
            self.connection.execute(
                "INSERT INTO feedback(feedback_id,run_id,category,comment,evidence) VALUES(?,?,?,?,?)",
                (feedback_id, run_id, category, comment.strip(), evidence.strip()),
            )
        return feedback_id

    def review_feedback(self, feedback_id, accepted, reason):
        if not reason.strip():
            raise ValueError("Can ly do duyet phan hoi")
        with self.connection:
            row = self.connection.execute(
                "SELECT * FROM feedback WHERE feedback_id=?", (feedback_id,)
            ).fetchone()
            if row is None or row["status"] != "pending":
                raise ValueError("Phan hoi khong ton tai hoac da duyet")
            if accepted and row["category"] != "helpful" and not row["evidence"].strip():
                raise ValueError("Phan hoi sua loi can bang chung truoc khi chap nhan")
            updated = self.connection.execute(
                "UPDATE feedback SET status=?,decision_reason=?,reviewed_at=CURRENT_TIMESTAMP WHERE feedback_id=? AND status='pending'",
                ("accepted" if accepted else "rejected", reason.strip(), feedback_id),
            )
            if updated.rowcount != 1:
                raise ValueError("Phan hoi vua duoc duyet o phien khac")

    def list_feedback(self):
        return [
            dict(r)
            for r in self.connection.execute(
                "SELECT * FROM feedback ORDER BY created_at DESC,feedback_id"
            )
        ]

    def coverage(self):
        active = self.active_snapshot_id()
        return [
            dict(r)
            for r in self.connection.execute(
                """
            SELECT s.subject_id,s.name,s.course_code,
            COUNT(DISTINCT v.document_id) AS documents,
            COUNT(DISTINCT CASE WHEN sv.version_id IS NOT NULL THEN v.document_id END) AS active_documents,
            COUNT(DISTINCT CASE WHEN v.status='needs_review' THEN v.document_id END) AS needs_review
            FROM subjects s LEFT JOIN document_subjects ds USING(subject_id)
            LEFT JOIN document_versions v USING(document_id)
            LEFT JOIN snapshot_versions sv ON sv.version_id=v.version_id AND sv.snapshot_id=?
            GROUP BY s.subject_id ORDER BY s.name
        """,
                (active,),
            )
        ]

    def backup(self, output):
        """Bundle one SQLite point-in-time copy and every data artifact it references."""
        output = Path(output).resolve()
        if output.exists():
            raise FileExistsError("Khong ghi de ban sao luu")
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".backup-", dir=output.parent) as directory:
            base = Path(directory)
            copied_db = base / "app.sqlite3"
            with closing(sqlite3.connect(copied_db)) as target:
                self.connection.backup(target)
            root = self.path.parent
            paths = {self.path: copied_db}
            with closing(sqlite3.connect(copied_db)) as con:
                for (source,) in con.execute(
                    "SELECT immutable_path FROM document_versions WHERE immutable_path IS NOT NULL"
                ):
                    paths[Path(source)] = Path(source)
                for table in ("ingestion_artifacts", "snapshots"):
                    for (artifact,) in con.execute(f"SELECT artifact_path FROM {table}"):
                        for file in Path(artifact).rglob("*"):
                            if file.is_file():
                                paths[file] = file
            manifest = dict(schema=1, original_runtime=str(root), database=self.path.name, files={})
            archive = base / "state.zip"
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
                for original, content in sorted(paths.items()):
                    original = original.resolve()
                    if not original.is_relative_to(root):
                        raise ValueError(
                            "Artifact nam ngoai runtime; can dua ve runtime truoc khi backup"
                        )
                    relative = original.relative_to(root).as_posix()
                    data = content.read_bytes()
                    manifest["files"][relative] = hashlib.sha256(data).hexdigest()
                    z.writestr("state/" + relative, data)
                z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            archive.rename(output)
        return dict(output=str(output), files=len(manifest["files"]))


def restore_backup(archive, destination):
    """Restore to a NEW runtime, verify hashes, then rebind its absolute source pointers."""
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError("Chi khoi phuc vao thu muc moi")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".restore-", dir=destination.parent) as directory:
        stage = Path(directory) / "state"
        stage.mkdir()
        with zipfile.ZipFile(archive) as z:
            manifest = json.loads(z.read("manifest.json"))
            if manifest.get("schema") != 1:
                raise ValueError("Backup schema khong duoc ho tro")
            database_name = manifest.get("database", "")
            if (
                not database_name
                or Path(database_name).name != database_name
                or "/" in database_name
                or "\\" in database_name
                or ":" in database_name
            ):
                raise ValueError("Ten database backup khong hop le")
            for name, expected in manifest["files"].items():
                pure = PurePosixPath(name)
                if pure.is_absolute() or ".." in pure.parts or ":" in name or "\\" in name:
                    raise ValueError("Duong dan backup khong an toan")
                payload = z.read("state/" + name)
                if hashlib.sha256(payload).hexdigest() != expected:
                    raise ValueError("Checksum backup khong khop")
                target = stage / Path(*pure.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payload)
        original = manifest["original_runtime"]

        def remap(value):
            if isinstance(value, dict):
                return {k: remap(v) for k, v in value.items()}
            if isinstance(value, list):
                return [remap(v) for v in value]
            if isinstance(value, str) and value.startswith(Path(original).as_uri() + "/"):
                return destination.as_uri() + value[len(Path(original).as_uri()) :]
            if isinstance(value, str) and (
                value == original
                or value.startswith(original + "\\")
                or value.startswith(original + "/")
            ):
                return str(destination / Path(value).relative_to(Path(original)))
            return value

        # Rebind paths in copied artifacts, never in immutable PDFs or vector bytes.
        for path in stage.rglob("*"):
            if path.suffix not in (".json", ".jsonl"):
                continue
            if path.suffix == ".jsonl":
                rows = [
                    remap(json.loads(line))
                    for line in path.read_text(encoding="utf-8").splitlines()
                    if line.strip()
                ]
                path.write_text(
                    "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8",
                )
            else:
                path.write_text(
                    json.dumps(
                        remap(json.loads(path.read_text(encoding="utf-8"))),
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
        database = stage / manifest["database"]
        with closing(sqlite3.connect(database)) as con:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("SQLite backup khong toan ven")
            for table, column in [
                ("document_versions", "source_path"),
                ("document_versions", "immutable_path"),
                ("ingestion_artifacts", "artifact_path"),
                ("version_reviews", "artifact_path"),
                ("snapshots", "artifact_path"),
            ]:
                for rowid, value in con.execute(f"SELECT rowid,{column} FROM {table}").fetchall():
                    con.execute(
                        f"UPDATE {table} SET {column}=? WHERE rowid=?", (remap(value), rowid)
                    )
            tables = {
                r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            for table in ("query_runs", "messages"):  # messages exist from schema v4
                if table not in tables:
                    continue
                for rowid, value in con.execute(
                    f"SELECT rowid,result_json FROM {table}"
                ).fetchall():
                    con.execute(
                        f"UPDATE {table} SET result_json=? WHERE rowid=?",
                        (json.dumps(remap(json.loads(value)), ensure_ascii=False), rowid),
                    )
            for snapshot_id, artifact in con.execute(
                "SELECT snapshot_id,artifact_path FROM snapshots"
            ).fetchall():
                relative = Path(artifact).relative_to(destination)
                snapshot_dir = stage / relative
                checksum = hashlib.sha256((snapshot_dir / "chunks.jsonl").read_bytes()).hexdigest()
                con.execute(
                    "UPDATE snapshots SET chunks_sha256=? WHERE snapshot_id=?",
                    (checksum, snapshot_id),
                )
                metadata_path = snapshot_dir / "manifest.json"
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                metadata["chunks_sha256"] = checksum
                metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
                dense_metadata = snapshot_dir / "dense/metadata.json"
                if dense_metadata.exists():
                    metadata = json.loads(dense_metadata.read_text(encoding="utf-8"))
                    metadata["chunks_sha256"] = checksum
                    dense_metadata.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
            con.commit()
        stage.rename(destination)
    return destination / manifest["database"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    add = commands.add_parser("add-subject")
    add.add_argument("name")
    add.add_argument("--id", required=True)
    add.add_argument("--course-code")
    add.add_argument("--alias", action="append", default=[])
    commands.add_parser("list-subjects")
    backup = commands.add_parser("backup")
    backup.add_argument("--output", type=Path, required=True)
    restore = commands.add_parser("restore")
    restore.add_argument("--archive", type=Path, required=True)
    restore.add_argument("--destination", type=Path, required=True)
    with_args = parser.parse_args()
    if with_args.command == "restore":
        print(restore_backup(with_args.archive, with_args.destination))
        return
    with Storage(with_args.db) as store:
        if with_args.command == "add-subject":
            try:
                result = {
                    "subject_id": store.add_subject(
                        with_args.name, with_args.id, with_args.course_code, with_args.alias
                    )
                }
            except (ValueError, sqlite3.IntegrityError) as error:
                parser.error(str(error))
        elif with_args.command == "list-subjects":
            result = store.list_subjects()
        elif with_args.command == "backup":
            result = store.backup(with_args.output)
        else:
            result = {"database": str(with_args.db.resolve()), "schema_version": 3}
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
