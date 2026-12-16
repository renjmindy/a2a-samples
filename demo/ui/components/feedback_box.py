"""Rating (up / flat / down) and comment under each KM agent answer, as on :9000.

The KM agent ends each reply with a hidden Markdown line naming the backend
answer, `[jtron-answer]: # "<uuid>"` (a link-reference definition, which renders
as nothing). The feedback is saved to the jtron backend with the signed-in user's
own session (the a2a_session cookie holds the backend session token), so it lands
in the same table as feedback given on :9000.
"""

from __future__ import annotations

import dataclasses
import re

import httpx
import mesop as me

from flask import request as flask_request

from service import jtron_auth

ANSWER_ID = re.compile(r'\[jtron-answer\]: # "([0-9a-fA-F-]{36})"')

RATINGS = (  # value, label, tooltip, rotate the thumb sideways
    ('up', '👍', 'Good answer', False),
    ('flat', '👍', 'So-so', True),
    ('down', '👎', 'Bad answer', False),
)


@me.stateclass
class FeedbackState:
    ratings: dict[str, str] = dataclasses.field(default_factory=dict)
    comments: dict[str, str] = dataclasses.field(default_factory=dict)
    notes: dict[str, str] = dataclasses.field(default_factory=dict)


def answer_id_of(message) -> str | None:
    """The backend answer id tagged in a KM agent reply, if any."""
    for content, media_type in message.content or []:
        if isinstance(content, str):
            m = ANSWER_ID.search(content)
            if m:
                return m.group(1)
    return None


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
    state = me.state(FeedbackState)
    new = None if state.ratings.get(answer_id) == rating else rating  # click again clears
    error = await _save(token, answer_id, {'rating': new})
    if not error:
        if new:
            state.ratings[answer_id] = new
        else:
            state.ratings.pop(answer_id, None)
    state.notes[answer_id] = error or ('Rating saved' if new else 'Rating cleared')
    yield


def on_comment_blur(e: me.InputBlurEvent):
    me.state(FeedbackState).comments[e.key.split('|', 1)[1]] = e.value


async def on_save_comment(e: me.ClickEvent):
    token = _token()
    answer_id = e.key.split('|', 1)[1]
    state = me.state(FeedbackState)
    error = await _save(token, answer_id, {'comment': state.comments.get(answer_id, '')})
    state.notes[answer_id] = error or 'Comment saved'
    yield


@me.component
def feedback_box(answer_id: str):
    state = me.state(FeedbackState)
    chosen = state.ratings.get(answer_id)
    with me.box(
        style=me.Style(
            display='flex', flex_direction='column', gap=4,
            margin=me.Margin(top=2, bottom=12), max_width=720,
        )
    ):
        with me.box(style=me.Style(display='flex', align_items='center', gap=6)):
            me.text('Your feedback', style=me.Style(font_size=13, opacity=0.8))
            for value, label, tip, rotate in RATINGS:
                with me.content_button(
                    type='stroked' if chosen == value else 'flat',
                    on_click=on_rate,
                    key=f'{value}|{answer_id}',
                    style=me.Style(min_width=44, opacity=1 if chosen in (None, value) else 0.5),
                ):
                    me.text(
                        label,
                        style=me.Style(
                            font_size=18,
                            display='inline-block',
                            transform='rotate(-90deg)' if rotate else None,
                        ),
                    )
            note = state.notes.get(answer_id)
            if note:
                me.text(note, style=me.Style(font_size=12, opacity=0.8))
        me.textarea(
            label='Comments or feedback on this answer (optional)',
            rows=2,
            value=state.comments.get(answer_id, ''),
            on_blur=on_comment_blur,
            key=f'comment|{answer_id}',
            style=me.Style(width='100%'),
        )
        with me.box(style=me.Style(display='flex')):
            me.button('Save comment', on_click=on_save_comment, key=f'save|{answer_id}', type='stroked')
