"""Words in a request that could mean more than one thing, and the question to ask instead of guessing.

A question is a sentence and a few choices; each choice carries the whole request again with the
word made exact, so the page needs no memory of the conversation. Everything here is rule-based.
"""

import difflib
import re
from dataclasses import dataclass

CLOSE = 0.75  # how alike two spellings must be to be offered as "did you mean"


@dataclass
class Ask:
    question: str
    choices: list[tuple[str, str]]  # (what the button says, the request it sends)


@dataclass
class Say:
    """Nothing to change: a sentence for the person (a request Studio cannot do, and why)."""

    message: str


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _one(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def _tokens(text: str) -> list[str]:
    return [_one(t) for t in norm(text).split()]


def candidates(phrase: str, columns: list[dict], types: tuple[str, ...] | None = None) -> list[str]:
    """The columns a phrase could mean: the one it names exactly, else every one that has all its words."""
    pool = [c["name"] for c in columns if types is None or c["type"] in types]
    for name in pool:
        if norm(name) == norm(phrase):  # a linked table's column of the same name is as exact: ask
            return [name] + [
                n
                for n in pool
                if "." in n and n != name and norm(n.split(".", 1)[1]) == norm(phrase)
            ]
    want = _tokens(phrase)
    return [n for n in pool if want and all(w in _tokens(n) for w in want)]


def no_column(phrase: str, columns: list[dict], types: tuple[str, ...] | None) -> str:
    """Why no column of these types matches: the column is there but of another type, or it is not there."""
    other = candidates(phrase, columns) if types else []
    if len(other) == 1:
        words = {"categorical": "category", "boolean": "yes or no", "datetime": "date", "numeric": "number"}  # fmt: skip
        wanted = " or ".join(dict.fromkeys(words[t] for t in types))
        return f"'{other[0]}' cannot be used here: it is not a {wanted} column."
    usable = [c["name"] for c in columns if types is None or c["type"] in types]
    shown = ", ".join(usable[:12]) + (", ..." if len(usable) > 12 else "")
    hint = f" Columns that fit here: {shown}." if usable else ""
    return f"The data has no column that matches '{phrase}'.{hint}"


def named_in(text: str, names: list[str]) -> list[str]:
    """The names that appear in the text as whole words, longest first (so order_date beats date)."""
    padded = f" {norm(text)} "
    return [n for n in sorted(names, key=len, reverse=True) if f" {norm(n)} " in padded]


def near(word: str, values: list[str]) -> list[str]:
    """Values that are not `word` but look like it: the same without regard to capitals, or a close spelling."""
    same = [v for v in values if v.lower() == word.lower() and v != word]
    if same:
        return same + [v for v in values if v.lower() != word.lower() and _alike(word, v)]
    return [v for v in values if _alike(word, v)]


def _alike(a: str, b: str) -> bool:
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= CLOSE
