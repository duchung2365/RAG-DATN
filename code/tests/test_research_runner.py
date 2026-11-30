"""Research runner: plans, budget gate, resumable execution and preregistered screening."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import research_runner as rr


def entry(qid, ok=True, answerable=True, status="answered", tokens=1000, rep=1, **extra):
    return dict(
        question_id=qid,
        answerable=answerable,
        answer_status=status,
        verdict="grounded" if ok else "wrong_or_ungrounded",
        correctness="correct" if ok else "incorrect",
        ledger_totals=dict(
            chat_input_tokens=tokens,
            chat_output_tokens=50,
            embedding_tokens=20,
            chat_requests=2,
            embedding_requests=1,
        ),
        judge_totals=dict(judge_input_tokens=300, judge_requests=2),
        latency_ms=1000.0,
        repetition=rep,
        **extra,
    )


def unapproved_budget():
    """Budget fixture independent of the live RESEARCH_BUDGET.json: nothing approved or spent."""
    budget = json.loads(rr.BUDGET_FILE.read_text(encoding="utf-8"))
    budget["approved"] = dict(paid_api_tokens=0, provider_data_permission_D6=False)
    budget["spent"] = dict(
        chat_prompt_tokens=0,
        chat_completion_tokens=0,
        embedding_tokens=0,
        judge_prompt_tokens=0,
        api_requests=0,
        by_phase={"M0": 0, "M1": 0, "M2": 0, "M3": 0, "M4": 0},
    )
    return budget


def dev_keys(limit=30):
    keys = []
    for name, split, _, q in rr.dev_questions():
        if q["answerable"] and name == "v3_dev.json":
            keys.append((name, q["question_id"]))
    return keys[:limit]


class PlanAndGate(unittest.TestCase):
    def test_stage_plans_are_deterministic_and_sized(self):
        e2 = rr.plan("E2")
        self.assertEqual({b["policy"] for b in e2}, {"C", "L"})
        self.assertEqual({b["repetition"] for b in e2}, {1, 2})
        self.assertTrue(all(Path(b["output"]).parent.name == "E2" for b in e2))
        pilot = rr.plan("M2c")
        self.assertEqual(sum(b["questions"] for b in pilot), 10)
        self.assertEqual(pilot, rr.plan("M2c"))
        e7 = rr.plan("E7")
        self.assertEqual(sum(b["questions"] for b in e7 if b["policy"] == "K0_L"), 40)

    def test_gate_refuses_without_budget_permission_key_or_db(self):
        budget = unapproved_budget()
        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            reasons = rr.budget_gate(1000, budget)
        self.assertTrue(any(r.startswith("BL-1") for r in reasons))
        self.assertTrue(any(r.startswith("BL-2") for r in reasons))
        approved = dict(
            budget,
            approved=dict(
                budget["approved"], paid_api_tokens=10**7, provider_data_permission_D6=True
            ),
        )
        with (
            tempfile.NamedTemporaryFile() as db,
            patch.object(rr, "RESEARCH_DB", Path(db.name)),
            patch.dict("os.environ", {"OPENAI_API_KEY": "placeholder"}),
        ):
            self.assertEqual(rr.budget_gate(1000, approved), [])
            self.assertTrue(rr.budget_gate(10**7, approved))  # 1.2 x estimate exceeds

    def test_run_without_approval_is_refused_and_spends_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            budget_path = Path(tmp) / "budget.json"
            budget_path.write_text(json.dumps(unapproved_budget()), encoding="utf-8")
            with (
                patch.object(rr, "RUNS", Path(tmp) / "m3"),
                patch.dict("os.environ", {"OPENAI_API_KEY": "placeholder"}),
            ):
                result = rr.run("M2c", budget_path=budget_path)
        self.assertFalse(result["ran"])
        self.assertTrue(any(r.startswith("BL-2") for r in result["refused"]))


class Execution(unittest.TestCase):
    def test_runs_are_resumable_and_usage_is_booked(self):
        with tempfile.TemporaryDirectory() as tmp:
            budget_path = Path(tmp) / "budget.json"
            budget_path.write_text(json.dumps(unapproved_budget()), encoding="utf-8")
            calls = []

            def fake_runner(dataset, manifest, role, db, output, split, method, **kw):
                calls.append((Path(dataset).name, split, kw["policy"], kw["question_ids"]))
                report = dict(grades=[entry("x"), entry("y", status="service_error")][:1])
                Path(output).parent.mkdir(parents=True, exist_ok=True)
                Path(output).write_text(json.dumps(report), encoding="utf-8")
                return report

            with patch.object(rr, "RUNS", Path(tmp) / "m3"):
                first = rr.run("M2c", runner=fake_runner, budget_path=budget_path)
                again = rr.run("M2c", runner=fake_runner, budget_path=budget_path)
            self.assertTrue(first["ran"])
            self.assertEqual(len(calls), len(rr.plan("M2c")))
            self.assertTrue(all(d.get("skipped") for d in again["done"]))
            spent = json.loads(budget_path.read_text(encoding="utf-8"))["spent"]
            self.assertEqual(spent["chat_prompt_tokens"], 1000 * len(calls))
            self.assertEqual(spent["judge_prompt_tokens"], 300 * len(calls))
            self.assertGreater(spent["by_phase"]["M2"], 0)
            self.assertTrue(all(c[3] for c in calls))  # pilot passes explicit question IDs


class LoadRuns(unittest.TestCase):
    def test_pilot_runs_do_not_enter_screening(self):
        with tempfile.TemporaryDirectory() as tmp:
            for stage, rep in (("M2c", 1), ("E2", 1), ("E2", 2)):
                folder = Path(tmp) / stage
                folder.mkdir(exist_ok=True)
                report = dict(policy="C", repetition=rep, grades=[entry("q1", rep=rep)])
                (folder / f"v3_dev__dev__C__r{rep}.json").write_text(
                    json.dumps(report), encoding="utf-8"
                )
            with patch.object(rr.evaluate, "replay_meta", return_value={}):
                runs, _ = rr.load_runs(Path(tmp))
            self.assertEqual(len(runs["C"][("v3_dev.json", "q1")]), 2)


class Screening(unittest.TestCase):
    def runs(self, candidate_ok, tokens):
        keys = dev_keys()
        runs = {"C": {k: [entry(k[1], tokens=6000, rep=r) for r in (1, 2)] for k in keys}}
        for policy, ok in candidate_ok.items():
            runs[policy] = {
                k: [entry(k[1], ok=ok(i), tokens=tokens[policy], rep=r) for r in (1, 2)]
                for i, k in enumerate(keys)
            }
        return runs

    def test_cheapest_passing_candidate_is_selected(self):
        runs = self.runs(
            {"L": lambda i: True, "W12": lambda i: i % 2 == 0}, {"L": 4000, "W12": 2700}
        )
        result = rr.screen(runs)
        self.assertEqual(result["candidates"]["L"]["status"], "pass")
        self.assertEqual(result["candidates"]["W12"]["status"], "not_screened_in")
        self.assertFalse(result["candidates"]["W12"]["checks"]["quality_lb5"])
        self.assertEqual(result["candidates"]["K0_L"]["status"], "not_run")
        self.assertEqual(result["selected"], "L")

    def test_tie_within_five_percent_prefers_simpler_policy(self):
        runs = self.runs({"L": lambda i: True, "W12": lambda i: True}, {"L": 2700, "W12": 2800})
        self.assertEqual(rr.screen(runs)["selected"], "W12")

    def test_no_passing_candidate_keeps_C(self):
        runs = self.runs({"L": lambda i: False}, {"L": 1000})
        result = rr.screen(runs)
        self.assertEqual(result["selected"], "C")
        self.assertIsNotNone(result["selection_note"])

    def test_k0_needs_sensitivity_accepted_error_and_e7_agreement(self):
        keys = dev_keys()
        runs = self.runs({}, {})
        replay = {
            k: [
                dict(
                    entry(k[1], tokens=1500),
                    accepted_fast=i % 3 != 0,
                    fast_context_gold_coverage=0.0 if i % 3 == 0 else 1.0,
                )
            ]
            for i, k in enumerate(keys)
        }
        good = rr.screen(runs, {"K0_L": replay}, {"K0_L": 0.95})["candidates"]["K0_L"]
        self.assertEqual(good["status"], "pass")
        self.assertEqual(good["k0"]["sensitivity"], 1.0)
        no_e7 = rr.screen(runs, {"K0_L": replay}, {"K0_L": None})["candidates"]["K0_L"]
        self.assertEqual(no_e7["status"], "not_screened_in")
        blind = {k: [dict(e, accepted_fast=True) for e in v] for k, v in replay.items()}
        bad = rr.screen(runs, {"K0_L": blind}, {"K0_L": 0.95})["candidates"]["K0_L"]
        self.assertFalse(bad["checks"]["sensitivity"])

    def test_metric_definitions(self):
        self.assertEqual(rr.gc(entry("a")), 1.0)
        self.assertEqual(rr.gc(entry("a", status="insufficient_evidence")), 0.0)
        partial = dict(entry("a"), correctness="partially_correct")
        self.assertEqual(rr.gc(partial), 0.0)
        self.assertTrue(rr.wrong_or_ungrounded(entry("a", ok=False)))
        self.assertEqual(rr.wilson(0, 0), None)
        low, high = rr.wilson(8, 10)
        self.assertTrue(low < 0.8 < high)


class M4(unittest.TestCase):
    """Candidate lock, owner-run M4 with dev settings, text-free export and section 8 analysis."""

    def heldout(self, tmp, questions=6):
        folder = Path(tmp) / "RAG_HELDOUT"
        folder.mkdir()
        manifest = dict(freeze_id="freeze-test", datasets=[])
        (folder / "manifest.frozen.json").write_text(json.dumps(manifest), encoding="utf-8")
        dataset = dict(
            questions=[
                dict(question_id=f"H{i}", question=f"secret question {i}", cluster=f"c{i // 2}")
                for i in range(questions)
            ]
        )
        (folder / "v3_test.json").write_text(json.dumps(dataset), encoding="utf-8")
        (folder / "heldout.sqlite3").write_bytes(b"")
        lock = Path(tmp) / "lock.json"
        lock.write_text(
            json.dumps(dict(selected="L", m4_allowed=True, freeze_id="freeze-test")),
            encoding="utf-8",
        )
        return folder, lock

    def test_lock_is_written_once_and_blocks_m4_when_no_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "m.json"
            manifest.write_text(json.dumps(dict(freeze_id="freeze-x")), encoding="utf-8")
            path = Path(tmp) / "lock.json"
            lock = rr.lock_candidate(dict(selected="C", selection_note="none"), path, manifest)
            self.assertFalse(lock["m4_allowed"])
            self.assertEqual(lock["freeze_id"], "freeze-x")
            with self.assertRaises(FileExistsError):
                rr.lock_candidate(dict(selected="L"), path, manifest)
            result = rr.m4_run(tmp, runner=lambda *a, **k: None, lock_path=path)
            self.assertFalse(result["ran"])

    def test_m4_runs_counterbalanced_with_dev_settings_and_resumes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder, lock = self.heldout(tmp)
            budget_path = Path(tmp) / "budget.json"
            budget_path.write_text(json.dumps(unapproved_budget()), encoding="utf-8")
            calls = []

            def fake_runner(dataset, manifest, role, db, output, split, method, **kw):
                calls.append((role, split, kw["policy"], kw["repetition"], kw))
                report = dict(grades=[entry("H0", rep=kw["repetition"])])
                Path(output).parent.mkdir(parents=True, exist_ok=True)
                Path(output).write_text(json.dumps(report), encoding="utf-8")
                return report

            first = rr.m4_run(folder, runner=fake_runner, budget_path=budget_path, lock_path=lock)
            self.assertTrue(first["ran"])
            self.assertEqual(
                [(c[2], c[3]) for c in calls], [("C", 1), ("L", 1), ("L", 2), ("C", 2)]
            )
            for role, split, _, _, kw in calls:
                self.assertEqual((role, split), ("heldout", "test"))
                self.assertEqual(kw["mode"], "retry")
                self.assertEqual(kw["judge_evidence"], "cited")
                self.assertEqual(kw["freeze_id"], "freeze-test")
                self.assertFalse(kw["use_history"])
            again = rr.m4_run(folder, runner=fake_runner, budget_path=budget_path, lock_path=lock)
            self.assertEqual(len(calls), 4)
            self.assertTrue(all(d["skipped"] for d in again["done"]))
            spent = json.loads(budget_path.read_text(encoding="utf-8"))["spent"]
            self.assertGreater(spent["by_phase"]["M4"], 0)

    def test_export_keeps_ids_and_numbers_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder, _ = self.heldout(tmp)
            (folder / "m4").mkdir()
            graded = dict(
                entry("H1"),
                answer="secret answer",
                reason="secret judge reason",
                trace=[dict(query="secret query")],
                calls=[dict(usage=dict(prompt_tokens=1), missing_reason=None)],
                judge_calls=[dict(usage=None, missing_reason=None)],
            )
            report = dict(
                policy="C",
                repetition=1,
                protocol_role="heldout",
                git_dirty=False,
                authorization=dict(freeze_id="freeze-test", question_ids=["H1"]),
                grades=[graded],
            )
            (folder / "m4" / "C__r1.json").write_text(json.dumps(report), encoding="utf-8")
            export = rr.m4_export(folder, Path(tmp) / "export.json")
            text = (Path(tmp) / "export.json").read_text(encoding="utf-8")
            self.assertNotIn("secret", text)
            row = export["reports"][0]["grades"][0]
            self.assertEqual(row["cluster"], "c0")
            self.assertEqual(row["calls_without_usage"], 1)
            self.assertEqual(export["reports"][0]["freeze_id"], "freeze-test")

    def export(self, candidate_ok, dirty=False, missing_usage=0):
        reports = []
        for policy, ok in (("C", lambda i: True), ("L", candidate_ok)):
            for rep in (1, 2):
                grades = []
                for i in range(40):
                    row = entry(f"H{i}", ok=ok(i), rep=rep, tokens=6000 if policy == "C" else 2000)
                    row.update(cluster=f"c{i}", calls_without_usage=missing_usage)
                    grades.append(row)
                reports.append(
                    dict(
                        policy=policy,
                        repetition=rep,
                        protocol_role="heldout",
                        freeze_id="freeze-test",
                        git_dirty=dirty,
                        code_sha256={"rag.py": "x"},
                        grades=grades,
                    )
                )
        return dict(reports=reports)

    def test_analysis_classifies_preregistered_outcomes(self):
        lock = dict(selected="L", freeze_id="freeze-test")
        same = rr.m4_analyze(self.export(lambda i: True), lock)
        self.assertEqual(same["outcome"], "non_inferior")
        self.assertTrue(same["success"])
        self.assertEqual(same["questions"], 40)
        self.assertTrue(same["ac2"]["prompt_ratio"] <= 0.5)
        worse = rr.m4_analyze(self.export(lambda i: i % 2 == 0), lock)
        self.assertEqual(worse["outcome"], "inferior")
        self.assertFalse(worse["success"])
        dirty = rr.m4_analyze(self.export(lambda i: True, dirty=True), lock)
        self.assertEqual(dirty["status"], "problems")
        self.assertFalse(dirty["success"])
        unaccounted = rr.m4_analyze(self.export(lambda i: True, missing_usage=1), lock)
        self.assertFalse(unaccounted["checks"]["ac5"])
        self.assertFalse(unaccounted["success"])


if __name__ == "__main__":
    unittest.main()
