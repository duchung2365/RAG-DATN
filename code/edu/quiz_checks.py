"""Pure checks for generated multiple-choice items (no I/O, no model, no benchmark imports).

Layers: structural (schema), source/provenance (quote, chunk, version, page) and lexical
proxies for semantic faults. What code can and cannot catch is listed in CHECK_MATRIX and
reported separately; passing these checks is NOT evidence that the answer is correct.
"""

import re
import unicodedata

SCHEMA_VERSION = "mcq-v1"
VALIDATOR_VERSION = "quiz-checks-v2"
OPTIONS = 4
QUESTION_CHARS = (12, 500)
OPTION_CHARS = (1, 200)
STOPWORDS = set(
    "la cua va cac mot nhung duoc trong cho voi khi thi de co khong nay do ve tu theo nhu "
    "the a an the of to in and or is are for on by with from as at be it this that which".split()
)
INJECTION = re.compile(
    r"(ignore (all |the )?(previous|above)|disregard .{0,20}instruction|system prompt|"
    r"bỏ qua (mọi |các )?(hướng dẫn|chỉ dẫn)|developer message|<\s*script|you are now|"
    r"assistant:|\bBEGIN (SYSTEM|PROMPT)\b)",
    re.IGNORECASE,
)
NEGATION = re.compile(r"\b(không|chẳng|sai|ngoại trừ|not|except|false|incorrect)\b", re.I)
NUMBER_UNIT = re.compile(r"(\d+(?:[.,]\d+)?)\s*([a-zA-Zµ%°/]+[a-zA-Z0-9/]*)?")

# code = caught by code (reject); proxy = lexical signal (reject); semantic = needs a judge.
CHECK_MATRIX = {
    "schema": "code",
    "option_count": "code",
    "duplicate_options": "code",
    "answer_index": "code",
    "empty_text": "code",
    "length": "code",
    "quote_not_in_chunk": "code",
    "unknown_chunk": "code",
    "page_mismatch": "code",
    "version_inactive": "code",
    "prompt_injection": "code_partial",
    "answer_in_question": "code_partial",
    "unit_mismatch": "code_partial",
    "answer_unsupported": "proxy",
    "multiple_correct_suspect": "proxy",
    "distractor_near_copy": "proxy",
    "negated_question": "flag_only",
}
HARD = {k for k, v in CHECK_MATRIX.items() if v != "flag_only"}


def normalize(text):
    """NFC, case-folded, whitespace collapsed; keeps Vietnamese marks (they change meaning)."""
    text = unicodedata.normalize("NFC", str(text or ""))
    return re.sub(r"\s+", " ", text).strip().casefold()


def fold(text):
    text = unicodedata.normalize("NFD", normalize(text)).replace("đ", "d")
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def content_tokens(text):
    return [t for t in re.findall(r"\w+", fold(text)) if len(t) > 1 and t not in STOPWORDS]


def structural(item):
    """Schema-level errors; an item failing here is never stored."""
    errors = []
    required = dict(question=str, options=list, answer_index=int, explanation=str, quote=str)
    for key, kind in required.items():
        if not isinstance(item.get(key), kind) or isinstance(item.get(key), bool):
            errors.append("schema")
            return errors
    if not isinstance(item.get("chunk_id"), str) or not item["chunk_id"]:
        return ["schema"]
    options = item["options"]
    if len(options) != OPTIONS or not all(isinstance(o, str) for o in options):
        return ["option_count"]
    if any(not o.strip() for o in options) or not item["question"].strip():
        errors.append("empty_text")
    if not item["explanation"].strip() or not item["quote"].strip():
        errors.append("empty_text")
    if len({normalize(o) for o in options}) != len(options):
        errors.append("duplicate_options")
    if not 0 <= item["answer_index"] < len(options):
        errors.append("answer_index")
    if not QUESTION_CHARS[0] <= len(item["question"]) <= QUESTION_CHARS[1] or any(
        not OPTION_CHARS[0] <= len(o.strip()) <= OPTION_CHARS[1] for o in options
    ):
        errors.append("length")
    return sorted(set(errors))


def provenance(item, chunk, active_version_ids):
    """chunk: the snapshot row the item cites (None when the ID is not in scope)."""
    if chunk is None:
        return ["unknown_chunk"]
    errors = []
    if normalize(item["quote"]) not in normalize(chunk["text"]):
        errors.append("quote_not_in_chunk")
    if item.get("page") is not None and item["page"] != chunk["page"]:
        errors.append("page_mismatch")
    if chunk["version_id"] not in active_version_ids:
        errors.append("version_inactive")
    return errors


def _numbers(text):
    return [(n.replace(",", "."), (u or "").casefold()) for n, u in NUMBER_UNIT.findall(text)]


def lexical(item, chunk):
    """Proxies for faults code cannot prove: leaks, unsupported answers, units, injection."""
    errors = []
    options = item["options"]
    answer = options[item["answer_index"]]
    question = normalize(item["question"])
    source = normalize(chunk["text"])
    if any(INJECTION.search(t) for t in [item["question"], item["explanation"], *options]):
        errors.append("prompt_injection")
    if len(normalize(answer)) >= 3 and re.search(
        r"(?<!\w)" + re.escape(normalize(answer)) + r"(?!\w)", question
    ):
        errors.append("answer_in_question")
    source_tokens = set(content_tokens(chunk["text"]))
    answer_tokens = content_tokens(answer)
    covered = sum(t in source_tokens for t in answer_tokens)
    if answer_tokens and covered / len(answer_tokens) < 0.5:
        errors.append("answer_unsupported")
    source_numbers = _numbers(chunk["text"])
    for number, unit in _numbers(answer):
        units = {u for n, u in source_numbers if n == number}
        if units and unit and unit not in units:
            errors.append("unit_mismatch")
            break
    for n, option in enumerate(options):
        if n != item["answer_index"] and len(normalize(option)) >= 4:
            if normalize(option) in source and normalize(option) in normalize(item["quote"]):
                errors.append("multiple_correct_suspect")
                break
    errors += distractors(item, chunk)
    if NEGATION.search(item["question"]) and not NEGATION.search(source):
        errors.append("negated_question")
    return errors


def _alnum(text):
    return "".join(c for c in fold(text) if c.isalnum() or c in ".,")  # 4,2 ms != 42 ms


def distractors(item, chunk):
    """Proxy only: a near copy of another option ("Cortex-M4" / "CortexM4"). Whether a
    distractor is plausible needs the semantic layer (an off-topic word-overlap rule was tried
    and rejected 5/10 valid fixtures, so it is not used)."""
    keys = [_alnum(o) for o in item["options"]]
    for i, a in enumerate(keys):
        for b in keys[i + 1 :]:
            if min(len(a), len(b)) >= 2 and (a.startswith(b) or b.startswith(a)):
                return ["distractor_near_copy"]
    return []


def check_item(item, chunk, active_version_ids):
    """All code-level checks: {'errors': [...], 'flags': [...], 'passed': bool}."""
    errors = structural(item)
    if not errors:
        errors = provenance(item, chunk, active_version_ids)
        if chunk is not None and "unknown_chunk" not in errors:
            errors += lexical(item, chunk)
    hard = sorted({e for e in errors if e in HARD})
    flags = sorted({e for e in errors if e not in HARD})
    return dict(errors=hard, flags=flags, passed=not hard, validator=VALIDATOR_VERSION)


def duplicate_of(item, accepted):
    """Same question or same (quote, answer) as an already accepted item."""
    key = (normalize(item["quote"]), normalize(item["options"][item["answer_index"]]))
    for other in accepted:
        if normalize(other["question"]) == normalize(item["question"]):
            return True
        if key == (normalize(other["quote"]), normalize(other["options"][other["answer_index"]])):
            return True
    return False
