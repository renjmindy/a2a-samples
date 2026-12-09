# Jtron KM A2A Agent

A2A remote agent that fronts the **Jtron Maintenance RAG** backend
(`backend/app/messages/routes.py` → DGX Spark RAG at `192.168.3.53`).

```
┌─ client agent (CLI or mesop UI) ─┐
│                                  │   A2A JSON-RPC / streaming
│  →  host agent (ADK, :9001) ─────┼──→ Jtron KM agent (:9002, localhost)
│                                  │        │
└──────────────────────────────────┘        │  POST /sessions/{id}/messages (SSE)
                                            ▼
                                 Jtron RAG backend (:9000)
                                            │
                                            ▼
                                   DGX Spark vLLM (:8000)
```

Port choices are driven by the LAN router allow-list (9000, 9001 are open;
the KM agent sits on :9002 bound to 127.0.0.1 only, which mesop reaches
via localhost).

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
curl -X POST http://localhost:9000/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"a2a-km-agent@jtron.ai","password":"<STRONG_PASSWORD>","display_name":"A2A KM Agent"}'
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
  --host 127.0.0.1 --port 9002 \
  --public-url http://127.0.0.1:9002/
```

You should see:

```
INFO: Jtron KM agent card advertised at http://127.0.0.1:9002/
INFO: Backend: https://127.0.0.1:9000 (user: a2a-km-agent@jtron.ai)
INFO: Uvicorn running on http://127.0.0.1:9002
```

### 6. Open the LAN port (Ubuntu / ufw)

No firewall change needed for the KM agent — it binds to 127.0.0.1 only.
The mesop UI (next section) is what the LAN connects to:

```bash
sudo ufw allow from 192.168.3.0/24 to any port 9001 proto tcp
sudo ufw allow from 192.168.2.0/24 to any port 9001 proto tcp
```

### 7. Smoke-test from another LAN machine

```bash
# From the jtron box (KM agent is localhost-only)
curl -s http://127.0.0.1:9002/.well-known/agent.json | jq .
```

You should get the `Jtron KM Agent` card.

CLI end-to-end:

```bash
cd ~/mySageMaker/GenAI/A2A/a2a-samples/samples/python/agents/jtron_km
uv run python -m app.test_client \
  --base http://localhost:9002 \
  --query "請問更換電源模組的標準步驟是什麼？"
```

### 8. Register in the demo UI (host agent)

On the same server, run the demo UI (mesop + ADK host agent):

```bash
cd ~/mySageMaker/GenAI/A2A/a2a-samples/demo/ui
A2A_UI_PORT=9001 uv run main.py            # :9001 is in the LAN router allow-list
```

Open `http://192.168.3.56:9001` in a browser, go to **Agents → Add Remote
Agent**, and enter:

```
http://127.0.0.1:9002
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
ExecStart=/home/jtron/.local/bin/uv run python -m app --host 127.0.0.1 --port 9002 --public-url http://127.0.0.1:9002/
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
