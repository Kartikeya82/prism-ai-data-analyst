"""A plain-English version of a finding that was written by rule, when the person asked for one.

The finding sentence is already checked; the model only rewords it (the tier that words findings,
Phi-4 in the Model menu if chosen). It is given the question and that sentence, nothing else, and
its answer is used only if every number in it is one the finding already states. Otherwise the
person keeps the rule-written sentence.
"""

import re

import openai

from orchestration.llm.provider import MissingApiKey, complete

ASKS = re.compile(
    r"\b(plain|simple|simply|easy|layman|laymen|non[- ]?technical|eli5|jargon|in other words)\b",
    re.IGNORECASE,
)
PROMPT = (
    "Rewrite the finding in plain English for someone with no statistics background, answering the "
    "question asked. Use only what the finding states: keep every number exactly as written, and add no "
    "numbers, causes, advice or predictions. Say what a statistic means in everyday words when the "
    "finding names one. At most four short sentences, no headings, no lists."
)
NUMBER = re.compile(r"-?\d[\d,]*\.?\d*")
EVERYDAY = {"0", "1", "-1", "100"}  # a scale such as "from -1 to 1", or "100%"
LIMIT = 700


def asks_plain(question: str) -> bool:
    return bool(ASKS.search(question))


def _numbers(text: str) -> set[str]:
    return {n.rstrip(".,").replace(",", "") for n in NUMBER.findall(text)}


def _ask(system: str, user: str, source: str, limit: int) -> str | None:
    """The model's answer, kept only if every number in it is one `source` states."""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    try:
        text = " ".join((complete(messages, [], "reasoning")["content"] or "").split())
    except (MissingApiKey, openai.OpenAIError):
        return None
    if not text or len(text) > limit:
        return None
    if not _numbers(text) <= _numbers(source) | EVERYDAY:
        return None
    return text


def reword(question: str, finding: str) -> str | None:
    """The plain-English version, or None when the model is unavailable or states a figure the
    finding does not."""
    return _ask(PROMPT, f"Question: {question}\nFinding: {finding}", finding, LIMIT)


SUMMARY_PROMPT = (
    "Write a short plain-English summary of this data report for a presentation, for people with no "
    "statistics background. Use only what the notes state: keep every number exactly as written, and "
    "add no numbers, causes, advice or predictions. Say 'related' or 'goes with', never 'causes'. "
    "At most six sentences, one paragraph, no headings, no lists."
)
SUMMARY_LIMIT = 1200


def summarise(sections: list[dict]) -> str | None:
    """A plain-English summary of the report's section notes (the rule-written "what this means"),
    or None if the model is unavailable or states a figure those notes do not."""
    notes = "\n".join(f"{s['title']}: {s['meaning']}" for s in sections if s.get("meaning"))
    if not notes:
        return None
    return _ask(SUMMARY_PROMPT, notes, notes, SUMMARY_LIMIT)


FOLLOW_UP = re.compile(
    r"(?:(?:please|can you|could you)\s+)?"
    r"(?:(?:explain|describe|say|put|tell me|walk me through|summari[sz]e)(?:\s+(?:this|that|it|the results?|the answer|the findings?))?"
    r"(?:\s+again)?(?:\s+(?:simply|more simply|in plain (?:english|words|language)|in simple (?:terms|words|english)|in layman'?s terms|like i'?m (?:five|5)|to me))"
    r"|explain\s+(?:this|that|it|the results?|the answer|the findings?)"
    r"|simplify(?:\s+(?:this|that|it))?|make (?:this|that|it) simpler|eli5|in plain (?:english|words|language)"
    r"|in simple (?:terms|words|english)|what does (?:this|that|it) mean|what do (?:these|those) (?:results?|numbers|figures) mean"
    r"|(?:say|put) (?:this|that|it) (?:more )?simply)",
    re.IGNORECASE,
)


def asks_follow_up(question: str) -> bool:
    """The whole question is a request to put the last answer in plain words (not a new analysis)."""
    text = " ".join(question.lower().split()).rstrip("?.! ")
    return bool(FOLLOW_UP.fullmatch(text))


def follow_up(question: str, last: dict) -> dict:
    """The last answer again, with its finding in plain words. Its tables, charts and checks are
    unchanged. If the model cannot reword it within the figures, the original wording stands and
    the answer says so."""
    sections = last.get("sections")
    text = summarise(sections) if sections else reword(question, last["finding"])
    answer = {key: value for key, value in last.items() if key != "question"}
    if text:
        return {**answer, "finding": text, "finding_by_model": True, "finding_by_rule": False}
    note = "The model could not put this in plain words within the figures, so the wording above is the original."
    return {**answer, "warning": " ".join(filter(None, [last.get("warning"), note]))}
