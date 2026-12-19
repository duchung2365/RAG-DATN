"""P4/P5: summaries, notes, flashcards, usage, and end-to-end UI journeys on the learning pages."""

from contextlib import ExitStack
from datetime import timedelta
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import m0_support as support
import retrieval
from test_product_learning import build_learning_store, graph_version
from edu import (
    budget,
    chat,
    flashcards,
    generation,
    quality,
    library,
    notes,
    quiz,
    review,
    summary,
    usage,
)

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


class Evaluation(Base):
    def test_batch_rechecks_every_citation_reports_latency_and_spends_no_tokens(self):
        doc = self.graph
        manifest = [dict(version_sha256=doc["version_sha256"], title=doc["title"], pages=8)]
        report, samples = quality.offline_batch(self.store, self.settings, manifest, n=3)
        totals = report["totals"]
        self.assertGreater(totals["quiz_accepted"], 0)
        self.assertEqual(totals["quiz_citations_ok"], totals["quiz_accepted"])
        self.assertEqual(totals["summary_citations_ok"], totals["summary_points"])
        self.assertEqual(totals["cards_citations_ok"], totals["cards_accepted"])
        self.assertEqual(report["product_tokens"], 0)
        self.assertEqual(set(report["documents"][0]["latency_ms"]), {"quiz", "summary", "cards"})
        self.assertTrue(all(s["reviewer_verdict"] is None for s in samples))
        picked = quality.select_batch(self.store, min_pages=1, exclude={doc["version_sha256"]})
        self.assertNotIn(doc["version_sha256"], {d["version_sha256"] for d in picked})


class StaleSources(Base):
    def test_withdrawn_source_stales_cards_and_cached_summaries(self):
        vid = self.graph["version_id"]
        deck, _ = flashcards.create(self.store, self.settings, vid, (1, 8), 2, live=False)
        summary.summarize(self.store, self.settings, vid, (1, 8))  # cached while active
        retrieval.publish_corpus(
            self.store, remove_document=self.graph["document_id"], reason="retired"
        )
        library._CACHE.clear()
        self.assertTrue(all(c["stale"] for c in flashcards.cards(self.store, deck)))
        later = review.utcnow() + timedelta(days=30)
        self.assertEqual(review.queue(self.store, later, kind="flashcard"), [])  # never due
        with self.assertRaises(ValueError):  # the cache is not served for a retired source
            summary.summarize(self.store, self.settings, vid, (1, 8))
        with self.assertRaises(ValueError):
            flashcards.create(self.store, self.settings, vid, (1, 8), 2, live=False)


class LegacyEncoding(Base):
    def test_tcvn3_documents_are_quarantined_from_every_generator(self):
        rows = [
            dict(
                version_id="old", file="c04.pdf", text="®ã, ta cã thÓ nhËn ®Þnh ®­îc c¸c ca sö dông"
            ),
            dict(version_id="new", file="ok.pdf", text="Trường áp dụng chế độ học theo tín chỉ."),
        ]
        kept, files = library.quarantine(rows)
        self.assertEqual(([r["file"] for r in kept], files), (["ok.pdf"], ["c04.pdf"]))
        vid = self.graph["version_id"]
        with patch("edu.library.legacy_encoded", return_value=True):
            quiz_id, report = quiz.generate(self.store, self.settings, 2, version_ids=[vid])
            deck, card_report = flashcards.create(self.store, self.settings, vid, (1, 8), 2)
            with self.assertRaises(ValueError):
                summary.summarize(self.store, self.settings, vid, (1, 8))
        self.assertEqual((quiz_id, deck), (None, None))
        self.assertIn("TCVN3", report["reason"])
        self.assertIn("TCVN3", card_report["reason"])


class LiveWithFakeProvider(Base):
    """Live paths with a scripted provider: no network, every request through the gate."""

    def live(self, script):
        client = support.FakeClient({"unknown": script})
        context = ExitStack()
        context.enter_context(patch.object(generation, "live_allowed", return_value=True))
        context.enter_context(patch("edu.budget.daily_caps", return_value={"product": 200_000}))
        context.enter_context(patch("edu.budget.total_caps", return_value={"product": 200_000}))
        return client, context

    def charged(self):
        return self.store.connection.execute(
            "SELECT requests, settled_tokens, reserved_tokens FROM usage_daily "
            "WHERE channel='product'"
        ).fetchone()

    def test_live_summary_keeps_only_cited_points_and_charges_every_request(self):
        def reply(system, user):
            return {
                "points": [
                    dict(text="Ý có nguồn.", evidence=["E1"]),
                    dict(text="Ý bịa không nguồn.", evidence=[]),
                    dict(text="Ý dẫn mã lạ.", evidence=["E99"]),
                ]
            }

        client, context = self.live([reply] * 20)
        with context:
            content, _ = summary.summarize(
                self.store,
                self.settings,
                self.graph["version_id"],
                (1, 8),
                live=True,
                client=client,
            )
        points = [p for s in content["sections"] for p in s["points"]]
        self.assertEqual(content["generator"]["kind"], "live")
        self.assertEqual({p["text"] for p in points}, {"Ý có nguồn."})
        self.assertTrue(all(p["citations"] for p in points))
        requests, settled, reserved = self.charged()
        self.assertEqual((requests, reserved), (len(client.calls), 0))
        self.assertGreater(settled, 0)

    def test_live_summary_partial_failure_is_not_cached_and_total_failure_falls_back(self):
        client, context = self.live([support.ProviderFailure("down")] * 20)
        with context:
            content, _ = summary.summarize(
                self.store,
                self.settings,
                self.graph["version_id"],
                (1, 8),
                live=True,
                client=client,
            )
        self.assertEqual(content["generator"]["kind"], "offline_extractive")  # labelled fallback
        self.assertGreater(content["live_failed_batches"], 0)
        rows = self.store.connection.execute("SELECT generator_json FROM summaries").fetchall()
        self.assertTrue(all("offline" in r[0] for r in rows))  # the failed live run is not cached

    def test_live_cards_reject_unquoted_or_injected_cards(self):
        def reply(system, user):
            sentence = user.split("\n")[1].split(". ")[0]
            return {
                "cards": [
                    dict(term="Thật", definition="định nghĩa có nguồn", quote=sentence),
                    dict(term="Bịa", definition="không có trong tài liệu", quote="Câu không có."),
                ]
            }

        client, context = self.live([reply] * 20)
        with context:
            deck, report = flashcards.create(
                self.store, self.settings, self.graph["version_id"], (1, 8), 3, True, client
            )
        self.assertEqual(report["generator"]["kind"], "live")
        self.assertEqual({c["term"] for c in flashcards.cards(self.store, deck)}, {"Thật"})
        self.assertGreater(report["rejected"], 0)

    def test_live_failures_fall_back_offline_with_a_label(self):
        client, context = self.live([support.ProviderFailure("down")] * 40)
        with context:
            deck, report = flashcards.create(
                self.store, self.settings, self.graph["version_id"], (1, 8), 2, True, client
            )
            quiz_id, quiz_report = quiz.generate(
                self.store,
                self.settings,
                2,
                version_ids=[self.graph["version_id"]],
                seed=7,
                live=True,
                client=client,
            )
        self.assertEqual(report["generator"]["kind"], "offline_definition")
        self.assertEqual(report["live_attempt"]["accepted"], 0)
        self.assertEqual(quiz_report["generator"]["kind"], "offline_cloze")
        self.assertIsNotNone(quiz_id)

    def test_semantic_check_failure_never_accepts_an_unchecked_item(self):
        item = dict(
            question="Theo tài liệu, thuật toán nào tìm đường đi ngắn nhất?",
            options=["Dijkstra", "Kruskal", "Prim", "Ford-Fulkerson"],
            answer_index=0,
            explanation="Theo đoạn trích.",
        )

        def generate(system, user):
            return {"items": [dict(item, quote=user.split("\n")[1].split(". ")[0])]}

        client, context = self.live([generate, support.ProviderFailure("down")] * 12)
        with context:
            _, report = quiz.generate(
                self.store,
                self.settings,
                2,
                version_ids=[self.graph["version_id"]],
                seed=7,
                live=True,
                client=client,
            )
        self.assertIn("semantic_unavailable", report["live_attempt"]["rejected"])
        self.assertEqual(report["generator"]["kind"], "offline_cloze")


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

    def test_full_learning_loop_from_library_to_weak_range_practice(self):
        """J6: Library -> summary -> quiz -> grade + explanation -> review -> progress ->
        re-practice the weak page range, in one session."""
        with self.env():
            app = self.go(self.app().run(timeout=30), "Thư viện")
            app.button(key=f"open_{self.graph['version_id']}").click().run(timeout=30)
            next(b for b in app.button if b.label == "Tóm tắt khoảng trang").click().run(timeout=30)
            self.assertIn("Offline", " ".join(c.value for c in app.caption))
            next(b for b in app.button if b.label == "Tạo đề luyện tập").click().run(timeout=30)
            next(b for b in app.button if b.label == "Tạo đề").click().run(timeout=30)
            next(b for b in app.button if b.label == "Làm bài ngay").click().run(timeout=30)
            self.assertEqual(len(app.exception), 0, [e.value for e in app.exception])
            (quiz_id,) = [q["quiz_id"] for q in quiz.list_quizzes(self.store)]
            items = quiz.items(self.store, quiz_id, reveal=True)
            for item in items:  # every answer wrong
                key = f"ans_{quiz_id}_{item['item_version_id']}"
                app.radio(key=key).set_value((item["answer_index"] + 1) % 4)
            next(b for b in app.button if b.label == "Nộp bài").click().run(timeout=30)
            self.assertIn("Giải thích", self.text(app))
            self.go(app, "Ôn tập")
            self.assertEqual(app.metric[1].value, str(len(items)))  # all wrong items scheduled
            self.go(app, "Tiến độ")
            self.assertIn("Phần cần luyện lại", self.text(app))
            next(b for b in app.button if b.label == "Luyện lại phần này").click().run(timeout=30)
            self.assertEqual(len(app.exception), 0, [e.value for e in app.exception])
            self.assertEqual(app.radio(key="page").value, "Luyện tập")
            weak = quiz.list_quizzes(self.store)[0]
            shortfall = f"Đã tạo {weak['accepted_n']}/5 câu" in " ".join(
                c.value for c in app.caption
            )
            self.assertEqual(shortfall, weak["accepted_n"] < 5)  # a short quiz says so
        titles = [q["title"] for q in quiz.list_quizzes(self.store)]
        self.assertEqual(len(titles), 2)
        self.assertTrue(any(t.startswith("Luyện lại") for t in titles), titles)

    def test_notes_page_adds_searches_and_deletes(self):
        with self.env():
            app = self.go(self.app().run(timeout=30), "Ghi chú")
            app.text_input(key="note_title").set_value("Dijkstra")
            # A body copied from a PDF with an image link must render literally (no fetch).
            app.text_area[0].set_value("Chỉ dùng khi trọng số không âm. ![t](http://x.test/t.png)")
            next(b for b in app.button if b.label == "Lưu").click().run(timeout=30)
            self.assertEqual(len(notes.list_notes(self.store)), 1)
            app.text_input(key="note_query").set_value("không âm").run()
            self.assertIn("Dijkstra", self.text(app))
            bodies = [m.value for m in app.markdown if "http" in m.value]
            self.assertTrue(bodies)
            self.assertTrue(all("![" not in b and "](" not in b for b in bodies), bodies)
            next(b for b in app.button if b.label == "Xóa").click().run(timeout=30)
            self.assertEqual(notes.list_notes(self.store), [])


if __name__ == "__main__":
    unittest.main()
