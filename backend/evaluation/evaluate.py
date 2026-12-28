"""How often does chat search find the right page?

Usage, from the backend folder:
    python evaluation/evaluate.py path/to/pdfs

questions.csv has questions and the pages that answer them. A question is used
for every PDF whose name contains its `file` text. No AI is called.

Recall@k: share of questions with a right page among the first k pages found.
MRR: average of 1 / (position of the first right page). 1.0 is perfect.
"""
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services import retrieval  # noqa: E402
from app.services.pdf_parser import PAGE_BREAK, extract_text_from_pdf  # noqa: E402


def plural_only(text):
    """The first version: only took an s off the end of words."""
    return [
        w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
        for w in re.findall(r"[^\W_]+", text.lower()) if w not in retrieval.STOPWORDS
    ]


def ranked_pages(pages, question, tokenize):
    original, retrieval.tokenize = retrieval.tokenize, tokenize
    try:
        passages = retrieval.make_passages(pages)
        order = retrieval.rank(passages, tokenize(question))
    finally:
        retrieval.tokenize = original
    return list(dict.fromkeys(passages[i]["page"] for i in order))


def main():
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "uploads")
    with open(Path(__file__).with_name("questions.csv"), encoding="utf-8") as f:
        questions = list(csv.DictReader(f))

    documents = {}
    for name in {q["file"] for q in questions}:
        match = next(iter(sorted(folder.glob(f"*{name}*.pdf"))), None)
        if match:
            documents[name] = extract_text_from_pdf(match)["text"].split(PAGE_BREAK)
        else:
            print(f"Skipped {name}: no such PDF in {folder}")
    questions = [q for q in questions if q["file"] in documents]
    if not questions:
        raise SystemExit("No questions to test.")

    print(f"{len(questions)} questions, {len(documents)} PDFs\n")
    print(f"{'':<14}{'Recall@1':>9}{'Recall@3':>9}{'Recall@5':>9}{'MRR':>7}")
    positions = {}
    for label, tokenize in (("Plurals only", plural_only), ("Word stems", retrieval.tokenize)):
        found = []
        for q in questions:
            right = {int(p) for p in q["pages"].split(";")}
            pages = ranked_pages(documents[q["file"]], q["question"], tokenize)
            found.append(next((i for i, p in enumerate(pages, 1) if p in right), None))
        positions[label] = found
        recall = [sum(1 for p in found if p and p <= k) / len(found) for k in (1, 3, 5)]
        mrr = sum(1 / p for p in found if p) / len(found)
        print(f"{label:<14}" + "".join(f"{r:>9.0%}" for r in recall) + f"{mrr:>7.2f}")

    print("\nQuestions where the right page isn't in the first 3:")
    for q, before, after in zip(questions, *positions.values()):
        if not after or after > 3:
            print(f"  position {after or 'none'} (was {before or 'none'}): {q['question']}")
    print("\nChanged by stemming:")
    for q, before, after in zip(questions, *positions.values()):
        if before != after:
            print(f"  {before or 'none'} -> {after or 'none'}: {q['question']}")


if __name__ == "__main__":
    main()
