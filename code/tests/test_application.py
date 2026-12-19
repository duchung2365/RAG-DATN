"""Lifecycle, snapshot, model-contract and UI integration checks; never call paid APIs."""

import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import tempfile
import shutil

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

    def scanned_pdf(self, name, text, mixed=False):
        pdf = ingestion.load_pymupdf()
        path = self.base / name
        with pdf.open() as source:
            page = source.new_page(width=500, height=220)
            page.insert_text((30, 70), text, fontsize=22)
            bitmap = page.get_pixmap(dpi=180).tobytes("png")
        with pdf.open() as doc:
            page = doc.new_page(width=500, height=400)
            page.insert_image(pdf.Rect(0, 160, 500, 380), stream=bitmap)
            if mixed:
                page.insert_text((30, 60), "Native heading remains unchanged", fontsize=16)
            doc.save(path)
        return path

    def test_auto_ocr_mixed_review_and_immutable_artifacts(self):
        path = self.scanned_pdf("mixed.pdf", "Input and Output", mixed=True)
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        native = ingestion.ingest_one(self.store, path, ["a"], "page-text", ocr="off")
        info = self.ingest(path)
        self.assertFalse(info["reused"])
        artifact = Path(info["artifact_path"])
        rows = [
            json.loads(line)
            for line in (artifact / "regions.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        self.assertEqual(rows[0]["text"], "Native heading remains unchanged")
        ocr = [r for r in rows if r.get("text_origin") == "ocr"]
        self.assertTrue(ocr)
        self.assertIn("Input", " ".join(r["text"] for r in ocr))
        self.assertTrue(all(r["bbox"][1] >= 160 for r in ocr))
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), checksum)
        self.assertEqual(ingestion.validate_artifact(artifact)["errors"], [])
        self.assertTrue(self.ingest(path)["reused"])
        with self.assertRaisesRegex(ValueError, "OCR"):
            self.approve(info)
        old = (artifact / "regions.jsonl").read_bytes()
        for row in ocr:
            edited = ingestion.review_ocr_region(
                self.store,
                info["version_id"],
                row["page"],
                row["region"],
                "Input and Output verified",
                "Compared with source image",
            )
        self.assertEqual((artifact / "regions.jsonl").read_bytes(), old)
        self.assertNotEqual(edited, artifact)
        self.assertTrue(Path(native["artifact_path"]).is_dir())
        self.assertIn("verified", (edited / "chunks.jsonl").read_text(encoding="utf-8"))
        self.approve(info)

    def test_auto_ocr_image_only_exclusion_cannot_approve_empty(self):
        info = self.ingest(self.scanned_pdf("scan.pdf", "Hello OCR"))
        artifact = Path(info["artifact_path"])
        rows = [
            json.loads(line)
            for line in (artifact / "regions.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        ocr = [r for r in rows if r.get("text_origin") == "ocr"]
        self.assertTrue(ocr)
        for row in ocr:
            ingestion.review_ocr_region(
                self.store,
                info["version_id"],
                row["page"],
                row["region"],
                row["text"],
                "Decorative image excluded",
                exclude=True,
            )
        with self.assertRaisesRegex(ValueError, "chunk"):
            self.approve(info)

    def test_native_title_does_not_require_ocr(self):
        with patch.object(ingestion, "ocr_page_regions", wraps=ingestion.ocr_page_regions):
            info = self.ingest(self.pdf("title.pdf", "Short title"))
        self.assertFalse(info["summary"]["ocr_enabled"])

    def test_ocr_failure_preserves_processed_artifact(self):
        path = self.scanned_pdf("failure.pdf", "Scan text", mixed=True)
        info = ingestion.ingest_one(self.store, path, ["a"], "page-text", ocr="off")
        self.approve(info)
        original = self.store.artifact_for(info["version_id"])
        with patch.object(ingestion, "ocr_page_regions", side_effect=RuntimeError("OCR failed")):
            with self.assertRaisesRegex(RuntimeError, "OCR failed"):
                self.ingest(path)
        self.assertEqual(self.store.artifact_for(info["version_id"]), original)
        self.assertEqual(self.store.get_version(info["version_id"])["status"], "processed")

    def test_native_gate_never_approves_automatic_ocr(self):
        path = self.scanned_pdf("gate.pdf", "Read image text", mixed=True)
        info = self.ingest(path)
        plan = self.base / "plan.json"
        plan.write_text(
            json.dumps(
                dict(
                    schema=1,
                    documents=[
                        dict(source="datamonhoc/gate.pdf", subject_ids=["a"], layout="page-text")
                    ],
                )
            ),
            encoding="utf-8",
        )
        with patch.object(ingestion, "ingest_one", return_value=info):
            report = ingestion.import_corpus(self.store, plan, review_native=True)
        self.assertFalse(report[0]["accepted"])
        self.assertEqual(self.store.get_version(report[0]["version_id"])["status"], "needs_review")

    def test_streamlit_ocr_region_review_flow(self):
        from streamlit.testing.v1 import AppTest

        info = self.ingest(self.scanned_pdf("ui.pdf", "Hello OCR"))
        original = self.store.artifact_for(info["version_id"])
        with patch.dict(
            os.environ,
            {
                "RAG_DATABASE": str(self.store.path),
                "RAG_RUNTIME": str(self.base),
                "OPENAI_API_KEY": "",
                "DEEPSEEK_API_KEY": "",
            },
        ):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(
                timeout=30
            )
            app.radio(key="page").set_value("Quản lý").run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertTrue(any("vùng cần đối chiếu" in item.value for item in app.info))
            next(
                item for item in app.text_input if item.label == "Ghi chú đối chiếu vùng OCR"
            ).set_value("Matched source image").run()
            next(item for item in app.button if item.label == "Xác nhận chữ của vùng").click().run(
                timeout=30
            )
            self.assertEqual(len(app.exception), 0)
        self.assertNotEqual(self.store.artifact_for(info["version_id"]), original)
        self.approve(info)

    def publish(self, text="Dijkstra shortest path nonnegative weights", subject="a", name="a.pdf"):
        info = self.ingest(self.pdf(name, text), subject)
        self.approve(info)
        retrieval.publish_corpus(self.store, [info["version_id"]])
        return info

    def reviewed_package(self, info):
        target = Path(tempfile.mkdtemp(dir=self.base))
        original = self.store.artifact_for(info["version_id"])
        for name in ("manifest.jsonl", "regions.jsonl", "summary.json"):
            shutil.copyfile(original / name, target / name)
        regions = [
            json.loads(line)
            for line in (target / "regions.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        for region in regions:
            region.update(
                text_origin="ocr_assistant_corrected",
                review_id="fixture-review",
                content_type="text",
            )
        ingestion.write_jsonl(target / "regions.jsonl", regions)
        ingestion.write_jsonl(target / "chunks.jsonl", ingestion.make_chunks(regions))
        summary = json.loads((target / "summary.json").read_text(encoding="utf-8"))
        summary.update(reviewed_import=True, ocr_enabled=True, layout="reviewed-regions-v1")
        (target / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
        (target / "coverage.json").write_text(
            json.dumps(
                [
                    dict(
                        page=1,
                        status="included",
                        region_ids=[r["region"] for r in regions],
                        exclusions=[],
                    )
                ]
            ),
            encoding="utf-8",
        )
        (target / "source_notes.json").write_text("[]", encoding="utf-8")
        version = self.store.get_version(info["version_id"])
        review = dict(
            schema=1,
            reviewer="Fixture source review",
            version_id=info["version_id"],
            source_sha256=version["checksum"],
        )
        self.seal_package(target, review)
        return target

    def seal_package(self, target, review=None):
        if review is None:
            review = json.loads((target / "review.json").read_text(encoding="utf-8"))
        review["files"] = {
            name: hashlib.sha256((target / name).read_bytes()).hexdigest()
            for name in ingestion.REVIEW_FILES
        }
        (target / "review.json").write_text(json.dumps(review), encoding="utf-8")

    def test_reviewed_import_requires_new_approval_before_publication(self):
        first = self.publish()
        old_snapshot = self.store.active_snapshot_id()
        old_artifact = self.store.artifact_for(first["version_id"])
        package = self.reviewed_package(first)
        imported = ingestion.import_reviewed_artifact(self.store, package)
        self.assertNotEqual(Path(imported["artifact_path"]), old_artifact)
        self.assertFalse(
            self.store.artifact_approved(first["version_id"], imported["artifact_path"])
        )
        with self.assertRaisesRegex(ValueError, "Artifact"):
            retrieval.publish_corpus(self.store, [first["version_id"]])
        self.assertEqual(self.store.active_snapshot_id(), old_snapshot)
        self.assertTrue(retrieval.retrieve(self.store, "Dijkstra", ["a"]))
        self.approve(imported)
        reused = self.ingest(self.base / "a.pdf")
        self.assertTrue(reused["reused"])
        self.assertEqual(reused["artifact_path"], imported["artifact_path"])
        retrieval.publish_corpus(self.store, [first["version_id"]])
        hit = retrieval.retrieve(self.store, "Dijkstra", ["a"])[0]
        self.assertEqual(hit["text_origin"], "ocr_assistant_corrected")
        self.assertFalse(ingestion.validate_artifact(old_artifact)["errors"])
        (Path(imported["artifact_path"]) / "review.json").unlink()
        with self.assertRaisesRegex(ValueError, "Artifact"):
            self.approve(imported)

    def test_reviewed_import_rejects_incomplete_coverage_and_unresolved_notes(self):
        first = self.publish()
        old_artifact, old_snapshot = (
            self.store.artifact_for(first["version_id"]),
            self.store.active_snapshot_id(),
        )
        for mode in ("coverage", "notes", "tampered"):
            with self.subTest(mode=mode):
                package = self.reviewed_package(first)
                if mode == "coverage":
                    (package / "coverage.json").write_text("[]", encoding="utf-8")
                    self.seal_package(package)
                elif mode == "notes":
                    (package / "source_notes.json").write_text(
                        '[{"disposition":"pending"}]', encoding="utf-8"
                    )
                    self.seal_package(package)
                else:
                    with (package / "summary.json").open("a", encoding="utf-8") as stream:
                        stream.write(" ")
                with self.assertRaises(ValueError):
                    ingestion.import_reviewed_artifact(self.store, package)
                self.assertEqual(self.store.artifact_for(first["version_id"]), old_artifact)
                self.assertEqual(self.store.active_snapshot_id(), old_snapshot)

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

    def test_verified_rag_repairs_once_and_requires_real_quoted_source(self):
        self.publish()
        repaired = "The source discusses Dijkstra."
        replies = [
            {"missing_query": ""},
            {"status": "answered", "answer": "Invented claim [E1]."},
            {
                "supported": True,
                "claims": [{"block": 1, "text": "Invented claim", "spans": ["E1:999"]}],
            },
            {"status": "answered", "answer": f"{repaired} [E1]"},
            {
                "supported": True,
                "claims": [{"block": 1, "text": repaired, "spans": ["E1:1"]}],
            },
        ]
        with patch.object(
            rag,
            "request_json",
            side_effect=[(reply, {"usage": {}, "model": "fixture"}) for reply in replies],
        ):
            result = rag.answer_question(
                self.store,
                "Dijkstra",
                ["a"],
                generate=True,
                mode="verified",
                focused_retrieval=False,
            )
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["verified_claims"][0]["text"], repaired)
        self.assertIn(
            result["verified_claims"][0]["sources"][0]["quote"], result["evidence"][0]["text"]
        )
        self.assertEqual(
            [step["stage"] for step in result["trace"]],
            ["coverage", "generate", "verify", "repair", "verify"],
        )
        self.assertNotIn(
            "Invented claim", json.dumps(self.store.get_run(result["run_id"])["result"])
        )

    def test_followup_rewrite_and_two_retries_keep_original_scope_and_snapshot(self):
        self.publish()
        active = self.store.active_snapshot_id()
        anchor = retrieval.retrieve(self.store, "Dijkstra", ["a"])[0]
        rows = [[dict(anchor, chunk_id=str(i), text=f"Candidate {i}")] for i in range(3)]
        replies = [
            {"question": "What does Dijkstra require?"},
            {"missing_query": "first focused query"},
            {"missing_query": "second focused query"},
            {"status": "insufficient_evidence", "answer": ""},
        ]
        with (
            patch.object(retrieval, "retrieve", side_effect=rows) as find,
            patch.object(
                rag,
                "request_json",
                side_effect=[(reply, {"usage": {}, "model": "fixture"}) for reply in replies],
            ),
        ):
            result = rag.answer_question(
                self.store,
                "What about its requirements?",
                ["a"],
                generate=True,
                mode="retry",
                history=["What is Dijkstra?"],
                focused_retrieval=False,
            )
        self.assertEqual(
            [c.args[1] for c in find.call_args_list],
            ["What does Dijkstra require?", "first focused query", "second focused query"],
        )
        self.assertTrue(
            all(c.args[2] == ["a"] and c.args[5] == active for c in find.call_args_list)
        )
        self.assertEqual(result["retrieval_stop"], "limit")
        self.assertEqual([row["chunk_id"] for row in result["evidence"]], ["0", "1", "2"])
        self.assertEqual(result["status"], "insufficient_evidence")

    def test_neighbors_respect_region_and_remove_boundary_overlap_from_context(self):
        self.publish()
        anchor = retrieval.retrieve(self.store, "Dijkstra", ["a"])[0]
        text = "alpha bravo charlie delta echo"
        common = dict(anchor, region="test_region")
        first = dict(common, chunk_id="a1", text=text[:19], char_start=0, char_end=19)
        second = dict(common, chunk_id="a2", text=text[6:], char_start=6, char_end=len(text))
        other = dict(second, chunk_id="b1", region="other_region")
        expanded = retrieval.context_neighbors([first], [first, second, other])
        context, evidence, _ = rag.build_context(expanded, self.settings.context_tokens)
        self.assertEqual([r["chunk_id"] for r in evidence], ["a1", "a2"])
        self.assertEqual(evidence[1]["text"].strip(), "delta echo")
        self.assertEqual(context.count("bravo charlie"), 1)

    def test_retry_switches_to_keyword_search_if_first_search_finds_nothing_new(self):
        self.publish()
        anchor = retrieval.retrieve(self.store, "Dijkstra", ["a"])[0]
        other = dict(anchor, chunk_id="new", text="The passage contains a new relevant detail.")
        replies = [
            {"missing_query": "first attempt"},
            {"missing_query": "specific keywords"},
            {"status": "insufficient_evidence", "answer": ""},
        ]
        with (
            patch.object(retrieval, "retrieve", side_effect=([anchor], [anchor], [other])) as find,
            patch.object(
                rag,
                "request_json",
                side_effect=[(reply, {"usage": {}, "model": "fixture"}) for reply in replies],
            ),
        ):
            result = rag.answer_question(
                self.store,
                "Dijkstra",
                ["a"],
                method="hybrid",
                generate=True,
                mode="retry",
                focused_retrieval=False,
            )
        self.assertEqual(
            [call.args[3] for call in find.call_args_list], ["hybrid", "hybrid", "bm25"]
        )
        self.assertEqual(result["retrieval_stop"], "limit")
        self.assertEqual(
            [row["chunk_id"] for row in result["evidence"]], [anchor["chunk_id"], "new"]
        )

    def test_retry_rewrites_once_when_citations_fail_and_names_the_rule(self):
        self.publish()
        replies = [
            {"missing_query": ""},
            {"status": "answered", "answer": "Lead-in.\n\nNonnegative weights [E1]."},
            {"status": "answered", "answer": "Nonnegative weights [E1]."},
        ]
        prompts = []

        def reply(settings, messages, max_tokens, client=None, deterministic=False):
            prompts.append((messages[0]["content"], deterministic))
            return replies[len(prompts) - 1], {"usage": {}, "model": "fixture"}

        with patch.object(rag, "request_json", side_effect=reply):
            result = rag.answer_question(
                self.store, "Dijkstra", ["a"], generate=True, mode="retry", focused_retrieval=False
            )
        self.assertEqual(result["status"], "answered")
        self.assertEqual(
            [step["stage"] for step in result["trace"]], ["coverage", "generate", "repair"]
        )
        self.assertEqual(result["trace"][1]["validation_errors"], ["uncited_paragraph"])
        self.assertIn(rag.REPAIR_HINTS["uncited_paragraph"], prompts[2][0])
        self.assertNotIn(rag.REPAIR_HINTS["uncited_paragraph"], prompts[1][0])
        self.assertTrue(prompts[1][1] and prompts[2][1])  # generation runs at temperature 0
        self.assertNotIn("Lead-in", json.dumps(self.store.get_run(result["run_id"])["result"]))
        replies[2] = {"status": "answered", "answer": "Still uncited."}
        prompts.clear()
        with patch.object(rag, "request_json", side_effect=reply):
            failed = rag.answer_question(
                self.store, "Dijkstra", ["a"], generate=True, mode="retry", focused_retrieval=False
            )
        self.assertEqual(failed["status"], "citation_rejected")
        self.assertEqual(failed["answer"], rag.CITATION_REJECTED)
        self.assertEqual(failed["citations"], [])

    def test_focused_retrieval_expands_queries_and_puts_selected_passages_first(self):
        self.publish()
        active = self.store.active_snapshot_id()
        anchor = retrieval.retrieve(self.store, "Dijkstra", ["a"])[0]
        first = [dict(anchor, chunk_id=f"q{i}", text=f"Question hit {i}") for i in range(3)]
        english = [dict(anchor, chunk_id="en", text="English definition")]
        replies = [
            {"queries": ["Dijkstra", "Dijkstra shortest path weights", 7, "extra", "dropped"]},
            {"ids": [99, 4, 4, 2]},
            {"missing_query": ""},
            {"status": "insufficient_evidence", "answer": ""},
        ]
        with (
            patch.object(retrieval, "retrieve", side_effect=[first, english, []]) as find,
            patch.object(
                rag,
                "request_json",
                side_effect=[(r, {"usage": {}, "model": "fixture"}) for r in replies],
            ),
        ):
            result = rag.answer_question(
                self.store, "Dijkstra", ["a"], method="hybrid", generate=True, mode="retry"
            )
        # The variant equal to the question and non-strings are dropped; two variants are kept.
        self.assertEqual(
            [c.args[1] for c in find.call_args_list],
            ["Dijkstra", "Dijkstra shortest path weights", "extra"],
        )
        self.assertTrue(all(c.args[4] == rag.FOCUS_CANDIDATES for c in find.call_args_list))
        self.assertTrue(all(c.args[5] == active for c in find.call_args_list))
        stages = [step["stage"] for step in result["trace"]]
        self.assertEqual(stages[:3], ["expand", "retrieve_focus", "select"])
        # Selection keeps only valid, distinct IDs, puts them first, then the fused order.
        selected = result["trace"][2]["selected"]
        fused = result["trace"][1]["candidate_chunk_ids"]
        self.assertEqual(selected, [fused[3], fused[1]])
        self.assertEqual(result["initial_chunk_ids"][:2], selected)
        self.assertEqual([r["chunk_id"] for r in result["evidence"]][:2], selected)
        config = json.loads(
            self.store.connection.execute(
                "SELECT config_json FROM query_runs WHERE run_id = ?", (result["run_id"],)
            ).fetchone()[0]
        )
        self.assertEqual(config["focused_retrieval"], rag.FOCUS_VERSION)
        with self.assertRaisesRegex(ValueError, "retry/verified"):
            rag.answer_question(self.store, "Dijkstra", ["a"], focused_retrieval=True)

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
        self.assertEqual(invalid["status"], "citation_rejected")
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
                        self.assertEqual(value["status"], "citation_rejected")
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
        # A blocked answer is a failure in the headline rate, not a missing denominator.
        self.assertEqual(report["summary"]["grounded_rate"], 0.0)
        self.assertIsNone(report["summary"]["grounded_rate_of_graded"])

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
        self.assertEqual(report["summary"]["judge_status_disagreements"], 1)
        self.assertEqual(report["summary"]["appropriate_refusal_rate"], 0)
        # A2 had no evidence and was not graded; it still counts in the denominator.
        self.assertEqual(report["summary"]["grounded_rate"], 0.5)
        self.assertEqual(report["summary"]["grounded_rate_of_graded"], 1.0)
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

    def test_streamlit_notebooks_keep_history_and_document_scope(self):
        from streamlit.testing.v1 import AppTest

        first = self.publish()
        second = self.ingest(
            self.pdf("another.pdf", "Dijkstra shortest path and predecessor array")
        )
        other = self.ingest(
            self.pdf("other.pdf", "Dijkstra shortest path on a directed graph"), "b"
        )
        for document in (second, other):
            self.approve(document)
        version = first["version_id"]
        retrieval.publish_corpus(self.store, [version, second["version_id"], other["version_id"]])
        with patch.dict(
            os.environ,
            {
                "RAG_DATABASE": str(self.store.path),
                "RAG_RUNTIME": str(self.base),
                "OPENAI_API_KEY": "",
                "DEEPSEEK_API_KEY": "",
            },
        ):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
            app.radio(key="page").set_value("Sổ tay theo môn").run()
            app.button(key="notebook_a").click().run()
            app.multiselect(key="notebook_sources_a").set_value([version]).run()
            app.chat_input(key="chat_prompt").set_value("Dijkstra").run()
            evidence = app.session_state["result"]["evidence"]
            self.assertEqual({row["version_id"] for row in evidence}, {version})
            conversation_id = app.session_state["active_chat"]
            app.radio(key="page").set_value("Sổ tay theo môn").run()
            app.button(key="notebook_b").click().run()
            self.assertFalse(app.chat_message)
            self.assertNotIn(f"history_{conversation_id}", [b.key for b in app.button])
            app.radio(key="page").set_value("Sổ tay theo môn").run()
            app.button(key="notebook_a").click().run()
            self.assertEqual(app.multiselect(key="notebook_sources_a").value, [version])
            self.assertEqual(len(app.chat_message), 2)
            self.assertFalse(app.exception)

    def test_streamlit_search_and_feedback_use_shared_backend(self):
        from streamlit.testing.v1 import AppTest

        self.publish()
        with patch.dict(
            os.environ,
            {
                "RAG_DATABASE": str(self.store.path),
                "RAG_RUNTIME": str(self.base),
                "OPENAI_API_KEY": "",
                "DEEPSEEK_API_KEY": "",
            },
        ):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(
                timeout=30
            )
            app.chat_input(key="chat_prompt").set_value("Dijkstra").run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            result = app.session_state["result"]
            self.assertEqual(result["status"], "retrieved")
            self.assertEqual(self.store.get_run(result["run_id"])["query"], "Dijkstra")
            original_chat = app.session_state["active_chat"]
            app.chat_input(key="chat_prompt").set_value("Dijkstra algorithm").run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(len(app.chat_message), 4)
            self.assertEqual(
                self.store.connection.execute("SELECT COUNT(*) FROM query_runs").fetchone()[0], 2
            )
            next(
                button for button in app.button if button.label == "Cuộc trò chuyện mới"
            ).click().run(timeout=30)
            self.assertEqual(len(app.chat_message), 0)
            app.button(key=f"history_{original_chat}").click().run(timeout=30)
            self.assertEqual(len(app.chat_message), 4)
            app.radio(key="page").set_value("Quản lý").run(timeout=30)
            app.radio(key="page").set_value("Tra cứu").run(timeout=30)
            self.assertEqual(len(app.chat_message), 4)
            self.assertEqual(len(app.exception), 0)
            next(t for t in app.text_area if t.label == "Nội dung góp ý").set_value(
                "Helpful source"
            )
            next(b for b in app.button if b.label == "Gửi góp ý").click().run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(self.store.list_feedback()[0]["status"], "pending")
            self.assertEqual(self.store.list_feedback()[0]["run_id"], result["run_id"])
            self.assertEqual(
                self.store.connection.execute("SELECT COUNT(*) FROM query_runs").fetchone()[0], 2
            )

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
            os.environ,
            {
                "RAG_DATABASE": str(self.store.path),
                "RAG_RUNTIME": str(self.base),
                "OPENAI_API_KEY": "",
                "DEEPSEEK_API_KEY": "",
            },
        ):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(
                timeout=30
            )
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(app.title[0].value, "Hỏi đáp học liệu")
            self.assertFalse(app.toggle(key="chat_ai_enabled").value)
            self.assertTrue(app.toggle(key="chat_ai_enabled").disabled)
            self.assertEqual(len(app.dataframe), 0)
            self.assertFalse(any(c.label == "Sinh câu trả lời bằng DeepSeek" for c in app.checkbox))
            app.radio(key="page").set_value("Quản lý").run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertGreater(len(app.dataframe), 0)

    def test_streamlit_uses_automatic_search_and_keeps_history_within_scope(self):
        from streamlit.testing.v1 import AppTest

        document = self.publish()
        result = dict(
            status="answered", answer="Answer from source", evidence=[], run_id="test-ai-run"
        )
        with (
            patch.dict(
                os.environ,
                {
                    "RAG_DATABASE": str(self.store.path),
                    "RAG_RUNTIME": str(self.base),
                    "RAG_GENERATION_PROVIDER": "openai",
                    "OPENAI_API_KEY": "test-only-not-real",
                },
            ),
            patch.object(rag, "answer_question", return_value=result) as answer,
        ):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(
                timeout=30
            )
            self.assertTrue(app.toggle(key="chat_ai_enabled").value)
            self.assertFalse(app.toggle(key="chat_ai_enabled").disabled)
            self.assertFalse(any(w.label == "Cách tìm kiếm" for w in app.selectbox))
            self.assertEqual(len(app.toggle), 1)
            app.chat_input(key="chat_prompt").set_value("First question").run(timeout=30)
            self.assertTrue(answer.call_args.args[4])
            self.assertEqual(answer.call_args.args[3], "bm25")
            self.assertEqual(answer.call_args.kwargs["mode"], "retry")

            def create(**kwargs):
                vector = [1.0] + [0.0] * (retrieval.EMBEDDING_DIMENSIONS - 1)
                return SimpleNamespace(
                    data=[
                        SimpleNamespace(index=index, embedding=vector)
                        for index in range(len(kwargs["input"]))
                    ]
                )

            retrieval.publish_corpus(
                self.store,
                [document["version_id"]],
                with_dense=True,
                client=SimpleNamespace(embeddings=SimpleNamespace(create=create)),
            )
            active = self.store.active_snapshot_id()
            app.chat_input(key="chat_prompt").set_value("Follow-up").run(timeout=30)
            self.assertEqual(answer.call_args.args[3], "hybrid")
            self.assertEqual(
                answer.call_args.kwargs,
                {
                    "mode": "retry",
                    "history": ["First question"],
                    "snapshot_id": active,
                    "instrument": True,
                },
            )
            app.multiselect(key="search_subjects").set_value(["a"]).run(timeout=30)
            app.chat_input(key="chat_prompt").set_value("New scope").run(timeout=30)
            self.assertEqual(answer.call_args.kwargs["history"], [])
            app.toggle(key="chat_ai_enabled").set_value(False).run(timeout=30)
            app.chat_input(key="chat_prompt").set_value("Second question").run(timeout=30)
            self.assertFalse(answer.call_args.args[4])
            self.assertEqual(answer.call_args.args[3], "bm25")
            self.assertEqual(answer.call_args.kwargs["mode"], "baseline")
            self.assertEqual(answer.call_count, 4)
            self.assertEqual(len(app.exception), 0)

    def test_streamlit_search_only_turn_can_be_reasked_with_ai(self):
        from streamlit.testing.v1 import AppTest

        self.publish()
        results = [
            dict(status="retrieved", answer="", evidence=[], run_id="search-run"),
            dict(status="answered", answer="Answer from source", evidence=[], run_id="ai-run"),
        ]
        with (
            patch.dict(
                os.environ,
                {
                    "RAG_DATABASE": str(self.store.path),
                    "RAG_RUNTIME": str(self.base),
                    "RAG_GENERATION_PROVIDER": "openai",
                    "OPENAI_API_KEY": "test-only-not-real",
                },
            ),
            patch.object(rag, "answer_question", side_effect=results) as answer,
        ):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(
                timeout=30
            )
            app.toggle(key="chat_ai_enabled").set_value(False).run(timeout=30)
            app.chat_input(key="chat_prompt").set_value("Primary key?").run(timeout=30)
            self.assertFalse(answer.call_args.args[4])
            app.button(key="ask-ai-search-run").click().run(timeout=30)
            self.assertEqual(answer.call_args.args[1], "Primary key?")
            self.assertTrue(answer.call_args.args[4])
            self.assertTrue(app.toggle(key="chat_ai_enabled").value)
            self.assertEqual(len(app.chat_message), 4)
            self.assertEqual(len(app.exception), 0)

    def test_streamlit_saving_mode_uses_w12_and_shows_recorded_steps(self):
        from streamlit.testing.v1 import AppTest

        self.publish()
        trace = [
            dict(stage="expand", usage=dict(total_tokens=100), latency_ms=500.0),
            dict(stage="retrieve_focus", candidate_chunk_ids=["x", "y"], latency_ms=20.0),
            dict(stage="generate", usage=dict(prompt_tokens=900, completion_tokens=50)),
        ]
        result = dict(
            status="answered",
            answer="Answer from source",
            evidence=[],
            run_id="mode-run",
            trace=trace,
            latency_ms=2100.0,
        )
        with (
            patch.dict(
                os.environ,
                {
                    "RAG_DATABASE": str(self.store.path),
                    "RAG_RUNTIME": str(self.base),
                    "RAG_GENERATION_PROVIDER": "openai",
                    "OPENAI_API_KEY": "test-only-not-real",
                },
            ),
            patch.object(rag, "answer_question", return_value=result) as answer,
        ):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(
                timeout=30
            )
            mode = app.segmented_control(key="answer_mode")
            self.assertEqual(mode.value, "Chuẩn")
            self.assertFalse(mode.disabled)
            app.chat_input(key="chat_prompt").set_value("Default question").run(timeout=30)
            # The default mode keeps the reference call unchanged (policy C path).
            self.assertNotIn("policy", answer.call_args.kwargs)
            app.segmented_control(key="answer_mode").set_value("Tiết kiệm (thử nghiệm)").run(
                timeout=30
            )
            app.chat_input(key="chat_prompt").set_value("Saving question").run(timeout=30)
            self.assertEqual(answer.call_args.kwargs["policy"], "W12")
            self.assertEqual(answer.call_args.kwargs["mode"], "retry")
            labels = [e.label for e in app.expander]
            self.assertIn("Chế độ Chuẩn · 2 lần gọi AI · 1.050 token · 2,1 giây", labels)
            self.assertIn(
                "Chế độ Tiết kiệm (thử nghiệm) · 2 lần gọi AI · 1.050 token · 2,1 giây", labels
            )
            steps = [m.value for m in app.markdown]
            self.assertIn(
                "2. Tìm theo các cách hỏi và gộp kết quả — 2 đoạn ứng viên, 0,0 giây", steps
            )
            # Search-only turns are not answers, so they have no mode and no steps.
            app.toggle(key="chat_ai_enabled").set_value(False).run(timeout=30)
            self.assertTrue(app.segmented_control(key="answer_mode").disabled)
            app.chat_input(key="chat_prompt").set_value("Search only").run(timeout=30)
            self.assertNotIn("policy", answer.call_args.kwargs)
            self.assertEqual(len(app.exception), 0)

    def test_streamlit_integrity_failure_in_saving_mode_is_shown_not_raised(self):
        from streamlit.testing.v1 import AppTest

        from errors import IntegrityError

        self.publish()
        with (
            patch.dict(
                os.environ,
                {
                    "RAG_DATABASE": str(self.store.path),
                    "RAG_RUNTIME": str(self.base),
                    "RAG_GENERATION_PROVIDER": "openai",
                    "OPENAI_API_KEY": "test-only-not-real",
                },
            ),
            patch.object(rag, "answer_question", side_effect=IntegrityError("mismatch")),
        ):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(
                timeout=30
            )
            app.segmented_control(key="answer_mode").set_value("Tiết kiệm (thử nghiệm)").run(
                timeout=30
            )
            app.chat_input(key="chat_prompt").set_value("Question").run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertIn("không khớp phiên bản", app.error[0].value)

    def test_long_context_and_closed_book_baselines_bypass_retrieval(self):
        self.publish()
        info = self.ingest(self.pdf("b.pdf", "Bellman Ford handles negative weights"))
        self.approve(info)
        retrieval.publish_corpus(self.store, [info["version_id"]])
        answer = self.fake_model()(dict(status="answered", answer="Nonnegative weights [E1]."))
        result = rag.answer_question(
            self.store,
            "Unrelated words only",
            ["a"],
            generate=True,
            settings=self.settings,
            model_client=answer,
            mode="long_context",
        )
        # Every chunk of the scope is in context, whatever the query says.
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["retrieval_results"], [])
        self.assertEqual(result["long_context"], dict(scope_chunks=2, included_chunks=2))
        self.assertEqual(len(result["evidence"]), 2)
        unscoped = rag.answer_question(
            self.store,
            "x",
            None,
            generate=True,
            settings=self.settings,
            model_client=answer,
            mode="long_context",
        )
        self.assertEqual(unscoped["status"], "service_error")
        closed = rag.answer_question(
            self.store,
            "Dijkstra",
            ["a"],
            generate=True,
            settings=self.settings,
            model_client=self.fake_model()(dict(status="answered", answer="From memory")),
            mode="closed_book",
        )
        self.assertEqual((closed["status"], closed["answer"]), ("answered", "From memory"))
        self.assertEqual(closed["evidence"], [])
        logged = json.loads(self.store.get_run(closed["run_id"])["config_json"])
        self.assertEqual(
            (logged["mode"], logged["method"], logged["top_k"]), ("closed_book", None, None)
        )
        with self.assertRaisesRegex(ValueError, "AI"):
            rag.answer_question(self.store, "x", ["a"], mode="long_context")

    def test_correctness_judge_scores_closed_book_without_grounded_judge(self):
        self.publish()
        dataset = dict(
            version="t",
            questions=[
                dict(
                    question_id="A1",
                    split="debug",
                    subject_ids=["a"],
                    answerable=True,
                    reference_answer="Nonnegative weights",
                    question="Dijkstra",
                    evidence_groups=[[dict(sha256="x", page=1)]],
                ),
                dict(
                    question_id="A2",
                    split="debug",
                    subject_ids=["a"],
                    answerable=True,
                    reference_answer="Something",
                    question="Other",
                    evidence_groups=[[dict(sha256="x", page=1)]],
                ),
            ],
        )
        prompts = []

        def create(**kwargs):
            prompt = kwargs["messages"][1]["content"]
            prompts.append(prompt)
            verdict = "correct" if "Dijkstra" in prompt else "incorrect"
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content=json.dumps(dict(verdict=verdict, reason="r"))
                        )
                    )
                ]
            )

        judge = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        report = evaluate.grade_answers(
            self.store,
            dataset,
            settings=self.settings,
            model_client=self.fake_model()(dict(status="answered", answer="Weights >= 0")),
            judge_client=judge,
            mode="closed_book",
        )
        self.assertTrue(report["correctness"])
        self.assertEqual(len(prompts), 2)
        self.assertTrue(all("Đáp án tham khảo" in p for p in prompts))
        by_id = {g["question_id"]: g for g in report["grades"]}
        self.assertEqual(by_id["A1"]["correctness"], "correct")
        self.assertFalse(by_id["A1"]["graded"])
        self.assertNotIn("retrieval", by_id["A1"])
        self.assertEqual(report["summary"]["correct_rate"], 0.5)
        self.assertEqual(report["summary"]["grounded_rate"], 0.0)

    def test_bootstrap_intervals_are_reproducible_and_paired(self):
        values = [1.0] * 23 + [0.0] * 8
        interval = evaluate.bootstrap_ci(values)
        self.assertEqual(interval, evaluate.bootstrap_ci(values))
        self.assertLess(interval[0], 23 / 31)
        self.assertGreater(interval[1], 23 / 31)
        self.assertIsNone(evaluate.bootstrap_ci([]))
        same = evaluate.paired_bootstrap(values, values)
        self.assertEqual(same["mean_difference"], 0)
        self.assertEqual(same["probability_not_better"], 1.0)
        better = evaluate.paired_bootstrap([0.0] * 20, [1.0] * 20)
        self.assertEqual((better["wins"], better["losses"]), (20, 0))
        self.assertEqual(better["probability_not_better"], 0.0)
        with self.assertRaises(ValueError):
            evaluate.paired_bootstrap([1.0], [1.0, 0.0])

    def test_reports_record_code_provenance(self):
        provenance = evaluate.code_provenance()
        self.assertEqual(
            set(provenance["code_sha256"]),
            {"config.py", "ingestion.py", "retrieval.py", "storage.py", "rag.py", "evaluate.py"},
        )
        self.assertIn("git_head", provenance)
        self.assertIn("git_dirty", provenance)

    def test_review_method_and_origin_labels_are_explicit(self):
        from streamlit.testing.v1 import AppTest

        import app
        from storage import AUTOMATED_REVIEW_PREFIX

        manual = self.publish()
        gated = self.ingest(self.pdf("gated.pdf", "Native text accepted by the gate"))
        self.store.review_version(gated["version_id"], True, f"{AUTOMATED_REVIEW_PREFIX}: test")
        methods = self.store.review_methods()
        self.assertEqual(methods[manual["version_id"]], "manual")
        self.assertEqual(methods[gated["version_id"]], "automatic")
        self.assertEqual(
            app.status_label(self.store.get_version(gated["version_id"]), methods),
            "Đạt kiểm tra tự động",
        )
        self.assertEqual(
            app.status_label(self.store.get_version(manual["version_id"]), methods),
            "Đã kiểm tra thủ công",
        )
        self.assertIsNone(app.origin_note(None))
        self.assertIsNone(app.origin_note("native"))
        for origin in ("assistant_diagram_description", "ocr_assistant_corrected", "assistant_x"):
            self.assertEqual(app.origin_note(origin)[0], "warning")
        self.assertEqual(app.origin_note("ocr_reviewed")[0], "caption")
        with patch.dict(
            os.environ,
            {
                "RAG_DATABASE": str(self.store.path),
                "RAG_RUNTIME": str(self.base),
                "OPENAI_API_KEY": "",
                "DEEPSEEK_API_KEY": "",
            },
        ):
            ui = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(
                timeout=30
            )
            ui.radio(key="page").set_value("Quản lý").run(timeout=30)
            self.assertEqual(len(ui.exception), 0)
            documents = next(table.value for table in ui.dataframe if "Trạng thái" in table.value)
            labels = set(documents["Trạng thái"])
            self.assertEqual(labels, {"Đạt kiểm tra tự động", "Đã kiểm tra thủ công"})

    def test_streamlit_search_examples_and_management_filters(self):
        from streamlit.testing.v1 import AppTest

        self.publish()
        self.ingest(self.pdf("pending.pdf", "Another document waiting for review"))
        with patch.dict(
            os.environ,
            {
                "RAG_DATABASE": str(self.store.path),
                "RAG_RUNTIME": str(self.base),
                "OPENAI_API_KEY": "",
                "DEEPSEEK_API_KEY": "",
            },
        ):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run(
                timeout=30
            )
            example = "Thuật toán Dijkstra cần điều kiện gì?"
            next(button for button in app.button if button.label == example).click().run(timeout=30)
            self.assertEqual(app.chat_input(key="chat_prompt").proto.value, example)
            self.assertEqual(
                self.store.connection.execute("SELECT COUNT(*) FROM query_runs").fetchone()[0], 0
            )
            app.radio(key="page").set_value("Quản lý").run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(
                [tab.label for tab in app.tabs],
                ["Kho học liệu", "Nhập tài liệu", "Duyệt & OCR", "Góp ý"],
            )
            next(
                widget for widget in app.selectbox if widget.label == "Trạng thái tài liệu"
            ).set_value("needs_review").run(timeout=30)
            documents = next(table.value for table in app.dataframe if "Trạng thái" in table.value)
            self.assertEqual(len(documents), 1)
            self.assertEqual(documents.iloc[0]["Tài liệu"], "pending.pdf")
            next(
                widget for widget in app.text_input if widget.label == "Tìm theo tên tài liệu"
            ).set_value("not-found").run(timeout=30)
            self.assertTrue(any("Không có tài liệu khớp bộ lọc" in item.value for item in app.info))
            self.assertEqual(len(app.exception), 0)


if __name__ == "__main__":
    unittest.main()


class TitlePageTests(unittest.TestCase):
    def test_title_only_page_is_described_and_content_page_is_not(self):
        title = dict(page=3, evidence_id="E6", text="THUẬT TOÁN ỨNG DỤNG\n\nQUY HOẠCH ĐỘNG\n\n   3")
        body = dict(
            page=6, evidence_id="E7", text="\n".join(f"Ý {i} của bài giảng" for i in range(5))
        )
        result = rag.title_page_answer("Trang 3 của tài liệu X trình bày gì?", [body, title])
        self.assertEqual(result["status"], "answered")
        self.assertIn("THUẬT TOÁN ỨNG DỤNG – QUY HOẠCH ĐỘNG", result["answer"])
        self.assertIn("[E6]", result["answer"])
        self.assertIsNone(rag.title_page_answer("Trang 6 trình bày gì?", [body, title]))
        self.assertIsNone(rag.title_page_answer("Quy hoạch động là gì?", [body, title]))


class UploadTests(unittest.TestCase):
    def test_save_upload_keeps_name_and_never_overwrites(self):
        import app

        with tempfile.TemporaryDirectory() as root:
            store = SimpleNamespace(path=Path(root) / "edu.db")
            upload = lambda data: SimpleNamespace(name="../x/bai.pdf", getvalue=lambda: data)
            first = app.save_upload(store, upload(b"%PDF-1 a"))
            self.assertEqual(first, Path(root) / "uploads" / "bai.pdf")
            self.assertEqual(app.save_upload(store, upload(b"%PDF-1 a")), first)
            second = app.save_upload(store, upload(b"%PDF-1 b"))
            self.assertNotEqual(second, first)
            self.assertEqual(first.read_bytes(), b"%PDF-1 a")
            with patch.object(app.st, "error"):
                self.assertIsNone(app.save_upload(store, upload(b"not a pdf")))
