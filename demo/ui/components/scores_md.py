"""Judge / RAGAS score tables and the review flag as Markdown, for "📊 Show scores".

Same labels and layout as the KM agent's reply formatter
(samples/python/agents/jtron_km/app/report.py); kept here so the UI does not
import from the agent package. Input: the backend's judge_scores for one answer.
"""

from __future__ import annotations

from typing import Any

DIMENSIONS = (
    ('source_purity', 'Source purity'),
    ('scope_fidelity', 'Scope fidelity'),
    ('honest_refusal', 'Honest refusal'),
    ('causal_grounding_on_corrections', 'Causal grounding on corrections'),
    ('variant_awareness', 'Variant awareness'),
    ('correct_identification', 'Correct identification'),
)
RAGAS_METRICS = (
    ('faithfulness', 'Faithfulness'),
    ('response_groundedness', 'Response groundedness'),
    ('context_relevance', 'Context relevance'),
    ('context_precision_without_reference', 'Context precision (no reference)'),
    ('context_utilization', 'Context utilization'),
    ('context_recall', 'Context recall'),
    ('context_precision_with_reference', 'Context precision (with reference)'),
    ('context_entity_recall', 'Context entity recall'),
    ('factual_correctness', 'Factual correctness'),
    ('noise_sensitivity', 'Noise sensitivity (lower is better)'),
)


def _cell(text: Any) -> str:
    return ' '.join(str(text or '').split()).replace('|', '\\|')


def _review(js: dict) -> str:
    review = js.get('review') or {}
    if not review.get('needs_review'):
        return ''
    reasons = '; '.join(review.get('reasons') or [])
    if review.get('kind') == 'documentation_gap':
        return f'⏰ **Documentation gap** · not covered by the documents ({reasons})'
    return f'⏰ **Needs SME review** · {reasons}'


def _judge(js: dict) -> str:
    entries = js.get('scores') or {}
    if not entries:
        return ''
    values = [float(e['value']) for e in entries.values() if 'value' in e]
    head = '**LLM Judge scores (0–5)**'
    if values:
        head += f' · avg {sum(values) / len(values):.1f}'
    rows = ['| Dimension | Score | Judge comment |', '|---|---|---|']
    for key, label in DIMENSIONS:
        e = entries.get(key)
        score = f"{float(e['value']):g} / 5" if e else 'pending'
        rows.append(f"| {label} | {score} | {_cell(e.get('comment') if e else '')} |")
    return head + '\n\n' + '\n'.join(rows)


def _ragas(js: dict) -> str:
    ragas = js.get('ragas') or {}
    if js.get('ragas_state') == 'unavailable':
        return '_RAGAS scores unavailable._'
    if not ragas:
        return ''
    known = dict(RAGAS_METRICS)
    order = [k for k, _ in RAGAS_METRICS if k in ragas] + [k for k in ragas if k not in known]
    rows = ['| Metric | Score | Comment |', '|---|---|---|']
    for key in order:
        e = ragas[key] or {}
        value = '—' if e.get('value') is None else f"{float(e['value']):.2f}"
        rows.append(f"| {known.get(key, key)} | {value} | {_cell(e.get('comment'))} |")
    return '**RAGAS (0–1)**\n\n' + '\n'.join(rows)


def still_scoring(js: dict | None) -> bool:
    """True while more scores are expected (Judge waiting/pending or RAGAS pending)."""
    if not js:
        return True
    return js.get('state') in ('waiting', 'pending') or js.get('ragas_state') == 'pending' or (
        js.get('state') == 'ready' and not js.get('ragas') and js.get('ragas_state') != 'unavailable'
    )


def scores_markdown(js: dict | None) -> str:
    """The flag and both tables; a note when scores are missing or still arriving."""
    if not js or js.get('state') == 'waiting':
        return '_Still being scored — try again in a minute._'
    if js.get('state') == 'unavailable' and not js.get('ragas'):
        return f"_Scores unavailable: {js.get('reason') or 'no reason given'}._"
    parts = [_review(js), _judge(js), _ragas(js)]
    if still_scoring(js):
        parts.append('_More scores may still arrive — click "Show scores" again in a minute._')
    return '\n\n'.join(p for p in parts if p)
