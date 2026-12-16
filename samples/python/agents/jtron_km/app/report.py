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
# Display order and labels; which ones arrive is set on the Spark (RAGAS_METRICS).
RAGAS_METRICS = (
    ("faithfulness", "Faithfulness"),
    ("response_groundedness", "Response groundedness"),
    ("context_relevance", "Context relevance"),
    ("context_precision_without_reference", "Context precision (no reference)"),
    ("context_utilization", "Context utilization"),
    ("context_recall", "Context recall"),
    ("context_precision_with_reference", "Context precision (with reference)"),
    ("context_entity_recall", "Context entity recall"),
    ("factual_correctness", "Factual correctness"),
    ("noise_sensitivity", "Noise sensitivity (lower is better)"),
)


def _ragas_md(scores: dict[str, Any] | None) -> str:
    if not scores or (not scores.get("ragas") and not scores.get("ragas_state")):
        return ""  # the Spark doesn't send RAGAS yet
    if scores.get("ragas_state") == "unavailable":
        return "_RAGAS scores unavailable._"
    ragas = scores.get("ragas") or {}
    known = dict(RAGAS_METRICS)
    order = [k for k, _ in RAGAS_METRICS if k in ragas] + [k for k in ragas if k not in known]
    if not order:
        return "_RAGAS scores: still being scored. See :9000 shortly._"
    rows = ["| Metric | Score | Comment |", "|---|---|---|"]
    for key in order:
        e = ragas[key]
        value = "—" if e.get("value") is None else f"{float(e['value']):.2f}"
        rows.append(f"| {known.get(key, key)} | {value} | {_cell(e.get('comment'))} |")
    if scores.get("ragas_state") == "pending":
        rows.append("")
        rows.append("_More RAGAS scores may still arrive; see :9000._")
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


def _review_md(scores: dict[str, Any] | None) -> str:
    """The backend's SME review flag (low faithfulness / low context relevance)."""
    review = (scores or {}).get("review") or {}
    if not review.get("needs_review"):
        return ""
    reasons = "; ".join(review.get("reasons") or [])
    if review.get("kind") == "documentation_gap":
        return f"⏰ **Documentation gap** · not covered by the documents ({reasons})"
    return "⏰ **Needs SME review** · " + reasons


def format_reply(
    answer: str,
    citations: list[dict[str, Any]],
    scores: dict[str, Any] | None,
    message_id: str | None = None,
) -> str:
    parts = [
        answer.rstrip(),
        _references_md(answer, citations),
        _review_md(scores),
        _scores_md(scores),
        _ragas_md(scores),
        # Hidden tag for the :9001 feedback box: a Markdown link-reference
        # definition, which renders as nothing.
        f'[jtron-answer]: # "{message_id}"' if message_id else "",
    ]
    return "\n\n".join(p for p in parts if p)
