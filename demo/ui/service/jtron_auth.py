"""Resolve this UI's sign-in cookie to the backend user's email.

Shared by the HTTP auth gate (main.py) and the chat send handler, which tags
outgoing messages with the signed-in user's email for per-user attribution.
"""

import os
import time

import httpx


COOKIE = 'a2a_session'
_TTL = 60.0
_cache: dict[str, tuple[float, str]] = {}


def backend_url() -> str:
    # Read at call time: main.py imports modules before load_dotenv() runs.
    return os.getenv('JTRON_BACKEND_URL', 'https://127.0.0.1:9000')


async def email_for_token(token: str) -> str | None:
    """Email of the backend user owning this session token, or None."""
    now = time.time()
    hit = _cache.get(token)
    if hit and hit[0] > now:
        return hit[1]
    try:
        # Backend serves a self-signed cert on loopback.
        async with httpx.AsyncClient(verify=False, timeout=5.0) as client:
            r = await client.get(
                f'{backend_url()}/auth/me', cookies={'jtron_session': token}
            )
        if r.status_code != 200:
            return None
        email = r.json().get('email')
        _cache[token] = (now + _TTL, email)
        return email
    except Exception:
        return None
