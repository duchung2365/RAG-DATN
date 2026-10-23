from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from storage import Storage


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.db = self.base / "metadata.sqlite3"
        self.store = Storage(self.db)
        self.store.add_subject("Môn A", "subject-a", aliases=["Subject A"])
        self.store.add_subject("Môn B", "subject-b")
        self.pdf = self.base / "sample.pdf"
        self.pdf.write_bytes(b"%PDF-test-metadata-only")

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_persistence_and_stable_subject_id(self):
        with Storage(self.db) as reopened:
            rows = reopened.list_subjects()
            self.assertEqual(rows[0]["subject_id"], "subject-a")
            self.assertEqual(rows[0]["aliases"], ["Subject A"])
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.add_subject("Duplicate", "subject-a")

    def test_duplicate_content_links_subjects_without_duplicate_versions(self):
        first = self.store.register_document(self.pdf, ["subject-a"])
        moved = self.base / "renamed.pdf"
        moved.write_bytes(self.pdf.read_bytes())
        second = self.store.register_document(moved, ["subject-b"])
        self.assertEqual(first["document_id"], second["document_id"])
        self.assertEqual(first["version_id"], second["version_id"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(len(self.store.list_versions()), 1)
        self.assertEqual([r["document_count"] for r in self.store.list_subjects()], [1, 1])

    def test_invalid_subject_does_not_leave_partial_document(self):
        with self.assertRaises(ValueError):
            self.store.register_document(self.pdf, ["unknown"])
        self.assertEqual(self.store.list_versions(), [])
        self.assertEqual(
            self.store.connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0], 0
        )

    def test_failed_replacement_preserves_previous_processed_version(self):
        original = self.store.register_document(self.pdf, ["subject-a"])
        self.store.set_version_status(original["version_id"], "processing")
        self.store.set_version_status(original["version_id"], "processed")
        self.pdf.write_bytes(b"%PDF-new-version")
        replacement = self.store.register_document(self.pdf, ["subject-a"], original["document_id"])
        self.assertNotEqual(original["version_id"], replacement["version_id"])
        self.store.set_version_status(replacement["version_id"], "processing")
        self.store.set_version_status(replacement["version_id"], "failed", "Extraction failed")
        rows = {row["version_id"]: row for row in self.store.list_versions()}
        self.assertEqual(rows[original["version_id"]]["status"], "processed")
        self.assertEqual(rows[replacement["version_id"]]["status"], "failed")

    def test_status_cannot_skip_processing_or_activate(self):
        version = self.store.register_document(self.pdf, ["subject-a"])["version_id"]
        for status in ["processed", "active", "failed"]:
            with self.assertRaises(ValueError):
                self.store.set_version_status(version, status)
        self.store.set_version_status(version, "processing")
        with self.assertRaises(ValueError):
            self.store.set_version_status(version, "failed")
        self.assertEqual(self.store.list_versions()[0]["status"], "processing")


if __name__ == "__main__":
    unittest.main()
