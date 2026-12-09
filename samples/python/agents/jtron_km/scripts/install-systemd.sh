#!/usr/bin/env bash
# Install the Jtron KM A2A agent as a systemd service so it survives reboots.
#
# Run on the jtron server as the `jtron` user:
#   bash scripts/install-systemd.sh
#
# What it does:
#   1. Writes /etc/systemd/system/jtron-km-a2a.service (needs sudo)
#   2. Stops any nohup-launched copy (same port)
#   3. systemctl daemon-reload, enable --now, then prints status + last logs
#
# Re-running is safe — the unit file is rewritten and the service restarted.

set -euo pipefail

SERVICE_NAME="jtron-km-a2a.service"
UNIT_PATH="/etc/systemd/system/${SERVICE_NAME}"
AGENT_DIR="/home/jtron/mySageMaker/GenAI/A2A/a2a-samples/samples/python/agents/jtron_km"
UV_BIN="/home/jtron/.local/bin/uv"
RUN_USER="jtron"
LISTEN_PORT="9002"
# Bind + advertise on localhost: the KM agent is only called by the mesop UI
# on the same box. Flip these to the LAN IP if an external client needs it.
BIND_HOST="127.0.0.1"
PUBLIC_URL="http://127.0.0.1:${LISTEN_PORT}/"

# Sanity: things the unit will reference must exist, or we fail loudly now
# instead of after systemd has tried five times.
[ -d "${AGENT_DIR}" ]      || { echo "ERROR: ${AGENT_DIR} not found" >&2; exit 1; }
[ -f "${AGENT_DIR}/.env" ] || { echo "ERROR: ${AGENT_DIR}/.env missing (copy .env.example and fill it)" >&2; exit 1; }
[ -x "${UV_BIN}" ]         || { echo "ERROR: ${UV_BIN} not found; install uv first" >&2; exit 1; }

echo ">> Writing ${UNIT_PATH}"
sudo tee "${UNIT_PATH}" > /dev/null <<EOF
[Unit]
Description=Jtron KM A2A Agent (remote agent at :${LISTEN_PORT})
After=network-online.target docker.service
Wants=network-online.target

[Service]
User=${RUN_USER}
WorkingDirectory=${AGENT_DIR}
EnvironmentFile=${AGENT_DIR}/.env
ExecStart=${UV_BIN} run python -m app --host ${BIND_HOST} --port ${LISTEN_PORT} --public-url ${PUBLIC_URL}
Restart=on-failure
RestartSec=5
# A2A streams can be long; give the process plenty of time to shut down cleanly.
TimeoutStopSec=30

[Install]
WantedBy=multi-user.target
EOF

echo ">> Stopping any existing nohup / older-port copies"
pkill -f 'python -m app --host 0\.0\.0\.0 --port 9001' 2>/dev/null || true   # legacy port 9001
pkill -f 'python -m app --host 127\.0\.0\.1 --port 9001' 2>/dev/null || true
pkill -f 'python -m app .* --port 9002' 2>/dev/null || true
sleep 1

echo ">> systemctl daemon-reload"
sudo systemctl daemon-reload

echo ">> systemctl enable --now ${SERVICE_NAME}"
sudo systemctl enable --now "${SERVICE_NAME}"

sleep 2

echo
echo "===== status ====="
sudo systemctl status --no-pager "${SERVICE_NAME}" || true

echo
echo "===== last 15 log lines ====="
sudo journalctl -u "${SERVICE_NAME}" -n 15 --no-pager || true

echo
echo "===== smoke test ====="
if curl -s -o /dev/null -w 'agent-card HTTP %{http_code}\n' "http://127.0.0.1:${LISTEN_PORT}/.well-known/agent.json"; then
    echo "If HTTP 200, the service is live."
    echo "The mesop UI should Add Remote Agent at: ${PUBLIC_URL}"
fi

echo
echo "Done. To tail logs: sudo journalctl -u ${SERVICE_NAME} -f"
echo "To stop:          sudo systemctl stop ${SERVICE_NAME}"
echo "To disable:       sudo systemctl disable --now ${SERVICE_NAME}"
