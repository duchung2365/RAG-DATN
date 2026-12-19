"""P2/P3: quiz checks + mutation report, generation (offline and gated live), immutable
storage, server grading, rerun safety, Leitner schedule, stale sources, chat-to-quiz, progress.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import tempfile
import unicodedata
import unittest
from unittest.mock import patch

import m0_support as support
import retrieval
from edu import chat, generation, library, quality, quiz, review, text
from edu import quiz_checks as checks

NOW = datetime(2026, 12, 5, 8, 0, tzinfo=timezone.utc)


# A lecture-like document for the learning features: prose sentences and recurring terms,
# as in real slides. The research fixture (m0_support.CORPUS) stays untouched.
LECTURE = [
    "The Dijkstra algorithm computes shortest paths from one source vertex in a weighted graph.\n"
    "Every edge weight must be nonnegative for Dijkstra to return correct distances.",
    "Relaxation is the step that lowers a distance estimate along one edge of the graph.\n"
    "The Bellman-Ford algorithm relaxes every edge repeatedly and detects negative cycles.",
    "A minimum spanning tree connects all vertices of the graph with the smallest total weight.\n"
    "Kruskal and Prim are two greedy algorithms that build a minimum spanning tree.",
    "Kruskal sorts every edge by weight and uses a Union-Find structure to avoid cycles.\n"
    "The Union-Find structure merges two vertex sets in nearly constant amortized time.",
    "Prim grows the spanning tree from one vertex using a priority queue of candidate edges.\n"
    "The priority queue always returns the lightest edge that leaves the current tree.",
    "Breadth first search visits the vertices level by level using a FIFO queue structure.\n"
    "Depth first search uses a stack and records discovery and finishing times of vertices.",
    "A DAG is a directed graph that contains no directed cycle between its vertices.\n"
    "Topological sort orders the vertices of a DAG so that every edge points forward.",
    "Ford-Fulkerson finds a maximum flow by augmenting paths in the residual graph.\n"
    "The residual graph shows how much extra flow each edge of the network can carry.",
]


def build_learning_store(base):
    store, settings = support.build_store(base, dense=False)
    info = support.ingestion.ingest_one(
        store, support.make_pdf(Path(base) / "lecture.pdf", LECTURE), ["a"], "page-text"
    )
    store.review_version(info["version_id"], True, "Synthetic lecture fixture verified")
    retrieval.publish_corpus(store, [info["version_id"]])
    library._CACHE.clear()
    return store, settings


def graph_version(store):
    """The practice document of the learning tests (lecture.pdf, subject a, 8 pages)."""
    return next(d for d in library.documents(store, "a") if d["file"] == "lecture.pdf")


class Fresh(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store, self.settings = build_learning_store(self.tmp.name)
        self.graph = graph_version(self.store)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def make_quiz(self, n=3, **kwargs):
        kwargs.setdefault("live", False)
        quiz_id, report = quiz.generate(
            self.store, self.settings, n, version_ids=[self.graph["version_id"]], seed=7, **kwargs
        )
        return quiz_id, report


class ChecksAndMutations(unittest.TestCase):
    def test_code_layer_catches_every_code_fault_and_rejects_no_valid_fixture(self):
        report = quality.mutation_report()
        self.assertEqual(report["valid"]["false_reject_rate"], 0.0)
        for kind, row in report["mutations"].items():
            if row["expected_layer"].startswith("code"):
                with self.subTest(kind):
                    self.assertEqual(row["detection_rate"], 1.0)
        # Honest limit: an implausible but wrong distractor is invisible to code.
        self.assertEqual(report["mutations"]["implausible_distractor"]["detected"], 0)
        self.assertIn("not run", report["semantic_layer"])

    def test_quote_matching_survives_unicode_normalization_but_not_changed_marks(self):
        chunk = dict(chunk_id="c", page=1, version_id="v", text="Khóa chính xác định bản ghi.")
        item = dict(
            question="Thành phần nào xác định bản ghi?",
            options=["Khóa chính", "B", "C", "D"],
            answer_index=0,
            explanation="x",
            chunk_id="c",
            page=1,
            quote=unicodedata.normalize("NFD", "Khóa  chính xác định"),
        )
        self.assertTrue(checks.check_item(item, chunk, {"v"})["passed"])
        item["quote"] = "Khoa chinh xac dinh"  # marks removed = different text
        self.assertIn("quote_not_in_chunk", checks.check_item(item, chunk, {"v"})["errors"])


class QuizFlow(Fresh):
    def test_offline_quiz_is_scoped_stored_immutable_and_hides_answers_before_submit(self):
        quiz_id, report = self.make_quiz(3)
        self.assertEqual(report["accepted"], 3)
        self.assertEqual(report["generator"]["kind"], "offline_cloze")
        hidden = quiz.items(self.store, quiz_id)
        self.assertEqual(len(hidden), 3)
        for item in hidden:
            self.assertFalse({"answer_index", "explanation", "quote"} & set(item))
        revealed = quiz.items(self.store, quiz_id, reveal=True)
        self.assertTrue(all(r["version_id"] == self.graph["version_id"] for r in revealed))
        self.assertTrue(all(r["status"] == "accepted_structural" for r in revealed))

    def test_shortfall_is_reported_instead_of_lowering_the_bar(self):
        quiz_id, report = self.make_quiz(30)
        self.assertLess(report["accepted"], 30)
        self.assertIn("không hạ tiêu chuẩn", report["reason"])
        quiz_id, report = quiz.generate(
            self.store,
            self.settings,
            3,
            version_ids=[self.graph["version_id"]],
            page_range=(40, 50),
            live=False,
        )
        self.assertIsNone(quiz_id)

    def test_submission_is_graded_on_server_and_idempotent_under_rerun(self):
        quiz_id, _ = self.make_quiz(3)
        items = quiz.items(self.store, quiz_id, reveal=True)
        answers = {
            items[0]["item_version_id"]: items[0]["answer_index"],
            items[1]["item_version_id"]: (items[1]["answer_index"] + 1) % 4,
        }  # third left blank
        first = quiz.submit(self.store, quiz_id, "token-1", answers, NOW)
        again = quiz.submit(self.store, quiz_id, "token-1", answers, NOW)
        self.assertEqual(first, again)
        count = lambda t: self.store.connection.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # noqa: E731
        self.assertEqual((count("attempts"), count("attempt_answers")), (1, 3))
        self.assertEqual(count("review_events"), 2)  # two wrong; the correct one stays out
        result = quiz.attempt_result(self.store, first)
        self.assertEqual((result["score"], result["total"]), (1, 3))
        self.assertEqual([r["correct"] for r in result["items"]], [True, False, False])
        notebook = review.wrong_notebook(self.store)
        self.assertEqual(len(notebook), 2)
        with self.assertRaises(ValueError):
            quiz.submit(self.store, quiz_id, "token-2", {"not-an-item": 0}, NOW)

    def test_leitner_schedule_and_rerun_safety(self):
        quiz_id, _ = self.make_quiz(1)
        ref = quiz.items(self.store, quiz_id)[0]["item_version_id"]
        self.assertTrue(review.record(self.store, "quiz_item", ref, False, "e0", NOW))
        state = lambda: self.store.connection.execute(  # noqa: E731
            "SELECT box, due_at FROM review_state WHERE item_ref=?", (ref,)
        ).fetchone()
        self.assertEqual(state()["box"], 1)
        self.assertEqual(state()["due_at"], review.iso(NOW + timedelta(days=1)))
        boxes = []
        for n in range(1, 6):
            review.record(self.store, "quiz_item", ref, True, f"e{n}", NOW)
            boxes.append(state()["box"])
        self.assertEqual(boxes, [2, 3, 4, 5, 5])
        self.assertEqual(state()["due_at"], review.iso(NOW + timedelta(days=16)))
        self.assertFalse(review.record(self.store, "quiz_item", ref, False, "e5", NOW))
        self.assertEqual(state()["box"], 5)
        review.record(self.store, "quiz_item", ref, False, "e6", NOW)
        self.assertEqual(state()["box"], 1)
        self.assertEqual(len(review.queue(self.store, NOW)), 0)
        self.assertEqual(len(review.queue(self.store, NOW + timedelta(days=1))), 1)

    def test_withdrawn_source_makes_items_stale_and_blocks_new_generation(self):
        quiz_id, _ = self.make_quiz(2)
        items = quiz.items(self.store, quiz_id, reveal=True)
        quiz.submit(self.store, quiz_id, "t", {i["item_version_id"]: 9 for i in items}, NOW)
        conversation_result = chat.ask(
            self.store,
            self.settings,
            "Dijkstra",
            ["a"],
            False,
            "bm25",
            None,
            self.store.active_snapshot_id(),
        )
        retrieval.publish_corpus(
            self.store, remove_document=self.graph["document_id"], reason="retired"
        )
        library._CACHE.clear()
        self.assertEqual(library.source_status(self.store, self.graph["version_id"]), "withdrawn")
        self.assertTrue(all(i["stale"] for i in quiz.items(self.store, quiz_id)))
        later = NOW + timedelta(days=30)
        self.assertEqual(review.queue(self.store, later), [])
        self.assertEqual(review.summary(self.store, later)["stale"], 2)
        with self.assertRaises(ValueError):
            self.make_quiz(2)
        graph_ids = {
            r["chunk_id"]
            for r in conversation_result["evidence"]
            if r["version_id"] == self.graph["version_id"]
        }
        self.assertTrue(graph_ids)
        only_graph = dict(
            conversation_result,
            evidence=[r for r in conversation_result["evidence"] if r["chunk_id"] in graph_ids],
        )
        quiz_id, report = quiz.from_turn(self.store, self.settings, only_graph, live=False)
        self.assertIsNone(quiz_id)
        self.assertIn("không còn trong kho", report["reason"])
        # History keeps its original provenance.
        result = quiz.attempt_result(
            self.store,
            self.store.connection.execute("SELECT attempt_id FROM attempts").fetchone()[0],
        )
        self.assertTrue(all(r["version_id"] == self.graph["version_id"] for r in result["items"]))

    def test_chat_turn_evidence_becomes_a_quiz_without_new_retrieval(self):
        result = chat.ask(
            self.store,
            self.settings,
            "Dijkstra shortest path",
            ["a"],
            False,
            "bm25",
            None,
            self.store.active_snapshot_id(),
        )
        with patch.object(retrieval, "retrieve", side_effect=AssertionError("no retrieval")):
            quiz_id, report = quiz.from_turn(
                self.store, self.settings, result, n=2, seed=3, live=False
            )
        self.assertIsNotNone(quiz_id, report)
        allowed = {r["chunk_id"] for r in result["evidence"]}
        stored = quiz.items(self.store, quiz_id, reveal=True)
        self.assertTrue(all(r["chunk_id"] in allowed for r in stored))

    def test_progress_by_document_and_page_range_uses_real_attempts_only(self):
        self.assertEqual(review.progress(self.store, NOW), [])
        quiz_id, _ = self.make_quiz(3)
        items = quiz.items(self.store, quiz_id, reveal=True)
        quiz.submit(
            self.store, quiz_id, "p", {i["item_version_id"]: i["answer_index"] for i in items}, NOW
        )
        (row,) = review.progress(self.store, NOW)
        self.assertEqual((row["answered"], row["correct"], row["page_count"]), (3, 3, 8))
        self.assertEqual(row["pages_practiced"], len({i["page"] for i in items}))
        self.assertEqual(sum(r["answered"] for r in row["ranges"]), 3)


class LiveGeneration(Fresh):
    def fake_item(self, system, user):
        text = user.split("\n", 1)[1].rsplit("\n</tai_lieu>", 1)[0]
        sentence = text.split("\n")[0]
        return {
            "items": [
                dict(
                    question="Theo tài liệu, phát biểu nào được nêu trong đoạn?",
                    options=[sentence, "Sai một", "Sai hai", "Sai ba"],
                    answer_index=0,
                    explanation="Theo đoạn trích.",
                    quote=sentence,
                )
            ]
        }

    def test_live_generation_needs_owner_permission_in_config(self):
        env = {"OPENAI_API_KEY": "test-only", "EDURAG_LIVE_GENERATION": "1"}
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", env):
            config = Path(tmp) / "budget.json"
            with patch.object(generation, "CONFIG", config):
                self.assertFalse(generation.live_allowed(self.settings))  # no config file
                config.write_text('{"product_live_generation_permitted": false}', "utf-8")
                self.assertFalse(generation.live_allowed(self.settings))
                config.write_text('{"product_live_generation_permitted": true}', "utf-8")
                self.assertTrue(generation.live_allowed(self.settings))

    def test_product_cap_zero_blocks_live_generation_before_any_request(self):
        client = support.FakeClient({"unknown": [self.fake_item] * 10})
        with (
            patch.object(generation, "live_allowed", return_value=True),
            patch("edu.budget.daily_caps", return_value={"product": 0}),
        ):
            quiz_id, report = self.make_quiz(2, client=client, live=True)
        self.assertEqual(client.calls, [])
        self.assertEqual(report["live_attempt"]["accepted"], 0)  # nothing was sent
        self.assertEqual(report["generator"]["kind"], "offline_cloze")  # labelled fallback

    def test_live_items_get_semantic_proxy_status_and_provenance(self):
        verdict = dict(
            supported=True, single_correct=True, ambiguous=False, distractors_plausible=True
        )
        client = support.FakeClient({"unknown": [self.fake_item, verdict] * 4})
        with (
            patch.object(generation, "live_allowed", return_value=True),
            patch("edu.budget.daily_caps", return_value={"product": 100_000}),
            patch("edu.budget.total_caps", return_value={"product": 100_000}),
        ):
            quiz_id, report = self.make_quiz(2, client=client, live=True)
        self.assertIsNotNone(quiz_id, report)
        stored = quiz.items(self.store, quiz_id, reveal=True)
        self.assertTrue(all(r["status"] == "reviewed_automatic" for r in stored))
        generator = json.loads(
            self.store.connection.execute("SELECT generator_json FROM quiz_sets").fetchone()[0]
        )
        self.assertEqual(generator["kind"], "live")
        prompts = {support.sha(quiz.LIVE_SYSTEM), support.sha(quiz.SEMANTIC_SYSTEM)}
        self.assertEqual({c["system_sha"] for c in client.calls}, prompts)
        used = self.store.connection.execute(
            "SELECT settled_tokens, requests FROM usage_daily WHERE channel='product'"
        ).fetchone()
        self.assertEqual(used["requests"], len(client.calls))
        self.assertGreater(used["settled_tokens"], 0)


class OfflineCloze(unittest.TestCase):
    def chunks(self, lines):
        return [
            dict(chunk_id=f"c{p}", version_id="v", page=p, text=text)
            for p, text in enumerate(lines, 1)
        ]

    def test_repeated_slide_footer_never_becomes_a_question(self):
        footer = "IT4611 - Các hệ thống phân tán và Ứng dụng trong thực tế {}"
        terms = ["client-server", "peer-to-peer", "publish-subscribe", "round-robin", "two-phase"]
        items = list(
            quiz.offline_items(
                self.chunks(
                    footer.format(p)
                    + f"\nMô hình {term} được dùng để tổ chức các tiến trình trong hệ thống."
                    for p, term in enumerate(terms, 1)
                )
            )
        )
        self.assertTrue(items)
        self.assertTrue(all("IT4611" not in i["quote"] for i in items))

    def test_vietnamese_syllables_citations_and_table_rows_are_never_blanked(self):
        lines = [
            "Các dòng điện trong transistor được điều khiển bởi dòng điện ở cực gốc nhau.",
            "Microelectronics circuit analysis and design, 4th edition, Prentice Hall (2010).",
            "20160001 IT4866 20172 7 9 IT1110 Tin học đại cương 4 60 điểm",
            "6.7 CÁC THAO TÁC SOẠN SLIDE TRÌNH CHIẾU TRONG PHẦN MỀM TRÌNH DIỄN",
        ]
        lines.append(
            "Transistor npn và transistor pnp có cách phân cực diode khác nhau trong mạch."
        )
        items = list(quiz.offline_items(self.chunks(lines * 2)))
        for item in items:
            self.assertIn(item["quote"], (lines[0], lines[-1]))
            self.assertFalse({"circuit", "edition", "analysis", "IT1110"} & set(item["options"]))
            answer = item["options"][item["answer_index"]]
            self.assertIsNone(text.VIET_SYLLABLE.fullmatch(answer), answer)

    def test_answer_and_distractors_are_whole_terms_of_the_same_kind_and_not_near_copies(self):
        lines = [
            f"Bộ vi điều khiển {chip} được dùng trong bài thực hành về ngoại vi và ngắt."
            for chip in ("Cortex-M4", "CortexM4", "ESP-32", "AVR-8", "MSP-430", "PIC-16")
        ]
        items = list(quiz.offline_items(self.chunks(lines)))
        self.assertTrue(items)
        for item in items:
            answer = item["options"][item["answer_index"]]
            others = [o for o in item["options"] if o != answer]
            self.assertTrue(all(text.kind(o) == text.kind(answer) for o in others))
            self.assertFalse(any(text.near(o, answer) for o in others), item["options"])

    def test_vietnamese_phrases_must_not_cut_a_word(self):
        # "chế độ" recurs; "ở chế" only appears because of it, so it is never a term.
        self.assertIn("chế độ", text.cohesive_phrases(["ở chế độ khuếch đại"] * 2 + ["chế độ"]))
        self.assertNotIn("ở chế", text.cohesive_phrases(["ở chế độ khuếch đại"] * 2 + ["chế độ"]))
        self.assertNotIn("n đối", text.vi_phrases("n đối tượng"))  # single-letter syllable


if __name__ == "__main__":
    unittest.main()
