"""Under each KM agent answer: "📊 Show scores", then rating (up / flat / down) and comment.

The KM agent ends each reply with a hidden Markdown line naming the backend
answer, `[jtron-answer]: # "<uuid>"` (a link-reference definition, which renders
as nothing). The feedback is saved to the jtron backend with the signed-in user's
own session (the a2a_session cookie holds the backend session token), so it lands
in the same table as feedback given on :9000.
"""

from __future__ import annotations

import re

import httpx
import mesop as me

from flask import request as flask_request

from service import jtron_auth
from state.state import AppState

from .scores_md import scores_markdown

ANSWER_ID = re.compile(r'\[jtron-answer\]: # "([0-9a-fA-F-]{36})"')

# The Spark's fixed replies to a greeting, thanks or goodbye; the backend keeps no scores
# for them. Same list as FIXED_REPLIES in the jtron backend's app/review.py.
FIXED_REPLIES = frozenset({
    '您好！我是維修知識助理，可以協助您查詢設備維修與保養手冊。請問您想查詢什麼問題？',
    '不客氣！如果還有設備維修或保養的問題，歡迎隨時提問。',
    '再見！有需要時歡迎隨時提問。',
    'Hello! I can help you look things up in the equipment maintenance manuals. What would you like to know?',
    "You're welcome! Feel free to ask if you have more maintenance questions.",
    'Goodbye! Come back any time you have a question.',
})

RATINGS = (  # value, label, tooltip, rotate the thumb sideways
    ('up', '👍', 'Good answer', False),
    ('flat', '👍', 'So-so', True),
    ('down', '👎', 'Bad answer', False),
)


def answer_id_of(message) -> str | None:
    """The backend answer id tagged in a KM agent reply, if any."""
    for content, media_type in message.content or []:
        if isinstance(content, str):
            m = ANSWER_ID.search(content)
            if m:
                return m.group(1)
    return None


def has_scores(message) -> bool:
    """False for a fixed greeting reply, which is never scored."""
    return not any(
        isinstance(content, str) and ANSWER_ID.sub('', content).strip() in FIXED_REPLIES
        for content, _ in message.content or []
    )


def _token() -> str | None:
    try:
        return flask_request.cookies.get(jtron_auth.COOKIE)
    except RuntimeError:  # no request context
        return None


async def _save(token: str | None, answer_id: str, body: dict) -> str:
    if not token:
        return 'Not saved: please sign in again'
    try:
        # Backend serves a self-signed cert on loopback.
        async with httpx.AsyncClient(verify=False, timeout=10.0) as client:
            r = await client.put(
                f'{jtron_auth.backend_url()}/messages/{answer_id}/feedback',
                json=body,
                cookies={'jtron_session': token},
            )
        if r.status_code == 200:
            return ''
        return f'Not saved ({r.status_code})'
    except Exception as exc:  # noqa: BLE001
        return f'Not saved: {exc}'


async def on_rate(e: me.ClickEvent):
    token = _token()  # read before any await
    rating, answer_id = e.key.split('|', 1)
    state = me.state(AppState)
    new = None if state.feedback_ratings.get(answer_id) == rating else rating  # click again clears
    error = await _save(token, answer_id, {'rating': new})
    if not error:
        if new:
            state.feedback_ratings[answer_id] = new
        else:
            state.feedback_ratings.pop(answer_id, None)
    state.feedback_notes[answer_id] = error or ('Rating saved' if new else 'Rating cleared')
    yield


def on_comment_input(e: me.InputEvent):
    # Kept as the user types, so "Save comment" always sends the current text (with
    # on_blur, a quick click on Save could run before the text reached the state).
    me.state(AppState).feedback_comments[e.key.split('|', 1)[1]] = e.value


async def on_save_comment(e: me.ClickEvent):
    token = _token()
    answer_id = e.key.split('|', 1)[1]
    state = me.state(AppState)
    error = await _save(token, answer_id, {'comment': state.feedback_comments.get(answer_id, '')})
    state.feedback_notes[answer_id] = error or 'Comment saved'
    yield


async def on_show_scores(e: me.ClickEvent):
    """Toggle: open (and load the latest scores) or close the score section."""
    token = _token()  # read before any await
    answer_id = e.key.split('|', 1)[1]
    state = me.state(AppState)
    if state.feedback_scores_open.get(answer_id):
        state.feedback_scores_open[answer_id] = False
        yield
        return
    state.feedback_scores_open[answer_id] = True
    if not token:
        state.feedback_scores[answer_id] = '_Scores not loaded: please sign in again._'
        yield
        return
    try:
        async with httpx.AsyncClient(verify=False, timeout=10.0) as client:
            r = await client.get(
                f'{jtron_auth.backend_url()}/messages/{answer_id}/scores',
                cookies={'jtron_session': token},
            )
        if r.status_code == 200:
            state.feedback_scores[answer_id] = scores_markdown(r.json().get('judge_scores'))
        else:
            state.feedback_scores[answer_id] = f'_Scores not loaded ({r.status_code})._'
    except Exception as exc:  # noqa: BLE001
        state.feedback_scores[answer_id] = f'_Scores not loaded: {exc}_'
    yield


@me.component
def feedback_box(answer_id: str, show_scores: bool = True):
    state = me.state(AppState)
    chosen = state.feedback_ratings.get(answer_id)
    with me.box(
        style=me.Style(
            display='flex', flex_direction='column', gap=4,
            margin=me.Margin(top=2, bottom=12), max_width=720,
        )
    ):
        if show_scores:
            is_open = bool(state.feedback_scores_open.get(answer_id))
            with me.box(style=me.Style(display='flex')):
                me.button(
                    '📊 Hide scores' if is_open else '📊 Show scores',
                    on_click=on_show_scores,
                    key=f'scores|{answer_id}',
                    type='stroked',
                )
            # Always rendered, only hidden when closed: inserting it on demand shifted the
            # elements after it, and mesop's page update then duplicated the keyed rating
            # buttons below on every click.
            with me.box(style=me.Style(display='block' if is_open else 'none')):
                me.markdown(
                    state.feedback_scores.get(answer_id) or ' ',
                    style=me.Style(font_size=13),
                )
        with me.box(style=me.Style(display='flex', align_items='center', gap=6)):
            me.text('Your feedback', style=me.Style(font_size=13, opacity=0.8))
            for value, label, tip, rotate in RATINGS:
                selected = chosen == value
                with me.content_button(
                    type='flat',
                    on_click=on_rate,
                    key=f'{value}|{answer_id}',
                    style=me.Style(
                        min_width=44,
                        background=me.theme_var('primary') if selected else 'transparent',
                        border=me.Border.all(
                            me.BorderSide(
                                width=2 if selected else 1,
                                style='solid',
                                color=me.theme_var('primary') if selected else me.theme_var('outline'),
                            )
                        ),
                        opacity=1 if chosen is None or selected else 0.45,
                    ),
                ):
                    me.text(
                        label,
                        style=me.Style(
                            font_size=18,
                            display='inline-block',
                            transform='rotate(-90deg)' if rotate else None,
                        ),
                    )
            note = state.feedback_notes.get(answer_id)
            if note:
                me.text(note, style=me.Style(font_size=12, opacity=0.8))
        me.textarea(
            label='Comments or feedback on this answer (optional)',
            rows=2,
            value=state.feedback_comments.get(answer_id, ''),
            on_input=on_comment_input,
            key=f'comment|{answer_id}',
            style=me.Style(width='100%'),
        )
        with me.box(style=me.Style(display='flex')):
            me.button('Save comment', on_click=on_save_comment, key=f'save|{answer_id}', type='stroked')
