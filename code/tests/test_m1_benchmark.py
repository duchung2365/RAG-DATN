"""M1.1 benchmark tooling on synthetic data only (no held-out content, no network)."""

import contextlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

import m0_support as support
import benchmark
from config import ROOT
from errors import HeldOutGuardError
import retrieval

NODE = shutil.which("node")


class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name)
        cls.store, cls.settings = support.build_store(cls.base / "corpus")
        cls.db = cls.store.path
        _, chunks = retrieval.snapshot_chunks(cls.store)
        cls.sha = {row["file"]: row["version"] for row in chunks}
        cls.snapshot = cls.store.active_snapshot_id()
        cls.store.close()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.work = Path(tempfile.mkdtemp(dir=self.base))

    def label(self, file, page, contains=None):
        out = dict(sha256=self.sha[file], page=page, region="whole_page")
        if contains:
            out["contains"] = contains
        return out

    def q(self, qid, text, subject, groups, answerable=True, **extra):
        return dict(
            question_id=qid,
            split="test",
            family=qid,
            subject_ids=[subject],
            question=text,
            answerable=answerable,
            reference_answer="Synthetic reference." if answerable else "",
            evidence_groups=groups,
            category="lookup" if answerable else "unanswerable",
            **extra,
        )

    def questions(self):
        L = self.label
        return [
            self.q("S1", "What edge weights does Dijkstra require?", "a", [[L("graph.pdf", 2)]]),
            self.q(
                "S2",
                "Name the source vertex role and weight rule of Dijkstra",
                "a",
                [[L("graph.pdf", 2, "source vertex")], [L("graph.pdf", 2, "nonnegative")]],
            ),
            self.q(
                "S3",
                "Compare Bellman-Ford with first normal form",
                "a",
                [[L("graph.pdf", 3)], [L("db.pdf", 1)]],
            ),
            self.q("S4", "What keeps an AVL tree balanced?", "a", [[L("tree.pdf", 2)]]),
            self.q("S5", "What does first normal form require?", "b", [[L("db.pdf", 1)]]),
            self.q("S6", "What identifies each record uniquely?", "b", [[L("db.pdf", 2)]]),
            self.q(
                "S7",
                "Who invented the Fibonacci heap?",
                "a",
                [],
                answerable=False,
                absence_checked_terms=["Fibonacci", "Fredman"],
            ),
            self.q("S8", "Which DBMS vendor is cheapest?", "b", [], answerable=False),
            self.q("S9", "what EDGE weights does Dijkstra require ??", "a", [[L("graph.pdf", 5)]]),
            self.q(
                "S10",
                "Heap property </script><b>x</b> in a max heap?",
                "a",
                [[L("tree.pdf", 3)]],
            ),
        ]

    def old_dev(self):
        return [self.q("D1", "What does ACID stand for?", "b", [[self.label("db.pdf", 3)]])]

    def write(self, name, questions, **top):
        path = self.work / name
        body = dict(version="synthetic-v1", snapshot_id=self.snapshot, questions=questions, **top)
        path.write_text(json.dumps(body), encoding="utf-8")
        return path

    def full_review(self, dataset_path, overrides=None):
        data = json.loads(dataset_path.read_text(encoding="utf-8"))
        decisions = {}
        for q in data["questions"]:
            answerable = q["answerable"]
            decisions[q["question_id"]] = dict(
                decision="accept",
                question=q["question"],
                reference_answer=q["reference_answer"],
                clarity="clear",
                corpus_answerable="yes" if answerable else "no",
                evidence_status="complete" if answerable else "not_applicable",
                question_type=benchmark.suggest_type(q),
                question_language="en",
                evidence_language="en",
                required_facts="",
                page_fix="",
                absence_confirmed=not answerable,
                searched_terms="" if answerable else "fibonacci, vendor",
                note="",
                at="2026-11-30T00:00:00Z",
            )
        for qid, change in (overrides or {}).items():
            decisions[qid].update(change)
        review = dict(
            kind=benchmark.REVIEW_KIND,
            schema=benchmark.REVIEW_SCHEMA,
            dataset_sha256=benchmark.sha256_bytes(dataset_path.read_bytes()),
            reviewer="tester",
            exported_at="2026-11-30T00:00:00Z",
            decisions=decisions,
        )
        path = self.work / "review.json"
        path.write_text(json.dumps(review), encoding="utf-8")
        return path

    def texts(self):
        return [q["question"] for q in self.questions()]


def run_cli(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        benchmark.main(argv)
    return out.getvalue()


class ValidateAndHints(Fixture):
    def test_validate_reports_ids_only(self):
        bad = self.questions()
        bad[0] = dict(bad[0], evidence_groups=[])
        bad.append(dict(bad[1]))  # duplicate ID
        path = self.write("bad.json", bad)
        output = run_cli(["validate", "--dataset", str(path)])
        result = json.loads(output)
        self.assertFalse(result["ok"])
        self.assertTrue(any(p.startswith("S1:") for p in result["problems"]))
        self.assertTrue(any(p.startswith("S2:") for p in result["problems"]))
        for text in self.texts():
            self.assertNotIn(text, output)

    def test_type_and_language_hints(self):
        by = {q["question_id"]: q for q in self.questions()}
        self.assertEqual(benchmark.suggest_type(by["S1"]), "single_fact")
        self.assertEqual(benchmark.suggest_type(by["S2"]), "single_passage_multi_fact")
        self.assertEqual(benchmark.suggest_type(by["S3"]), "multi_passage")
        self.assertEqual(benchmark.suggest_type(by["S7"]), "unanswerable")
        self.assertEqual(benchmark.language_of("Thuật toán Dijkstra yêu cầu gì?"), "vi")
        self.assertEqual(benchmark.language_of("What does Dijkstra require?"), "en")
        self.assertEqual(
            benchmark.language_of("Explain primary key, foreign key và index trong database"),
            "mixed",
        )


class ReviewPage(Fixture):
    def build(self, **kwargs):
        dataset = self.write("draft.json", self.questions())
        out = self.work / "review.html"
        result = benchmark.build_review_page(dataset, out, self.db, **kwargs)
        html = out.read_text(encoding="utf-8")
        payload = json.loads(
            re.search(r'<script id="payload" type="application/json">(.*?)</script>', html, re.S)[1]
        )
        return dataset, out, result, html, payload

    def test_page_is_self_contained_and_escapes_script_breakers(self):
        _, _, result, html, payload = self.build()
        self.assertEqual(result["questions"], 10)
        self.assertEqual(html.count("</script>"), 2)  # payload + code; injection is escaped
        self.assertNotRegex(html, r"https?://(?!127\.0\.0\.1)")  # no remote asset or call
        self.assertNotIn("fetch(", html)
        items = {i["id"]: i for i in payload["items"]}
        self.assertEqual(items["S10"]["question"], "Heap property </script><b>x</b> in a max heap?")
        self.assertEqual(items["S3"]["suggest"]["question_type"], "multi_passage")
        self.assertEqual(len(items["S2"]["groups"]), 2)
        self.assertTrue(items["S1"]["groups"][0][0]["text"])
        self.assertGreater(result["page_images"], 0)
        # BM25 hints exist only when some term matches; S8 has no matching term.
        self.assertTrue(items["S7"]["hints"])
        self.assertEqual(items["S8"]["hints"], [])
        self.assertTrue(all(i["hints"] == [] for i in payload["items"] if i["answerable"]))
        self.assertEqual(items["S7"]["absence_checked_terms"], ["Fibonacci", "Fredman"])
        self.assertTrue(payload["meta"]["legacy_key"].startswith("duyet_test_v3:"))
        self.assertNotIn("machine", items["S1"])  # no pre-verdict shown to the reviewer

    def test_review_page_must_be_written_outside_the_repository(self):
        dataset = self.write("draft.json", self.questions())
        with self.assertRaises(HeldOutGuardError):
            benchmark.build_review_page(dataset, ROOT / "never_written.html", self.db)
        self.assertFalse((ROOT / "never_written.html").exists())

    def test_no_images_mode(self):
        _, _, result, _, payload = self.build(images=False)
        self.assertEqual((result["page_images"], payload["images"]), (0, {}))


@unittest.skipUnless(NODE, "can node de kiem JS")
class ReviewScript(Fixture):
    def node(self, script):
        js = self.work / "review.js"
        js.write_text(benchmark.REVIEW_JS, encoding="utf-8")
        runner = self.work / "run.js"
        runner.write_text(script.replace("__JS__", json.dumps(str(js))), encoding="utf-8")
        done = subprocess.run([NODE, str(runner)], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_script_parses(self):
        js = self.work / "check.js"
        js.write_text(benchmark.REVIEW_JS, encoding="utf-8")
        done = subprocess.run([NODE, "--check", str(js)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_page_and_python_apply_the_same_rules(self):
        base = dict(
            decision="accept",
            question="q",
            reference_answer="a",
            clarity="clear",
            corpus_answerable="yes",
            evidence_status="complete",
            question_type="single_fact",
            question_language="vi",
            evidence_language="en",
            page_fix="",
            absence_confirmed=False,
            searched_terms="",
            note="",
        )
        records = [
            base,
            dict(base, decision=""),
            dict(base, decision="reject"),
            dict(base, decision="reject", note="mo ho"),
            dict(base, clarity="ambiguous"),
            dict(base, clarity="ambiguous", decision="edit"),
            dict(base, corpus_answerable="no"),
            dict(
                base,
                corpus_answerable="no",
                question_type="unanswerable",
                evidence_status="not_applicable",
            ),
            dict(
                base,
                corpus_answerable="no",
                question_type="unanswerable",
                evidence_status="not_applicable",
                absence_confirmed=True,
                searched_terms="x",
            ),
            dict(base, evidence_status="wrong_page"),
            dict(base, evidence_status="wrong_page", page_fix="12, 14"),
            dict(base, page_fix="12a"),
            dict(base, reference_answer=" "),
            dict(base, evidence_status="not_applicable"),
            dict(base, question_language="fr"),
            dict(base, corpus_answerable="uncertain"),
        ]
        cases = []
        for groups in ([[{"page": 1}]], []):
            for record in records:
                cases.append(dict(item=dict(groups=groups), record=record))
        expected = [
            benchmark.record_problems(dict(evidence_groups=c["item"]["groups"]), c["record"])
            for c in cases
        ]
        got = self.node(
            "const m = require(__JS__);\n"
            f"const cases = {json.dumps(cases)};\n"
            "console.log(JSON.stringify(cases.map((c) => m.problems(c.item, c.record))));\n"
        )
        self.assertEqual(got, expected)

    def test_legacy_decisions_are_carried_over_in_both_languages(self):
        dataset = self.write("draft.json", self.questions())
        data = json.loads(dataset.read_text(encoding="utf-8"))
        legacy = dict(
            kind=benchmark.LEGACY_REVIEW_KIND,
            decisions={
                "S1": dict(decision="ok", question="Q1", reference_answer="A1", note=""),
                "S2": dict(decision="drop", question="Q2", reference_answer="A2", note="trung"),
                "S4": dict(decision="edit", question="Q4 edited", reference_answer="A4", note=""),
                "ZZ": dict(decision="ok"),
            },
        )
        python = benchmark.from_legacy(legacy, data)
        self.assertEqual(
            {k: v["decision"] for k, v in python.items()},
            {"S1": "accept", "S2": "reject", "S4": "edit"},
        )
        items = [
            dict(
                id=q["question_id"],
                question=q["question"],
                reference_answer=q["reference_answer"],
                answerable=q["answerable"],
                groups=q["evidence_groups"],
                absence_checked_terms=[],
                suggest=dict(
                    question_type="single_fact", question_language="en", evidence_language="en"
                ),
            )
            for q in data["questions"]
        ]
        got = self.node(
            "const m = require(__JS__);\n"
            f"const out = m.fromLegacy({json.dumps(legacy)}, {json.dumps(items)});\n"
            "console.log(JSON.stringify(Object.fromEntries(Object.entries(out).map(([k, v]) => [k, [v.decision, v.question, v.migrated_from]]))));\n"
        )
        self.assertEqual(
            got,
            {
                "S1": ["accept", "Q1", "test_v3_human_review"],
                "S2": ["reject", "Q2", "test_v3_human_review"],
                "S4": ["edit", "Q4 edited", "test_v3_human_review"],
            },
        )
        with self.assertRaises(ValueError):
            benchmark.from_legacy(dict(kind="other"), data)


class ApplyReview(Fixture):
    def test_incomplete_or_invalid_review_writes_nothing(self):
        dataset = self.write("draft.json", self.questions())
        review = self.full_review(dataset, {"S4": dict(clarity="ambiguous")})
        payload = json.loads(review.read_text(encoding="utf-8"))
        del payload["decisions"]["S6"]
        review.write_text(json.dumps(payload), encoding="utf-8")
        out = self.work / "reviewed.json"
        result = benchmark.apply_review(dataset, review, out)
        self.assertFalse(result["ok"])
        self.assertEqual(result["missing"], ["S6"])
        self.assertIn("cau mo ho phai sua hoac loai", result["invalid"]["S4"])
        self.assertFalse(out.exists())

    def test_edits_labels_rejections_and_corpus_answerability(self):
        dataset = self.write("draft.json", self.questions())
        review = self.full_review(
            dataset,
            {
                "S1": dict(decision="accept", question="What weights must Dijkstra edges have?"),
                "S2": dict(decision="reject", note="trung y voi S1"),
                "S4": dict(evidence_status="wrong_page", page_fix="3"),
                "S5": dict(corpus_answerable="uncertain"),
                "S6": dict(
                    corpus_answerable="no",
                    question_type="unanswerable",
                    evidence_status="not_applicable",
                    absence_confirmed=True,
                    searched_terms="record, khoa",
                ),
            },
        )
        out = self.work / "reviewed.json"
        result = benchmark.apply_review(dataset, review, out)
        self.assertTrue(result["ok"], result)
        data = json.loads(out.read_text(encoding="utf-8"))
        by = {q["question_id"]: q for q in data["questions"]}
        self.assertNotIn("S2", by)
        self.assertEqual(data["rejected"], [dict(question_id="S2", reason="trung y voi S1")])
        self.assertEqual(by["S1"]["review"]["decision"], "edit")  # accept + changed text
        self.assertEqual(by["S1"]["question"], "What weights must Dijkstra edges have?")
        self.assertEqual(by["S4"]["evidence_groups"], [[dict(sha256=self.sha["tree.pdf"], page=3)]])
        self.assertFalse(by["S5"]["primary_eligible"])
        self.assertFalse(by["S6"]["answerable"])
        self.assertEqual(by["S6"]["evidence_groups"], [])
        self.assertEqual(data["review_status"], "human_reviewed")
        self.assertEqual(result["kept"], 9)

    def test_review_must_belong_to_the_dataset(self):
        dataset = self.write("draft.json", self.questions())
        review = self.full_review(dataset)
        other = self.write("other.json", self.questions()[:3])
        with self.assertRaisesRegex(ValueError, "dataset khac"):
            benchmark.apply_review(other, review, self.work / "x.json")
        with self.assertRaises(HeldOutGuardError):
            benchmark.apply_review(dataset, review, ROOT / "never.json")


class NearDuplicatesAndClusters(Fixture):
    def test_near_duplicates_ignore_case_accents_and_punctuation(self):
        pairs = benchmark.near_duplicates(self.questions())
        self.assertIn(("S1", "S9"), [(a, b) for a, b, _ in pairs])
        vi = [
            dict(question_id="A", question="Thuật toán Dijkstra yêu cầu trọng số gì?"),
            dict(question_id="B", question="thuat toan dijkstra yeu cau trong so gi"),
            dict(question_id="C", question="Cây AVL cân bằng như thế nào?"),
        ]
        pairs = benchmark.near_duplicates(vi)
        self.assertEqual([(a, b) for a, b, _ in pairs], [("A", "B")])
        self.assertEqual(benchmark.near_duplicates(vi, threshold=1.01), [])

    def test_clusters_join_documents_near_duplicates_and_refusals(self):
        questions = self.questions()
        clusters = benchmark.cluster_questions(questions, benchmark.near_duplicates(questions))
        self.assertEqual(clusters["S3"], clusters["S5"])  # graph + db joined by S3
        self.assertEqual(clusters["S1"], clusters["S9"])
        self.assertEqual(clusters["S4"], clusters["S10"])  # same document
        self.assertNotEqual(clusters["S4"], clusters["S1"])
        self.assertNotEqual(clusters["S7"], clusters["S8"])  # refusals grouped by subject


class Split(Fixture):
    def reviewed(self):
        dataset = self.write("draft.json", self.questions())
        out = self.work / "reviewed.json"
        self.assertTrue(benchmark.apply_review(dataset, self.full_review(dataset), out)["ok"])
        return out

    def test_document_disjoint_split_keeps_seen_documents_out_of_test(self):
        reviewed = self.reviewed()
        old = self.write("old_dev.json", self.old_dev())
        paths = dict(
            dev_out=self.work / "dev.json",
            test_out=self.work / "test.json",
            report_out=self.work / "report.json",
        )
        report = benchmark.write_split(reviewed, [old], "document_disjoint", 1, 0.65, **paths)
        self.assertEqual(report["test_documents_seen_in_old_dev"], 0)
        self.assertEqual(report["documents_in_both_splits"], 0)
        test = json.loads(paths["test_out"].read_text(encoding="utf-8"))
        dev = json.loads(paths["dev_out"].read_text(encoding="utf-8"))
        self.assertEqual({q["question_id"] for q in test["questions"]}, {"S4", "S10"})
        self.assertTrue(all(q["split"] == "test" for q in test["questions"]))
        self.assertTrue(all(q["split"] == "dev" for q in dev["questions"]))
        self.assertEqual(len(test["questions"]) + len(dev["questions"]), 10)
        text = paths["report_out"].read_text(encoding="utf-8")
        for question in self.texts():
            self.assertNotIn(question, text)
        again = self.work / "again"
        again.mkdir()
        repeat = benchmark.write_split(
            reviewed,
            [old],
            "document_disjoint",
            1,
            0.65,
            again / "d.json",
            again / "t.json",
            again / "r.json",
        )
        self.assertEqual(repeat["assignment"], report["assignment"])

    def test_near_duplicate_of_old_dev_is_never_in_test(self):
        questions = self.questions()
        old = [
            dict(
                question_id="D9",
                question="What keeps an AVL tree balanced ?",
                evidence_groups=[],
                answerable=False,
                subject_ids=["a"],
            )
        ]
        assignment, _, report = benchmark.split_questions(questions, old)
        self.assertEqual(assignment["S4"], "dev")
        self.assertEqual(report["near_duplicates_with_old_dev_in_test"], 0)

    def test_stratified_split_is_seeded_and_reports_seen_clusters(self):
        questions = self.questions() + [
            self.q(
                f"T{i}",
                f"Distinct synthetic question number {i} about trees",
                "a",
                [[self.label("tree.pdf", 1 + i % 4)]],
            )
            for i in range(4)
        ]
        old = self.old_dev()
        first = benchmark.split_questions(questions, old, "stratified", seed=7, test_fraction=0.5)
        second = benchmark.split_questions(questions, old, "stratified", seed=7, test_fraction=0.5)
        self.assertEqual(first[0], second[0])
        self.assertIn("seen_document_clusters_in_test", first[2])
        self.assertEqual(first[2]["documents_in_both_splits"], 0)

    def test_split_needs_a_completed_human_review_and_external_test_path(self):
        draft = self.write("draft.json", self.questions())
        with self.assertRaisesRegex(HeldOutGuardError, "duyet"):
            benchmark.write_split(
                draft,
                [],
                "document_disjoint",
                1,
                0.65,
                self.work / "d.json",
                self.work / "t.json",
                self.work / "r.json",
            )
        with self.assertRaises(HeldOutGuardError):
            benchmark.write_split(
                self.reviewed(),
                [],
                "document_disjoint",
                1,
                0.65,
                self.work / "d.json",
                ROOT / "t.json",
                self.work / "r.json",
            )
        self.assertFalse((ROOT / "t.json").exists())


class ManifestAndGuard(Fixture):
    def split_files(self):
        dev = self.write("dev.json", [dict(q, split="dev") for q in self.questions()[:5]])
        test = self.write("test.json", self.questions()[5:])
        return dev, test

    def test_unfrozen_manifest_blocks_protected_runs_then_freeze_allows_them(self):
        dev, test = self.split_files()
        manifest = self.work / "manifest.json"
        built = benchmark.build_manifest([("dev", dev), ("heldout", test)], self.snapshot, manifest)
        self.assertFalse(built["frozen"])
        output = self.work / "out" / "heldout.json"
        with self.assertRaisesRegex(HeldOutGuardError, "chua dong bang"):
            benchmark.preflight(manifest, test, "heldout", self.db, output, built["freeze_id"])
        ok_dev = benchmark.preflight(manifest, dev, "dev", self.db, output, split="dev")
        self.assertEqual(ok_dev["questions"], 5)
        frozen = self.work / "manifest.frozen.json"
        freeze_id = benchmark.freeze_manifest(manifest, frozen)
        self.assertTrue(freeze_id.startswith("freeze-"))
        ok = benchmark.preflight(frozen, test, "heldout", self.db, output, freeze_id)
        self.assertEqual((ok["protocol_role"], ok["questions"]), ("heldout", 5))
        self.assertNotIn("question_ids", ok)
        with self.assertRaises(ValueError):
            benchmark.freeze_manifest(frozen, self.work / "twice.json")

    def test_verify_detects_tampering_and_snapshot(self):
        dev, test = self.split_files()
        manifest = self.work / "manifest.json"
        benchmark.build_manifest([("dev", dev), ("heldout", test)], self.snapshot, manifest)
        ok = benchmark.verify_manifest(manifest, [("dev", dev), ("heldout", test)], self.db)
        self.assertTrue(ok["ok"])
        self.assertTrue(ok["snapshot_matches_db"])
        data = json.loads(test.read_text(encoding="utf-8"))
        data["questions"][0]["question"] += " changed"
        test.write_text(json.dumps(data), encoding="utf-8")
        bad = benchmark.verify_manifest(manifest, [("dev", dev), ("heldout", test)])
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["manifest_datasets_not_checked"], [ok["checks"][1]["sha256"]])
        wrong_role = benchmark.verify_manifest(manifest, [("heldout", dev)])
        self.assertIn("vai tro khac manifest", wrong_role["checks"][0]["problems"])

    def test_manifest_rejects_a_dataset_pinned_to_another_snapshot(self):
        other = self.write("pinned.json", self.questions()[:2])
        data = json.loads(other.read_text(encoding="utf-8"))
        data["snapshot_id"] = "another"
        other.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "snapshot"):
            benchmark.build_manifest([("dev", other)], self.snapshot, self.work / "m.json")

    def test_cli_outputs_carry_no_question_text(self):
        dev, test = self.split_files()
        manifest = self.work / "m.json"
        outputs = [
            run_cli(
                [
                    "manifest",
                    "--entry",
                    f"dev={dev}",
                    "--entry",
                    f"heldout={test}",
                    "--db",
                    str(self.db),
                    "--out",
                    str(manifest),
                ]
            ),
            run_cli(["verify-manifest", "--manifest", str(manifest), "--entry", f"heldout={test}"]),
            run_cli(["near-dup", "--dataset", str(test), "--against", str(dev)]),
        ]
        for output in outputs:
            for question in self.texts():
                self.assertNotIn(question, output)


class ResearchRuntime(Fixture):
    def test_research_db_copy_leaves_the_source_untouched(self):
        before = benchmark.sha256_bytes(self.db.read_bytes())
        dest = self.work / "research" / "dev.sqlite3"
        info = benchmark.research_db(self.db, dest)
        self.assertEqual(benchmark.sha256_bytes(self.db.read_bytes()), before)
        self.assertEqual(info["source_sha256"], before)
        self.assertEqual(info["snapshot_id"], self.snapshot)
        self.assertTrue((dest.parent / "dev.sqlite3.provenance.json").is_file())
        self.assertEqual(benchmark.read_snapshot(dest)[0], self.snapshot)
        with self.assertRaises(FileExistsError):
            benchmark.research_db(self.db, dest)
        with self.assertRaises(ValueError):
            benchmark.research_db(self.db, self.db)
        with self.assertRaises(HeldOutGuardError):
            benchmark.research_db(self.db, ROOT / "runtime" / "never.sqlite3", role="heldout")

    def test_review_page_reads_the_db_without_writing(self):
        before = benchmark.sha256_bytes(self.db.read_bytes())
        dataset = self.write("draft.json", self.questions())
        benchmark.build_review_page(dataset, self.work / "r.html", self.db, images=False)
        self.assertEqual(benchmark.sha256_bytes(self.db.read_bytes()), before)


class NaturalQuestions(Fixture):
    def write_csv(self, name, columns, rows):
        path = self.work / name
        import csv

        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def rows(self):
        questions = [
            dict(
                writer_id="sv1",
                written_at="2026-12-01",
                subject_id="a",
                question="Dijkstra dung duoc voi trong so am khong?",
                question_language="vi",
                writer_expects="answerable",
                writer_note="",
            ),
            dict(
                writer_id="sv2",
                written_at="2026-12-01",
                subject_id="b",
                question="He quan tri nao re nhat?",
                question_language="vi",
                writer_expects="unsure",
                writer_note="",
            ),
        ]
        notes = [
            dict(
                question_id="N001",
                corpus_answerable="yes",
                reference_answer="Khong.",
                required_facts="trong so khong am",
                evidence="graph.pdf:2:nonnegative | graph.pdf:3",
                question_type="multi_passage",
                searched_terms="",
                annotator_id="owner",
                second_checker_id="",
                annotation_note="",
            ),
            dict(
                question_id="N002",
                corpus_answerable="no",
                reference_answer="",
                required_facts="",
                evidence="",
                question_type="unanswerable",
                searched_terms="gia, vendor",
                annotator_id="owner",
                second_checker_id="ban",
                annotation_note="",
            ),
        ]
        return questions, notes

    def test_template_and_valid_import(self):
        paths = benchmark.n_template(self.work / "tpl")
        self.assertEqual(len(paths), 2)
        questions, notes = self.rows()
        q = self.write_csv("q.csv", benchmark.N_QUESTION_COLUMNS, questions)
        a = self.write_csv("a.csv", benchmark.N_ANNOTATION_COLUMNS, notes)
        out = self.work / "n.json"
        result = benchmark.n_import(q, a, out, self.db)
        self.assertTrue(result["ok"], result)
        data = json.loads(out.read_text(encoding="utf-8"))
        first, second = data["questions"]
        self.assertEqual(len(first["evidence_groups"]), 2)
        self.assertEqual(first["evidence_groups"][0][0]["contains"], "nonnegative")
        self.assertFalse(second["answerable"])
        self.assertEqual(second["review"]["second_checker_id"], "ban")
        self.assertTrue(all(q["split"] == "test" for q in data["questions"]))

    def test_import_refuses_unverified_refusals_and_unknown_evidence(self):
        questions, notes = self.rows()
        notes[1]["second_checker_id"] = "owner"  # same person cannot confirm absence
        notes[0]["evidence"] = "missing.pdf:2"
        questions[1]["subject_id"] = "zz"
        q = self.write_csv("q.csv", benchmark.N_QUESTION_COLUMNS, questions)
        a = self.write_csv("a.csv", benchmark.N_ANNOTATION_COLUMNS, notes)
        out = self.work / "n.json"
        result = benchmark.n_import(q, a, out, self.db)
        self.assertFalse(result["ok"])
        self.assertIn("khong xac dinh duy nhat tai lieu trong snapshot", result["problems"]["N001"])
        self.assertIn("cau khong co dap an can nguoi thu hai xac nhan", result["problems"]["N002"])
        self.assertIn("subject_id khong co trong snapshot", result["problems"]["N002"])
        self.assertFalse(out.exists())
        with self.assertRaises(HeldOutGuardError):
            benchmark.n_import(q, a, ROOT / "n.json", self.db)

    def test_evidence_reference_by_sha_prefix(self):
        groups = benchmark.parse_evidence(
            f"{self.sha['tree.pdf'][:10]}:2 / tree.pdf:3",
            {sha: file for file, sha in self.sha.items()},
        )
        self.assertEqual([[label["page"] for label in g] for g in groups], [[2, 3]])

    def test_local_search_needs_no_api(self):
        hits = benchmark.search_corpus("Dijkstra nonnegative", ["a"], 3, self.db)
        self.assertTrue(hits)
        self.assertEqual(hits[0]["file"], "graph.pdf")


if __name__ == "__main__":
    unittest.main()


class Audit(Fixture):
    """auto-validation-v1.1 on synthetic items: every hard check fires, soft flags noted."""

    def audit(self, questions, dev=()):
        path = self.write("audit_in.json", questions)
        dev_paths = []
        if dev:
            dev_paths.append(self.write("audit_dev.json", list(dev)))
        report = benchmark.audit_dataset(path, self.db, dev_paths)
        return path, report

    def good(self, qid="G1", **extra):
        item = self.q(
            qid,
            "Which edge weights are required for the Dijkstra shortest path method?",
            "a",
            [[self.label("graph.pdf", 2, "nonnegative edge weights")]],
        )
        item["reference_answer"] = "Dijkstra requires nonnegative edge weights."
        item.update(extra)
        return item

    def test_every_hard_check_fires(self):
        L = self.label
        bad = [
            self.good("OK"),
            self.good("A2", evidence_groups=[[dict(sha256="0" * 64, page=2)]]),
            self.good("A3", evidence_groups=[[L("graph.pdf", 99)]]),
            self.good("A4", evidence_groups=[[L("graph.pdf", 2, "not on this page at all")]]),
            self.good("A5", subject_ids=["b"]),
            self.good(
                "A6", reference_answer="Photosynthesis happens inside chloroplasts with light."
            ),
            self.good("A8", question="Dijkstra weights?"),
            self.q(
                "A7",
                "Who designed the union find heap tree?",
                "a",
                [],
                answerable=False,
                absence_checked_terms=["Kruskal"],
            ),
            self.q(
                "U1",
                "Who invented the Fibonacci heap structure?",
                "a",
                [],
                answerable=False,
                absence_checked_terms=["Fibonacci"],
            ),
        ]
        _, report = self.audit(bad)
        items = report["items"]
        self.assertEqual(items["OK"]["decision"], "accept")
        self.assertEqual(items["U1"]["decision"], "accept")
        expected = {
            "A2": "A2_source",
            "A3": "A3_page",
            "A4": "A4_contains",
            "A5": "A5_scope",
            "A6": "A6_answer_support",
            "A8": "A8_too_short",
            "A7": "A7_absence_term_found",
        }
        for qid, code in expected.items():
            with self.subTest(qid):
                self.assertEqual(items[qid]["decision"], "quarantine")
                self.assertIn(code, items[qid]["hard"])
        self.assertEqual(report["audit_version"], "auto-validation-v1.1")
        self.assertIn("not_performed", report["independent_llm_reviewer"])

    def test_soft_flags_do_not_quarantine(self):
        L = self.label
        items = [
            self.good("D1", question="It requires which edge weights for the shortest path?"),
            self.good(
                "C1",
                question="Dijkstra algorithm finds the shortest path from a source vertex?",
                evidence_groups=[[L("graph.pdf", 2)]],
            ),
            self.good(
                "T1",
                evidence_groups=[[L("graph.pdf", 1)]],
                reference_answer="Contents shortest path spanning tree flows",
            ),
            self.good(
                "X1", reference_answer="Dijkstra yêu cầu trọng số cạnh không âm trên đồ thị."
            ),
            self.good("N1"),
            self.good(
                "N2",
                question="which EDGE weights are required for the dijkstra shortest path method",
            ),
        ]
        dev = [self.q("DV", "What does ACID stand for?", "b", [[L("db.pdf", 3)]])]
        _, report = self.audit(items, dev)
        flags = {k: v["soft"] for k, v in report["items"].items()}
        self.assertTrue(all(v["decision"] == "accept" for v in report["items"].values()))
        self.assertIn("deictic_reference", flags["D1"])
        self.assertFalse(report["items"]["D1"]["primary_eligible"])
        self.assertIn("lexical_copy", flags["C1"])
        self.assertIn("toc_like_evidence", flags["T1"])
        self.assertIn("support_unchecked_crosslingual", flags["X1"])
        self.assertIn("near_duplicate_internal", flags["N1"])
        _, seen = self.audit(
            [
                self.good(
                    "S",
                    evidence_groups=[[L("db.pdf", 1)]],
                    subject_ids=["b"],
                    reference_answer="atomic values first normal form",
                )
            ],
            dev,
        )
        self.assertIn("seen_document", seen["items"]["S"]["soft"])

    def test_audit_cli_and_auto_review(self):
        questions = [self.good("OK"), self.good("A8", question="Dijkstra weights?")]
        path = self.write("audit_cli.json", questions)
        report_path = self.work / "audit.json"
        output = run_cli(
            ["audit", "--dataset", str(path), "--db", str(self.db), "--out", str(report_path)]
        )
        for q in questions:
            self.assertNotIn(q["question"], output)
            self.assertNotIn(q["question"], report_path.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(output)["quarantined_ids"], ["A8"])
        out = self.work / "validated.json"
        result = benchmark.auto_review(path, report_path, out)
        self.assertEqual((result["kept"], result["quarantined"]), (1, 1))
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["review_status"], "automated_validated")
        self.assertFalse(data["questions"][0]["review"]["human_reviewed"])
        self.assertEqual(data["quarantined"], [dict(question_id="A8", codes=["A8_too_short"])])
        with self.assertRaises(HeldOutGuardError):
            benchmark.auto_review(path, report_path, ROOT / "never.json")
        other = self.write("other.json", questions[:1])
        with self.assertRaises(ValueError):
            benchmark.auto_review(other, report_path, self.work / "x.json")
        report = benchmark.write_split(
            out,
            [],
            "document_disjoint",
            1,
            0.65,
            self.work / "d.json",
            self.work / "t.json",
            self.work / "r.json",
        )
        self.assertEqual(report["review_status"], "automated_validated")
