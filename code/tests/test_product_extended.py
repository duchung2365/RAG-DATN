"""P4/P5: summaries, notes, flashcards, usage, and end-to-end UI journeys on the learning pages."""

from datetime import timedelta
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_product_learning import build_learning_store, graph_version
from edu import budget, chat, flashcards, library, notes, quiz, review, summary, usage

APP = str(Path(__file__).resolve().parents[1] / "app.py")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store, self.settings = build_learning_store(self.tmp.name)
        self.graph = graph_version(self.store)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()


class Services(Base):
    def test_summary_walks_the_range_in_order_cites_pages_and_caches(self):
        content, hit = summary.summarize(
            self.store, self.settings, self.graph["version_id"], (2, 5)
        )
        self.assertFalse(hit)
        self.assertEqual(content["generator"]["kind"], "offline_extractive")
        pages = [
            c["page"] for s in content["sections"] for p in s["points"] for c in p["citations"]
        ]
        self.assertEqual(pages, sorted(pages))
        self.assertTrue(set(pages) <= {2, 3, 4, 5})
        again, hit = summary.summarize(self.store, self.settings, self.graph["version_id"], (2, 5))
        self.assertTrue(hit)
        self.assertEqual(again, content)
        with self.assertRaises(ValueError):
            summary.summarize(self.store, self.settings, self.graph["version_id"], (1, 999))

    def test_flashcards_quote_the_source_and_enter_review(self):
        deck, report = flashcards.create(
            self.store, self.settings, self.graph["version_id"], (1, 8), n=5, live=False
        )
        self.assertIsNotNone(deck, report)
        cards = flashcards.cards(self.store, deck)
        self.assertEqual(len(cards), report["accepted"])
        texts = {
            r["chunk_id"]: r["text"]
            for r in library.page_chunks(self.store, self.graph["version_id"], cards[0]["page"])
        }
        self.assertIn(cards[0]["quote"], texts[cards[0]["chunk_id"]].replace("\n", " "))
        due = review.queue(self.store, kind="flashcard")
        self.assertEqual({e["ref"] for e in due}, {c["card_id"] for c in cards})

    def test_notes_store_answers_with_sources_and_search(self):
        result = dict(
            status="answered",
            answer="Dijkstra cần trọng số không âm.",
            evidence=[dict(file="graph.pdf", page=2, version="sha", chunk_id="c1")],
        )
        note_id = notes.from_answer(self.store, "Dijkstra cần gì?", result)
        with self.assertRaises(ValueError):
            notes.from_answer(self.store, "x", dict(status="insufficient_evidence", answer=""))
        (row,) = notes.list_notes(self.store, "trọng số")
        self.assertEqual(row["sources"][0]["page"], 2)
        self.assertEqual(notes.list_notes(self.store, "không có"), [])
        self.assertEqual(notes.delete(self.store, note_id), 1)

    def test_usage_reports_gate_totals_without_money(self):
        self.assertEqual(usage.daily(self.store), [])
        gate = budget.BudgetGate(self.store, "qa", cap_tokens=1000)
        gate.reserve("chat", 100)
        gate.settle("chat", dict(input=40, output=20, total=60, cached_input=0))
        (row,) = usage.daily(self.store)
        self.assertEqual((row["channel"], row["used"], row["requests"]), ("qa", 60, 1))
        self.assertNotIn("cost", " ".join(row))

    def test_offline_cards_skip_titles_openers_fragments_and_symbols(self):
        lines = [
            "Chương 6: Tính chịu lỗi trong hệ phân tán hiện đại",
            "Đây là tài liệu được biên soạn cho sinh viên năm nhất",
            "documents that are stored on the Internet and accessed",
            "Write retrieval statement in SQL: from simple queries to",
            "(u,v)  E: ta nói v kề với u trong đồ thị",
            "Kafka topic is a stream of records kept by the brokers.",
        ]
        rows = [dict(chunk_id=f"c{n}", page=n, version_id="v", text=t) for n, t in enumerate(lines)]
        cards = list(flashcards.offline_cards(rows))
        self.assertEqual([c["term"] for c in cards], ["Kafka topic"])
        self.assertTrue(flashcards.valid(cards[0], rows[-1]))  # quote still verbatim


class Journeys(Base):
    """AppTest journeys on a v4 copy: library, practice (no answer leak), review, progress, notes."""

    def app(self):
        from streamlit.testing.v1 import AppTest

        return AppTest.from_file(APP)

    def env(self):
        return patch.dict(
            os.environ,
            {
                "RAG_DATABASE": str(self.store.path),
                "RAG_RUNTIME": self.tmp.name,
                "OPENAI_API_KEY": "",
                "DEEPSEEK_API_KEY": "",
            },
        )

    def go(self, app, page):
        app.radio(key="page").set_value(page).run(timeout=30)
        self.assertEqual(len(app.exception), 0, [e.value for e in app.exception])
        return app

    def text(self, app):
        return " ".join(str(getattr(e, "value", "")) for e in app.main)

    def test_every_learning_page_renders_empty_states(self):
        with self.env():
            app = self.app().run(timeout=30)
            self.assertEqual(app.radio(key="page").value, "Tra cứu")
            for page in ("Thư viện", "Luyện tập", "Ôn tập", "Tiến độ", "Ghi chú"):
                with self.subTest(page):
                    self.go(app, page)
                    self.assertTrue(app.title and app.title[0].value)

    def test_practice_journey_hides_answers_until_submit_then_feeds_review(self):
        quiz_id, report = quiz.generate(
            self.store, self.settings, 3, version_ids=[self.graph["version_id"]], seed=7, live=False
        )
        revealed = quiz.items(self.store, quiz_id, reveal=True)
        with self.env():
            app = self.go(self.app().run(timeout=30), "Luyện tập")
            next(b for b in app.button if b.label == "Làm bài").click().run(timeout=30)
            page = self.text(app)
            self.assertNotIn("đáp án đúng", page)
            for item in revealed:
                self.assertNotIn(item["explanation"], page)
            # Answer the first item wrong, leave the rest blank.
            wrong = (revealed[0]["answer_index"] + 1) % 4
            app.radio(key=f"ans_{quiz_id}_{revealed[0]['item_version_id']}").set_value(wrong)
            next(b for b in app.button if b.label == "Nộp bài").click().run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(app.metric[0].value, f"0/{len(revealed)}")
            self.assertIn("đáp án đúng", self.text(app))
            self.go(app, "Ôn tập")
            # Wrong answers enter box 1, due tomorrow: tracked now, not yet due.
            self.assertEqual((app.metric[0].value, app.metric[1].value), ("0", str(len(revealed))))
            self.go(app, "Tiến độ")
            self.assertEqual(app.metric[1].value, str(len(revealed)))
        self.assertEqual(len(review.wrong_notebook(self.store)), len(revealed))

    def test_library_reader_summary_and_chat_actions(self):
        with self.env():
            app = self.go(self.app().run(timeout=30), "Thư viện")
            next(b for b in app.button if b.label == "Mở tài liệu").click().run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            next(b for b in app.button if b.label == "Tóm tắt khoảng trang").click().run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertIn("Offline", " ".join(c.value for c in app.caption))
            next(b for b in app.button if b.label == "Lưu tóm tắt vào ghi chú").click().run()
            self.assertEqual(len(notes.list_notes(self.store)), 1)
            # A persisted search turn offers "practice from this answer".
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
            conversation = chat.new_conversation(self.store)
            chat.save_turn(self.store, conversation, "Dijkstra shortest path", ["a"], None, result)
            app.session_state["active_chat"] = conversation
            self.go(app, "Tra cứu")
            next(
                b for b in app.button if b.label == "Tạo câu luyện tập từ câu trả lời này"
            ).click().run(timeout=30)
            self.assertEqual(len(app.exception), 0)
        (row,) = [q for q in quiz.list_quizzes(self.store) if q["origin"] == "chat"]
        self.assertGreater(row["accepted_n"], 0)

    def test_review_session_grades_due_items_and_cards_once_then_asks_ai(self):
        quiz_id, _ = quiz.generate(
            self.store, self.settings, 2, version_ids=[self.graph["version_id"]], seed=7, live=False
        )
        items = quiz.items(self.store, quiz_id, reveal=True)
        past = review.utcnow() - timedelta(days=2)  # wrong two days ago: due again today
        quiz.submit(self.store, quiz_id, "t", {i["item_version_id"]: None for i in items}, now=past)
        flashcards.create(self.store, self.settings, self.graph["version_id"], (1, 8), 2, False)
        due = review.queue(self.store)
        self.assertGreaterEqual(len(due), 3)
        events = "SELECT COUNT(*) FROM review_events"
        before = self.store.connection.execute(events).fetchone()[0]
        with self.env():
            app = self.go(self.app().run(timeout=30), "Ôn tập")
            for entry in due:
                if entry["kind"] == "quiz_item":
                    app.radio(key=f"rv_{entry['ref']}").set_value(entry["answer_index"]).run()
                    next(b for b in app.button if b.label == "Kiểm tra").click().run(timeout=30)
                else:
                    app.toggle(key=f"flip_{entry['ref']}").set_value(True).run()
                    next(b for b in app.button if b.label == "Nhớ rồi").click().run(timeout=30)
                self.assertEqual(len(app.exception), 0, [e.value for e in app.exception])
            app.run()  # a plain rerun must not grade anything again
            self.assertIn("Không còn mục nào cần ôn", self.text(app))
            after = self.store.connection.execute(events).fetchone()[0]
            self.assertEqual(after - before, len(due))
            self.assertEqual(review.queue(self.store), [])
            # Wrong notebook -> "Hỏi AI về câu này" opens Q&A with the question answered.
            app.tabs[1].run()
            next(b for b in app.button if b.label == "Hỏi AI về câu này").click().run(timeout=30)
            self.assertEqual(len(app.exception), 0, [e.value for e in app.exception])
            self.assertEqual(app.radio(key="page").value, "Tra cứu")
            self.assertTrue(
                any(
                    "Giải thích giúp tôi" in m.markdown[0].value
                    for m in app.chat_message
                    if m.markdown
                )
            )

    def test_notes_page_adds_searches_and_deletes(self):
        with self.env():
            app = self.go(self.app().run(timeout=30), "Ghi chú")
            app.text_input[0].set_value("Dijkstra")
            app.text_area[0].set_value("Chỉ dùng khi trọng số không âm.")
            next(b for b in app.button if b.label == "Lưu").click().run(timeout=30)
            self.assertEqual(len(notes.list_notes(self.store)), 1)
            app.text_input(key="note_query").set_value("không âm").run()
            self.assertIn("Dijkstra", self.text(app))
            next(b for b in app.button if b.label == "Xóa").click().run(timeout=30)
            self.assertEqual(notes.list_notes(self.store), [])


if __name__ == "__main__":
    unittest.main()
