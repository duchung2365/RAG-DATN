"""Shared fakes for M0 tests: synthetic corpus, scripted client, call recorders.

Everything here is synthetic. No real course material, benchmark question, API key
or network access is used; the fake client replaces the provider at the
`client.chat.completions.create` / `client.embeddings.create` level so the real
request/validation code in rag.py and retrieval.py runs.
"""

from contextlib import contextmanager
import hashlib
import inspect
import itertools
import json
from pathlib import Path
import re
from types import SimpleNamespace
from unittest.mock import patch
import uuid

from config import Settings
import ingestion
import rag
import retrieval
from storage import Storage

DIM = retrieval.EMBEDDING_DIMENSIONS

# Synthetic ASCII text (the default PDF font has no Vietnamese glyphs).
CORPUS = {
    ("graph.pdf", "a"): [
        "Chapter 3 Graph algorithms\nContents: shortest path, spanning tree, flows",
        "Dijkstra algorithm finds the shortest path from a source vertex.\n"
        "Dijkstra requires nonnegative edge weights.",
        "Bellman-Ford algorithm handles negative edge weights\nand detects negative cycles.",
        "Thuat toan Prim xay dung cay khung nho nhat\nbang cach them canh nhe nhat.",
        "Kruskal algorithm sorts edges by weight\nand uses a union-find structure.",
        "Do phuc tap cua Dijkstra voi hang doi uu tien\nla O((V+E) log V).",
        "Max flow: Ford-Fulkerson augments paths\nuntil no augmenting path remains.",
        "Topological sort orders vertices of a DAG\nusing depth first search finishing times.",
    ],
    ("tree.pdf", "a"): [
        "Binary search tree keeps smaller keys on the left\nand larger keys on the right.",
        "AVL tree rotations keep the height balanced\nafter insert and delete.",
        "Heap property: parent key is at least the child key\nin a max heap.",
        "Cay do den (red-black tree) bao dam chieu cao\nla O(log n).",
    ],
    ("db.pdf", "b"): [
        "Database normalization reduces redundancy.\nFirst normal form requires atomic values.",
        "Khoa chinh xac dinh duy nhat moi ban ghi trong bang.",
        "Transaction ACID: atomicity, consistency,\nisolation and durability.",
    ],
}


def embed_vector(text):
    """Deterministic bag-of-words hashing vector (not a semantic model)."""
    vector = [0.0] * DIM
    for token in re.findall(r"[a-z0-9]+", text.lower()):
        vector[int(hashlib.md5(token.encode()).hexdigest(), 16) % DIM] += 1.0
    if not any(vector):
        vector[0] = 1.0
    return vector


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def make_pdf(path, pages):
    pdf = ingestion.load_pymupdf()
    with pdf.open() as doc:
        for text in pages:
            doc.new_page().insert_text((50, 100), text)
        # Fixed metadata and trailer ID: identical bytes, hence identical checksums.
        doc.set_metadata({})
        doc.save(path, no_new_id=True)
    return path


def build_store(base, dense=True):
    """Ingest, approve and publish the synthetic corpus into a temp store.

    Document/version IDs are UUIDs in production; here they come from a counter so
    chunk IDs, and therefore tie-breaks in ranking, are the same on every run.
    """
    base = Path(base)
    counter = itertools.count(1)
    with patch("uuid.uuid4", side_effect=lambda: uuid.UUID(int=next(counter))):
        store = Storage(base / "app.sqlite3")
        store.add_subject("Subject A", "a")
        store.add_subject("Subject B", "b")
        versions = []
        for (name, subject), pages in CORPUS.items():
            info = ingestion.ingest_one(store, make_pdf(base / name, pages), [subject], "page-text")
            store.review_version(info["version_id"], True, "Synthetic fixture verified")
            versions.append(info["version_id"])
        retrieval.publish_corpus(store, versions, with_dense=dense, client=FakeClient())
    settings = Settings(store.path, base, top_k=5)
    return store, settings


def usage_payload(prompt_tokens, completion_tokens, cached=0):
    return dict(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
        prompt_tokens_details=dict(cached_tokens=cached, audio_tokens=0),
        completion_tokens_details=dict(reasoning_tokens=0),
    )


def chat_stage(system):
    if "câu hỏi độc lập" in system:
        return "rewrite"
    if rag.EXPAND_PROMPT in system:
        return "expand"
    if rag.SELECT_PROMPT in system:
        return "select"
    if "Kiểm tra đủ bằng chứng cho từng ý" in system:
        return "coverage"
    if rag.VERIFICATION_PROMPT in system:
        return "verify"
    if system.startswith(rag.CLOSED_BOOK_PROMPT):
        return "closed_book"
    if system.startswith("Bạn là giám khảo so sánh"):
        return "judge_correctness"
    if system.startswith("Bạn là giám khảo"):
        return "judge"
    if "Xếp các đoạn theo mức hỗ trợ" in system:
        return "rerank"
    if system.startswith("Bạn trả lời bằng tiếng Việt dựa duy nhất"):
        return "generate"
    return "unknown"


class ProviderFailure(Exception):
    """Stands in for an SDK exception (timeout, HTTP error)."""


class APITimeoutError(ProviderFailure):
    pass


class FakeClient:
    """Scripted chat + embedding client.

    script: {stage: [reply, ...]} where a reply is a dict (sent as JSON), a str (raw
    content), an Exception instance (raised by create) or a callable(system, user).
    A reply wrapped as dict(__usage__=None, ...) is returned without usage.
    """

    def __init__(self, script=None, cached=0, embed_usage=True, model="fake-model"):
        self.script = {k: list(v) for k, v in (script or {}).items()}
        self.calls = []
        self.embedding_calls = []
        self.cached = cached
        self.embed_usage = embed_usage
        self.model = model
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._chat))
        self.embeddings = SimpleNamespace(create=self._embed)

    def _chat(self, **kwargs):
        messages = kwargs["messages"]
        system = messages[0]["content"]
        user = messages[-1]["content"]
        stage = chat_stage(system)
        self.calls.append(
            dict(
                stage=stage,
                system_sha=sha(system),
                user_sha=sha(user),
                max_tokens=kwargs.get("max_tokens"),
                temperature=kwargs.get("temperature"),
                response_format=kwargs.get("response_format"),
                model=kwargs.get("model"),
            )
        )
        queue = self.script.get(stage)
        if not queue:
            self.calls[-1]["exhausted"] = True
            raise ProviderFailure(f"script exhausted for {stage}")
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if callable(reply):
            reply = reply(system, user)
        with_usage = True
        if isinstance(reply, dict) and "__usage__" in reply:
            reply = dict(reply)
            with_usage = reply.pop("__usage__") is not None
        content = reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)
        prompt_tokens = (len(system) + len(user)) // 4
        usage = usage_payload(prompt_tokens, 10, min(self.cached, prompt_tokens))
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
            usage=SimpleNamespace(model_dump=lambda: dict(usage)) if with_usage else None,
            model=self.model,
        )

    def _embed(self, **kwargs):
        texts = list(kwargs["input"])
        self.embedding_calls.append([sha(t) for t in texts])
        rows = [SimpleNamespace(index=n, embedding=embed_vector(t)) for n, t in enumerate(texts)]
        tokens = sum(len(t) // 4 + 1 for t in texts)
        usage = (
            SimpleNamespace(
                prompt_tokens=tokens,
                total_tokens=tokens,
                model_dump=lambda: dict(prompt_tokens=tokens, total_tokens=tokens),
            )
            if self.embed_usage
            else None
        )
        return SimpleNamespace(data=rows, usage=usage, model=kwargs.get("model"))

    def close(self):
        pass


@contextmanager
def record_retrieve(log):
    """Record the retrieval arguments that matter for behavior; still runs retrieval."""
    original = retrieval.retrieve
    signature = inspect.signature(original)

    def wrapper(*args, **kwargs):
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        a = bound.arguments
        log.append(
            dict(
                query=a["query"],
                subject_ids=a["subject_ids"],
                method=a["method"],
                k=a["k"],
                page=a["page"],
                deduplicate=a["deduplicate"],
            )
        )
        return original(*args, **kwargs)

    with patch.object(retrieval, "retrieve", wrapper):
        yield


def chunk_labels(store):
    _, chunks = retrieval.snapshot_chunks(store)
    return {
        row["chunk_id"]: f"{row['file']}#p{row['page']}:{row['region']}:{row['char_start']}"
        for row in chunks
    }


_ID_LISTS = ("candidate_chunk_ids", "selected", "new_chunk_ids")


def normalize_trace(trace, labels):
    events = []
    for step in trace:
        event = {}
        for key, value in step.items():
            if key == "latency_ms":
                continue
            if key in _ID_LISTS:
                value = [labels.get(v, v) for v in value]
            event[key] = value
        events.append(event)
    return events


def normalize_result(result, labels):
    """Stable view of a result: temp paths, hashes, UUIDs and timings removed."""

    def rows(items):
        return [
            [labels.get(r["chunk_id"], r["chunk_id"]), r.get("evidence_id"), sha(r["text"])]
            for r in items
        ]

    out = dict(keys=sorted(result))
    for key in (
        "status",
        "answer",
        "mode",
        "retrieval_stop",
        "context_tokens",
        "validation_errors",
        "usage",
        "pipeline_usage",
        "model",
        "long_context",
        "verified_claims",
    ):
        if key in result:
            out[key] = result[key]
    out["evidence"] = rows(result.get("evidence", []))
    out["citations"] = rows(result.get("citations", []))
    if "retrieval_results" in result:
        out["retrieval_results"] = rows(result["retrieval_results"])
    if "initial_chunk_ids" in result:
        out["initial_chunk_ids"] = [labels.get(c, c) for c in result["initial_chunk_ids"]]
    if "trace" in result:
        out["trace"] = normalize_trace(result["trace"], labels)
    return out


def stored_config(store, run_id):
    row = store.connection.execute(
        "SELECT config_json FROM query_runs WHERE run_id = ?", (run_id,)
    ).fetchone()
    return json.loads(row[0])


def run_scenario(store, settings, scenario, **extra):
    """Run one scenario through answer_question with a fresh scripted client."""
    client = FakeClient(scenario.get("script"))
    retrieves = []
    kwargs = dict(scenario["kwargs"])
    kwargs.update(extra)
    with record_retrieve(retrieves):
        result = rag.answer_question(
            store,
            scenario["query"],
            scenario.get("subjects", ["a"]),
            settings=settings,
            model_client=client,
            embedding_client=client,
            **kwargs,
        )
    return result, client, retrieves


def observe(store, settings, scenario, labels, **extra):
    result, client, retrieves = run_scenario(store, settings, scenario, **extra)
    return dict(
        chat_calls=client.calls,
        embedding_calls=client.embedding_calls,
        retrieve_calls=retrieves,
        result=normalize_result(result, labels),
        config=stored_config(store, result["run_id"]),
    )


ANSWER = {"status": "answered", "answer": "Dijkstra requires nonnegative edge weights [E1]."}
EXPAND = {"queries": ["Dijkstra trong so canh", "Dijkstra nonnegative edge weight requirement"]}

# CH1-CH8 of RAG_M0_READINESS.md section 6.1. CH9 (policy="C") reuses these goldens.
SCENARIOS = {
    "CH1_c_basic": dict(
        query="What edge weights does Dijkstra require?",
        kwargs=dict(method="hybrid", generate=True, mode="retry"),
        script=dict(
            expand=[EXPAND],
            select=[{"ids": [2, 1]}],
            coverage=[{"missing_query": ""}],
            generate=[ANSWER],
        ),
    ),
    "CH2_c_history": dict(
        query="What weights does it require?",
        kwargs=dict(method="hybrid", generate=True, mode="retry", history=["What is Dijkstra?"]),
        script=dict(
            rewrite=[{"question": "What weights does Dijkstra require?"}],
            expand=[EXPAND],
            select=[{"ids": [1]}],
            coverage=[{"missing_query": ""}],
            generate=[ANSWER],
        ),
    ),
    "CH3_c_coverage_repeat": dict(
        query="Compare Dijkstra and Bellman-Ford edge weights",
        kwargs=dict(method="hybrid", generate=True, mode="retry"),
        script=dict(
            expand=[{"queries": ["Dijkstra Bellman-Ford", "negative edge weights"]}],
            select=[{"ids": [1, 2]}],
            coverage=[
                {"missing_query": "topological sort finishing times"},
                {"missing_query": "topological sort finishing times"},
            ],
            generate=[ANSWER],
        ),
    ),
    # Scope "b" has three chunks, all already in context: the first extra search finds
    # nothing new (stalled), so the second one switches to BM25 (rag.py retry_context).
    "CH4_c_stalled": dict(
        query="What does first normal form require?",
        subjects=["b"],
        kwargs=dict(method="hybrid", generate=True, mode="retry"),
        script=dict(
            expand=[{"queries": ["dang chuan 1", "first normal form atomic values"]}],
            select=[{"ids": [1]}],
            coverage=[
                {"missing_query": "normalization redundancy atomic"},
                {"missing_query": "khoa chinh ban ghi"},
            ],
            generate=[{"status": "insufficient_evidence", "answer": "Khong du"}],
        ),
    ),
    "CH5_c_page": dict(
        query="Noi dung trang 7 cua tai lieu graph ve Dijkstra la gi?",
        kwargs=dict(method="hybrid", generate=True, mode="retry"),
        script=dict(
            expand=[EXPAND],
            select=[{"ids": [1]}],
            coverage=[{"missing_query": ""}],
            generate=[ANSWER],
        ),
    ),
    "CH6_c_empty_pool": dict(
        query="zzqx yyvw",
        kwargs=dict(method="bm25", generate=True, mode="retry"),
        script=dict(coverage=[{"missing_query": ""}]),
    ),
    "CH7a_c_repair_ok": dict(
        query="What edge weights does Dijkstra require?",
        kwargs=dict(method="hybrid", generate=True, mode="retry"),
        script=dict(
            expand=[EXPAND],
            select=[{"ids": [2]}],
            coverage=[{"missing_query": ""}],
            generate=[
                {"status": "answered", "answer": "Lead-in.\n\nNonnegative weights [E1]."},
                {"status": "answered", "answer": "Nonnegative weights [E1]."},
            ],
        ),
    ),
    "CH7b_c_repair_fail": dict(
        query="What edge weights does Dijkstra require?",
        kwargs=dict(method="hybrid", generate=True, mode="retry"),
        script=dict(
            expand=[EXPAND],
            select=[{"ids": [2]}],
            coverage=[{"missing_query": ""}],
            generate=[
                {"status": "answered", "answer": "Lead-in.\n\nNonnegative weights [E1]."},
                {"status": "answered", "answer": "Still uncited."},
            ],
        ),
    ),
    "CH7c_c_insufficient": dict(
        query="What edge weights does Dijkstra require?",
        kwargs=dict(method="hybrid", generate=True, mode="retry"),
        script=dict(
            expand=[EXPAND],
            select=[{"ids": [2]}],
            coverage=[{"missing_query": ""}],
            generate=[{"status": "insufficient_evidence", "answer": "An essay"}],
        ),
    ),
    "CH7d_c_service_error": dict(
        query="What edge weights does Dijkstra require?",
        kwargs=dict(method="hybrid", generate=True, mode="retry"),
        script=dict(expand=[APITimeoutError("timeout")]),
    ),
    "CH7e_c_parse_error": dict(
        query="What edge weights does Dijkstra require?",
        kwargs=dict(method="hybrid", generate=True, mode="retry"),
        script=dict(
            expand=[EXPAND],
            select=[{"ids": [2]}],
            coverage=[{"missing_query": ""}],
            generate=["not json at all"],
        ),
    ),
    "CH8a_baseline_retrieve": dict(
        query="Dijkstra nonnegative weights",
        kwargs=dict(method="hybrid"),
    ),
    "CH8b_baseline_generate": dict(
        query="What edge weights does Dijkstra require?",
        kwargs=dict(method="hybrid", generate=True),
        script=dict(generate=[ANSWER]),
    ),
    "CH8c_retry_nofocus": dict(
        query="What edge weights does Dijkstra require?",
        kwargs=dict(method="hybrid", generate=True, mode="retry", focused_retrieval=False),
        script=dict(
            coverage=[{"missing_query": "Bellman-Ford negative cycles"}, {"missing_query": ""}],
            generate=[ANSWER],
        ),
    ),
    "CH8d_neighbors": dict(
        query="What edge weights does Dijkstra require?",
        kwargs=dict(method="hybrid", generate=True, mode="neighbors"),
        script=dict(generate=[ANSWER]),
    ),
    "CH8e_closed_book": dict(
        query="What edge weights does Dijkstra require?",
        kwargs=dict(method="hybrid", generate=True, mode="closed_book"),
        script=dict(closed_book=[{"status": "answered", "answer": "Nonnegative."}]),
    ),
    "CH8f_long_context": dict(
        query="What edge weights does Dijkstra require?",
        kwargs=dict(method="hybrid", generate=True, mode="long_context"),
        script=dict(generate=[ANSWER]),
    ),
    "CH8g_verified": dict(
        query="What edge weights does Dijkstra require?",
        kwargs=dict(method="hybrid", generate=True, mode="verified"),
        script=dict(
            expand=[EXPAND],
            select=[{"ids": [2]}],
            coverage=[{"missing_query": ""}],
            generate=[ANSWER],
            verify=[
                {
                    "supported": True,
                    "claims": [{"block": 1, "text": "Nonnegative weights", "spans": ["E1:1"]}],
                }
            ],
        ),
    ),
}

# Scenarios that are expected to end with an exhausted/failed provider call.
EXPECTED_PROVIDER_FAILURE = {"CH7d_c_service_error"}
