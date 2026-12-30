import mesop as me

import uuid

from flask import request as flask_request

from service import jtron_auth
from state.state import AppState, SettingsState, StateMessage
from state.host_agent_service import (
    SendMessage,
    ListConversations,
    convert_message_to_state,
)
from .chat_bubble import chat_bubble
from .feedback_box import answer_id_of, feedback_box, has_scores
from .form_render import is_form, render_form, form_sent
from a2a.types import Message, TextPart, Part, Role
from state.host_agent_service import (
    ListConversations,
    SendMessage,
    convert_message_to_state,
)
from state.state import AppState, SettingsState, StateMessage

from .chat_bubble import chat_bubble
from .form_render import form_sent, is_form, render_form


# Shown at the top of every conversation, before the first question. Display only: it is not
# a saved message, so it is never sent to an agent. Same wording as JAAP's :9000 page.
GREETING = StateMessage(
    message_id='greeting',
    role='agent',
    content=[
        (
            '您好！我是維修知識助理，可以協助您查詢設備維修與保養手冊。'
            '請問您想查詢什麼問題？',
            'text/plain',
        )
    ],
)


@me.stateclass
class PageState:
    """Local Page State"""

    conversation_id: str = ''
    message_content: str = ''


def on_blur(e: me.InputBlurEvent):
    """Input handler"""
    state = me.state(PageState)
    state.message_content = e.value


def _signed_in_token() -> str | None:
    # Mesop runs event handlers inside the Flask request for the UI call,
    # so the browser's sign-in cookie is readable here.
    try:
        return flask_request.cookies.get(jtron_auth.COOKIE)
    except RuntimeError:  # no request context
        return None


async def send_message(message: str, message_id: str = ''):
    token = _signed_in_token()  # read before any await
    state = me.state(PageState)
    app_state = me.state(AppState)
    user_email = await jtron_auth.email_for_token(token) if token else None
    if not user_email:
        print('[attribution] no signed-in user; chat saved under service account')
    c = next(
        (
            x
            for x in await ListConversations()
            if x.conversation_id == state.conversation_id
        ),
        None,
    )
    if not c:
        print('Conversation id ', state.conversation_id, ' not found')
    request = Message(
        messageId=message_id,
        contextId=state.conversation_id,
        role=Role.user,
        parts=[Part(root=TextPart(text=message))],
        metadata={'user_email': user_email} if user_email else None,
    )
    # Add message to state until refresh replaces it.
    state_message = convert_message_to_state(request)
    if not app_state.messages:
        app_state.messages = []
    app_state.messages.append(state_message)
    conversation = next(
        filter(
            lambda x: c and x.conversation_id == c.conversation_id,
            app_state.conversations,
        ),
        None,
    )
    if conversation:
        conversation.message_ids.append(state_message.message_id)
    await SendMessage(request)


async def send_message_enter(e: me.InputEnterEvent):  # pylint: disable=unused-argument
    """Send message handler"""
    yield
    state = me.state(PageState)
    state.message_content = e.value
    app_state = me.state(AppState)
    message_id = str(uuid.uuid4())
    app_state.background_tasks[message_id] = ''
    yield
    await send_message(state.message_content, message_id)
    yield


async def send_message_button(e: me.ClickEvent):  # pylint: disable=unused-argument
    """Send message button handler"""
    yield
    state = me.state(PageState)
    app_state = me.state(AppState)
    message_id = str(uuid.uuid4())
    app_state.background_tasks[message_id] = ''
    await send_message(state.message_content, message_id)
    yield


@me.component
def conversation():
    """Conversation component"""
    page_state = me.state(PageState)
    app_state = me.state(AppState)
    if 'conversation_id' in me.query_params:
        page_state.conversation_id = me.query_params['conversation_id']
        app_state.current_conversation_id = page_state.conversation_id
    with me.box(
        style=me.Style(
            display='flex',
            justify_content='space-between',
            flex_direction='column',
        )
    ):
        chat_bubble(GREETING, GREETING.message_id)
        for message in app_state.messages:
            if is_form(message):
                render_form(message, app_state)
            elif form_sent(message, app_state):
                chat_bubble(
                    StateMessage(
                        message_id=message.message_id,
                        role=message.role,
                        content=[('Form submitted', 'text/plain')],
                    ),
                    message.message_id,
                )
            else:
                chat_bubble(message, message.message_id)
                answer_id = answer_id_of(message) if message.role == 'agent' else None
                if answer_id:
                    feedback_box(answer_id, has_scores(message))

        with me.box(
            style=me.Style(
                display='flex',
                flex_direction='row',
                gap=5,
                align_items='center',
                min_width=500,
                width='100%',
            )
        ):
            me.input(
                label='How can I help you?',
                on_blur=on_blur,
                on_enter=send_message_enter,
                style=me.Style(min_width='80vw'),
            )
            with me.content_button(
                type='flat',
                on_click=send_message_button,
            ):
                me.icon(icon='send')
