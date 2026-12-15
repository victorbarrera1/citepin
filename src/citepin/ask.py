"""Ask a model about a PDF, make it quote its sources, and check every quote before showing it.

The loop is: retrieve passages -> answer with quotes and pages -> check -> if a
quote is not in the PDF, show the model the closest real text and ask it to fix
the answer (``repairs`` times) -> check again. What you get is always checked.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .llm import Complete
from .match import find_fuzzy
from .pdftext import Document
from .retrieve import Passage, search
from .verify import CLOSE, NOT_FOUND, Report, check

NOT_IN_DOCUMENT = "NOT IN THE DOCUMENT"

SYSTEM = f"""You answer questions about one PDF, using only the passages you are given.
Rules:
1. Support every statement with a word-for-word quote from a passage, in double quotes,
   followed by its page, like this: "the exact words" (p. 3).
2. Copy quotes exactly, including every number, "not" and "without". Never paraphrase inside quotes.
3. If the passages do not answer the question, reply only: {NOT_IN_DOCUMENT}
4. Be brief. Answer in the language of the question."""


@dataclass
class Answer:
    question: str
    text: str
    report: Report
    passages: list[Passage]
    rounds: int = 1
    history: list[str] = field(default_factory=list)

    @property
    def refused(self) -> bool:
        return NOT_IN_DOCUMENT.lower() in self.text.lower()

    def to_dict(self) -> dict:
        return {
            "question": self.question,
            "answer": self.text,
            "rounds": self.rounds,
            "refused": self.refused,
            "passages": [{"page": p.page, "score": p.score} for p in self.passages],
            **self.report.to_dict(),
        }


def prompt(question: str, found: list[Passage]) -> list[dict]:
    context = "\n\n".join(f"[p. {p.page}] {p.text}" for p in found) or "(no passage matched)"
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Passages:\n\n{context}\n\nQuestion: {question}"},
    ]


def repair_request(doc: Document, report: Report) -> str | None:
    """A message listing the quotes that failed, with the closest real text, or None if all passed."""
    problems: list[str] = []
    for result in report.results:
        if result.claim.kind != "quote" or result.verdict not in (NOT_FOUND, CLOSE):
            continue
        line = f'- "{result.claim.text}" is not word for word in the PDF.'
        nearest = find_fuzzy(doc, result.claim.text)
        if nearest is not None and nearest.score >= 0.5:
            pages = doc.pages_of(nearest.start, nearest.end)
            real = doc.printed(nearest.start, nearest.end)
            line += f' Closest text in the PDF (p. {pages[0]}): "{real}".'
        problems.append(line)
    if not problems:
        return None
    return (
        "Some of your quotes do not match the PDF:\n"
        + "\n".join(problems)
        + "\nRewrite the whole answer. Copy quotes exactly from the passages, "
        "or remove any statement you cannot support with an exact quote."
    )


def ask(
    doc: Document,
    question: str,
    complete: Complete,
    *,
    k: int = 5,
    repairs: int = 1,
    min_score: float = 0.8,
    numbers: bool = True,
) -> Answer:
    found = search(doc, question, k=k)
    messages = prompt(question, found)
    text = complete(messages)
    history = [text]
    result = check(doc, text, min_score=min_score, numbers=numbers)
    rounds = 1
    while rounds <= repairs and NOT_IN_DOCUMENT.lower() not in text.lower():
        request = repair_request(doc, result)
        if request is None:
            break
        messages = messages + [
            {"role": "assistant", "content": text},
            {"role": "user", "content": request},
        ]
        text = complete(messages)
        history.append(text)
        result = check(doc, text, min_score=min_score, numbers=numbers)
        rounds += 1
    return Answer(question, text, result, found, rounds, history)
