"""M0.3 research policies, shared budget, K0 escalation and replay (no network)."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import m0_support as support
from config import Settings
from errors import BudgetExceeded, IntegrityError
import evaluate
import rag
import telemetry

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "c_golden.json"
Q = "What edge weights does Dijkstra require?"
PAGE_Q = support.SCENARIOS["CH5_c_page"]["query"]
EXPAND = support.EXPAND
FULL = {"status": "answered", "coverage": "full", "missing": [], "answer": "Nonnegative [E1]."}
PARTIAL = {
    "status": "answered",
    "coverage": "partial",
    "missing": ["do phuc tap"],
    "answer": "Nonnegative weights [E1].",
}
INSUFF_V3 = {"status": "insufficient_evidence", "coverage": "none", "missing": ["x"], "answer": ""}
REJECT_V3 = {"status": "answered", "coverage": "full", "missing": [], "answer": "Lead.\n\nx [E1]."}
DEEP_OK = {"status": "answered", "answer": "Dijkstra requires nonnegative edge weights [E2]."}
DEEP_INSUFF = {"status": "insufficient_evidence", "answer": ""}
DEEP_REJECT = {"status": "answered", "answer": "Lead.\n\nx [E1]."}
# Reference C scenarios: retry mode with the default focused retrieval (CH1-CH7).
RETRY_SCENARIOS = [
    n
    for n, s in support.SCENARIOS.items()
    if s["kwargs"].get("mode") == "retry" and "focused_retrieval" not in s["kwargs"]
]


def golden():
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def chat_stages(result):
    return [e["stage"] for e in result["calls"] if e["kind"] == "chat"]


def requests(result, kind):
    return result["ledger_totals"][f"{kind}_requests"]


class PolicyBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.store, cls.settings = support.build_store(cls.tmp.name)
        cls.labels = support.chunk_labels(cls.store)

    @classmethod
    def tearDownClass(cls):
        cls.store.close()
        cls.tmp.cleanup()

    def run_policy(
        self, policy, script, query=Q, history=(), memo=True, settings=None, method="hybrid"
    ):
        client = support.FakeClient(script)
        retrieves = []
        with support.record_retrieve(retrieves):
            result = rag.answer_question(
                self.store,
                query,
                ["a"],
                method,
                True,
                settings or self.settings,
                client,
                client,
                mode="retry",
                history=list(history),
                policy=policy,
                embedding_memo=memo,
            )
        return result, client, retrieves


class ReferenceEquivalence(PolicyBase):
    def compare(self, name, observed):
        expected = golden()[name]
        observed = json.loads(json.dumps(observed))
        for key in ("chat_calls", "embedding_calls", "retrieve_calls"):
            self.assertEqual(observed[key], expected[key], key)
        got, want = dict(observed["result"]), dict(expected["result"])
        self.assertTrue(set(want.pop("keys")) <= set(got.pop("keys")))
        self.assertEqual(got, want)
        for key, value in expected["config"].items():
            self.assertEqual(observed["config"][key], value, key)

    def test_CH9_policy_C_reproduces_the_reference_golden(self):
        for name in RETRY_SCENARIOS:
            with self.subTest(name):
                observed = support.observe(
                    self.store, self.settings, support.SCENARIOS[name], self.labels, policy="C"
                )
                self.compare(name, observed)

    def test_policy_building_blocks_rebuild_C_exactly(self):
        """The orchestrator used by L/W12/F/K0, configured like C, equals the golden.

        This is what makes "L = C without coverage" an ablation of one component.
        """
        spec = dict(strategy="select", coverage=True, schema=rag.SCHEMA_V2, escalate=None)
        for name in RETRY_SCENARIOS:
            scenario = support.SCENARIOS[name]
            with self.subTest(name):
                client = support.FakeClient(scenario.get("script"))
                retrieves = []
                kwargs = scenario["kwargs"]
                with (
                    support.record_retrieve(retrieves),
                    telemetry.recording("online", policy="C_composed") as ledger,
                ):
                    result = rag._answer_policy(
                        self.store,
                        scenario["query"],
                        scenario.get("subjects", ["a"]),
                        kwargs["method"],
                        self.settings,
                        client,
                        client,
                        None,
                        kwargs.get("history", ()),
                        "C_composed",
                        spec,
                        rag.QueryBudget(enforce=False),
                        ledger,
                        False,
                    )
                observed = dict(
                    chat_calls=client.calls,
                    embedding_calls=client.embedding_calls,
                    retrieve_calls=retrieves,
                    result=support.normalize_result(result, self.labels),
                    config=support.stored_config(self.store, result["run_id"]),
                )
                self.compare(name, observed)


class StaticPolicies(PolicyBase):
    def test_P1_L_has_no_coverage_call(self):
        result, client, _ = self.run_policy(
            "L", dict(expand=[EXPAND], select=[{"ids": [2]}], generate=[support.ANSWER])
        )
        self.assertEqual(chat_stages(result), ["expand", "select", "generate"])
        self.assertEqual(result["retrieval_stop"], "coverage_disabled")
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["policy"], "L")
        self.assertFalse(result["cap_flags"]["chat_cap_exceeded"])

    def test_P2_L_keeps_the_page_branch_of_C(self):
        result, _, retrieves = self.run_policy(
            "L",
            dict(expand=[EXPAND], select=[{"ids": [1]}], generate=[support.ANSWER]),
            query=PAGE_Q,
        )
        reference = golden()["CH5_c_page"]
        self.assertEqual(
            [(r["method"], r["k"], r["page"]) for r in retrieves],
            [(r["method"], r["k"], r["page"]) for r in reference["retrieve_calls"]],
        )
        self.assertNotIn("coverage", chat_stages(result))
        self.assertTrue(result["page_request"]["in_context"])
        self.assertEqual(
            [support.chunk_labels(self.store)[c] for c in result["context_chunk_ids"]],
            [row[0] for row in reference["result"]["evidence"]],
        )

    def test_P3_empty_pool_spends_no_chat(self):
        result, client, _ = self.run_policy("L", {}, query="zzqx yyvw", method="bm25")
        self.assertEqual((result["status"], client.calls), ("no_evidence", []))

    def test_P4_W12_uses_fused_top_twelve_without_select(self):
        result, _, retrieves = self.run_policy(
            "W12", dict(expand=[EXPAND], generate=[support.ANSWER])
        )
        self.assertEqual(chat_stages(result), ["expand", "generate"])
        self.assertEqual(len(result["initial_chunk_ids"]), 12)  # subject "a" has 12 chunks
        self.assertEqual(self.settings.top_k, 5)
        self.assertEqual([r["k"] for r in retrieves], [20, 20, 20])

    def test_P5_W12_records_a_requested_page_dropped_by_the_budget(self):
        tight = Settings(self.settings.database, self.settings.runtime, top_k=5, context_tokens=110)
        result, _, _ = self.run_policy(
            "W12", dict(expand=[EXPAND], generate=[support.ANSWER]), query=PAGE_Q, settings=tight
        )
        self.assertTrue(result["dropped"])
        self.assertTrue(all(d["reason"] == "budget" for d in result["dropped"]))
        page7 = [d for d in result["dropped"] if d["page"] == 7]
        self.assertEqual(bool(page7), not result["page_request"]["in_context"])

    def test_P6_F_and_F_v3_share_context_and_only_the_prompt_differs(self):
        f, f_client, _ = self.run_policy("F", dict(generate=[support.ANSWER]))
        v3, v3_client, _ = self.run_policy("F_v3", dict(generate=[FULL]))
        self.assertEqual(f["context_chunk_ids"], v3["context_chunk_ids"])
        self.assertEqual(f_client.calls[0]["user_sha"], v3_client.calls[0]["user_sha"])
        self.assertNotEqual(f_client.calls[0]["system_sha"], v3_client.calls[0]["system_sha"])
        self.assertEqual(f_client.embedding_calls, v3_client.embedding_calls)
        self.assertNotIn("coverage", f)
        self.assertEqual((v3["coverage"], v3["coverage_state"]), ("full", "valid"))
        k0, k0_client, _ = self.run_policy("K0_L", dict(generate=[FULL]))
        self.assertEqual(k0_client.calls, v3_client.calls)  # fast step of K0 == F_v3
        self.assertEqual(k0["context_chunk_ids"], v3["context_chunk_ids"])

    def test_v3_prompt_differs_from_v2_by_the_json_contract_only(self):
        v2 = rag.SYSTEM_PROMPT.splitlines()
        v3 = rag.SYSTEM_PROMPT_V3_FAST.splitlines()
        self.assertEqual(len(v2), len(v3))
        self.assertEqual(sum(a != b for a, b in zip(v2, v3)), 1)


class CoverageSchema(unittest.TestCase):
    def test_P7_contract_table(self):
        cases = [
            (dict(status="answered", coverage="full", missing=[]), "valid"),
            (dict(status="answered", coverage="partial", missing=["a"]), "valid"),
            (dict(status="insufficient_evidence", coverage="none", missing=[]), "valid"),
            (dict(status="insufficient_evidence", coverage="none", missing=["a"]), "valid"),
            (dict(status="answered", coverage="none", missing=[]), "invalid:answered_none"),
            (dict(status="answered", coverage="full", missing=["a"]), "invalid:full_with_missing"),
            (
                dict(status="answered", coverage="partial", missing=[]),
                "invalid:partial_without_missing",
            ),
            (
                dict(status="insufficient_evidence", coverage="full", missing=[]),
                "invalid:insufficient_with_coverage",
            ),
            (dict(status="answered", missing=[]), "invalid:coverage_value"),
            (dict(status="answered", coverage="FULL", missing=[]), "invalid:coverage_value"),
            (dict(status="answered", coverage="full"), "invalid:missing_type"),
            (dict(status="answered", coverage="partial", missing="a"), "invalid:missing_type"),
            (dict(status="answered", coverage="partial", missing=[1]), "invalid:missing_type"),
            (dict(status="answered", coverage="partial", missing=[" "]), "invalid:missing_blank"),
            (
                dict(status="answered", coverage="partial", missing=["a"] * 11),
                "invalid:missing_size",
            ),
            (
                dict(status="answered", coverage="partial", missing=["a" * 301]),
                "invalid:missing_size",
            ),
        ]
        for payload, state in cases:
            with self.subTest(payload=payload):
                self.assertEqual(rag.validate_coverage(payload)["coverage_state"], state)

    def test_P7_fields_come_back_in_every_branch_and_never_in_v2(self):
        evidence = [dict(evidence_id="E1", text="t", chunk_id="c")]
        replies = [
            dict(FULL),
            dict(REJECT_V3),
            dict(INSUFF_V3),
        ]
        for reply in replies:
            client = support.FakeClient(dict(generate=[reply]))
            draft = rag.generate_answer(
                "q",
                "[E1] f | trang PDF 1\nt",
                evidence,
                Settings(Path("x"), Path("y")),
                client,
                partial=True,
                schema=rag.SCHEMA_V3_FAST,
            )
            with self.subTest(status=draft["status"]):
                self.assertIn(draft["coverage_state"], ("valid",))
                self.assertIn("missing", draft)
        client = support.FakeClient(dict(generate=[dict(support.ANSWER)]))
        draft = rag.generate_answer(
            "q", "[E1] f | trang PDF 1\nt", evidence, Settings(Path("x"), Path("y")), client
        )
        self.assertEqual(set(draft), {"status", "answer", "citations", "usage", "model"})
        with self.assertRaises(ValueError):
            rag.generate_answer(
                "q", "c", evidence, Settings(Path("x"), Path("y")), client, schema="x"
            )


class K0Policies(PolicyBase):
    def test_P8_confident_wrong_full_draft_is_accepted(self):
        """Known limitation: a wrong answer with valid citations and coverage=full passes."""
        wrong = dict(FULL, answer="Dijkstra accepts negative weights [E1].")
        result, client, _ = self.run_policy("K0_L", dict(generate=[wrong]))
        self.assertEqual((result["final_source"], result["escalation_reason"]), ("fast", "none"))
        self.assertEqual(result["deep_outcome"], "not_run")
        self.assertEqual(result["answer"], wrong["answer"])
        self.assertEqual(len(client.calls), 1)

    def test_P9_partial_escalates_to_deep_L_on_the_shared_pool(self):
        script = dict(generate=[PARTIAL, DEEP_OK], expand=[EXPAND], select=[{"ids": [2, 1]}])
        result, _, retrieves = self.run_policy("K0_L", script)
        self.assertEqual(chat_stages(result), ["generate", "expand", "select", "generate"])
        self.assertEqual((result["final_source"], result["deep_outcome"]), ("deep", "answered"))
        self.assertEqual(result["escalation_reason"], "coverage_partial")
        self.assertEqual(result["answer"], DEEP_OK["answer"])
        self.assertEqual(requests(result, "embedding"), 3)  # pool once + two variants
        self.assertEqual([r["k"] for r in retrieves], [20, 20, 20])
        phases = {e["phase"] for e in result["trace"]}
        self.assertEqual(phases, {"fast", "deep"})
        self.assertEqual(result["fast"]["coverage"], "partial")
        self.assertEqual(
            result["coverage"], "partial"
        )  # top-level coverage is the fast self-report

    def test_P9_deep_L_equals_standalone_L_given_the_same_pool(self):
        script_l = dict(expand=[EXPAND], select=[{"ids": [2, 1]}], generate=[DEEP_OK])
        standalone, l_client, _ = self.run_policy("L", script_l)
        k0, k0_client, _ = self.run_policy(
            "K0_L", dict(generate=[PARTIAL, DEEP_OK], expand=[EXPAND], select=[{"ids": [2, 1]}])
        )
        self.assertEqual(k0_client.calls[1:], l_client.calls)
        self.assertEqual(k0["context_chunk_ids"], standalone["context_chunk_ids"])
        self.assertEqual(k0["deep"]["initial_chunk_ids"], standalone["initial_chunk_ids"])

    def test_P10_deep_service_error_returns_fast_partial_degraded(self):
        script = dict(generate=[PARTIAL], expand=[support.APITimeoutError("t")])
        result, _, _ = self.run_policy("K0_L", script)
        self.assertEqual((result["status"], result["final_source"]), ("answered", "fast_degraded"))
        self.assertTrue(result["degraded"])
        self.assertEqual(result["deep_outcome"], "service_error")
        self.assertEqual(result["answer"], PARTIAL["answer"])

    def test_P11_deep_insufficient_after_fast_partial_is_degraded(self):
        script = dict(generate=[PARTIAL, DEEP_INSUFF], expand=[EXPAND], select=[{"ids": [1]}])
        result, _, _ = self.run_policy("K0_L", script)
        self.assertEqual(
            (result["final_source"], result["deep_outcome"]), ("fast_degraded", "insufficient")
        )
        self.assertTrue(result["degraded"])

    def test_P12_insufficient_then_insufficient_is_a_refusal(self):
        script = dict(generate=[INSUFF_V3, DEEP_INSUFF], expand=[EXPAND], select=[{"ids": [1]}])
        result, _, _ = self.run_policy("K0_L", script)
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["answer"], rag.REFUSAL)
        self.assertEqual(
            (result["final_source"], result["escalation_reason"]), ("deep", "insufficient_fast")
        )
        self.assertFalse(result["degraded"])

    def test_P13_fast_service_error_does_not_escalate(self):
        result, client, _ = self.run_policy("K0_L", dict(generate=[support.APITimeoutError("t")]))
        self.assertEqual(result["status"], "service_error")
        self.assertEqual([c["stage"] for c in client.calls], ["generate"])
        self.assertNotIn("deep", result)

    def test_P14_shared_repair_budget_blocks_a_deep_repair(self):
        script = dict(
            generate=[REJECT_V3, PARTIAL, DEEP_REJECT, DEEP_OK],
            expand=[EXPAND],
            select=[{"ids": [1]}],
        )
        result, client, _ = self.run_policy("K0_L", script)
        self.assertEqual(result["repairs_used"], 1)
        self.assertEqual(sum(1 for e in result["calls"] if e.get("stage") == "repair"), 1)
        self.assertEqual(
            (result["deep_outcome"], result["final_source"]), ("citation_rejected", "fast_degraded")
        )
        self.assertEqual(result["answer"], PARTIAL["answer"])
        self.assertEqual(len(client.calls), 5)  # DEEP_OK was never requested

    def test_P15_both_rejected_hides_all_text(self):
        script = dict(
            generate=[REJECT_V3, REJECT_V3, DEEP_REJECT], expand=[EXPAND], select=[{"ids": [1]}]
        )
        result, _, _ = self.run_policy("K0_L", script)
        self.assertEqual(result["status"], "citation_rejected")
        self.assertEqual(result["answer"], rag.CITATION_REJECTED)
        self.assertEqual(result["citations"], [])
        self.assertEqual(result["repairs_used"], 1)
        self.assertNotIn("Lead.", json.dumps(self.store.get_run(result["run_id"])["result"]))

    def test_P16_invalid_coverage_escalates(self):
        bad = dict(FULL, missing=["but something"])
        script = dict(generate=[bad, DEEP_OK], expand=[EXPAND], select=[{"ids": [2]}])
        result, _, _ = self.run_policy("K0_L", script)
        self.assertEqual(result["escalation_reason"], "coverage_invalid")
        self.assertEqual(result["coverage_state"], "invalid:full_with_missing")
        self.assertEqual(result["final_source"], "deep")

    def test_P17_P19_history_worst_case_stays_within_six_chats(self):
        script = dict(
            rewrite=[{"question": Q}],
            generate=[REJECT_V3, PARTIAL, DEEP_OK],
            expand=[EXPAND],
            select=[{"ids": [2]}],
        )
        result, _, _ = self.run_policy("K0_L", script, query="What weights?", history=["Dijkstra?"])
        self.assertEqual(
            chat_stages(result), ["rewrite", "generate", "repair", "expand", "select", "generate"]
        )
        self.assertEqual(result["cap_flags"]["chat_requests"], 6)
        self.assertFalse(result["cap_flags"]["chat_cap_exceeded"])
        self.assertEqual(sum(1 for s in chat_stages(result) if s == "rewrite"), 1)

    def test_P18_page_question_uses_at_most_three_embedding_requests(self):
        script = dict(generate=[PARTIAL, DEEP_OK], expand=[EXPAND], select=[{"ids": [1]}])
        result, client, retrieves = self.run_policy("K0_L", script, query=PAGE_Q)
        self.assertLessEqual(len(client.embedding_calls), 3)
        self.assertGreaterEqual(result["ledger_totals"]["embedding_memo_hits"], 1)
        self.assertTrue(any(r["page"] == 7 for r in retrieves))
        self.assertIn("page_request", result)

    def test_P19_soft_cap_is_observed_not_enforced(self):
        budget = rag.QueryBudget(prompt_soft_cap=10)
        with telemetry.recording("online") as ledger:
            ledger.budget = budget
            client = support.FakeClient(dict(expand=[EXPAND]))
            rag.expand_query("q", Settings(Path("x"), Path("y")), client, [])
        flags = budget.flags(ledger)
        self.assertTrue(flags["prompt_soft_cap_exceeded"])
        self.assertFalse(flags["chat_cap_exceeded"])

    def test_chat_cap_is_enforced_before_the_request_is_sent(self):
        settings = Settings(Path("x"), Path("y"))
        client = support.FakeClient(dict(expand=[EXPAND, EXPAND]))
        with telemetry.recording("online") as ledger:
            ledger.budget = rag.QueryBudget(max_chat=1)
            rag.expand_query("q", settings, client, [])
            with self.assertRaises(BudgetExceeded):
                rag.expand_query("q", settings, client, [])
        self.assertEqual(len(client.calls), 1)  # the second request never left
        self.assertEqual(telemetry.count_requests(ledger, "chat"), 1)

    def test_deep_budget_stop_is_not_reported_as_missing_evidence(self):
        with patch.object(rag.QueryBudget, "can_deepen", return_value=False):
            partial, _, _ = self.run_policy("K0_L", dict(generate=[PARTIAL]))
            insufficient, _, _ = self.run_policy("K0_L", dict(generate=[INSUFF_V3]))
        self.assertEqual(
            (partial["deep_outcome"], partial["final_source"]), ("budget_stop", "fast_degraded")
        )
        self.assertEqual(insufficient["status"], "budget_stop")
        self.assertEqual(insufficient["answer"], rag.BUDGET_STOP_ANSWER)
        self.assertNotEqual(insufficient["answer"], rag.REFUSAL)

    def test_integrity_failure_in_deep_fails_closed(self):
        original = rag.focused_retrieve

        def broken(*args, **kwargs):
            if kwargs.get("pool") is not None:
                raise IntegrityError("Snapshot chunks da thay doi; dung tra cuu de tranh sai nguon")
            return original(*args, **kwargs)

        with patch.object(rag, "focused_retrieve", side_effect=broken):
            with self.assertRaises(IntegrityError):
                self.run_policy("K0_L", dict(generate=[PARTIAL]))
            with self.assertRaises(IntegrityError):
                self.run_policy("L", dict(generate=[PARTIAL]))

    def test_P20_empty_pool_has_no_additional_chat(self):
        result, client, _ = self.run_policy("K0_W", {}, query="zzqx yyvw", method="bm25")
        self.assertEqual((result["status"], client.calls), ("no_evidence", []))
        self.assertEqual(result["escalation_reason"], "no_evidence")

    def test_K0_W_deep_is_W12(self):
        script = dict(generate=[PARTIAL, DEEP_OK], expand=[EXPAND])
        result, _, _ = self.run_policy("K0_W", script)
        self.assertEqual(chat_stages(result), ["generate", "expand", "generate"])
        self.assertEqual(len(result["deep"]["initial_chunk_ids"]), 12)

    def test_P21_policy_needs_the_research_retry_setup(self):
        bad = [
            dict(mode="baseline"),
            dict(rerank_model="gpt-4o-mini"),
            dict(use_neighbors=True),
            dict(focused_retrieval=False),
            dict(generate=False),
        ]
        for extra in bad:
            with self.subTest(extra):
                kwargs = dict(mode="retry", generate=True, policy="L")
                kwargs.update(extra)
                with self.assertRaises(ValueError):
                    rag.answer_question(
                        self.store, Q, ["a"], "hybrid", settings=self.settings, **kwargs
                    )
        with self.assertRaises(ValueError):
            rag.answer_question(
                self.store, Q, ["a"], "hybrid", True, self.settings, mode="retry", policy="K1"
            )

    def test_P22_C_with_memo_only_drops_the_duplicate_page_embedding(self):
        scenario = support.SCENARIOS["CH5_c_page"]
        observed = support.observe(
            self.store, self.settings, scenario, self.labels, policy="C", embedding_memo=True
        )
        reference = golden()["CH5_c_page"]
        self.assertEqual(len(observed["embedding_calls"]), len(reference["embedding_calls"]) - 1)
        got, want = dict(observed["result"]), dict(reference["result"])
        got.pop("keys"), want.pop("keys")
        self.assertEqual(got, want)


class ReplayTests(PolicyBase):
    """R1: replay from standalone F_v3 + L/W12 runs equals a real K0 run (same fakes)."""

    def dataset(self, question=Q):
        _, chunks = __import__("retrieval").snapshot_chunks(self.store, subject_ids=["a"])
        version = next(r["version"] for r in chunks if r["file"] == "graph.pdf")
        return dict(
            questions=[
                dict(
                    question_id="Q1",
                    split="dev",
                    answerable=True,
                    subject_ids=["a"],
                    question=question,
                    reference_answer="Nonnegative.",
                    evidence_groups=[[dict(sha256=version, page=2)]],
                )
            ]
        )

    def grade(self, policy, script, question=Q, memo=True):
        judges = dict(
            judge=[{"verdict": "grounded", "citation_support": {}, "reason": "ok"}],
            judge_correctness=[{"verdict": "correct", "reason": "ok"}],
        )
        client = support.FakeClient(dict(script, **judges))
        report = evaluate.grade_answers(
            self.store,
            self.dataset(question),
            "dev",
            "hybrid",
            settings=self.settings,
            model_client=client,
            judge_client=client,
            embedding_client=client,
            mode="retry",
            correctness=True,
            policy=policy,
            embedding_memo=memo,
            repetition=1,
        )
        report["dataset_sha256"] = "d" * 64
        return report

    CASES = {
        "accept": (
            dict(generate=[FULL]),
            dict(expand=[EXPAND], select=[{"ids": [2]}], generate=[DEEP_OK]),
        ),
        "partial_deep_ok": (
            dict(generate=[PARTIAL]),
            dict(expand=[EXPAND], select=[{"ids": [2, 1]}], generate=[DEEP_OK]),
        ),
        "partial_deep_insufficient": (
            dict(generate=[PARTIAL]),
            dict(expand=[EXPAND], select=[{"ids": [1]}], generate=[DEEP_INSUFF]),
        ),
        "insufficient_both": (
            dict(generate=[INSUFF_V3]),
            dict(expand=[EXPAND], select=[{"ids": [1]}], generate=[DEEP_INSUFF]),
        ),
        "repair_spent_deep_rejected": (
            dict(generate=[REJECT_V3, PARTIAL]),
            dict(expand=[EXPAND], select=[{"ids": [1]}], generate=[DEEP_REJECT, DEEP_OK]),
        ),
        "invalid_coverage": (
            dict(generate=[dict(FULL, missing=["x"])]),
            dict(expand=[EXPAND], select=[{"ids": [2]}], generate=[DEEP_OK]),
        ),
        # Page questions: the page query equals the pool query, so K0 serves it from the
        # request memo in both phases; replay must count those as memo hits, not requests.
        "page_partial_deep_ok": (
            dict(generate=[PARTIAL]),
            dict(expand=[EXPAND], select=[{"ids": [1]}], generate=[DEEP_OK]),
            PAGE_Q,
        ),
        "page_accept": (
            dict(generate=[FULL]),
            dict(expand=[EXPAND], select=[{"ids": [1]}], generate=[DEEP_OK]),
            PAGE_Q,
        ),
    }
    COMPARED = (
        "status",
        "final_source",
        "deep_outcome",
        "degraded",
        "escalation_reason",
        "verdict",
        "correctness",
    )
    COST = (
        "chat_requests",
        "chat_input_tokens",
        "chat_output_tokens",
        "embedding_requests",
        "embedding_texts",
        "embedding_tokens",
        "embedding_memo_hits",
        "judge_requests",
    )

    def test_R1_replay_matches_a_real_K0_run(self):
        cases = [
            (name, case, policy, deep_policy, standalone_memo)
            for name, case in self.CASES.items()
            for policy, deep_policy in (("K0_L", "L"), ("K0_W", "W12"))
            for standalone_memo in (True, False)
        ]
        for name, case, policy, deep_policy, standalone_memo in cases:
            fast_script, deep_script, *rest = case
            question = rest[0] if rest else Q
            if deep_policy == "W12":
                deep_script = {k: v for k, v in deep_script.items() if k != "select"}
            with self.subTest(case=name, policy=policy, standalone_memo=standalone_memo):
                # Standalone runs may or may not use the memo; K0 itself always does.
                fast = self.grade("F_v3", fast_script, question, standalone_memo)
                deep = self.grade(deep_policy, deep_script, question, standalone_memo)
                combined = dict(fast_script)
                for key, value in deep_script.items():
                    combined[key] = combined.get(key, []) + value
                real = self.grade(policy, combined, question)["grades"][0]
                if question == PAGE_Q:
                    self.assertGreater(real["ledger_totals"]["embedding_memo_hits"], 0)
                replay = evaluate.replay_k0(
                    fast["grades"][0],
                    deep["grades"][0],
                    evaluate.replay_meta(fast),
                    evaluate.replay_meta(deep),
                    policy=policy,
                )
                self.assertTrue(replay["replayable"], replay.get("reasons"))
                self.assertTrue(replay["pool_match"])
                for key in self.COMPARED:
                    expected = real.get(key) if key != "status" else real["answer_status"]
                    if key in ("deep_outcome", "final_source", "degraded", "escalation_reason"):
                        expected = real[key]
                    self.assertEqual(replay[key], expected, key)
                for key in self.COST:
                    self.assertEqual(replay["cost"][key], real["ledger_totals"][key], key)
                self.assertIsNone(replay["latency_ms"])

    def test_R2_missing_fields_or_mismatches_are_not_replayed(self):
        fast = self.grade("F_v3", dict(generate=[PARTIAL]))
        deep = self.grade("L", dict(expand=[EXPAND], select=[{"ids": [1]}], generate=[DEEP_OK]))
        f, d = fast["grades"][0], deep["grades"][0]
        meta_f, meta_d = evaluate.replay_meta(fast), evaluate.replay_meta(deep)
        broken = {k: v for k, v in f.items() if k != "calls"}
        self.assertFalse(evaluate.replay_k0(broken, d, meta_f, meta_d)["replayable"])
        other = dict(d, repetition=2)
        self.assertIn(
            "repetition_mismatch", evaluate.replay_k0(f, other, meta_f, meta_d)["reasons"]
        )
        self.assertIn(
            "snapshot_id_mismatch",
            evaluate.replay_k0(f, d, meta_f, dict(meta_d, snapshot_id="x"))["reasons"],
        )
        self.assertIn(
            "deep_policy_mismatch",
            evaluate.replay_k0(f, d, meta_f, meta_d, policy="K0_W")["reasons"],
        )
        self.assertIn(
            "effective_query_mismatch",
            evaluate.replay_k0(f, dict(d, effective_query_sha256="0"), meta_f, meta_d)["reasons"],
        )


if __name__ == "__main__":
    unittest.main()
