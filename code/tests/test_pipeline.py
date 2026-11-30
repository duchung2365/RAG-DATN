"""Regression checks for the small ingestion/retrieval modules."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))
import ingestion
import retrieval
from storage import Storage


class PipelineTests(unittest.TestCase):
    def test_reviewed_region_provenance_survives_chunks_and_rejects_tampering(self):
        # Source text can match while its review identity or diagram origin is lost.
        # Use both legacy native and reviewed artifacts without needing PDF/OCR runtimes.
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "source.pdf"
            source.write_bytes(b"source bytes for checksum only")
            checksum = hashlib.sha256(source.read_bytes()).hexdigest()
            region = dict(
                document_id="doc",
                version_id="version",
                version=checksum,
                file="source.pdf",
                source_path=str(source),
                subject="A",
                page=1,
                region="diagram",
                bbox=[10, 20, 100, 200],
                warnings=[],
                text="MAIN has Process as a child. Process has Calculate as a child.",
            )
            ingestion.write_jsonl(
                base / "manifest.jsonl",
                [
                    dict(
                        version_id="version",
                        document_id="doc",
                        sha256=checksum,
                        source_path=str(source),
                        pages=1,
                    )
                ],
            )
            ingestion.write_jsonl(base / "regions.jsonl", [region])
            legacy = ingestion.make_chunks([region], size=6, overlap=1)
            ingestion.write_jsonl(base / "chunks.jsonl", legacy)
            self.assertFalse(ingestion.validate_artifact(base)["errors"])

            metadata = dict(
                text_origin="assistant_diagram_description",
                content_type="diagram_description",
                review_id="source-review",
                extraction_config_sha256="c" * 64,
            )
            region.update(metadata)
            chunks = ingestion.make_chunks([region], size=6, overlap=1)
            self.assertGreater(len(chunks), 1)
            ingestion.write_jsonl(base / "regions.jsonl", [region])
            ingestion.write_jsonl(base / "chunks.jsonl", chunks)
            self.assertFalse(ingestion.validate_artifact(base)["errors"])
            for chunk in chunks:
                for key, value in metadata.items():
                    self.assertEqual(chunk[key], value)
            hit = retrieval.search("Calculate", chunks, k=1)[0]
            self.assertEqual(hit["text_origin"], metadata["text_origin"])
            self.assertEqual(hit["review_id"], metadata["review_id"])

            for key in (*metadata, "bbox"):
                for operation in ("remove", "change"):
                    with self.subTest(field=key, operation=operation):
                        altered = [dict(c) for c in chunks]
                        if operation == "remove":
                            altered[0].pop(key)
                        else:
                            altered[0][key] = "tampered"
                        ingestion.write_jsonl(base / "chunks.jsonl", altered)
                        self.assertTrue(ingestion.validate_artifact(base)["errors"])
            # Inventing review metadata on a native region is also a mismatch.
            for key in metadata:
                region.pop(key)
            ingestion.write_jsonl(base / "regions.jsonl", [region])
            ingestion.write_jsonl(base / "chunks.jsonl", chunks)
            self.assertTrue(ingestion.validate_artifact(base)["errors"])

    def test_dense_round_trip_scope_and_stale_artifact(self):
        # Real FAISS, synthetic embeddings: exercise source mapping, normalization,
        # filtering before top-k and rejection before a paid query on stale data.
        def create(**kwargs):
            data = []
            for i, text in enumerate(kwargs["input"]):
                values = [0.0] * retrieval.EMBEDDING_DIMENSIONS
                values[0], values[1] = (5.0, 0.0) if text != "other" else (0.0, 3.0)
                data.append(SimpleNamespace(index=i, embedding=values))
            return SimpleNamespace(data=list(reversed(data)))

        client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "chunks.jsonl"
            rows = [
                dict(
                    chunk_id="a",
                    subject="A",
                    text="match",
                    page=7,
                    file="a.pdf",
                    source_path=str(base / "a.pdf"),
                ),
                dict(
                    chunk_id="b",
                    subject="B",
                    text="other",
                    page=2,
                    file="b.pdf",
                    source_path=str(base / "b.pdf"),
                ),
            ]
            source.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
            output = base / "chi_muc"
            retrieval.build_dense_index(source, output, client)
            result = retrieval.dense_search("query", source, output, k=1, client=client)
            self.assertEqual(result[0]["chunk_id"], "a")
            self.assertAlmostEqual(result[0]["score"], 1.0)
            self.assertTrue(result[0]["source_uri"].endswith("#page=7"))
            scoped = retrieval.dense_search("query", source, output, 1, ["B"], client)
            self.assertEqual(scoped[0]["chunk_id"], "b")
            self.assertEqual(
                retrieval.dense_search("query", source, output, subjects=[], client=client), []
            )
            with self.assertRaises(FileExistsError):
                retrieval.build_dense_index(source, output, client)
            source.write_text(source.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            with patch.object(retrieval, "embed_texts") as embed:
                with self.assertRaisesRegex(ValueError, "khong khop"):
                    retrieval.dense_search("query", source, output, client=client)
                embed.assert_not_called()

    def test_embedding_invalid_response_and_failure_does_not_publish(self):
        def bad_create(**kwargs):
            return SimpleNamespace(data=[SimpleNamespace(index=0, embedding=[0.0])])

        client = SimpleNamespace(embeddings=SimpleNamespace(create=bad_create))
        with self.assertRaisesRegex(ValueError, "sai so chieu"):
            retrieval.embed_texts(["hello"], client)
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "chunks.jsonl"
            source.write_text(json.dumps(dict(chunk_id="a", text="hello")), encoding="utf-8")
            output = base / "index"
            with patch.object(
                retrieval, "embed_texts", side_effect=RuntimeError("service unavailable")
            ):
                with self.assertRaisesRegex(RuntimeError, "unavailable"):
                    retrieval.build_dense_index(source, output, client)
            self.assertFalse(output.exists())
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "OPENAI_API_KEY"):
                retrieval.embed_texts(["hello"])

    def test_dense_rejects_corrupt_index_and_wrong_model_before_embedding(self):
        faiss, np, _ = retrieval.dense_dependencies()
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "chunks.jsonl"
            source.write_text(
                json.dumps(dict(chunk_id="a", text="hello", subject="A")), encoding="utf-8"
            )
            vector = np.zeros((1, retrieval.EMBEDDING_DIMENSIONS), dtype="float32")
            vector[0, 0] = 1
            with patch.object(retrieval, "embed_texts", return_value=vector):
                retrieval.build_dense_index(source, base / "index")
            output = base / "index"
            (output / "index.faiss").write_bytes(b"corrupt")
            with patch.object(retrieval, "embed_texts") as embed:
                with self.assertRaisesRegex(ValueError, "bi hong"):
                    retrieval.dense_search("query", source, output)
                metadata_path = output / "metadata.json"
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                metadata["model"] = "another-model"
                metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "khong khop"):
                    retrieval.dense_search("query", source, output)
                embed.assert_not_called()

    def test_registered_ingestion_uses_stable_ids_and_deduplicates(self):
        pdf = ingestion.load_pymupdf()
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "input"
            source.mkdir()
            with pdf.open() as doc:
                page = doc.new_page()
                page.insert_text((50, 100), "Dijkstra shortest path")
                doc.save(source / "original.pdf")
            (source / "duplicate.pdf").write_bytes((source / "original.pdf").read_bytes())
            with Storage(base / "db.sqlite3") as store:
                store.add_subject("A", "a")
                store.add_subject("B", "b")
                output = base / "artifact"
                result = ingestion.ingest_registered(source, output, "page-text", store, ["a", "b"])
                self.assertEqual(result["documents"], 1)
                self.assertFalse(result["active"])
                version = store.list_versions()[0]
                self.assertEqual(version["status"], "needs_review")
                chunks = [
                    json.loads(line)
                    for line in (output / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
                ]
                self.assertEqual(len(chunks), 1)
                self.assertEqual(chunks[0]["document_id"], version["document_id"])
                self.assertEqual(chunks[0]["version_id"], version["version_id"])
                self.assertEqual(chunks[0]["subject_ids"], ["a", "b"])
                pointer = store.connection.execute(
                    "SELECT artifact_path FROM ingestion_artifacts"
                ).fetchone()[0]
                self.assertEqual(Path(pointer), output)

    def test_registered_failure_keeps_old_version_and_no_artifact_pointer(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "file.pdf"
            source.write_bytes(b"old")
            with Storage(base / "db.sqlite3") as store:
                store.add_subject("A", "a")
                original = store.register_document(source, ["a"])
                store.set_version_status(original["version_id"], "processing")
                store.set_version_status(original["version_id"], "processed")
                source.write_bytes(b"new")
                output = base / "artifact"
                with patch.object(
                    ingestion, "ingest", side_effect=RuntimeError("PDF parsing failed")
                ):
                    with self.assertRaisesRegex(RuntimeError, "parsing failed"):
                        ingestion.ingest_registered(
                            source,
                            output,
                            "page-text",
                            store,
                            ["a"],
                            document_id=original["document_id"],
                        )
                rows = store.list_versions()
                self.assertEqual(store.get_version(original["version_id"])["status"], "processed")
                failed = next(row for row in rows if row["version_id"] != original["version_id"])
                self.assertEqual(failed["status"], "failed")
                self.assertFalse(output.exists())
                self.assertEqual(
                    store.connection.execute("SELECT COUNT(*) FROM ingestion_artifacts").fetchone()[
                        0
                    ],
                    0,
                )

    def test_registered_invalid_subject_does_not_register_file(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "file.pdf"
            source.write_bytes(b"metadata only")
            with Storage(base / "db.sqlite3") as store:
                with self.assertRaises(ValueError):
                    ingestion.ingest_registered(
                        source, base / "out", "page-text", store, ["unknown"]
                    )
                self.assertEqual(store.list_versions(), [])

    def test_existing_output_is_rejected_before_loading_pdf(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            output.mkdir()
            marker = output / "keep.txt"
            marker.write_text("keep", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                ingestion.ingest(directory, output, "slides-2x2")
            self.assertEqual(marker.read_text(encoding="utf-8"), "keep")

    def test_unsupported_layout_and_invalid_chunking_rejected(self):
        with self.assertRaises(ValueError):
            ingestion.ingest(".", "unused", "auto")
        for size, overlap in [(0, 0), (3, 3), (3, -1)]:
            with self.assertRaises(ValueError):
                ingestion.make_chunks([], size, overlap)

    def test_scope_is_applied_before_top_k(self):
        def chunk(identifier, subject, text):
            return dict(
                chunk_id=identifier,
                subject=subject,
                text=text,
                source_path=str(CODE / "README.md"),
                page=1,
            )

        rows = [chunk("a", "A", "graph graph graph"), chunk("b", "B", "graph definition")]
        self.assertEqual(retrieval.search("graph", rows, 1, ["B"])[0]["chunk_id"], "b")
        self.assertEqual(retrieval.search("graph", rows, subjects=[]), [])
        self.assertEqual(retrieval.search("absent", rows), [])

    def test_bm25_vietnamese_folding_only_applies_to_unaccented_queries(self):
        self.assertEqual(retrieval.fold_marks("Khóa chính Đồ thị"), "Khoa chinh Do thi")
        self.assertTrue(retrieval.has_marks("khóa"))
        self.assertTrue(retrieval.has_marks("đi"))
        self.assertFalse(retrieval.has_marks("primary key"))
        rows = [
            dict(
                chunk_id=name,
                subject="A",
                text=text,
                page=1,
                source_path=str(CODE / "README.md"),
            )
            for name, text in (
                ("key", "Khóa chính xác định duy nhất một bộ"),
                ("faculty", "Khoa công nghệ thông tin"),
            )
        ]
        # Accented queries keep exact syllables: identical results to the legacy analyzer.
        self.assertEqual(
            retrieval.search("khóa chính", rows, analyzer="vi-fold"),
            retrieval.search("khóa chính", rows, analyzer="legacy"),
        )
        self.assertEqual(
            [r["chunk_id"] for r in retrieval.search("khóa", rows, analyzer="vi-fold")], ["key"]
        )
        # An unaccented query reaches accented text only through folding.
        self.assertEqual(
            retrieval.search("khoa chinh", rows, analyzer="legacy")[0]["chunk_id"], "faculty"
        )
        self.assertEqual(
            retrieval.search("khoa chinh", rows, analyzer="vi-fold")[0]["chunk_id"], "key"
        )
        self.assertIn("khóa_chính", retrieval.analyze("Khóa chính", "vi-bigram"))
        self.assertNotIn("khóa_chính", retrieval.analyze("Khóa chính", "vi-fold"))
        with self.assertRaises(ValueError):
            retrieval.analyze("x", "unknown")

    def test_bm25_known_score_and_deterministic_order(self):
        # N=2, df(graph)=1, equal lengths, tf=1: BM25 score is log(2).
        rows = [
            dict(
                chunk_id="a",
                subject="A",
                text="graph path",
                page=1,
                source_path=str(CODE / "README.md"),
            ),
            dict(
                chunk_id="b",
                subject="A",
                text="tree root",
                page=2,
                source_path=str(CODE / "README.md"),
            ),
        ]
        result = retrieval.search("graph", rows)
        self.assertEqual([row["chunk_id"] for row in result], ["a"])
        self.assertAlmostEqual(result[0]["score"], 0.6931471805599453)
        self.assertEqual(result, retrieval.search("graph", list(reversed(rows))))

    def test_pdf_to_chunks_to_search(self):
        pdf = ingestion.load_pymupdf()
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "input" / "Subject A"
            source.mkdir(parents=True)
            with pdf.open() as doc:
                page = doc.new_page(width=600, height=800)
                for position, text in [
                    ((30, 100), "Dijkstra shortest path algorithm"),
                    ((30, 500), "Graph vertex definition"),
                    ((330, 100), "Weighted graph example"),
                    ((330, 500), "Final slide"),
                ]:
                    page.insert_text(position, text)
                page.insert_text((570, 780), "1")
                doc.save(source / "sample.pdf")
            output = base / "artifact"
            summary = ingestion.ingest(base / "input", output, "slides-2x2", 3, 1)
            self.assertEqual(summary["pages"], 1)
            self.assertEqual(summary["regions"], 4)
            regions = [
                json.loads(line)
                for line in (output / "regions.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            chunks = [
                json.loads(line)
                for line in (output / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual(len(chunks), len({r["chunk_id"] for r in chunks}))
            by_region = {r["region"]: r for r in regions}
            for chunk in chunks:
                self.assertEqual(
                    chunk["text"],
                    by_region[chunk["region"]]["text"][chunk["char_start"] : chunk["char_end"]],
                )
                self.assertEqual(chunk["page"], 1)
            self.assertEqual(sum(len(r["removed_footer_lines"]) for r in regions), 1)
            result = retrieval.search("Dijkstra", chunks, 1)
            self.assertEqual(result[0]["region"], "tren_trai")
            self.assertTrue(result[0]["source_uri"].endswith("#page=1"))

    def test_whole_page_preserves_text_across_center_and_page_references(self):
        pdf = ingestion.load_pymupdf()
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "Subject"
            source.mkdir()
            with pdf.open() as doc:
                for text in [
                    "A full sentence crosses the middle of this page.",
                    "Second page: independent evidence.",
                ]:
                    page = doc.new_page(width=600, height=800)
                    page.insert_text((150, 390), text)
                doc.save(source / "ordinary.PDF")
            output = base / "artifact"
            summary = ingestion.ingest(
                source / "ordinary.PDF", output, "page-text", subject="Example course"
            )
            self.assertEqual(summary["regions"], 2)
            self.assertIsNone(summary["gap_ratio"])
            regions = [
                json.loads(line)
                for line in (output / "regions.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            self.assertIn("crosses the middle of this page.", regions[0]["text"])
            self.assertEqual([r["page"] for r in regions], [1, 2])
            self.assertTrue(all(r["region"] == "whole_page" for r in regions))
            self.assertTrue(all(r["subject"] == "Example course" for r in regions))
            self.assertTrue(
                all(not r["removed_footer_lines"] and not r["inserted_spaces"] for r in regions)
            )
            chunks = [
                json.loads(line)
                for line in (output / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual(retrieval.search("independent", chunks, 1)[0]["page"], 2)

    def test_image_only_pdf_is_flagged_and_has_no_invented_chunks(self):
        pdf = ingestion.load_pymupdf()
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "Subject"
            source.mkdir()
            with pdf.open() as image_doc:
                page = image_doc.new_page(width=100, height=100)
                page.insert_text((5, 30), "Raster text")
                png = page.get_pixmap().tobytes("png")
            with pdf.open() as doc:
                page = doc.new_page()
                page.insert_image(page.rect, stream=png)
                doc.save(source / "scan.pdf")
            output = base / "artifact"
            summary = ingestion.ingest(source, output, "page-text", ocr="off")
            self.assertEqual(summary["no_text_regions"], 1)
            self.assertEqual(summary["chunks"], 0)
            region = json.loads((output / "regions.jsonl").read_text(encoding="utf-8").strip())
            self.assertIn("no_extractable_text_needs_review_or_ocr", region["warnings"])

    def test_password_protected_pdf_does_not_publish_artifact(self):
        pdf = ingestion.load_pymupdf()
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "Subject"
            source.mkdir()
            with pdf.open() as doc:
                doc.new_page()
                doc.save(
                    source / "locked.pdf",
                    encryption=pdf.PDF_ENCRYPT_AES_256,
                    owner_pw="owner",
                    user_pw="reader",
                )
            output = base / "artifact"
            with self.assertRaisesRegex(ValueError, "mat khau"):
                ingestion.ingest(source, output, "page-text")
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
