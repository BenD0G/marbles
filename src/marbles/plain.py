"""The plain-English check for everything the human reads on the board.

Marble titles and descriptions are for agents and stay technical. The board's
words (a stream's name, goal and "where we are"; station names; steps; notes;
needs-you lines; ideas) are for the human, who wants them short, plain and
free of jargon. Every write of those fields goes through `check`; a write that
fails is refused with the reasons, and the agent rewrites it.

What it catches is what agents leak without noticing: task ids, file paths,
code identifiers, commit hashes, letter-and-digit codes and unexplained
acronyms, plus length. A word the human uses (an acronym like HIP or a name like
v2) can be allowed for the project with `marbles words add`.
"""

from __future__ import annotations

import re

# Word limits per field. A sentence limit applies to the longer fields.
LIMITS: dict[str, int] = {
    "name": 5,
    "goal": 25,
    "now": 60,  # all five lines of "where we are" together
    "line": 16,  # one line of "where we are"
    "station": 5,
    "step": 10,
    "note": 15,
    "needs": 20,
    "idea": 15,
    "why": 15,
}
SENTENCE_LIMIT = 20

LABELS: dict[str, str] = {
    "name": "stream name",
    "goal": "goal",
    "now": "where we are",
    "line": "line of where we are",
    "station": "station name",
    "step": "step",
    "note": "note",
    "needs": "needs-you line",
    "idea": "idea",
    "why": "reason",
}

# "Where we are" is five labelled lines, always all five and in this order, so
# the human finds each answer in the same place. A line with nothing to say
# says so ("none yet", "nothing"): a missing line reads as "not said".
NOW_LINES = ("Now", "Result", "Blocking", "Next", "Needs you")

# Acronyms plain enough to need no allowing.
DEFAULT_WORDS = frozenset({"US", "UK", "EU", "OK", "UTC", "AM", "PM"})

_TASK_ID = re.compile(r"\b[a-z]{2,}[a-z0-9]*(?:-[a-z0-9]+)*-\d+\b")
_PR_REF = re.compile(r"#\d+")
_PATH = re.compile(
    r"(?:^|\s)(?:~|\.{1,2})?/[\w.-]+"
    r"|\b[\w-]+/[\w-]+/[\w./-]+"
    r"|\b[\w-]+\.(?:py|rs|md|toml|json|tf|sh|html|npz|parquet|tsv|csv|ya?ml|txt|sql|js|ts)\b"
)
_CODE_CHARS = ("`", "{", "}", "[", "]", "=", "::", "->", "=>", "_", "<", ">", "()")
_CAMEL = re.compile(r"\b[a-z]+[A-Z][A-Za-z]*\b|\b[A-Z][a-z]+[A-Z][A-Za-z]*\b")
_HEX = re.compile(r"\b(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{7,}\b")
_MIXED = re.compile(r"(?<![\w$])(?:[A-Za-z]+\d[A-Za-z\d]*|\d+[A-Za-z][A-Za-z\d]*)\b")
_ORDINAL = re.compile(r"^\d+(?:st|nd|rd|th)$")
_MONEY = re.compile(r"(?<=\$)\d+(?:\.\d+)?(?:k|m|bn)\b")
_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]+\b")
_SENTENCES = re.compile(r"[^.!?;]+")


def check(text: str, kind: str, allowed: frozenset[str] | set[str] = frozenset()) -> list[str]:
    """Return the problems with `text` as a `kind` field; empty means it passes."""
    problems: list[str] = []
    text = text.strip()
    if not text:
        return [f"the {LABELS[kind]} is empty"]

    words = text.split()
    limit = LIMITS[kind]
    if len(words) > limit:
        problems.append(f"{len(words)} words (the limit for a {LABELS[kind]} is {limit})")
    if limit > SENTENCE_LIMIT:
        for sentence in _SENTENCES.findall(text):
            n = len(sentence.split())
            if n > SENTENCE_LIMIT:
                problems.append(f"a sentence of {n} words (keep each under {SENTENCE_LIMIT})")
                break

    ok = DEFAULT_WORDS | set(allowed)

    def flag(found: list[str], what: str) -> None:
        found = [f for f in dict.fromkeys(found) if f not in ok]
        if found:
            problems.append(f"{what}: {', '.join(repr(f) for f in found)}")

    flag(_TASK_ID.findall(text), "task ids")
    flag(_PR_REF.findall(text), "pull request or issue numbers")
    flag([m.strip() for m in _PATH.findall(text)], "file paths")
    flag([c for c in _CODE_CHARS if c in text], "code symbols")
    flag(_CAMEL.findall(text), "code names")
    flag(_HEX.findall(text), "hashes")
    money = {m.group(0) for m in _MONEY.finditer(text)}
    flag(
        [m for m in _MIXED.findall(text) if not _ORDINAL.match(m) and m not in money],
        "codes mixing letters and digits",
    )
    flag(_ACRONYM.findall(text), "acronyms")
    return problems


def check_now(lines: list[str], allowed: frozenset[str] | set[str] = frozenset()) -> list[str]:
    """Return the problems with the five lines of "where we are", in NOW_LINES order."""
    problems = [f"{label}: {p}" for label, text in zip(NOW_LINES, lines) for p in check(text, "line", allowed)]
    total = sum(len(text.split()) for text in lines)
    if total > LIMITS["now"]:
        problems.append(f"{total} words in all (the limit for where we are is {LIMITS['now']})")
    return problems


def join_now(lines: list[str]) -> str:
    """The stored text of "where we are": one "Label: text" line each."""
    return "\n".join(f"{label}: {' '.join(text.split())}" for label, text in zip(NOW_LINES, lines))


def split_now(text: str | None) -> list[list[str]] | None:
    """[[label, text], ...] for a "where we are" stored by `join_now`, else None (older free text)."""
    parts = (text or "").splitlines()
    if len(parts) != len(NOW_LINES) or not all(p.startswith(f"{label}: ") for label, p in zip(NOW_LINES, parts)):
        return None
    return [[label, p[len(label) + 2 :]] for label, p in zip(NOW_LINES, parts)]


def refusal(field: str, kind: str, problems: list[str]) -> str:
    """The error an agent sees when a plain field fails the check."""
    return (
        f"{field} failed the plain-English check: {'; '.join(problems)}. "
        "The human reads this on the board: rewrite it in short, everyday "
        "words, with no ids, paths, code names or abbreviations. Allow a word "
        "only if the human uses it: `marbles words add <word>`."
    )
