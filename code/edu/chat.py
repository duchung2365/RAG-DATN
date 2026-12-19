"""Chat service: persistent conversations over the unchanged reference pipeline (Policy C).

Answers come from rag.answer_question exactly as before; the product only adds the usage
ledger (instrument=True, same code path) and the daily BudgetGate around paid requests.
"""

import json
import uuid

import rag
import retrieval
import telemetry
from edu.budget import BUDGET_STOP_ANSWER, BudgetGate
from edu.db import LOCAL_USER, is_v4
from errors import IntegrityError

# Below this many tokens left today a new AI turn is not started at all.
QA_MIN_TOKENS = 12_000
ANSWER_MODES = {"Chuẩn": None, "Tiết kiệm (thử nghiệm)": "W12"}
INTEGRITY_ANSWER = "Nguồn trích dẫn không khớp phiên bản tài liệu nên câu trả lời đã bị chặn."


def new_conversation(store):
    conversation_id = uuid.uuid4().hex
    with store.connection:
        store.connection.execute(
            "INSERT INTO conversations(conversation_id,user_id) VALUES(?,?)",
            (conversation_id, LOCAL_USER),
        )
    return conversation_id


def list_conversations(store, limit=20, notebook_id=""):
    return [
        dict(r)
        for r in store.connection.execute(
            """SELECT c.conversation_id, c.title, c.updated_at, COUNT(m.message_id) AS turns
            FROM conversations c JOIN messages m USING(conversation_id)
            JOIN messages first ON first.conversation_id=c.conversation_id AND first.seq=1
            WHERE c.user_id=? AND COALESCE(json_extract(first.scope_json, '$.notebook'), '')=?
            GROUP BY c.conversation_id
            ORDER BY c.updated_at DESC, c.rowid DESC LIMIT ?""",
            (LOCAL_USER, notebook_id, limit),
        )
    ]


def load_turns(store, conversation_id):
    return [
        dict(
            question=r["question"],
            result=json.loads(r["result_json"]),
            scope=json.loads(r["scope_json"]),
            answer_mode=r["answer_mode"],
            message_id=r["message_id"],
        )
        for r in store.connection.execute(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY seq", (conversation_id,)
        )
    ]


def recent_history(turns, scope, question):
    """Up to four previous questions of the same scope, oldest first (as the UI always did)."""
    recent = []
    for turn in reversed(turns[-4:]):
        if turn.get("scope") != scope:
            break
        if turn["question"] != question:  # a re-asked turn is not its own context
            recent.append(turn["question"])
    return list(reversed(recent))


def save_turn(store, conversation_id, question, scope, answer_mode, result):
    with store.connection:
        if not store.connection.execute(
            "SELECT 1 FROM conversations WHERE conversation_id=?", (conversation_id,)
        ).fetchone():
            store.connection.execute(
                "INSERT INTO conversations(conversation_id,user_id) VALUES(?,?)",
                (conversation_id, LOCAL_USER),
            )
        seq = store.connection.execute(
            "SELECT COALESCE(MAX(seq),0)+1 FROM messages WHERE conversation_id=?",
            (conversation_id,),
        ).fetchone()[0]
        store.connection.execute(
            """INSERT INTO messages(message_id,conversation_id,seq,question,scope_json,
            answer_mode,run_id,status,result_json) VALUES(?,?,?,?,?,?,?,?,?)""",
            (
                uuid.uuid4().hex,
                conversation_id,
                seq,
                question,
                json.dumps(scope),
                answer_mode,
                result.get("run_id"),
                result["status"],
                json.dumps(result, ensure_ascii=False),
            ),
        )
        store.connection.execute(
            "UPDATE conversations SET updated_at=CURRENT_TIMESTAMP, "
            "title=CASE WHEN title='' THEN ? ELSE title END WHERE conversation_id=?",
            (question[:60], conversation_id),
        )


def budget_stop_result(snapshot_id):
    return dict(
        status="budget_stop",
        answer=BUDGET_STOP_ANSWER,
        citations=[],
        evidence=[],
        snapshot_id=snapshot_id,
        run_id=None,
    )


def ask(
    store,
    settings,
    question,
    subject_ids,
    generate,
    method,
    answer_mode,
    snapshot_id,
    history=(),
    version_ids=None,
):
    """One turn. Paid turns run under the daily 'qa' gate when the DB has schema v4."""
    policy = ANSWER_MODES.get(answer_mode) if generate else None
    options = dict(
        mode="retry" if generate else "baseline",
        history=list(history) if generate else (),
        snapshot_id=snapshot_id,
    )
    if policy:
        options["policy"] = policy
    elif generate:
        options["instrument"] = True  # same code path as C, plus the usage ledger
    gate = BudgetGate(store, "qa") if generate and is_v4(store) else None
    if gate is not None and not gate.can_start(QA_MIN_TOKENS):
        gate.stopped = True
        return budget_stop_result(snapshot_id)
    try:
        with retrieval.version_scope(version_ids):
            if gate is None:
                result = rag.answer_question(
                    store, question, subject_ids, method, generate, settings, **options
                )
            else:
                with telemetry.gated(gate):
                    result = rag.answer_question(
                        store, question, subject_ids, method, generate, settings, **options
                    )
    except IntegrityError:
        return dict(status="service_error", answer=INTEGRITY_ANSWER, evidence=[], run_id=None)
    if gate is not None and gate.stopped:
        # The run stopped at a reservation: report it as a budget stop, not missing evidence.
        result = dict(result, status="budget_stop", answer=BUDGET_STOP_ANSWER, citations=[])
    return result
