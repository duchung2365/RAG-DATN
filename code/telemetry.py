"""Per-request usage ledger for research runs; no network, no question or document text.

A ledger is active only inside `recording(...)`. Outside it every hook is a no-op, so
the application path behaves exactly as before. Events describe provider calls (one
event per HTTP request), never their content. Retrieval and context records keep
chunk IDs, ranks and scores only.
"""

from contextlib import contextmanager
from contextvars import ContextVar
import time
import uuid

LEDGER_VERSION = "ledger-v1"
KINDS = ("chat", "embedding", "judge", "rerank")
STATUSES = ("ok", "http_error", "timeout", "parse_error")
# Raw ranks kept per retrieval branch; the research pool uses k=20.
SIGNAL_DEPTH = 20

_LEDGER = ContextVar("rag_usage_ledger", default=None)
_STAGE = ContextVar("rag_ledger_stage", default=None)
_PHASE = ContextVar("rag_ledger_phase", default=None)
_ATTRS = ContextVar("rag_ledger_attrs", default=None)
# Product spending gate (edu.budget.BudgetGate); independent of the research ledger.
_GATE = ContextVar("rag_budget_gate", default=None)


class Ledger:
    def __init__(self, channel, request_id=None, policy=None, policy_version=None, memo=False):
        if channel not in ("online", "eval", "offline"):
            raise ValueError("channel phai la online/eval/offline")
        self.channel = channel
        self.request_id = request_id or uuid.uuid4().hex
        self.policy = policy
        self.policy_version = policy_version
        self.events = []
        self.retrievals = []
        self.contexts = []
        self.memo = {} if memo else None
        self.memo_hits = 0
        # Optional per-query budget (duck-typed: .check(kind, ledger)); set by policies.
        self.budget = None

    # Embedding memo: exact input text + model + dimensions, RAM only, this request only.
    def memo_get(self, key):
        if self.memo is None or key not in self.memo:
            return None
        self.memo_hits += 1
        _note_memo_hit(self)
        return self.memo[key]

    def memo_put(self, key, vector):
        if self.memo is not None:
            self.memo[key] = vector


def _note_memo_hit(ledger):
    ledger.events.append(
        dict(
            call_id=uuid.uuid4().hex,
            request_id=ledger.request_id,
            seq=len(ledger.events) + 1,
            channel=ledger.channel,
            kind="embedding_memo_hit",
            stage=_STAGE.get(),
            phase=_PHASE.get(),
            provider_request=False,
            n_texts=1,
        )
    )


def active():
    return _LEDGER.get()


def before_request(kind, estimate=0):
    """Enforce the active policy budget and product gate before a provider request is sent.

    estimate is a conservative token count reserved by the gate until the call settles.
    """
    ledger = _LEDGER.get()
    if ledger is not None and ledger.budget is not None:
        ledger.budget.check(kind, ledger)
    gate = _GATE.get()
    if gate is not None:
        gate.reserve(kind, estimate)


@contextmanager
def gated(gate):
    token = _GATE.set(gate)
    try:
        yield gate
    finally:
        _GATE.reset(token)
        gate.release_pending()


def count_requests(ledger, kind):
    return sum(1 for e in ledger.events if e.get("provider_request") and e["kind"] == kind)


@contextmanager
def recording(channel, request_id=None, policy=None, policy_version=None, memo=False):
    ledger = Ledger(channel, request_id, policy, policy_version, memo)
    token = _LEDGER.set(ledger)
    try:
        yield ledger
    finally:
        _LEDGER.reset(token)


@contextmanager
def stage(name, **attrs):
    token = _STAGE.set(name)
    previous = _ATTRS.get() or {}
    attrs_token = _ATTRS.set(dict(previous, **attrs) if attrs else previous)
    try:
        yield
    finally:
        _ATTRS.reset(attrs_token)
        _STAGE.reset(token)


@contextmanager
def phase(name):
    token = _PHASE.set(name)
    try:
        yield
    finally:
        _PHASE.reset(token)


def current_stage():
    return _STAGE.get()


def usage_dump(response):
    """Provider usage as a plain dict, or None when the response carries none."""
    usage = getattr(response, "usage", None)
    if usage is None:
        return None
    if isinstance(usage, dict):
        return dict(usage)
    dump = getattr(usage, "model_dump", None)
    if callable(dump):
        value = dump()
        return dict(value) if isinstance(value, dict) else None
    return None


def _int(value):
    return value if type(value) is int else None


def normalize_usage(raw):
    """{input, cached_input, output, total}; cached_input is a subset of input."""
    if not raw:
        return None
    details = raw.get("prompt_tokens_details")
    cached = _int(details.get("cached_tokens")) if isinstance(details, dict) else None
    if cached is None:
        # DeepSeek reports cache hits separately; still a subset of prompt_tokens.
        cached = _int(raw.get("prompt_cache_hit_tokens"))
    prompt = _int(raw.get("prompt_tokens"))
    output = _int(raw.get("completion_tokens"))
    total = _int(raw.get("total_tokens"))
    if prompt is None and output is None and total is None:
        return None
    return dict(
        input=prompt,
        cached_input=cached if cached is not None else 0,
        output=output if output is not None else 0,
        total=total,
    )


def classify_error(error):
    return "timeout" if "timeout" in type(error).__name__.lower() else "http_error"


def record_call(
    kind,
    provider,
    model_requested,
    status,
    raw_usage=None,
    model_returned=None,
    started=None,
    n_texts=None,
    error_type=None,
):
    """Append one provider-request event to the active ledger (no-op without one)."""
    gate = _GATE.get()
    if gate is not None:
        gate.settle(kind, normalize_usage(raw_usage))
    ledger = _LEDGER.get()
    if ledger is None:
        return None
    if kind not in KINDS or status not in STATUSES:
        raise ValueError("Su kien ledger khong hop le")
    usage = normalize_usage(raw_usage)
    if status in ("http_error", "timeout"):
        missing = "no_response"
    elif usage is None:
        missing = "provider_omitted"
    else:
        missing = None
    attrs = _ATTRS.get() or {}
    event = dict(
        call_id=uuid.uuid4().hex,
        request_id=ledger.request_id,
        seq=len(ledger.events) + 1,
        channel=ledger.channel,
        phase=_PHASE.get(),
        stage=_STAGE.get(),
        kind=kind,
        provider=provider,
        model_requested=model_requested,
        model_returned=model_returned,
        policy=ledger.policy,
        policy_version=ledger.policy_version,
        prompt_version=attrs.get("prompt_version"),
        repair=bool(attrs.get("repair", False)),
        status=status,
        usage=usage,
        usage_raw=raw_usage if usage is not None else None,
        missing_reason=missing,
        provider_request=True,
        n_texts=n_texts,
        error_type=error_type,
        latency_ms=round((time.perf_counter() - started) * 1000, 2) if started else None,
    )
    ledger.events.append(event)
    return event


def record_retrieval(method, k, page, bm25, dense, fused):
    """Raw per-branch ranks before RRF (RRF overwrites scores) and the fused order."""
    ledger = _LEDGER.get()
    if ledger is None:
        return

    def ranks(rows):
        return [
            dict(chunk_id=row["chunk_id"], rank=n, score=round(float(row["score"]), 6))
            for n, row in enumerate(rows[:SIGNAL_DEPTH], 1)
        ]

    ledger.retrievals.append(
        dict(
            seq=len(ledger.retrievals) + 1,
            stage=_STAGE.get(),
            phase=_PHASE.get(),
            method=method,
            k=k,
            page=page,
            bm25=ranks(bm25),
            dense=ranks(dense),
            fused=[row["chunk_id"] for row in fused],
        )
    )


def record_context(evidence, dropped, used, budget):
    ledger = _LEDGER.get()
    if ledger is None:
        return
    ledger.contexts.append(
        dict(
            seq=len(ledger.contexts) + 1,
            stage=_STAGE.get(),
            phase=_PHASE.get(),
            included=[row["chunk_id"] for row in evidence],
            dropped=list(dropped),
            used_tokens=used,
            budget=budget,
        )
    )


def totals(events, memo_hits=0):
    """Counts and token sums; unknown usage is counted, never treated as zero."""
    out = dict(
        chat_requests=0,
        embedding_requests=0,
        embedding_texts=0,
        judge_requests=0,
        rerank_requests=0,
        failed_requests=0,
        usage_missing=0,
        embedding_memo_hits=memo_hits,
        chat_input_tokens=0,
        chat_cached_input_tokens=0,
        chat_output_tokens=0,
        embedding_tokens=0,
        judge_input_tokens=0,
        judge_output_tokens=0,
        rerank_input_tokens=0,
        rerank_output_tokens=0,
    )
    for event in events:
        if not event.get("provider_request"):
            continue
        kind, usage = event["kind"], event.get("usage")
        out[f"{kind}_requests"] += 1
        if kind == "embedding":
            out["embedding_texts"] += event.get("n_texts") or 0
        if event["status"] != "ok":
            out["failed_requests"] += 1
        if usage is None or usage.get("input") is None:
            out["usage_missing"] += 1
            continue
        if kind == "chat":
            out["chat_input_tokens"] += usage["input"]
            out["chat_cached_input_tokens"] += usage["cached_input"]
            out["chat_output_tokens"] += usage["output"]
        elif kind == "embedding":
            out["embedding_tokens"] += usage["input"]
        else:
            out[f"{kind}_input_tokens"] += usage["input"]
            out[f"{kind}_output_tokens"] += usage["output"]
    return out
