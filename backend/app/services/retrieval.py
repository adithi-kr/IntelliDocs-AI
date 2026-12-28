"""Find the passages of a document that best match a question (BM25 ranking)."""
import math
import re
from collections import Counter

import snowballstemmer

PASSAGE_CHARS = 1000
OVERLAP_CHARS = 150
MAX_PASSAGES = 14

# Words that say what kind of answer is wanted, not what it is about
STOPWORDS = set("""
a about all also an and answer answers any are as at be been between by can compare concept
concepts could describe detail details difference do document does each example examples exam
explain first for from give had hard hardest has have how i important in into is it its likely
list make me more most my of on one or other our pdf please point points question questions
related say should show simple simply some study summarise summarize summary tell than that the
their them then there these they this those to topic topics up us was we were what when where
which who why will with word words would you your
""".split())


_stemmer = snowballstemmer.stemmer("english")


def tokenize(text: str) -> list[str]:
    """Words without endings, so "queries" matches "query" and "locking" matches "lock"."""
    words = re.findall(r"[^\W_]+", text.lower())
    return _stemmer.stemWords([w for w in words if w not in STOPWORDS])


def evenly_spaced(items: list, count: int) -> list:
    """Pick `count` items from start to end, or all of them if there are fewer."""
    if len(items) <= count:
        return list(items)
    step = (len(items) - 1) / (count - 1)
    return [items[round(i * step)] for i in range(count)]


def make_passages(pages: list[str], numbered: bool = True) -> list[dict]:
    """Cut each page into overlapping passages that remember their page number."""
    passages = []
    for number, page in enumerate(pages, 1):
        text = page.strip()
        start = 0
        while start < len(text):
            end = min(start + PASSAGE_CHARS, len(text))
            if end < len(text):
                space = text.rfind(" ", start + PASSAGE_CHARS // 2, end)
                end = space if space > 0 else end
            passages.append({
                "page": number if numbered else None,
                "text": text[start:end].strip(),
            })
            if end == len(text):
                break
            start = end - OVERLAP_CHARS
    return passages


def rank(passages: list[dict], query: list[str]) -> list[int]:
    """Indexes of the passages that match the query, best first."""
    k1, b = 1.5, 0.75
    counts = [Counter(tokenize(p["text"])) for p in passages]
    lengths = [sum(c.values()) for c in counts]
    average = (sum(lengths) / len(lengths)) or 1

    scores = [0.0] * len(passages)
    for term in set(query):
        containing = sum(1 for c in counts if term in c)
        if not containing:
            continue
        idf = math.log(1 + (len(passages) - containing + 0.5) / (containing + 0.5))
        for i, c in enumerate(counts):
            tf = c[term]
            scores[i] += idf * tf * (k1 + 1) / (
                tf + k1 * (1 - b + b * lengths[i] / average)
            )

    order = sorted(range(len(passages)), key=lambda i: -scores[i])
    return [i for i in order if scores[i] > 0]


def find_passages(
    pages: list[str], question: str, previous_question: str = "", numbered: bool = True
) -> list[dict]:
    """Passages to answer from, in reading order."""
    passages = make_passages(pages, numbered)
    if len(passages) <= MAX_PASSAGES:
        return passages  # a short document fits as it is

    query = tokenize(question)
    if len(query) < 2:  # "explain more" only makes sense with the question before it
        query += tokenize(previous_question)

    chosen = rank(passages, query)[:MAX_PASSAGES]
    if len(chosen) < 4:  # broad question: look across the whole document
        spread = evenly_spaced(range(len(passages)), MAX_PASSAGES)
        chosen += [i for i in spread if i not in chosen]

    return [passages[i] for i in sorted(chosen[:MAX_PASSAGES])]


CITATION = re.compile(r"\s*[\[(]\s*(?:pages?|pp?)\b[^\])\d]*(\d[^\])]*)[\])]", re.IGNORECASE)


def clean_citations(answer: str, allowed: set[int]) -> tuple[str, list[int]]:
    """Tidy "[p. 3]" style citations and drop pages the AI was never shown."""
    cited = set()

    def fix(match):
        found = set()
        for first, last in re.findall(r"(\d+)(?:\s*[-–]\s*(\d+))?", match.group(1)):
            first, last = int(first), int(last or first)
            found.update(p for p in allowed if first <= p <= last)
        cited.update(found)
        return f" [p. {', '.join(map(str, sorted(found)))}]" if found else ""

    return CITATION.sub(fix, answer).strip(), sorted(cited)
