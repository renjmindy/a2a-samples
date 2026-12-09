"""A UI solution and host service to interact with the agent framework.
run:
  uv main.py
"""

import os
import time
import httpx
from contextlib import asynccontextmanager
from urllib.parse import quote

import mesop as me

from components.api_key_dialog import api_key_dialog
from components.page_scaffold import page_scaffold
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.wsgi import WSGIMiddleware
from fastapi.responses import RedirectResponse
from pages.agent_list import agent_list_page
from pages.conversation import conversation_page
from pages.event_list import event_list_page
from pages.home import home_page_content
from pages.settings import settings_page_content
from pages.task_list import task_list_page
from service.server.server import ConversationServer
from state import host_agent_service
from state.state import AppState


load_dotenv()


def on_load(e: me.LoadEvent):  # pylint: disable=unused-argument
    """On load event"""
    state = me.state(AppState)
    me.set_theme_mode(state.theme_mode)
    if 'conversation_id' in me.query_params:
        state.current_conversation_id = me.query_params['conversation_id']
    else:
        state.current_conversation_id = ''

    # check if the API key is set in the environment
    # and if the user is using Vertex AI
    uses_vertex_ai = (
        os.getenv('GOOGLE_GENAI_USE_VERTEXAI', '').upper() == 'TRUE'
    )
    api_key = os.getenv('GOOGLE_API_KEY', '')
    # OpenAI-compatible path: the host agent uses LiteLLM (see samples/python/
    # hosts/multiagent/host_agent.py). When OPENAI_API_KEY is set we don't need
    # a Google key, so skip the dialog.
    uses_openai_compatible = bool(os.getenv('OPENAI_API_KEY', ''))

    if uses_vertex_ai:
        state.uses_vertex_ai = True
    elif api_key:
        state.api_key = api_key
    elif uses_openai_compatible:
        pass
    else:
        # Show the API key dialog if none of the above is set
        state.api_key_dialog_open = True


# Policy to allow the lit custom element to load
security_policy = me.SecurityPolicy(
    allowed_script_srcs=[
        'https://cdn.jsdelivr.net',
    ]
)


@me.page(
    path='/',
    title='Chat',
    on_load=on_load,
    security_policy=security_policy,
)
def home_page():
    """Main Page"""
    state = me.state(AppState)
    # Show API key dialog if needed
    api_key_dialog()
    with page_scaffold():  # pylint: disable=not-context-manager
        home_page_content(state)


@me.page(
    path='/agents',
    title='Agents',
    on_load=on_load,
    security_policy=security_policy,
)
def another_page():
    """Another Page"""
    api_key_dialog()
    agent_list_page(me.state(AppState))


@me.page(
    path='/conversation',
    title='Conversation',
    on_load=on_load,
    security_policy=security_policy,
)
def chat_page():
    """Conversation Page."""
    api_key_dialog()
    conversation_page(me.state(AppState))


@me.page(
    path='/event_list',
    title='Event List',
    on_load=on_load,
    security_policy=security_policy,
)
def event_page():
    """Event List Page."""
    api_key_dialog()
    event_list_page(me.state(AppState))


@me.page(
    path='/settings',
    title='Settings',
    on_load=on_load,
    security_policy=security_policy,
)
def settings_page():
    """Settings Page."""
    api_key_dialog()
    settings_page_content()


@me.page(
    path='/task_list',
    title='Task List',
    on_load=on_load,
    security_policy=security_policy,
)
def task_page():
    """Task List Page."""
    api_key_dialog()
    task_list_page(me.state(AppState))


class HTTPXClientWrapper:
    """Wrapper to return the singleton client where needed."""

    async_client: httpx.AsyncClient = None

    def start(self):
        """ Instantiate the client. Call from the FastAPI startup hook."""
        self.async_client = httpx.AsyncClient(timeout=30)

    async def stop(self):
        """ Gracefully shutdown. Call from FastAPI shutdown hook."""
        await self.async_client.aclose()
        self.async_client = None

    def __call__(self):
        """ Calling the instantiated HTTPXClientWrapper returns the wrapped singleton."""
        # Ensure we don't use it if not started / running
        assert self.async_client is not None
        return self.async_client


# Setup the server global objects
httpx_client_wrapper = HTTPXClientWrapper()
agent_server = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    httpx_client_wrapper.start()
    agent_server = ConversationServer(app, httpx_client_wrapper())
    app.openapi_schema = None
    app.mount(
        '/',
        WSGIMiddleware(
            me.create_wsgi_app(
                debug_mode=os.environ.get('DEBUG_MODE', '') == 'true'
            )
        ),
    )
    app.setup()
    yield
    await httpx_client_wrapper.stop()

if __name__ == '__main__':
    import uvicorn

    app = FastAPI(lifespan=lifespan)

    # Setup the connection details, these should be set in the environment
    host = os.environ.get('A2A_UI_HOST', '0.0.0.0')
    port = int(os.environ.get('A2A_UI_PORT', '12000'))

    # Set the client to talk to the server
    host_agent_service.server_url = f'http://{host}:{port}'

    # --- Jtron backend auth gate -------------------------------------------
    # Gate every HTTP request on the backend's jtron_session cookie. Backend
    # is reached locally over https with a self-signed cert; login is at the
    # LAN URL the browser already uses. Set JTRON_AUTH_DISABLED=1 to skip.
    _BACKEND_URL = os.getenv('JTRON_BACKEND_URL', 'https://127.0.0.1:9000')
    _BACKEND_LOGIN_URL = os.getenv(
        'JTRON_BACKEND_LOGIN_URL', 'https://192.168.3.56:9000/login'
    )
    _AUTH_DISABLED = os.getenv('JTRON_AUTH_DISABLED', '').lower() in {
        '1', 'true', 'yes'
    }
    _auth_cache: dict[str, tuple[float, str]] = {}
    _AUTH_TTL = 60.0

    async def _validate_cookie(cookie: str) -> str | None:
        now = time.time()
        hit = _auth_cache.get(cookie)
        if hit and hit[0] > now:
            return hit[1]
        try:
            async with httpx.AsyncClient(verify=False, timeout=5.0) as client:
                r = await client.get(
                    f'{_BACKEND_URL}/auth/me',
                    cookies={'jtron_session': cookie},
                )
            if r.status_code != 200:
                return None
            email = r.json().get('email')
            _auth_cache[cookie] = (now + _AUTH_TTL, email)
            return email
        except Exception:
            return None

    @app.middleware('http')
    async def require_backend_auth(request: Request, call_next):
        if _AUTH_DISABLED:
            return await call_next(request)
        cookie = request.cookies.get('jtron_session')
        next_url = quote(str(request.url), safe='')
        login_redirect = f'{_BACKEND_LOGIN_URL}?next={next_url}'
        if not cookie:
            print(
                f'[authgate] NO_COOKIE path={request.url.path} '
                f'all_cookies={list(request.cookies.keys())}',
                flush=True,
            )
            return RedirectResponse(login_redirect, status_code=302)
        email = await _validate_cookie(cookie)
        if email is None:
            print(
                f'[authgate] COOKIE_REJECTED path={request.url.path} '
                f'cookie_prefix={cookie[:12]}...',
                flush=True,
            )
            return RedirectResponse(login_redirect, status_code=302)
        print(f'[authgate] OK path={request.url.path} email={email}', flush=True)
        request.state.user_email = email
        return await call_next(request)
    # -----------------------------------------------------------------------

    uvicorn.run(
        app,
        host=host,
        port=port,
        timeout_graceful_shutdown=0,
    )
