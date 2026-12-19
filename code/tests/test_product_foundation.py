"""P0/P1 product foundation: schema v4 + migration, BudgetGate, scope, persistent chat.

Synthetic corpus only (m0_support); network is blocked by conftest.
"""

from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import m0_support as support
import rag
import retrieval
import telemetry
from edu import chat, db, library
from edu.budget import BudgetGate
from errors import BudgetExceeded
from storage import Storage

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "c_golden.json"
CODE = Path(__file__).resolve().parents[1]


def downgrade_to_v3(path):
    """Turn a fresh (v4) test DB into the v3 layout the real runtime DB has."""
    with closing(sqlite3.connect(path)) as con, con:
        con.execute("DROP TRIGGER IF EXISTS quiz_item_versions_immutable")
        for table in reversed(db.V4_TABLES):
            con.execute(f"DROP TABLE IF EXISTS {table}")
        con.execute("PRAGMA user_version = 3")


class SharedStore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.store, cls.settings = support.build_store(cls.tmp.name)
        cls.labels = support.chunk_labels(cls.store)

    @classmethod
    def tearDownClass(cls):
        cls.store.close()
        cls.tmp.cleanup()


class SchemaAndMigration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_database_is_v4_and_existing_v3_is_not_auto_migrated(self):
        with Storage(self.base / "new.sqlite3") as store:
            self.assertTrue(db.is_v4(store))
        path = self.base / "old.sqlite3"
        Storage(path).close()
        downgrade_to_v3(path)
        with Storage(path) as store:
            self.assertEqual(db.schema_version(store.connection), 3)
            names = {r[0] for r in store.connection.execute("SELECT name FROM sqlite_master")}
            self.assertNotIn("messages", names)

    def test_migration_is_additive_verified_idempotent_and_reversible(self):
        store, _ = support.build_store(self.base)
        store.save_run("q", ["a"], store.active_snapshot_id(), {}, dict(status="x"))
        path, active = store.path, store.active_snapshot_id()
        store.close()
        downgrade_to_v3(path)
        with closing(sqlite3.connect(path)) as con, con:
            before = {
                t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in db.OLD_TABLES
            }
        report = db.migrate(path, self.base / "bk")
        self.assertEqual(report["status"], "migrated")
        self.assertEqual(report["counts"], before)
        self.assertEqual(report["active_snapshot"], active)
        self.assertTrue(Path(report["backup"]).is_file())
        self.assertEqual(db.migrate(path, self.base / "bk")["status"], "already_v4")
        with Storage(path) as store:
            self.assertTrue(db.is_v4(store))
            self.assertEqual(store.active_snapshot_id(), active)
            self.assertEqual(store.connection.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(
                store.connection.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0], 1
            )
        db.restore_from(report["backup"], path)
        with closing(sqlite3.connect(path)) as con, con:
            self.assertEqual(db.schema_version(con), 3)

    def test_migration_refuses_unknown_schema_and_rolls_back_on_failure(self):
        path = self.base / "x.sqlite3"
        sqlite3.connect(path).close()
        with self.assertRaises(ValueError):
            db.migrate(path, self.base / "bk")
        store, _ = support.build_store(self.base / "s")
        path = store.path
        store.close()
        downgrade_to_v3(path)
        with patch.object(db, "_counts", side_effect=[{"a": 1}, {"a": 2}]):
            with self.assertRaises(RuntimeError):
                db.migrate(path, self.base / "bk2")
        with closing(sqlite3.connect(path)) as con, con:
            self.assertEqual(db.schema_version(con), 3)
            names = {r[0] for r in con.execute("SELECT name FROM sqlite_master")}
            self.assertNotIn("messages", names)
        # Another session in the middle of a write: refuse, change nothing, leave no backup.
        with closing(sqlite3.connect(path, isolation_level=None)) as other:
            other.execute("BEGIN IMMEDIATE")
            with patch.object(db, "LOCK_TIMEOUT", 0.1), self.assertRaises(RuntimeError):
                db.migrate(path, self.base / "bk3")
            other.execute("ROLLBACK")
        self.assertFalse(any((self.base / "bk3").glob("*.sqlite3")))
        self.assertEqual(db.migrate(path, self.base / "bk3")["status"], "migrated")


class BudgetGateTests(SharedStore):
    def setUp(self):
        self.store.connection.execute("DELETE FROM usage_daily")
        self.store.connection.commit()

    def test_chat_request_is_blocked_before_sending_when_cap_is_reached(self):
        gate = BudgetGate(self.store, "qa", cap_tokens=50)
        client = support.FakeClient({"generate": [{"status": "answered", "answer": "x"}]})
        with telemetry.gated(gate), self.assertRaises(BudgetExceeded):
            rag.request_json(self.settings, [dict(role="user", content="hello")], 100, client)
        self.assertEqual(client.calls, [])
        self.assertTrue(gate.stopped)
        self.assertEqual(gate.usage()["stopped"], 1)

    def test_embedding_is_gated_and_settled_with_real_usage(self):
        gate = BudgetGate(self.store, "qa", cap_tokens=10_000)
        client = support.FakeClient()
        with telemetry.gated(gate):
            retrieval.embed_texts(["Dijkstra shortest path"], client)
        usage = gate.usage()
        self.assertEqual(usage["requests"], 1)
        self.assertEqual(usage["used"], len("Dijkstra shortest path") // 4 + 1)
        tiny = BudgetGate(self.store, "qa", cap_tokens=usage["used"])
        with telemetry.gated(tiny), self.assertRaises(BudgetExceeded):
            retrieval.embed_texts(["another query text"], client)
        self.assertEqual(len(client.embedding_calls), 1)

    def test_unknown_usage_is_charged_conservatively_and_in_flight_counts(self):
        first = BudgetGate(self.store, "qa", cap_tokens=1000)
        first.reserve("chat", 600)
        with Storage(self.store.path) as other:
            second = BudgetGate(other, "qa", cap_tokens=1000)
            with self.assertRaises(BudgetExceeded):
                second.reserve("chat", 600)  # first is still in flight
        first.settle("chat", None)
        usage = first.usage()
        self.assertEqual((usage["used"], usage["unknown_usage"]), (600, 1))
        first.reserve("chat", 100)
        first.settle("chat", dict(input=20, output=5, total=25, cached_input=0))
        self.assertEqual(first.usage()["used"], 625)

    def test_total_cap_spans_days_and_counts_in_flight_requests(self):
        days = iter(["2026-12-01", "2026-12-02", "2026-12-02"])
        clock = lambda: datetime.strptime(next(days), "%Y-%m-%d")  # noqa: E731
        gate = BudgetGate(self.store, "product", cap_tokens=500, total_cap_tokens=700, clock=clock)
        gate.reserve("chat", 400)
        gate.settle("chat", dict(input=300, output=100, total=400, cached_input=0))
        gate.reserve("chat", 250)  # day 2, in flight: 650 of 700 used
        with self.assertRaises(BudgetExceeded):
            gate.reserve("chat", 100)  # daily cap left (250), total cap not
        self.assertEqual(gate.total_used(), 650)
        self.assertEqual(gate.usage("2026-12-02")["remaining"], 50)

    def test_gate_does_not_change_reference_answers(self):
        golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
        for name, scenario in support.SCENARIOS.items():
            with self.subTest(name):
                gate = BudgetGate(self.store, "qa", cap_tokens=10**9)
                with telemetry.gated(gate):
                    observed = json.loads(
                        json.dumps(
                            support.observe(
                                self.store, self.settings, scenario, self.labels, instrument=True
                            )
                        )
                    )
                for key in ("chat_calls", "embedding_calls", "retrieve_calls"):
                    self.assertEqual(observed[key], golden[name][key])
                got, want = dict(observed["result"]), dict(golden[name]["result"])
                got.pop("keys"), want.pop("keys")
                self.assertEqual(got, want)
                self.assertEqual(gate.pending, [])

    def test_chat_service_reports_budget_stop_without_calling_the_pipeline(self):
        gate = BudgetGate(self.store, "qa")
        gate.reserve("chat", gate.cap - 10)
        gate.settle("chat", None)
        with patch.object(rag, "answer_question") as answer:
            result = chat.ask(
                self.store,
                self.settings,
                "q",
                None,
                True,
                "bm25",
                "Chuẩn",
                self.store.active_snapshot_id(),
            )
        answer.assert_not_called()
        self.assertEqual(result["status"], "budget_stop")
        self.assertIn("không phải do thiếu tài liệu", result["answer"])


class ScopeAndChat(SharedStore):
    def versions(self):
        docs = library.documents(self.store, "a")
        return {d["file"]: d["version_id"] for d in docs}

    def test_scope_to_one_document_excludes_the_other_document_of_the_same_subject(self):
        versions = self.versions()
        self.assertEqual(set(versions), {"graph.pdf", "tree.pdf"})
        for method in ("bm25", "hybrid", "dense"):
            with self.subTest(method):
                rows = retrieval.retrieve(
                    self.store,
                    "Dijkstra shortest path tree",
                    ["a"],
                    method,
                    5,
                    client=support.FakeClient(),
                    version_ids=[versions["tree.pdf"]],
                )
                self.assertTrue(rows)
                self.assertEqual({r["version_id"] for r in rows}, {versions["tree.pdf"]})
        rows = retrieval.retrieve(
            self.store,
            "Dijkstra",
            ["a"],
            "bm25",
            5,
            version_ids=[versions["graph.pdf"]],
            page_range=(2, 3),
        )
        self.assertTrue(rows and all(2 <= r["page"] <= 3 for r in rows))
        with self.assertRaises(ValueError):
            retrieval.retrieve(self.store, "x", ["a"], "bm25", 5, version_ids=["missing"])

    def test_ask_about_a_page_only_sees_that_document(self):
        versions = self.versions()
        args = (
            self.store,
            self.settings,
            "Dijkstra shortest path tree",
            ["a"],
            False,
            "bm25",
            "Chuẩn",
            self.store.active_snapshot_id(),
        )
        scoped = chat.ask(*args, version_ids=[versions["tree.pdf"]])
        self.assertTrue(scoped["retrieval_results"])
        self.assertEqual(
            {r["version_id"] for r in scoped["retrieval_results"]}, {versions["tree.pdf"]}
        )
        unscoped = chat.ask(*args)  # the scope does not leak into the next question
        self.assertIn(
            versions["graph.pdf"], {r["version_id"] for r in unscoped["retrieval_results"]}
        )

    def test_library_lists_documents_pages_and_source_status(self):
        docs = library.documents(self.store, "a")
        graph = next(d for d in docs if d["file"] == "graph.pdf")
        self.assertEqual(graph["page_count"], 8)
        self.assertIn(
            "Dijkstra", library.page_chunks(self.store, graph["version_id"], 2)[0]["text"]
        )
        self.assertEqual(library.source_status(self.store, graph["version_id"]), "active")
        self.assertEqual(library.source_status(self.store, "unknown"), "inactive")

    def test_conversation_persists_across_restart_and_history_respects_scope(self):
        conversation = chat.new_conversation(self.store)
        snapshot = self.store.active_snapshot_id()
        first = chat.ask(
            self.store, self.settings, "Dijkstra", ["a"], False, "bm25", None, snapshot
        )
        chat.save_turn(self.store, conversation, "Dijkstra", ["a"], None, first)
        chat.save_turn(self.store, conversation, "Kruskal", ["a"], None, first)
        with Storage(self.store.path) as reopened:
            turns = chat.load_turns(reopened, conversation)
            self.assertEqual([t["question"] for t in turns], ["Dijkstra", "Kruskal"])
            self.assertEqual(turns[0]["result"]["status"], "retrieved")
            listed = chat.list_conversations(reopened)
            self.assertEqual(listed[0]["title"], "Dijkstra")
        self.assertEqual(chat.recent_history(turns, ["a"], "Next"), ["Dijkstra", "Kruskal"])
        self.assertEqual(chat.recent_history(turns, ["b"], "Next"), [])

    def test_quiz_item_versions_are_immutable(self):
        con = self.store.connection
        snapshot = self.store.active_snapshot_id()
        version = self.versions()["graph.pdf"]
        with con:
            con.execute(
                "INSERT INTO quiz_sets VALUES('q','local','t','document','{}',?,'{}',1,1,'{}',"
                "CURRENT_TIMESTAMP)",
                (snapshot,),
            )
            con.execute("INSERT INTO quiz_items VALUES('i','q',1)")
            con.execute(
                "INSERT INTO quiz_item_versions(item_version_id,item_id,version_no,snapshot_id,"
                "version_id,version_sha256,document_id,source_file,page,chunk_id,quote,question,"
                "options_json,"
                "answer_index,explanation,status,checks_json,schema_version,generator_json) "
                "VALUES('v','i',1,?,?,'s','d','f.pdf',1,'c','q','Q','[]',0,'e','accepted_structural',"
                "'{}','1','{}')",
                (snapshot, version),
            )
        with self.assertRaises(sqlite3.DatabaseError):
            with con:
                con.execute("UPDATE quiz_item_versions SET answer_index=1")
        with con:
            con.execute("DELETE FROM quiz_item_versions")
            con.execute("DELETE FROM quiz_items")
            con.execute("DELETE FROM quiz_sets")


class ServiceIndependence(unittest.TestCase):
    def test_services_never_import_streamlit(self):
        code = (
            "import sys, pkgutil, importlib, edu\n"
            "for m in pkgutil.iter_modules(edu.__path__): importlib.import_module('edu.' + m.name)\n"
            "assert 'streamlit' not in sys.modules, 'streamlit imported'\n"
        )
        subprocess.run([sys.executable, "-c", code], cwd=CODE, check=True)


if __name__ == "__main__":
    unittest.main()
