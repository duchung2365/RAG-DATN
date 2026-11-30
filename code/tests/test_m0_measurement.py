"""M0.2 measurement infrastructure: ledger, artifacts, guard, statistics (no network)."""

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import m0_support as support
from errors import HeldOutGuardError, IntegrityError
import evaluate
import rag
import retrieval
import telemetry

CODE = Path(__file__).resolve().parents[1]
GOLDEN = Path(__file__).resolve().parent / "fixtures" / "c_golden.json"


def golden():
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


class SharedStore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.store, cls.settings = support.build_store(cls.tmp.name)
        cls.labels = support.chunk_labels(cls.store)
        cls.golden = golden()

    @classmethod
    def tearDownClass(cls):
        cls.store.close()
        cls.tmp.cleanup()

    def instrumented(self, name, **extra):
        scenario = support.SCENARIOS[name]
        result, client, retrieves = support.run_scenario(
            self.store, self.settings, scenario, instrument=True, **extra
        )
        return result, client, retrieves


class InstrumentationPreservesReference(SharedStore):
    """C_ref with memo off must equal C_original (golden) on every original field."""

    def test_instrumented_runs_match_golden_on_original_fields(self):
        for name in support.SCENARIOS:
            with self.subTest(name):
                observed = json.loads(
                    json.dumps(
                        support.observe(
                            self.store,
                            self.settings,
                            support.SCENARIOS[name],
                            self.labels,
                            instrument=True,
                        )
                    )
                )
                expected = self.golden[name]
                for key in ("chat_calls", "embedding_calls", "retrieve_calls"):
                    self.assertEqual(observed[key], expected[key])
                got, want = dict(observed["result"]), dict(expected["result"])
                got_keys, want_keys = set(got.pop("keys")), set(want.pop("keys"))
                self.assertTrue(want_keys <= got_keys)
                self.assertEqual(got, want)
                for key, value in expected["config"].items():
                    self.assertEqual(observed["config"][key], value)

    def test_default_path_adds_no_research_keys(self):
        result, _, _ = support.run_scenario(
            self.store, self.settings, support.SCENARIOS["CH1_c_basic"]
        )
        for key in ("calls", "ledger_totals", "request_id", "retrievals", "dropped"):
            self.assertNotIn(key, result)
        with self.assertRaises(ValueError):
            support.run_scenario(
                self.store, self.settings, support.SCENARIOS["CH1_c_basic"], embedding_memo=True
            )


class LedgerTests(SharedStore):
    def test_T1_every_provider_request_has_one_event_and_cached_is_subset(self):
        scenario = support.SCENARIOS["CH3_c_coverage_repeat"]
        client = support.FakeClient(scenario["script"], cached=7)
        result = rag.answer_question(
            self.store,
            scenario["query"],
            ["a"],
            settings=self.settings,
            model_client=client,
            embedding_client=client,
            instrument=True,
            **scenario["kwargs"],
        )
        events = [e for e in result["calls"] if e["provider_request"]]
        self.assertEqual(sum(e["kind"] == "chat" for e in events), len(client.calls))
        self.assertEqual(sum(e["kind"] == "embedding" for e in events), len(client.embedding_calls))
        for event in events:
            self.assertTrue(event["usage"] is not None or event["missing_reason"])
            self.assertLessEqual(event["usage"]["cached_input"], event["usage"]["input"])
            self.assertEqual(event["channel"], "online")
        totals = result["ledger_totals"]
        self.assertEqual(totals["chat_cached_input_tokens"], 7 * len(client.calls))
        self.assertEqual(totals["chat_requests"], len(client.calls))
        # The original accounting is untouched and still drops cached tokens.
        self.assertEqual(result["pipeline_usage"]["prompt_tokens"], totals["chat_input_tokens"])
        self.assertNotIn("cached_tokens", result["pipeline_usage"])
        stages = [e["stage"] for e in events if e["kind"] == "chat"]
        self.assertEqual(stages, ["expand", "select", "coverage", "coverage", "generate"])
        embed_stages = [e["stage"] for e in events if e["kind"] == "embedding"]
        self.assertEqual(
            embed_stages,
            ["retrieve_pool", "retrieve_variant", "retrieve_variant", "retrieve_more"],
        )

    def test_T2_timeout_is_recorded_without_usage(self):
        result, client, _ = self.instrumented("CH7d_c_service_error")
        failed = [e for e in result["calls"] if e["kind"] == "chat"]
        self.assertEqual(len(failed), 1)
        self.assertEqual(failed[0]["status"], "timeout")
        self.assertIsNone(failed[0]["usage"])
        self.assertEqual(failed[0]["missing_reason"], "no_response")
        self.assertEqual(result["status"], "service_error")
        self.assertEqual(result["answer"], "Dich vu sinh cau tra loi that bai (APITimeoutError)")
        self.assertEqual(result["ledger_totals"]["failed_requests"], 1)

    def test_T3_parse_error_keeps_usage(self):
        result, _, _ = self.instrumented("CH7e_c_parse_error")
        generate = [e for e in result["calls"] if e.get("stage") == "generate"]
        self.assertEqual(generate[0]["status"], "parse_error")
        self.assertIsNotNone(generate[0]["usage"])
        self.assertIsNone(generate[0]["missing_reason"])
        self.assertEqual(result["answer"], "Model tra JSON khong hop le")

    def test_T4_missing_usage_is_explicit(self):
        scenario = dict(support.SCENARIOS["CH1_c_basic"])
        scenario["script"] = dict(
            scenario["script"], generate=[dict(support.ANSWER, __usage__=None)]
        )
        result, _, _ = support.run_scenario(self.store, self.settings, scenario, instrument=True)
        generate = [e for e in result["calls"] if e.get("stage") == "generate"][0]
        self.assertEqual(generate["missing_reason"], "provider_omitted")
        self.assertEqual(result["ledger_totals"]["usage_missing"], 1)

    def test_T5_embedding_batches_and_missing_embedding_usage(self):
        texts = [f"text number {n}" for n in range(20)]
        with telemetry.recording("offline") as ledger:
            retrieval.embed_texts(texts, support.FakeClient())
        self.assertEqual([e["n_texts"] for e in ledger.events], [16, 4])
        self.assertTrue(all(e["usage"]["input"] > 0 for e in ledger.events))
        with telemetry.recording("offline") as ledger:
            retrieval.embed_texts(["one"], support.FakeClient(embed_usage=False))
        self.assertEqual(ledger.events[0]["missing_reason"], "provider_omitted")

    def test_T7_ledger_holds_no_question_prompt_or_source_text(self):
        result, _, _ = self.instrumented("CH2_c_history")
        blob = json.dumps(
            [result["calls"], result["retrievals"], result["contexts"], result["dropped"]],
            ensure_ascii=False,
        )
        for needle in (
            "What weights does it require",
            "What is Dijkstra",
            "nonnegative edge weights",
            "Bạn trả lời bằng tiếng Việt",
            "Dijkstra trong so canh",
        ):
            self.assertNotIn(needle, blob)

    def test_T8_context_drop_report_does_not_change_context(self):
        _, chunks = retrieval.snapshot_chunks(self.store, subject_ids=["a"])
        rows = chunks[:6]
        duplicate = dict(rows[1], chunk_id="dup")
        missing = dict(rows[2], chunk_id="gone", text="unique text", source_path="Z:/none.pdf")
        candidates = rows[:3] + [duplicate, missing] + rows[3:]
        plain = rag.build_context(candidates, 4000)
        report = []
        with telemetry.recording("offline") as ledger:
            reported = rag.build_context(candidates, 4000, report)
        self.assertEqual(plain, reported)
        reasons = {item["chunk_id"]: item["reason"] for item in report}
        self.assertEqual(reasons, {"dup": "duplicate_text", "gone": "missing_source"})
        self.assertEqual(ledger.contexts[0]["dropped"], report)
        small = []
        context = rag.build_context(rows, 64, small)
        self.assertEqual(context, rag.build_context(rows, 64))
        self.assertTrue(small and all(item["reason"] == "budget" for item in small))
        self.assertEqual(len(small) + len(context[1]), len(rows))

    def test_T9_raw_ranks_before_fusion_do_not_change_results(self):
        client = support.FakeClient()
        plain = retrieval.retrieve(
            self.store, "Dijkstra weights", ["a"], "hybrid", 20, client=client
        )
        with telemetry.recording("online") as ledger:
            observed = retrieval.retrieve(
                self.store, "Dijkstra weights", ["a"], "hybrid", 20, client=client
            )
        self.assertEqual([r["chunk_id"] for r in plain], [r["chunk_id"] for r in observed])
        record = ledger.retrievals[0]
        self.assertEqual(record["fused"], [r["chunk_id"] for r in observed])
        self.assertEqual(
            [x["rank"] for x in record["bm25"]], list(range(1, len(record["bm25"]) + 1))
        )
        self.assertTrue(record["dense"])
        # BM25 scores are raw BM25, not RRF scores.
        self.assertGreater(record["bm25"][0]["score"], 0.1)

    def test_T10_integrity_errors_fail_closed_and_keep_legacy_handling(self):
        _, chunks = retrieval.snapshot_chunks(self.store, subject_ids=["a"])
        bad = dict(chunks[0], version="0" * 64)
        with self.assertRaises(IntegrityError) as caught:
            rag.build_context([bad], 4000)
        self.assertIsInstance(caught.exception, ValueError)
        self.assertIs(rag.IntegrityError, IntegrityError)

    def test_embedding_memo_is_request_scoped_and_only_skips_identical_text(self):
        result, client, _ = self.instrumented("CH5_c_page", embedding_memo=True)
        self.assertEqual(len(client.embedding_calls), 3)  # golden (memo off): 4
        self.assertEqual(len(self.golden["CH5_c_page"]["embedding_calls"]), 4)
        totals = result["ledger_totals"]
        self.assertEqual((totals["embedding_requests"], totals["embedding_memo_hits"]), (3, 1))
        hit = [e for e in result["calls"] if e["kind"] == "embedding_memo_hit"]
        self.assertEqual(hit[0]["stage"], "retrieve_page")
        observed = support.normalize_result(result, self.labels)
        expected = dict(self.golden["CH5_c_page"]["result"])
        observed.pop("keys"), expected.pop("keys")
        self.assertEqual(observed, expected)  # deterministic fake: same answer and context
        _, again, _ = self.instrumented("CH5_c_page", embedding_memo=True)
        self.assertEqual(len(again.embedding_calls), 3)  # no reuse across requests


class TempTamperedStore(unittest.TestCase):
    def test_tampered_snapshot_raises_integrity_error(self):
        with tempfile.TemporaryDirectory() as directory:
            store, _ = support.build_store(directory)
            try:
                path = Path(store.get_snapshot()["artifact_path"]) / "chunks.jsonl"
                path.write_bytes(path.read_bytes() + b"\n")
                with self.assertRaises(IntegrityError):
                    retrieval.retrieve(store, "Dijkstra", ["a"], "bm25")
            finally:
                store.close()


class JudgeAndArtifactTests(SharedStore):
    def dataset(self):
        _, chunks = retrieval.snapshot_chunks(self.store, subject_ids=["a"])
        version = next(r["version"] for r in chunks if r["file"] == "graph.pdf")
        return dict(
            questions=[
                dict(
                    question_id="Q1",
                    split="dev",
                    answerable=True,
                    subject_ids=["a"],
                    question="What edge weights does Dijkstra require?",
                    reference_answer="Nonnegative edge weights.",
                    evidence_groups=[[dict(sha256=version, page=2)]],
                )
            ]
        )

    def script(self, judge_reply):
        scenario = support.SCENARIOS["CH1_c_basic"]["script"]
        return dict(
            scenario,
            judge=[judge_reply],
            judge_correctness=[{"verdict": "correct", "reason": "ok"}],
        )

    def test_T6_research_entry_has_artifacts_and_separate_judge_ledger(self):
        client = support.FakeClient(
            self.script(
                {"verdict": "grounded", "citation_support": {"E1": "supports"}, "reason": "ok"}
            )
        )
        report = evaluate.grade_answers(
            self.store,
            self.dataset(),
            "dev",
            "hybrid",
            settings=self.settings,
            model_client=client,
            judge_client=client,
            embedding_client=client,
            mode="retry",
            correctness=True,
            instrument=True,
            repetition=1,
            protocol_role="dev",
        )
        entry = report["grades"][0]
        self.assertEqual(entry["answer"], support.ANSWER["answer"])
        self.assertEqual(entry["citations"][0]["evidence_id"], "E1")
        self.assertEqual(set(entry["citations"][0]), {"evidence_id", "chunk_id", "page", "version"})
        self.assertEqual(entry["context_chunk_ids"], entry["initial_chunk_ids"])
        self.assertEqual([e["kind"] for e in entry["judge_calls"]], ["judge", "judge"])
        self.assertTrue(all(e["channel"] == "eval" for e in entry["judge_calls"]))
        self.assertTrue(all(e["channel"] == "online" for e in entry["calls"]))
        self.assertEqual(entry["judge_totals"]["judge_requests"], 2)
        self.assertEqual(entry["ledger_totals"]["judge_requests"], 0)  # not online cost
        self.assertEqual(entry["judge_calls"][0]["request_id"], entry["request_id"])
        self.assertEqual(
            entry["drafts"], [dict(stage="generate", phase=None, validation_errors=[])]
        )
        self.assertEqual((entry["repetition"], entry["protocol_role"]), (1, "dev"))
        self.assertIn("context_gold_coverage", entry)
        self.assertTrue(report["instrumented"])

    def test_T6_judge_failure_is_an_event_with_missing_usage(self):
        client = support.FakeClient(self.script(support.APITimeoutError("judge timeout")))
        report = evaluate.grade_answers(
            self.store,
            self.dataset(),
            "dev",
            "hybrid",
            settings=self.settings,
            model_client=client,
            judge_client=client,
            embedding_client=client,
            mode="retry",
            correctness=True,
            instrument=True,
        )
        entry = report["grades"][0]
        self.assertEqual(entry["verdict"], "judge_error")
        failed = entry["judge_calls"][0]
        self.assertEqual((failed["status"], failed["missing_reason"]), ("timeout", "no_response"))

    def test_judge_can_see_only_cited_evidence(self):
        result = dict(
            status="answered",
            answer="x [E1]",
            evidence=[
                dict(evidence_id="E1", file="f", page=1, text="cited"),
                dict(evidence_id="E2", file="f", page=2, text="uncited"),
            ],
            citations=[dict(evidence_id="E1", file="f", page=1, text="cited")],
        )
        case = dict(answerable=True, question="q", reference_answer="r")
        self.assertIn("uncited", evaluate._judge_prompt(case, result, "all"))
        self.assertNotIn("uncited", evaluate._judge_prompt(case, result, "cited"))
        self.assertEqual(
            evaluate._judge_prompt(case, result), evaluate._judge_prompt(case, result, "all")
        )


class StatisticsTests(unittest.TestCase):
    def test_S1_constant_difference(self):
        a = {f"q{i}": 0.0 for i in range(10)}
        b = {q: 0.5 for q in a}
        out = evaluate.paired_cluster_bootstrap(a, b, {q: q for q in a}, resamples=500)
        self.assertEqual((out["mean_difference"], out["lb5"], out["ub95"]), (0.5, 0.5, 0.5))

    def test_S2_clustered_interval_is_wider_than_question_level(self):
        a = {f"q{i}": 1.0 for i in range(16)}
        b = dict(a)
        for i in range(8):
            b[f"q{i}"] = 0.0  # one document, eight failures moving together
        clusters = {f"q{i}": ("doc" if i < 8 else f"d{i}") for i in range(16)}
        out = evaluate.paired_cluster_bootstrap(a, b, clusters, resamples=4000)
        width = out["ub95"] - out["lb5"]
        question_width = out["question_level"]["ub95"] - out["question_level"]["lb5"]
        self.assertGreater(width, question_width)
        self.assertEqual((out["n_questions"], out["n_clusters"]), (16, 9))
        self.assertEqual(out["question_level"]["clusters"], 16)
        self.assertEqual(out, evaluate.paired_cluster_bootstrap(a, b, clusters, resamples=4000))

    def test_S3_boundaries_are_exact(self):
        classify = evaluate.classify_noninferiority
        self.assertEqual(classify(-0.0799, 0.1, 0.08), "non_inferior")
        self.assertEqual(classify(-0.08, 0.1, 0.08), "inconclusive")  # LB == -delta: not NI
        self.assertEqual(classify(-0.2, -0.08, 0.08), "inconclusive")  # UB == -delta
        self.assertEqual(classify(-0.2, -0.0801, 0.08), "inferior")
        self.assertEqual(classify(-0.1, 0.05, 0.08), "inconclusive")
        for bad in ((0.0, 0.1, 0.0), (0.0, 0.1, -0.1), (0.2, 0.1, 0.08)):
            with self.assertRaises(ValueError):
                classify(*bad)

    def test_S4_inputs_must_pair_and_have_clusters(self):
        with self.assertRaises(ValueError):
            evaluate.paired_cluster_bootstrap({"a": 1.0}, {"b": 1.0}, {"a": 1, "b": 1})
        with self.assertRaises(ValueError):
            evaluate.paired_cluster_bootstrap({"a": 1.0}, {"a": 0.0}, {})
        with self.assertRaises(ValueError):
            evaluate.paired_cluster_bootstrap({}, {}, {})

    def test_S5_repetitions_average_per_question(self):
        entries = [
            dict(question_id="q1", ok=1),
            dict(question_id="q1", ok=0),
            dict(question_id="q2", ok=1),
            dict(question_id="q2", ok=1),
        ]
        means = evaluate.per_question_means(entries, lambda e: e["ok"])
        self.assertEqual(means, {"q1": 0.5, "q2": 1.0})

    def test_strata_resample_within_each_set(self):
        a = {"x1": 1.0, "x2": 1.0, "y1": 0.0, "y2": 0.0}
        b = {"x1": 1.0, "x2": 1.0, "y1": 1.0, "y2": 1.0}
        strata = {"x1": "v3", "x2": "v3", "y1": "n", "y2": "n"}
        out = evaluate.paired_cluster_bootstrap(a, b, {q: q for q in a}, strata, resamples=500)
        # Each stratum keeps its size, so every resample mean is exactly 0.5.
        self.assertEqual((out["lb5"], out["ub95"]), (0.5, 0.5))


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.outside = base / "outside"
        self.repo.mkdir()
        self.outside.mkdir()
        self.store, self.settings = support.build_store(self.outside)
        self.snapshot = self.store.active_snapshot_id()
        self.store.close()
        self.db = self.outside / "app.sqlite3"
        self.questions = [
            dict(
                question_id="h1",
                split="test",
                answerable=True,
                subject_ids=["a"],
                question="Held-out style question one?",
            ),
            dict(
                question_id="h2",
                split="test",
                answerable=True,
                subject_ids=["a"],
                question="Held-out style question two?",
            ),
        ]

    def tearDown(self):
        self.tmp.cleanup()

    def write_dataset(self, folder, questions, name="data.json"):
        path = folder / name
        path.write_text(json.dumps(dict(questions=questions)), encoding="utf-8")
        return path

    def write_manifest(self, entries, name="manifest.json", **overrides):
        body = dict(schema=1, freeze_id="freeze-1", snapshot_id=self.snapshot, datasets=entries)
        body.update(overrides)
        path = self.outside / name
        path.write_text(json.dumps(body), encoding="utf-8")
        return path

    def entry(self, path, role, ids=("h1", "h2"), hashes=()):
        import hashlib

        return dict(
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            role=role,
            question_ids=list(ids),
            question_sha256=list(hashes),
        )

    def guard(self, manifest, dataset, role, db=None, output=None, freeze_id=None, split="test"):
        return evaluate.research_guard(
            manifest,
            dataset,
            dataset.read_bytes(),
            split,
            role,
            db or self.db,
            output or self.outside / "out.json",
            freeze_id,
            repo_root=self.repo,
        )

    def test_G1_protected_role_needs_matching_freeze_id(self):
        data = self.write_dataset(self.outside, self.questions)
        manifest = self.write_manifest([self.entry(data, "heldout")])
        for freeze in (None, "wrong"):
            with self.assertRaisesRegex(HeldOutGuardError, "freeze_id"):
                self.guard(manifest, data, "heldout", freeze_id=freeze)
        ok = self.guard(manifest, data, "heldout", freeze_id="freeze-1")
        self.assertEqual(ok["protocol_role"], "heldout")
        self.assertEqual(ok["question_ids"], ["h1", "h2"])

    def test_G2_protected_paths_must_resolve_outside_repository(self):
        inside = self.write_dataset(self.repo, self.questions)
        manifest = self.write_manifest([self.entry(inside, "heldout")])
        with self.assertRaisesRegex(HeldOutGuardError, "dataset phai nam ngoai"):
            self.guard(manifest, inside, "heldout", freeze_id="freeze-1")
        data = self.write_dataset(self.outside, self.questions)
        manifest = self.write_manifest([self.entry(data, "heldout")])
        inner_db = self.repo / "app.sqlite3"
        shutil.copyfile(self.db, inner_db)
        with self.assertRaisesRegex(HeldOutGuardError, "DB phai nam ngoai"):
            self.guard(manifest, data, "heldout", db=inner_db, freeze_id="freeze-1")
        with self.assertRaisesRegex(HeldOutGuardError, "output phai nam ngoai"):
            self.guard(manifest, data, "heldout", output=self.repo / "o.json", freeze_id="freeze-1")
        with self.assertRaisesRegex(HeldOutGuardError, "output phai nam ngoai"):
            self.guard(
                manifest,
                data,
                "heldout",
                output=self.outside / ".." / "repo" / "o.json",
                freeze_id="freeze-1",
            )

    def test_G2_link_into_repository_is_resolved(self):
        link = self.outside / "link"
        try:
            os.symlink(self.repo, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            try:
                import _winapi

                _winapi.CreateJunction(str(self.repo), str(link))
            except (ImportError, OSError, AttributeError):
                self.skipTest("Khong tao duoc symlink/junction tren may nay")
        data = self.write_dataset(self.outside, self.questions)
        manifest = self.write_manifest([self.entry(data, "heldout")])
        with self.assertRaisesRegex(HeldOutGuardError, "output phai nam ngoai"):
            self.guard(manifest, data, "heldout", output=link / "o.json", freeze_id="freeze-1")

    def test_G3_role_comes_from_manifest_not_split_label(self):
        data = self.write_dataset(self.outside, self.questions)  # split="test" in the file
        manifest = self.write_manifest([self.entry(data, "dev")])
        ok = self.guard(manifest, data, "dev")
        self.assertEqual(ok["protocol_role"], "dev")
        with self.assertRaisesRegex(HeldOutGuardError, "vai tro"):
            self.guard(manifest, data, "heldout", freeze_id="freeze-1")

    def test_G4_unknown_or_altered_dataset_is_refused(self):
        data = self.write_dataset(self.outside, self.questions)
        manifest = self.write_manifest([self.entry(data, "dev")])
        data.write_text(json.dumps(dict(questions=self.questions[:1])), encoding="utf-8")
        with self.assertRaisesRegex(HeldOutGuardError, "khong co trong manifest"):
            self.guard(manifest, data, "dev")

    def test_G5_dev_dataset_cannot_carry_protected_questions(self):
        held = self.write_dataset(self.outside, self.questions, "held.json")
        leaked = [dict(self.questions[0], question_id="d1", split="dev")]
        dev = self.write_dataset(self.outside, leaked, "dev.json")
        hashes = [evaluate.question_digest(q["question"]) for q in self.questions]
        manifest = self.write_manifest(
            [self.entry(held, "heldout", hashes=hashes), self.entry(dev, "dev", ids=["d1"])]
        )
        with self.assertRaisesRegex(HeldOutGuardError, "tap bao ve"):
            self.guard(manifest, dev, "dev", split="dev")

    def test_G6_other_refusals(self):
        data = self.write_dataset(self.outside, self.questions)
        good = [self.entry(data, "dev")]
        cases = [
            (self.write_manifest(good, "m1.json", snapshot_id="other"), {}, "snapshot"),
            (
                self.write_manifest([self.entry(data, "dev", ids=["h1"])], "m2.json"),
                {},
                "khong duoc manifest",
            ),
            (self.write_manifest(good, "m3.json", schema=2), {}, "schema"),
        ]
        for manifest, kwargs, message in cases:
            with self.subTest(message):
                with self.assertRaisesRegex(HeldOutGuardError, message):
                    self.guard(manifest, data, "dev", **kwargs)
        manifest = self.write_manifest(good)
        existing = self.outside / "exists.json"
        existing.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(HeldOutGuardError, "output da ton tai"):
            self.guard(manifest, data, "dev", output=existing)
        with self.assertRaisesRegex(HeldOutGuardError, "DB khong ton tai"):
            self.guard(manifest, data, "dev", db=self.outside / "none.sqlite3")
        with self.assertRaisesRegex(HeldOutGuardError, "manifest"):
            evaluate.research_guard(
                None, data, data.read_bytes(), "test", "dev", self.db, self.outside / "o.json"
            )

    def test_G7_refusal_happens_before_any_side_effect(self):
        data = self.write_dataset(self.outside, self.questions)
        manifest = self.write_manifest([self.entry(data, "heldout")])
        client = support.FakeClient()
        output = self.outside / "never.json"
        new_db = self.outside / "never.sqlite3"
        with self.assertRaises(HeldOutGuardError):
            evaluate.research_grade(
                data,
                manifest,
                "heldout",
                new_db,
                output,
                "test",
                "hybrid",
                freeze_id="freeze-1",
                model_client=client,
                judge_client=client,
                embedding_client=client,
            )
        self.assertFalse(output.exists())
        self.assertFalse(new_db.exists())
        self.assertEqual((client.calls, client.embedding_calls), ([], []))

    def test_G8_authorized_dev_run_writes_one_instrumented_report(self):
        questions = [
            dict(
                question_id="d1",
                split="dev",
                answerable=False,
                subject_ids=["a"],
                question="What edge weights does Dijkstra require?",
            )
        ]
        data = self.write_dataset(self.outside, questions)
        manifest = self.write_manifest([self.entry(data, "dev", ids=["d1"])])
        script = dict(
            support.SCENARIOS["CH1_c_basic"]["script"],
            judge=[{"verdict": "invented_answer", "reason": "x"}],
        )
        client = support.FakeClient(script)
        output = self.outside / "report.json"
        report = evaluate.research_grade(
            data,
            manifest,
            "dev",
            self.db,
            output,
            "dev",
            "hybrid",
            repetition=1,
            settings=self.settings,
            model_client=client,
            judge_client=client,
            embedding_client=client,
        )
        self.assertTrue(output.is_file())
        self.assertEqual(report["authorization"]["protocol_role"], "dev")
        self.assertTrue(report["embedding_memo"])
        self.assertIn("calls", report["grades"][0])

    def test_legacy_cli_refuses_protected_draft(self):
        data = self.write_dataset(self.outside, self.questions)
        import hashlib

        digest = hashlib.sha256(data.read_bytes()).hexdigest()
        argv = ["evaluate.py", "--dataset", str(data), "--split", "test", "--db", str(self.db)]
        with (
            patch.object(evaluate, "_legacy_blocked_digests", return_value={digest}),
            patch.object(sys, "argv", argv),
            patch.object(evaluate, "evaluate") as run,
        ):
            with self.assertRaises(SystemExit):
                evaluate.main()
        run.assert_not_called()


class EnvironmentTests(unittest.TestCase):
    def test_network_guard_blocks_outbound_and_dns_but_keeps_loopback(self):
        with socket.socket() as sock:
            with self.assertRaisesRegex(OSError, "blocked in tests"):
                sock.connect(("203.0.113.1", 443))
        with self.assertRaisesRegex(OSError, "blocked in tests"):
            socket.getaddrinfo("api.openai.com", 443)
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen(1)
            with socket.create_connection(server.getsockname(), timeout=2):
                pass

    def test_no_circular_import_retrieval_does_not_load_rag(self):
        code = (
            "import sys; import errors, telemetry, retrieval; "
            "assert 'rag' not in sys.modules and 'evaluate' not in sys.modules; "
            "import rag, evaluate; print('ok')"
        )
        done = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=CODE,
            capture_output=True,
            text=True,
            env=dict(os.environ, OPENAI_API_KEY="", DEEPSEEK_API_KEY=""),
            timeout=120,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), "ok")


if __name__ == "__main__":
    unittest.main()
