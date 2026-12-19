"""Text heuristics shared by the offline generators (quiz cloze, flashcards, summaries).

Pure functions over chunk text: no I/O, no model, no Streamlit.
"""

from collections import Counter, defaultdict
import random
import re

from edu import quiz_checks as checks

TERM = re.compile(r"[A-Za-zÀ-ỹ][\w\-+#]*[\w+#]|[A-Za-zÀ-ỹ]")


def terms(text):
    out = []
    for word in TERM.findall(text):
        folded = checks.fold(word)
        if len(word) >= 4 and folded not in checks.STOPWORDS and not word.isdigit():
            out.append(word)
    return out


def technical(term):
    return any(c.isdigit() or c in "-+#" for c in term) or any(c.isupper() for c in term[1:])


LATIN = re.compile(r"[A-Za-z][A-Za-z0-9\-+#]*")  # no Vietnamese syllables: they are word fragments
NOISE = re.compile(
    r"\.{4,}|…\s*…|\?\s*$|https?://|www\.|[{};=]|//|\bedition\b|\bprentice\b|\bwiley\b|\bpress\b|"
    r"nhà xuất bản|\bnxb\b|\bisbn\b|et al\.|\(\d{4}\)|slides? (is |are )?based on|"
    r"copyright|©|all rights reserved|licensed under",
    re.IGNORECASE,
)
# A plain-ASCII word shaped like one Vietnamese syllable (onset + vowels + coda), e.g. "nhau".
VIET_SYLLABLE = re.compile(
    r"(ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnpqrstvx])?[aeiouy]{1,3}(ng|nh|ch|[cmnpt])?",
    re.IGNORECASE,
)
FUNCTION_WORDS = set(
    "into they them their there that this these those with from have been will also when then "
    "than some such each which other only over more most used using same thing what where "
    "your yours first second called sent next size another many make made like just very well "
    "include includes including based following example examples page slide slides".split()
)
DANGLING = set(
    "the a an of to and or in on for with by that is are as at from into than early "
    "của và các là có cho với hệ ít những một này nên khi".split()
)


def usable(sentence):
    """A self-contained prose line: no heading, citation, table of contents, code or fragment."""
    letters = [c for c in sentence if c.isalpha()]
    if not letters or sum(c.isupper() for c in letters) > 0.6 * len(letters):
        return False
    if NOISE.search(sentence) or sentence.rstrip()[-1] in "-,(/&":
        return False
    words = sentence.split()
    if sum(any(c.isdigit() for c in w) for w in words) > 0.3 * len(words):
        return False  # a table row, not a sentence
    return sentence.rstrip(" .!?:;").split()[-1].casefold() not in DANGLING


def near(a, b):
    """Same word up to punctuation/case, or one is a prefix of the other (CortexM, Cortex-M)."""
    a, b = (re.sub(r"[^0-9a-z]", "", w.casefold()) for w in (a, b))
    return a.startswith(b) or b.startswith(a)


def kind(word):
    case = "upper" if word.isupper() else "title" if word[0].isupper() else "lower"
    return case, technical(word)


LEADING_MARKS = re.compile(r"^[\s-❑§•▪●➢►–-]+")  # PDF symbol-font bullets


def clean_line(text):
    """Collapse whitespace and drop leading bullet glyphs; the result stays a verbatim
    substring of the chunk after quiz_checks.normalize."""
    return LEADING_MARKS.sub("", re.sub(r"\s+", " ", text)).strip()


def sentences(text):
    parts = re.split(r"(?<=[.!?;:])\s+|\n+|\s*[•▪●]\s*", text)
    return [line for line in map(clean_line, parts) if 40 <= len(line) <= 260]


def shape(sentence):
    return re.sub(r"\d+", "#", checks.fold(sentence))


def boilerplate(chunks, min_pages=3):
    """Sentence shapes (digits ignored) repeated on >= min_pages pages: slide headers/footers."""
    pages = defaultdict(set)
    for row in chunks:
        for sentence in sentences(row["text"]):
            pages[shape(sentence)].add((row["version_id"], row["page"]))
    return {shape for shape, seen in pages.items() if len(seen) >= min_pages}


def stratified(chunks, seed):
    """Round-robin over pages (in page order), shuffled within a page: spreads the quiz."""
    rng = random.Random(seed)
    pages = defaultdict(list)
    for row in chunks:
        pages[(row["version_id"], row["page"])].append(row)
    queues = [pages[key] for key in sorted(pages)]
    for queue in queues:
        rng.shuffle(queue)
    while any(queues):
        for queue in queues:
            if queue:
                yield queue.pop()


VI_STOP = set(
    "của và các là có được cho với những một trong này khi thì để đã sẽ không cũng như theo từ "
    "đến ra vào nào tại bởi nên hay hoặc nhiều mỗi rất đó đây ta chúng người cần phải sau trước "
    "trên dưới giữa về lại vẫn còn thể bằng nếu mà hai ba gì nhau tất cả việc cách sự".split()
)
WORD = re.compile(r"[^\W\d_]+")


def vi_phrases(sentence):
    """Two-syllable Vietnamese candidates (e.g. "điều khiển"): lowercase syllables, at least
    one diacritic, no function word. Vietnamese writes spaces between syllables, not words, so
    a single syllable is never a term; cohesion() later drops pairs that cut a word."""
    words = WORD.findall(sentence)
    out = []
    for first, second in zip(words, words[1:]):
        phrase = f"{first} {second}"
        if (
            first.islower()
            and second.islower()
            and min(len(first), len(second)) >= 2
            and not phrase.isascii()
            and first not in VI_STOP
            and second not in VI_STOP
            and phrase in sentence
        ):
            out.append(phrase)
    return out


def cohesive_phrases(texts):
    """Pairs (a, b) seen more often than any pair (b, c) after them or (z, a) before them:
    "chế độ" survives, the cut "ở chế" / "phép biến" (of "biến đổi") does not."""
    pairs = Counter()
    for text in texts:
        words = [w.casefold() for w in WORD.findall(text)]
        pairs.update(zip(words, words[1:]))
    starts, ends = defaultdict(int), defaultdict(int)
    for (a, b), n in pairs.items():
        starts[a] = max(starts[a], n)
        ends[b] = max(ends[b], n)
    return {f"{a} {b}" for (a, b), n in pairs.items() if n >= starts[b] and n >= ends[a]}


# Characters a TCVN3 (pre-Unicode Vietnamese font) PDF yields without a ToUnicode map, e.g.
# "häc kú", "®ã". Measured over the active corpus: 1/145 documents exceeds 0.5 %.
TCVN3 = re.compile("[®¸¹µ¶·­¬«»¼½¾¿×Øöþø]")


def legacy_encoded(text, threshold=0.005):
    return len(TCVN3.findall(text)) > threshold * max(len(text), 1)
