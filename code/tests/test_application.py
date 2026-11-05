"""Lifecycle, snapshot, model-contract and UI integration checks; never call paid APIs."""

import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import tempfile

from config import Settings
import evaluate
import ingestion
import rag
import retrieval
from storage import Storage


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.store = Storage(self.base / "app.sqlite3")
        self.store.add_subject("Subject A", "a")
        self.store.add_subject("Subject B", "b")
        self.settings = Settings(self.store.path, self.base, top_k=5)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def pdf(self, name, text):
        path = self.base / name
        pdf = ingestion.load_pymupdf()
        with pdf.open() as doc:
            doc.new_page().insert_text((50, 100), text)
            doc.save(path)
        return path

    def ingest(self, path, subject="a", document_id=None):
        return ingestion.ingest_one(self.store, path, [subject], "page-text", document_id)

    def approve(self, info):
        self.store.review_version(
            info["version_id"], True, "Verified native text, source and offsets"
        )

    def publish(self, text="Dijkstra shortest path nonnegative weights", subject="a", name="a.pdf"):
        info = self.ingest(self.pdf(name, text), subject)
        self.approve(info)
        retrieval.publish_corpus(self.store, [info["version_id"]])
        return info

    def test_unreviewed_versions_never_enter_snapshot_and_failed_publish_keeps_pointer(self):
        first = self.publish()
        old = self.store.active_snapshot_id()
        other = self.ingest(self.pdf("other.pdf", "tree forest cycle"), "b")
        with self.assertRaisesRegex(ValueError, "duyet"):
            retrieval.publish_corpus(self.store, [other["version_id"]])
        self.assertEqual(self.store.active_snapshot_id(), old)
        self.assertEqual(retrieval.retrieve(self.store, "forest", ["b"]), [])
        with self.assertRaises(ValueError):
            self.store.review_version(first["version_id"], False, "unapprove active")

    def test_scope_multi_subject_and_removal_preserve_old_snapshot(self):
        first = self.publish()
        self.publish("Dijkstra graph search", "b", "b.pdf")
        old = self.store.active_snapshot_id()
        self.assertEqual(
            {r["subject_ids"][0] for r in retrieval.retrieve(self.store, "Dijkstra", ["b"])}, {"b"}
        )
        self.assertEqual(len(retrieval.retrieve(self.store, "Dijkstra", ["a", "b"])), 2)
        self.assertEqual(retrieval.retrieve(self.store, "Dijkstra", []), [])
        with self.assertRaises(ValueError):
            retrieval.retrieve(self.store, "Dijkstra", ["missing"])
        retrieval.publish_corpus(self.store, remove_document=first["document_id"], reason="retired")
        self.assertEqual(retrieval.retrieve(self.store, "Dijkstra", ["a"]), [])
        self.assertEqual(len(retrieval.retrieve(self.store, "Dijkstra", ["a"], snapshot_id=old)), 1)
        self.assertTrue(
            Path(self.store.get_version(first["version_id"])["immutable_path"]).is_file()
        )

    def test_source_replacement_old_citations_and_active_version_are_stable(self):
        first = self.publish()
        original = self.base / "a.pdf"
        original.unlink()
        new_path = self.pdf("a.pdf", "Bellman Ford allows negative edges")
        second = self.ingest(new_path, document_id=first["document_id"])
        self.assertNotEqual(first["version_id"], second["version_id"])
        self.assertEqual(len(retrieval.retrieve(self.store, "Dijkstra", ["a"])), 1)
        self.approve(second)
        retrieval.publish_corpus(self.store, [second["version_id"]])
        self.assertEqual(retrieval.retrieve(self.store, "Dijkstra", ["a"]), [])
        self.assertEqual(len(retrieval.retrieve(self.store, "Bellman", ["a"])), 1)

    def test_concurrent_publication_is_rejected(self):
        self.publish()
        snapshot = self.store.get_snapshot()
        with self.assertRaisesRegex(ValueError, "thay doi"):
            self.store.publish_snapshot("conflict", self.base / "conflict", "hash", {}, {}, None)
        self.assertEqual(self.store.active_snapshot_id(), snapshot["snapshot_id"])

    def test_corrupt_artifact_offset_or_source_cannot_be_approved(self):
        info = self.ingest(self.pdf("a.pdf", "Evidence for offset checking"))
        path = Path(info["artifact_path"]) / "chunks.jsonl"
        row = json.loads(path.read_text(encoding="utf-8").strip())
        row["char_end"] += 4
        path.write_text(json.dumps(row) + "\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.approve(info)
        self.assertIsNone(self.store.active_snapshot_id())

    def test_empty_image_only_artifact_cannot_be_approved(self):
        pdf = ingestion.load_pymupdf()
        path = self.base / "empty.pdf"
        with pdf.open() as doc:
            doc.new_page()
            doc.save(path)
        info = self.ingest(path)
        with self.assertRaises(ValueError):
            self.approve(info)

    def test_reingest_same_bytes_reuses_artifact_and_adds_scope_only_after_publication(self):
        first = self.publish()
        second = self.ingest(self.base / "a.pdf", "b")
        self.assertTrue(second["reused"])
        self.assertEqual(retrieval.retrieve(self.store, "Dijkstra", ["b"]), [])
        retrieval.publish_corpus(self.store, [first["version_id"]])
        self.assertEqual(len(retrieval.retrieve(self.store, "Dijkstra", ["b"])), 1)

    def test_rrf_counts_ranks_not_incomparable_scores_and_is_deterministic(self):
        a, b = dict(chunk_id="a", score=100), dict(chunk_id="b", score=0.3)
        result = retrieval.reciprocal_rank_fusion([[a, b], [b, a]])
        self.assertEqual([r["chunk_id"] for r in result], ["a", "b"])
        self.assertAlmostEqual(result[0]["score"], 1 / 61 + 1 / 62)

    def test_rerank_reorders_only_supplied_candidates_and_keeps_accounting(self):
        rows = [
            dict(chunk_id="a", text="Index", score=0.9),
            dict(chunk_id="b", text="Direct evidence", score=0.5),
        ]
        calls = []
        response = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"order":[2,1]}'))],
            model="rerank-version",
            usage=SimpleNamespace(model_dump=lambda: dict(total_tokens=50)),
        )
        client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda **kw: (calls.append(kw), response)[1])
            )
        )
        ranked, info = retrieval.rerank("question", rows, client=client)
        self.assertEqual([r["chunk_id"] for r in ranked], ["b", "a"])
        self.assertIs(ranked[0], rows[1])
        self.assertEqual([r["chunk_id"] for r in rows], ["a", "b"])
        self.assertEqual(info["model"], "rerank-version")
        self.assertEqual(info["usage"], dict(total_tokens=50))
        data = json.loads(calls[0]["messages"][1]["content"])
        self.assertEqual(set(data), {"question", "candidates"})
        self.assertEqual(
            data["candidates"], [dict(id=1, text="Index"), dict(id=2, text="Direct evidence")]
        )

    def test_rerank_rejects_bad_permutations_and_sanitizes_api_failure(self):
        rows = [dict(chunk_id="a", text="a"), dict(chunk_id="b", text="b")]
        for content in (
            '{"order":[1,1]}',
            '{"order":[1]}',
            '{"order":[1,3]}',
            '{"order":[true,2]}',
            '{"order":["1",2]}',
            "[]",
            "null",
            "{",
            None,
        ):
            with self.subTest(content=content):
                response = SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
                )
                client = SimpleNamespace(
                    chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: response))
                )
                with self.assertRaisesRegex(ValueError, "hoan vi"):
                    retrieval.rerank("q", rows, client=client)

        def fail(**kwargs):
            raise RuntimeError("SECRET_KEY raw API body")

        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fail)))
        with self.assertRaises(RuntimeError) as error:
            retrieval.rerank("q", rows, client=client)
        self.assertNotIn("SECRET_KEY", str(error.exception))
        self.assertTrue(retrieval.rerank("q", [], client=client)[1]["skipped"])
        self.assertEqual(retrieval.rerank("q", rows[:1], client=client)[0], rows[:1])

    def test_rerank_evaluation_pairs_baseline_and_candidate_without_labels_in_prompt(self):
        self.publish()
        row = retrieval.retrieve(self.store, "Dijkstra", ["a"])[0]
        rows = [dict(row, chunk_id=str(i), page=i, text=f"Candidate {i}") for i in range(1, 11)]
        dataset = dict(
            version="debug-fixture",
            questions=[
                dict(
                    question_id="P",
                    split="debug",
                    question="Dijkstra",
                    subject_ids=["a"],
                    answerable=True,
                    reference_answer="SECRET_REFERENCE",
                    evidence_groups=[[dict(sha256=row["version"], page=6)]],
                )
            ],
        )
        calls = []
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content='{"order":[6,1,2,3,4,5,7,8,9,10]}'))
            ],
            model="fake-rerank",
            usage=None,
        )
        client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda **kw: (calls.append(kw), response)[1])
            )
        )
        with patch.object(evaluate, "retrieve", return_value=rows):
            report = evaluate.evaluate(
                self.store,
                dataset,
                method="hybrid",
                rerank_model="gpt-4o-mini",
                rerank_client=client,
            )
        run = report["runs"][0]
        self.assertEqual(run["baseline_metrics"]["recall_at_5"], 0)
        self.assertAlmostEqual(run["baseline_metrics"]["mrr_at_10"], 1 / 6)
        self.assertEqual(run["metrics"]["recall_at_5"], 1)
        self.assertEqual(run["metrics"]["mrr_at_10"], 1)
        self.assertEqual([r["page"] for r in run["baseline_retrieved"]], list(range(1, 11)))
        self.assertEqual({r["chunk_id"] for r in run["retrieved"]}, {r["chunk_id"] for r in rows})
        self.assertNotIn("SECRET_REFERENCE", json.dumps(calls))
        self.assertIn("baseline_latency_ms", run)
        self.assertIn("latency_ms", run["rerank"])
        with self.assertRaisesRegex(ValueError, "debug/dev"):
            evaluate.evaluate(self.store, dataset, split="test", rerank_model="gpt-4o-mini")

    def test_rag_reranks_ten_candidates_before_topk_context_and_persists_config(self):
        from dataclasses import replace

        self.publish()
        row = retrieval.retrieve(self.store, "Dijkstra", ["a"])[0]
        rows = [dict(row, chunk_id=str(i), text=f"Candidate {i}") for i in range(1, 11)]
        response = SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content='{"order":[6,1,2,3,4,5,7,8,9,10]}'))
            ],
            model="rerank-version",
            usage=None,
        )
        rerank_client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: response))
        )
        with patch.object(retrieval, "retrieve", return_value=rows) as get_rows:
            result = rag.answer_question(
                self.store,
                "Dijkstra",
                ["a"],
                generate=True,
                settings=replace(self.settings, top_k=2),
                rerank_model="gpt-4o-mini",
                rerank_client=rerank_client,
                model_client=self.fake_model()(dict(status="answered", answer="Answer [E1]")),
            )
        self.assertEqual(get_rows.call_args.args[4], 10)
        self.assertEqual(result["status"], "answered")
        self.assertEqual([r["chunk_id"] for r in result["retrieval_results"]], ["6", "1"])
        self.assertEqual(result["evidence"][0]["evidence_id"], "E1")
        self.assertEqual(result["evidence"][0]["text"], "Candidate 6")
        self.assertLessEqual(result["context_tokens"], self.settings.context_tokens)
        saved = self.store.get_run(result["run_id"])
        self.assertEqual(json.loads(saved["config_json"])["rerank_candidates"], 10)
        self.assertEqual(
            saved["result"]["rerank"]["candidate_chunk_ids"], [str(i) for i in range(1, 11)]
        )

    def test_failed_rag_rerank_stops_generation_instead_of_falling_back(self):
        self.publish()
        with (
            patch.object(retrieval, "rerank", side_effect=ValueError("Invalid permutation")),
            patch.object(rag, "generate_answer") as generate,
        ):
            result = rag.answer_question(
                self.store, "Dijkstra", ["a"], generate=True, rerank_model="gpt-4o-mini"
            )
        generate.assert_not_called()
        self.assertEqual(result["status"], "service_error")
        self.assertEqual(result["citations"], [])

    def test_answer_rerank_grading_records_latency_and_rejects_test_split(self):
        self.publish()
        case = dict(
            question_id="D",
            split="debug",
            question="Dijkstra",
            subject_ids=["a"],
            answerable=True,
            reference_answer="Nonnegative",
            evidence_groups=[],
        )
        report = evaluate.grade_answers(
            self.store,
            dict(version="fixture", questions=[case]),
            settings=self.settings,
            model_client=self.fake_model()(dict(status="answered", answer="Nonnegative [E1]")),
            judge_client=self.fake_judge([]),
            rerank_model="gpt-4o-mini",
        )
        grade = report["grades"][0]
        self.assertEqual(grade["verdict"], "grounded")
        self.assertTrue(grade["rerank"]["skipped"])
        self.assertGreaterEqual(grade["latency_ms"], 0)
        self.assertGreaterEqual(grade["judge_latency_ms"], 0)
        self.assertEqual(report["rerank_model"], "gpt-4o-mini")
        self.assertEqual(report["prompt_version"], rag.PROMPT_VERSION)
        with self.assertRaisesRegex(ValueError, "debug/dev"):
            evaluate.grade_answers(
                self.store, dict(questions=[case]), split="test", rerank_model="gpt-4o-mini"
            )

    def test_dense_and_hybrid_use_same_snapshot_and_scope(self):
        first = self.publish()
        second = self.ingest(self.pdf("b.pdf", "Graph tree algorithm"), "b")
        self.approve(second)

        def create(**kwargs):
            rows = []
            for n, text in enumerate(kwargs["input"]):
                vector = [0.0] * retrieval.EMBEDDING_DIMENSIONS
                vector[0 if "Dijkstra" in text else 1] = 1.0
                rows.append(SimpleNamespace(index=n, embedding=vector))
            return SimpleNamespace(data=rows)

        client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
        retrieval.publish_corpus(self.store, [second["version_id"]], with_dense=True, client=client)
        dense = retrieval.retrieve(self.store, "Dijkstra", ["b"], "dense", client=client)
        self.assertEqual(dense[0]["version_id"], second["version_id"])
        hybrid = retrieval.retrieve(self.store, "Dijkstra", ["a"], "hybrid", client=client)
        self.assertEqual(hybrid[0]["version_id"], first["version_id"])
        path = Path(self.store.get_snapshot()["artifact_path"]) / "dense/index.faiss"
        path.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            retrieval.retrieve(self.store, "Dijkstra", method="hybrid", client=client)

    def test_context_budget_refusal_citation_validation_and_sanitized_api_error(self):
        self.publish()
        retrieved = rag.answer_question(self.store, "Dijkstra", ["a"], settings=self.settings)
        self.assertEqual(retrieved["status"], "retrieved")
        self.assertEqual(retrieved["evidence"][0]["evidence_id"], "E1")
        self.assertEqual(
            rag.answer_question(self.store, "unseen-word", ["a"])["status"], "no_evidence"
        )

        def client(payload):
            response = SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))],
                usage=None,
                model="fake",
            )
            return SimpleNamespace(
                chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs: response))
            )

        valid = rag.answer_question(
            self.store,
            "Dijkstra",
            ["a"],
            generate=True,
            settings=self.settings,
            model_client=client(dict(status="answered", answer="Nonnegative weights [E1].")),
        )
        self.assertEqual(valid["status"], "answered")
        invalid = rag.answer_question(
            self.store,
            "Dijkstra",
            ["a"],
            generate=True,
            settings=self.settings,
            model_client=client(dict(status="answered", answer="Invented source [E99].")),
        )
        self.assertEqual(invalid["status"], "service_error")
        refusal = rag.answer_question(
            self.store,
            "Dijkstra",
            ["a"],
            generate=True,
            settings=self.settings,
            model_client=client(dict(status="insufficient_evidence", answer="unsupported essay")),
        )
        self.assertEqual(refusal["status"], "insufficient_evidence")
        self.assertNotIn("essay", refusal["answer"])
        with patch.dict(os.environ, {}, clear=True):
            missing = rag.answer_question(
                self.store, "Dijkstra", ["a"], generate=True, settings=self.settings
            )
        self.assertEqual(missing["status"], "service_error")

        def fail(**kwargs):
            raise RuntimeError("SECRET_KEY response body")

        failing = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fail)))
        result = rag.answer_question(
            self.store,
            "Dijkstra",
            ["a"],
            generate=True,
            settings=self.settings,
            model_client=failing,
        )
        self.assertNotIn("SECRET_KEY", json.dumps(result))

    def test_blocked_citations_log_reasons_and_usage_without_rejected_text(self):
        from dataclasses import replace

        self.publish()
        cases = (
            ("REJECTED_TEXT", ["missing_citation", "uncited_paragraph"]),
            ("REJECTED_TEXT [E99]", ["unknown_citation"]),
            ("  ", ["empty_answer", "missing_citation"]),
            ("Valid [E1]\n\nREJECTED_TEXT", ["uncited_paragraph"]),
            ("REJECTED_TEXT https://example.test [E1]", ["forbidden_link"]),
            ("REJECTED_TEXT file:private [E1]", ["forbidden_link"]),
            ("REJECTED_TEXT C:\\private [E1]", ["forbidden_link"]),
            ("REJECTED_TEXT https://example.test [E99]", ["unknown_citation", "forbidden_link"]),
        )
        usage = dict(prompt_tokens=25, completion_tokens=10, total_tokens=35)
        for provider in ("openai", "deepseek"):
            for answer, errors in cases:
                with self.subTest(provider=provider, errors=errors, answer=answer):
                    response = SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                message=SimpleNamespace(
                                    content=json.dumps(dict(status="answered", answer=answer))
                                )
                            )
                        ],
                        usage=SimpleNamespace(model_dump=lambda: usage.copy()),
                        model="returned-model-version",
                    )
                    client = SimpleNamespace(
                        chat=SimpleNamespace(
                            completions=SimpleNamespace(create=lambda **kwargs: response)
                        )
                    )
                    result = rag.answer_question(
                        self.store,
                        "Dijkstra",
                        ["a"],
                        generate=True,
                        settings=replace(self.settings, generation_provider=provider),
                        model_client=client,
                    )
                    saved = self.store.get_run(result["run_id"])["result"]
                    for value in (result, saved):
                        self.assertEqual(value["status"], "service_error")
                        self.assertEqual(value["validation_errors"], errors)
                        self.assertEqual(value["usage"], usage)
                        self.assertEqual(value["model"], "returned-model-version")
                        self.assertEqual(value["citations"], [])
                        self.assertNotIn("REJECTED_TEXT", json.dumps(value))
                        self.assertNotIn("example.test", json.dumps(value))

    def test_answer_evaluation_preserves_block_diagnostics_and_skips_judge(self):
        self.publish()
        dataset = dict(
            version="debug-fixture",
            questions=[
                dict(
                    question_id="D1",
                    split="debug",
                    question="Dijkstra",
                    subject_ids=["a"],
                    answerable=True,
                    evidence_groups=[[dict(sha256="sha", page=1)]],
                )
            ],
        )
        with patch.object(evaluate, "judge_answer") as judge:
            report = evaluate.grade_answers(
                self.store,
                dataset,
                settings=self.settings,
                model_client=self.fake_model()(dict(status="answered", answer="Rejected [E99]")),
            )
        judge.assert_not_called()
        entry = report["grades"][0]
        self.assertEqual(entry["validation_errors"], ["unknown_citation"])
        self.assertEqual(entry["model"], "fake-gen")
        self.assertEqual(entry["usage"], {})
        self.assertEqual(
            self.store.get_run(entry["run_id"])["result"]["validation_errors"], ["unknown_citation"]
        )
        self.assertFalse(entry["graded"])
        self.assertEqual(report["summary"]["not_sent"], 1)
        self.assertIsNone(report["summary"]["grounded_rate"])

    def test_generation_provider_uses_matching_client_kwargs_and_key(self):
        from dataclasses import replace

        self.publish()
        calls = []

        def client(payload):
            response = SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))],
                usage=None,
                model="fake",
            )
            return SimpleNamespace(
                chat=SimpleNamespace(
                    completions=SimpleNamespace(
                        create=lambda **kwargs: (calls.append(kwargs), response)[1]
                    )
                )
            )

        openai = rag.answer_question(
            self.store,
            "Dijkstra",
            ["a"],
            generate=True,
            settings=replace(self.settings, model="gpt-4o-mini"),
            model_client=client(dict(status="answered", answer="Nonnegative weights [E1].")),
        )
        self.assertEqual(openai["status"], "answered")
        kwargs = calls[0]
        self.assertNotIn("extra_body", kwargs)
        self.assertEqual(kwargs["model"], "gpt-4o-mini")

        deepseek = replace(self.settings, generation_provider="deepseek", model="deepseek-flash")
        with patch.dict(os.environ, {}, clear=True):
            owned = rag.answer_question(
                self.store, "Dijkstra", ["a"], generate=True, settings=deepseek
            )
        self.assertEqual(owned["status"], "service_error")
        self.assertEqual(owned["answer"], "Chua co DEEPSEEK_API_KEY trong moi truong khoi chay")
        with patch.dict(os.environ, {}, clear=True):
            missing_openai = rag.answer_question(
                self.store, "Dijkstra", ["a"], generate=True, settings=self.settings
            )
        self.assertEqual(missing_openai["status"], "service_error")
        self.assertEqual(
            missing_openai["answer"], "Chua co OPENAI_API_KEY trong moi truong khoi chay"
        )
        with self.assertRaisesRegex(ValueError, "khong ho tro"):
            rag.generate_answer(
                "Dijkstra",
                "",
                [],
                replace(self.settings, generation_provider="mistral"),
                client(dict(status="answered", answer="x")),
            )

    def test_cli_provider_selects_matching_default_or_configured_model(self):
        for configured, selected, expected in (
            ("openai", "deepseek", "deepseek-flash"),
            ("deepseek", "openai", "gpt-4o-mini"),
        ):
            for custom in (False, True):
                with self.subTest(configured=configured, selected=selected, custom=custom):
                    env = {"RAG_GENERATION_PROVIDER": configured}
                    if custom:
                        env.update(OPENAI_MODEL="custom-openai", DEEPSEEK_MODEL="custom-deepseek")
                    with (
                        patch.dict(os.environ, env, clear=True),
                        patch(
                            "sys.argv", ["rag.py", "question", "--generate", "--provider", selected]
                        ),
                        patch.object(rag, "Storage"),
                        patch.object(rag, "answer_question", return_value={}) as answer,
                        patch("builtins.print"),
                    ):
                        rag.main()
                    settings = answer.call_args.kwargs["settings"]
                    self.assertEqual(settings.generation_provider, selected)
                    self.assertEqual(settings.model, f"custom-{selected}" if custom else expected)

    def test_judge_malformed_responses_are_grading_gaps(self):
        for content in ("[]", "null", '"text"', "42", "{", None):
            with self.subTest(content=content):
                response = SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
                )
                client = SimpleNamespace(
                    chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **k: response))
                )
                grade = evaluate.judge_answer(
                    dict(answerable=True, question="q"),
                    dict(status="answered", answer="a", evidence=[]),
                    self.settings,
                    client=client,
                )
                self.assertFalse(grade["graded"])
                self.assertEqual(grade["verdict"], "judge_error")

    def fake_model(self):
        def client(payload):
            response = SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))],
                usage=None,
                model="fake-gen",
            )
            return SimpleNamespace(
                chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs: response))
            )

        return client

    def fake_judge(self, calls):
        def create(**kwargs):
            prompt = kwargs["messages"][1]["content"]
            calls.append(prompt)
            refusal = "invented_answer" in prompt
            payload = dict(
                verdict="appropriate_refusal" if refusal else "grounded",
                citation_support={"E1": "supports"},
                reason="r",
            )
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))]
            )

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    def test_judge_answer_validates_verdict_and_citation_support(self):
        self.publish()
        result = rag.answer_question(self.store, "Dijkstra", ["a"])
        case = dict(answerable=True, question="Dijkstra")
        ok = evaluate.judge_answer(
            case,
            dict(status="answered", answer="x [E1]", evidence=result["evidence"]),
            self.settings,
            client=self.fake_judge([]),
        )
        self.assertEqual(ok["verdict"], "grounded")
        self.assertTrue(ok["graded"])
        self.assertIn("E1", ok["citation_support"])

    def test_judge_answer_returns_judge_error_on_invalid_or_failing_call(self):
        self.publish()
        case = dict(answerable=True, question="Dijkstra")
        base = dict(status="answered", answer="x [E1]", evidence=[])

        def out_of_set():
            payload = json.dumps(dict(verdict="nonsense"))
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=payload))]
            )

        out_of_set_client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **k: out_of_set()))
        )
        error = evaluate.judge_answer(case, base, self.settings, client=out_of_set_client)
        self.assertEqual(error["verdict"], "judge_error")
        self.assertFalse(error["graded"])

        def raise_now(**kwargs):
            raise RuntimeError("boom")

        failing_client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=raise_now))
        )
        error2 = evaluate.judge_answer(case, base, self.settings, client=failing_client)
        self.assertEqual(error2["verdict"], "judge_error")
        self.assertNotIn("boom", json.dumps(error2))

    def test_grade_answers_grades_generated_answers_and_marks_unanswerable_runs(self):
        self.publish()
        dataset = dict(
            version="t",
            questions=[
                dict(
                    question_id="A1",
                    split="debug",
                    subject_ids=["a"],
                    answerable=True,
                    reference_answer="nonnegative",
                    question="Dijkstra",
                    evidence_groups=[[dict(sha256="sha", page=1)]],
                ),
                dict(
                    question_id="A2",
                    split="debug",
                    subject_ids=["a"],
                    answerable=True,
                    reference_answer="x",
                    question="zzz-no-match",
                    evidence_groups=[],
                ),
                dict(
                    question_id="N1",
                    split="debug",
                    subject_ids=["a"],
                    answerable=False,
                    reference_answer="insufficient input",
                    question="Dijkstra",
                    evidence_groups=[],
                ),
            ],
        )
        judge_calls = []
        report = evaluate.grade_answers(
            self.store,
            dataset,
            "debug",
            "bm25",
            settings=self.settings,
            model_client=self.fake_model()(
                dict(status="answered", answer="Nonnegative weights [E1].")
            ),
            judge_client=self.fake_judge(judge_calls),
        )
        by_id = {g["question_id"]: g for g in report["grades"]}
        self.assertEqual(by_id["A1"]["verdict"], "grounded")
        self.assertEqual(by_id["A1"]["citation_support"]["E1"], "supports")
        self.assertIn("retrieval", by_id["A1"])
        self.assertEqual(by_id["A2"]["answer_status"], "no_evidence")
        self.assertFalse(by_id["A2"]["graded"])
        self.assertIsNone(by_id["A2"]["verdict"])
        self.assertEqual(by_id["N1"]["verdict"], "appropriate_refusal")
        self.assertEqual(report["summary"]["questions"], 3)
        self.assertEqual(report["summary"]["graded"], 2)
        self.assertEqual(report["summary"]["judge_errors"], 0)
        self.assertEqual(len(judge_calls), 2)
        self.assertTrue(any("invented_answer" in c for c in judge_calls))

    def test_grade_answers_without_keys_marks_service_error_not_a_grade(self):
        self.publish()
        dataset = dict(
            version="t",
            questions=[
                dict(
                    question_id="A1",
                    split="debug",
                    subject_ids=["a"],
                    answerable=True,
                    reference_answer="nonnegative",
                    question="Dijkstra",
                    evidence_groups=[[dict(sha256="sha", page=1)]],
                ),
            ],
        )
        with patch.dict(os.environ, {}, clear=True):
            report = evaluate.grade_answers(
                self.store, dataset, "debug", "bm25", settings=self.settings
            )
        entry = report["grades"][0]
        self.assertEqual(entry["answer_status"], "service_error")
        self.assertFalse(entry["graded"])
        self.assertIsNone(entry["verdict"])

    def test_feedback_review_requires_evidence_and_never_modifies_corpus(self):
        self.publish()
        before = self.store.active_snapshot_id()
        run = rag.answer_question(self.store, "Dijkstra", ["a"])
        feedback_id = self.store.submit_feedback(run["run_id"], "wrong_answer", "Needs correction")
        with self.assertRaises(ValueError):
            self.store.review_feedback(feedback_id, True, "verified")
        self.store.review_feedback(feedback_id, False, "No evidence supplied")
        self.assertEqual(self.store.active_snapshot_id(), before)
        self.assertEqual(self.store.list_feedback()[0]["status"], "rejected")

    def test_recall_requires_all_evidence_groups_and_no_answer_is_excluded(self):
        a = dict(version="sha", page=1, region="whole_page", text="first")
        groups = [[dict(sha256="sha", page=1)], [dict(sha256="sha", page=2)]]
        score = evaluate.score_retrieval([a], groups)
        self.assertEqual(score["recall_at_5"], 0.5)
        self.assertEqual(score["mrr_at_10"], 1)
        self.assertIsNone(evaluate.score_retrieval([], [])["recall_at_5"])

    def test_new_layout_for_same_bytes_requires_a_new_artifact_review(self):
        first = self.publish()
        old = self.store.active_snapshot_id()
        new = ingestion.ingest_one(self.store, self.base / "a.pdf", ["a"], "slides-2x2")
        self.assertEqual(first["version_id"], new["version_id"])
        self.assertFalse(self.store.artifact_approved(new["version_id"], new["artifact_path"]))
        with self.assertRaisesRegex(ValueError, "Artifact"):
            retrieval.publish_corpus(self.store, [new["version_id"]])
        self.assertEqual(self.store.active_snapshot_id(), old)
        self.approve(new)
        retrieval.publish_corpus(self.store, [new["version_id"]])
        self.assertNotEqual(self.store.active_snapshot_id(), old)

    def test_source_http_serves_only_hash_named_pdfs(self):
        import urllib.request
        import urllib.error
        from app import source_server

        info = self.publish()
        version = self.store.get_version(info["version_id"])
        server = source_server(str(self.base / "sources"))
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            with urllib.request.urlopen(f"{base}/{version['checksum']}.pdf") as response:
                self.assertEqual(response.headers["Content-Type"], "application/pdf")
                self.assertEqual(response.read(), Path(version["immutable_path"]).read_bytes())
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(base + "/../app.sqlite3")
            Path(version["immutable_path"]).write_bytes(b"tampered")
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(f"{base}/{version['checksum']}.pdf")
            self.assertEqual(error.exception.code, 409)
        finally:
            server.shutdown()
            server.server_close()

    def test_streamlit_search_and_feedback_use_shared_backend(self):
        from streamlit.testing.v1 import AppTest

        self.publish()
        with patch.dict(
            os.environ, {"RAG_DATABASE": str(self.store.path), "RAG_RUNTIME": str(self.base)}
        ):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(
                timeout=30
            )
            next(t for t in app.text_area if t.label == "Câu hỏi").set_value("Dijkstra")
            next(b for b in app.button if b.label == "Tìm kiếm").click().run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            result = app.session_state["result"]
            self.assertEqual(result["status"], "retrieved")
            self.assertEqual(self.store.get_run(result["run_id"])["query"], "Dijkstra")
            next(t for t in app.text_area if t.label == "Nội dung góp ý").set_value(
                "Helpful source"
            )
            next(b for b in app.button if b.label == "Gửi góp ý").click().run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(self.store.list_feedback()[0]["status"], "pending")

    def test_backup_restore_preserves_snapshot_provenance_and_approvals(self):
        from storage import restore_backup

        self.publish()
        report = self.store.backup(self.base / "backup.zip")
        self.assertGreater(report["files"], 4)
        restored = restore_backup(self.base / "backup.zip", self.base / "restored")
        with Storage(restored) as store:
            rows = retrieval.retrieve(store, "Dijkstra", ["a"])
            self.assertEqual(len(rows), 1)
            self.assertTrue(Path(rows[0]["source_path"]).is_relative_to(restored.parent))
            version_id = rows[0]["version_id"]
            self.assertTrue(store.artifact_approved(version_id, store.artifact_for(version_id)))
            self.assertFalse(ingestion.validate_artifact(store.artifact_for(version_id))["errors"])
            retrieval.publish_corpus(store, [version_id])
        with self.assertRaises(FileExistsError):
            restore_backup(self.base / "backup.zip", self.base / "restored")

    def test_restore_rejects_path_traversal_and_does_not_leave_destination(self):
        import zipfile
        from storage import restore_backup

        archive = self.base / "bad.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr(
                "manifest.json",
                json.dumps(
                    dict(
                        schema=1,
                        original_runtime=str(self.base),
                        database="app.sqlite3",
                        files={"../escape.pdf": "bad"},
                    )
                ),
            )
        with self.assertRaises(ValueError):
            restore_backup(archive, self.base / "restored")
        self.assertFalse((self.base / "restored").exists())

    def test_benchmark_refuses_paraphrase_families_across_splits(self):
        self.publish()
        case = dict(
            question_id="a",
            split="debug",
            family="same-concept",
            question="q",
            subject_ids=["a"],
            answerable=False,
            evidence_groups=[],
        )
        dataset = dict(version="x", questions=[case, dict(case, question_id="b", split="test")])
        with self.assertRaisesRegex(ValueError, "nhieu split"):
            evaluate.evaluate(self.store, dataset)

    def test_streamlit_app_runs_without_api_keys(self):
        from streamlit.testing.v1 import AppTest

        with patch.dict(
            os.environ, {"RAG_DATABASE": str(self.store.path), "RAG_RUNTIME": str(self.base)}
        ):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(
                timeout=30
            )
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(app.title[0].value, "Tra cứu học liệu")
            self.assertEqual(len(app.dataframe), 0)
            self.assertFalse(any(c.label == "Sinh câu trả lời bằng DeepSeek" for c in app.checkbox))
            app.radio(key="page").set_value("Quản lý").run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertGreater(len(app.dataframe), 0)


if __name__ == "__main__":
    unittest.main()
