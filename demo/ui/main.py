"""A UI solution and host service to interact with the agent framework.
run:
  uv main.py
"""

import asyncio
import html
import os
import time
import httpx
from contextlib import asynccontextmanager
from urllib.parse import parse_qs, quote

import mesop as me

from components.api_key_dialog import api_key_dialog
from components.page_scaffold import page_scaffold
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.wsgi import WSGIMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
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


async def _auto_register_agents(manager) -> None:
    """Register every URL in A2A_REMOTE_AGENTS (comma-separated).

    Retries for ~5 minutes so the UI can start before the remote agents do.
    register_agent() does a blocking HTTP fetch, so it runs in a thread.
    """
    urls = [
        u.strip().rstrip('/')
        for u in os.getenv('A2A_REMOTE_AGENTS', '').split(',')
        if u.strip()
    ]
    for url in urls:
        for attempt in range(60):
            if any((a.url or '').rstrip('/') == url for a in manager.agents):
                break
            try:
                await asyncio.to_thread(manager.register_agent, url)
                print(f'[autoreg] registered {url}', flush=True)
                break
            except Exception as e:  # noqa: BLE001
                if attempt == 0:
                    print(f'[autoreg] {url} not ready ({e}); retrying', flush=True)
                await asyncio.sleep(5)
        else:
            print(f'[autoreg] gave up on {url}', flush=True)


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
    autoreg = asyncio.create_task(_auto_register_agents(agent_server.manager))
    yield
    autoreg.cancel()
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
    # Browsers bind cookies to scheme+port, so the backend's :9000 cookie is
    # never sent here. Instead this UI has its own /login form: credentials
    # are checked server-side against the backend's /auth/login (same user
    # DB), and the returned session token is stored in a cookie on this
    # origin. Set JTRON_AUTH_DISABLED=1 to skip (dev only).
    _BACKEND_URL = os.getenv('JTRON_BACKEND_URL', 'https://127.0.0.1:9000')
    _AUTH_DISABLED = os.getenv('JTRON_AUTH_DISABLED', '').lower() in {
        '1', 'true', 'yes'
    }
    _COOKIE = 'a2a_session'
    _PUBLIC_PATHS = {'/login', '/logout'}
    _LOOPBACK = {'127.0.0.1', '::1'}
    _auth_cache: dict[str, tuple[float, str]] = {}
    _AUTH_TTL = 60.0

    def _safe_next(target: str | None) -> str:
        # Only same-origin relative paths; blocks open redirects.
        if target and target.startswith('/') and not target.startswith('//'):
            return target
        return '/'

    def _login_page(next_path: str, error: str = '') -> HTMLResponse:
        err = f'<p class="err">{html.escape(error)}</p>' if error else ''
        body = f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sign in · A2A Host</title>
<style>
body{{margin:0;min-height:100vh;display:grid;place-items:center;
background:#0d1117;color:#e6edf3;font:14px system-ui,sans-serif}}
form{{width:min(360px,90vw);background:#161b22;border:1px solid #30363d;
border-radius:12px;padding:24px;display:flex;flex-direction:column;gap:12px}}
h1{{font-size:18px;margin:0}} .sub{{color:#8b949e;font-size:12px;margin:0}}
label{{font-size:12px;color:#c9d1d9}}
input{{width:100%;box-sizing:border-box;background:#0d1117;color:#e6edf3;
border:1px solid #30363d;border-radius:6px;padding:8px 10px;font-size:14px}}
button{{background:#e6edf3;color:#0d1117;border:0;border-radius:6px;
padding:9px;font-weight:600;cursor:pointer}}
.err{{color:#f85149;font-size:12px;margin:0}}
</style></head><body>
<form method="post" action="/login">
<h1>A2A Host Agent</h1>
<p class="sub">Sign in with your Jtron account</p>
<input type="hidden" name="next" value="{html.escape(next_path)}">
<label>Email<input type="email" name="email" autocomplete="email" required></label>
<label>Password<input type="password" name="password" autocomplete="current-password" required></label>
{err}<button type="submit">Sign in</button>
</form></body></html>"""
        return HTMLResponse(body, status_code=401 if error else 200)

    async def _validate_token(token: str) -> str | None:
        now = time.time()
        hit = _auth_cache.get(token)
        if hit and hit[0] > now:
            return hit[1]
        try:
            async with httpx.AsyncClient(verify=False, timeout=5.0) as client:
                r = await client.get(
                    f'{_BACKEND_URL}/auth/me',
                    cookies={'jtron_session': token},
                )
            if r.status_code != 200:
                return None
            email = r.json().get('email')
            _auth_cache[token] = (now + _AUTH_TTL, email)
            return email
        except Exception:
            return None

    @app.get('/login')
    async def login_form(next: str = '/'):
        return _login_page(_safe_next(next))

    @app.post('/login')
    async def login_submit(request: Request):
        form = parse_qs((await request.body()).decode())
        email = (form.get('email') or [''])[0].strip()
        password = (form.get('password') or [''])[0]
        next_path = _safe_next((form.get('next') or ['/'])[0])
        try:
            async with httpx.AsyncClient(verify=False, timeout=10.0) as client:
                r = await client.post(
                    f'{_BACKEND_URL}/auth/login',
                    json={'email': email, 'password': password},
                )
        except Exception:
            return _login_page(next_path, 'Login service unreachable.')
        token = r.cookies.get('jtron_session')
        if r.status_code != 200 or not token:
            return _login_page(next_path, 'Invalid email or password.')
        resp = RedirectResponse(next_path, status_code=303)
        resp.set_cookie(
            _COOKIE, token, httponly=True, samesite='lax', path='/',
            max_age=60 * 60 * 24 * 14,
        )
        return resp

    @app.get('/logout')
    async def logout():
        resp = RedirectResponse('/login', status_code=303)
        resp.delete_cookie(_COOKIE, path='/')
        return resp

    @app.middleware('http')
    async def require_backend_auth(request: Request, call_next):
        if _AUTH_DISABLED or request.url.path in _PUBLIC_PATHS:
            return await call_next(request)
        # The UI's server-side state code calls this app's own JSON API
        # (/conversation/*, /agent/*, ...) over loopback without cookies.
        # Let loopback through; everything from the LAN stays gated.
        if request.client and request.client.host in _LOOPBACK:
            return await call_next(request)
        token = request.cookies.get(_COOKIE)
        email = await _validate_token(token) if token else None
        if email is None:
            target = request.url.path
            if request.url.query:
                target += '?' + request.url.query
            return RedirectResponse(
                f'/login?next={quote(target, safe="")}', status_code=302
            )
        request.state.user_email = email
        return await call_next(request)
    # -----------------------------------------------------------------------

    uvicorn.run(
        app,
        host=host,
        port=port,
        timeout_graceful_shutdown=0,
    )
