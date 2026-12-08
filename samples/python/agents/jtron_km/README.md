# Jtron KM A2A Agent

A2A remote agent that fronts the **Jtron Maintenance RAG** backend
(`backend/app/messages/routes.py` → DGX Spark RAG at `192.168.3.53`).

```
┌─ client agent (CLI or mesop UI) ─┐
│                                  │   A2A JSON-RPC / streaming
│  →  host agent (ADK, :12000) ────┼──→ Jtron KM agent (:9000)
│                                  │        │
└──────────────────────────────────┘        │  POST /sessions/{id}/messages (SSE)
                                            ▼
                                 Jtron RAG backend (:8686)
                                            │
                                            ▼
                                     DGX Spark RAG (:53)
```

The KM agent is a thin A2A ↔ SSE adapter. Every token the backend streams is
forwarded as an A2A `working` status update; the final text + citations become
the task artifact. Conversations persist in the backend's Postgres exactly as
if they came from a browser (one jtron session per A2A `contextId`).

---

## Deploy on the jtron server (192.168.3.56)

All commands run as `jtron` on `192.168.3.56`.

### 1. Pull the latest fork

```bash
cd ~/mySageMaker/GenAI/A2A/a2a-samples   # (create the symlink first if needed)
git pull origin chore/annotate-samples-fix-langgraph
```

### 2. Create the service account the KM agent will log in with

The backend uses cookie auth, so the KM agent needs a real user row. Register
one by hitting the backend from the same box:

```bash
curl -X POST http://localhost:8686/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"a2a-km-agent@jtron.local","password":"<STRONG_PASSWORD>","display_name":"A2A KM Agent"}'
```

Expected: HTTP 201 with the user object. The password you set here goes into
`.env` in the next step — write it down once, nowhere else.

### 3. Configure the agent

```bash
cd ~/mySageMaker/GenAI/A2A/a2a-samples/samples/python/agents/jtron_km
cp .env.example .env
nano .env
# Set JTRON_SERVICE_EMAIL and JTRON_SERVICE_PASSWORD to what you registered.
chmod 600 .env
```

### 4. Install deps

```bash
uv sync
```

### 5. Launch

```bash
uv run python -m app \
  --host 0.0.0.0 --port 9000 \
  --public-url http://192.168.3.56:9000/
```

You should see:

```
INFO: Jtron KM agent card advertised at http://192.168.3.56:9000/
INFO: Backend: http://localhost:8686 (user: a2a-km-agent@jtron.local)
INFO: Uvicorn running on http://0.0.0.0:9000
```

### 6. Open the LAN port (Ubuntu / ufw)

```bash
sudo ufw allow from 192.168.3.0/24 to any port 9000 proto tcp
```

### 7. Smoke-test from another LAN machine

```bash
curl http://192.168.3.56:9000/.well-known/agent.json | jq .
```

You should get the `Jtron KM Agent` card.

CLI end-to-end:

```bash
cd ~/mySageMaker/GenAI/A2A/a2a-samples/samples/python/agents/jtron_km
uv run python -m app.test_client \
  --base http://192.168.3.56:9000 \
  --query "請問更換電源模組的標準步驟是什麼？"
```

### 8. Register in the demo UI (host agent)

On the same server, run the demo UI (mesop + ADK host agent):

```bash
cd ~/mySageMaker/GenAI/A2A/a2a-samples/demo/ui
uv run main.py            # binds :12000 by default
```

Open `http://192.168.3.56:12000` in a browser, go to **Agents → Add Remote
Agent**, and enter:

```
http://192.168.3.56:9000
```

Then start a conversation. The host agent (ADK) will discover the KM skill
from the agent card and route maintenance-SOP-style questions to it.

### Run as a service (optional)

See `docs/setup-20261206.txt` for the pattern. Minimal systemd unit:

```ini
# /etc/systemd/system/jtron-km-a2a.service
[Unit]
Description=Jtron KM A2A Agent
After=network-online.target docker.service
Wants=network-online.target

[Service]
User=jtron
WorkingDirectory=/home/jtron/mySageMaker/GenAI/A2A/a2a-samples/samples/python/agents/jtron_km
EnvironmentFile=/home/jtron/mySageMaker/GenAI/A2A/a2a-samples/samples/python/agents/jtron_km/.env
ExecStart=/home/jtron/.local/bin/uv run python -m app --host 0.0.0.0 --port 9000 --public-url http://192.168.3.56:9000/
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now jtron-km-a2a.service
sudo journalctl -u jtron-km-a2a.service -f
```

---

## Development notes

- The KM agent carries **no LLM of its own** — the model work happens in the
  Jtron backend's call to DGX Spark. The A2A layer is pure plumbing.
- `app.backend_client` logs in once and relies on httpx's cookie jar.
  If the backend restarts, the cookie is invalidated; the next request will
  409 and the agent will relog on next call to `ensure_logged_in()`
  (TODO: catch 401 explicitly and retry).
- Every A2A `contextId` becomes one jtron `ChatSession` row, so multi-turn
  A2A conversations are browsable in the Postgres/UI exactly like real users.
- Token-count attribution: because the KM agent calls the backend as the
  service account, every message shows up under that user. Add
  `X-Forwarded-For-User` or similar if you need per-caller attribution.
