"""Format the KM agent's final reply: answer + References + LLM Judge scores (Markdown)."""

from __future__ import annotations

from typing import Any

# Same order and names as the RAG service's Judge (queryservice/scores.py).
DIMENSIONS = (
    ("source_purity", "Source purity"),
    ("scope_fidelity", "Scope fidelity"),
    ("honest_refusal", "Honest refusal"),
    ("causal_grounding_on_corrections", "Causal grounding on corrections"),
    ("variant_awareness", "Variant awareness"),
    ("correct_identification", "Correct identification"),
)


# RAGAS metrics (0-1), when the Spark publishes them with the Judge scores.
RAGAS_METRICS = (
    ("faithfulness", "Faithfulness"),
    ("context_recall", "Context recall"),
)


def _ragas_md(scores: dict[str, Any] | None) -> str:
    if not scores or (not scores.get("ragas") and not scores.get("ragas_state")):
        return ""  # the Spark doesn't send RAGAS yet
    if scores.get("ragas_state") == "unavailable":
        return "_RAGAS scores unavailable._"
    ragas = scores.get("ragas") or {}
    rows = ["| Metric | Score | Comment |", "|---|---|---|"]
    for key, label in RAGAS_METRICS:
        e = ragas.get(key)
        if e is None:
            value = "pending"
        elif e.get("value") is None:
            value = "no reference"
        else:
            value = f"{float(e['value']):.2f}"
        rows.append(f"| {label} | {value} | {_cell(e.get('comment') if e else '')} |")
    return "**RAGAS (0–1)**\n\n" + "\n".join(rows)


def _references_md(answer: str, citations: list[dict[str, Any]]) -> str:
    # The DGX answer often ends with its own "References" section already.
    if not citations or "reference" in answer.lower():
        return ""
    seen: list[str] = []
    for c in citations:
        label = str(c.get("source") or "").strip()
        if not label:
            continue
        if c.get("page"):
            label += f" (p. {c['page']})"
        if label not in seen:
            seen.append(label)
    if not seen:
        return ""
    return "**References**\n" + "\n".join(f"- {s}" for s in seen)


def _cell(text: Any) -> str:
    return " ".join(str(text or "").split()).replace("|", "\\|")


def _scores_md(scores: dict[str, Any] | None) -> str:
    if scores is None:  # scoring not attempted (e.g. backend without judge_scores)
        return ""
    state = scores.get("state")
    if state == "waiting":
        return (
            "_LLM Judge scores: still being scored. Open this conversation on "
            ":9000 to see them shortly._"
        )
    if state == "unavailable":
        return f"_LLM Judge scores unavailable: {scores.get('reason') or 'no reason given'}._"
    entries = scores.get("scores") or {}
    values = [float(e["value"]) for e in entries.values() if "value" in e]
    head = "**LLM Judge scores (0–5)**"
    if values:
        head += f" · avg {sum(values) / len(values):.1f}"
    if state == "pending":
        head += f" · partial ({len(values)}/{len(DIMENSIONS)})"
    rows = ["| Dimension | Score | Judge comment |", "|---|---|---|"]
    for key, label in DIMENSIONS:
        e = entries.get(key)
        score = f"{float(e['value']):g} / 5" if e else "pending"
        rows.append(f"| {label} | {score} | {_cell(e.get('comment') if e else '')} |")
    return head + "\n\n" + "\n".join(rows)


def format_reply(
    answer: str, citations: list[dict[str, Any]], scores: dict[str, Any] | None
) -> str:
    parts = [
        answer.rstrip(),
        _references_md(answer, citations),
        _scores_md(scores),
        _ragas_md(scores),
    ]
    return "\n\n".join(p for p in parts if p)
