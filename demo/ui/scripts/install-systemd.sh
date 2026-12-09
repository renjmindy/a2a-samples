#!/usr/bin/env bash
# Install the A2A host UI (mesop) as a systemd service so it survives reboots.
#
# Run on the jtron server as the `jtron` user:
#   bash scripts/install-systemd.sh
#
# What it does:
#   1. Ensures demo/ui/.env has A2A_REMOTE_AGENTS (the KM agent URL) so the
#      UI re-registers it on every start
#   2. Writes /etc/systemd/system/a2a-host-ui.service (needs sudo)
#   3. Stops any nohup-launched copy, then enable --now + status
#
# Re-running is safe — the unit file is rewritten and the service restarted.

set -euo pipefail

SERVICE_NAME="a2a-host-ui.service"
UNIT_PATH="/etc/systemd/system/${SERVICE_NAME}"
UI_DIR="/home/jtron/mySageMaker/GenAI/A2A/a2a-samples/demo/ui"
UV_BIN="/home/jtron/.local/bin/uv"
RUN_USER="jtron"
KM_AGENT_URL="http://127.0.0.1:9002"

[ -d "${UI_DIR}" ]      || { echo "ERROR: ${UI_DIR} not found" >&2; exit 1; }
[ -f "${UI_DIR}/.env" ] || { echo "ERROR: ${UI_DIR}/.env missing" >&2; exit 1; }
[ -x "${UV_BIN}" ]      || { echo "ERROR: ${UV_BIN} not found; install uv first" >&2; exit 1; }

if ! grep -q '^A2A_REMOTE_AGENTS=' "${UI_DIR}/.env"; then
    echo ">> Adding A2A_REMOTE_AGENTS=${KM_AGENT_URL} to .env"
    echo "A2A_REMOTE_AGENTS=${KM_AGENT_URL}" >> "${UI_DIR}/.env"
fi
port=$(grep -E '^A2A_UI_PORT=' "${UI_DIR}/.env" | cut -d= -f2- || true)
port="${port:-12000}"

echo ">> Writing ${UNIT_PATH}"
sudo tee "${UNIT_PATH}" > /dev/null <<EOF
[Unit]
Description=A2A host UI (mesop + ADK host agent, :${port})
After=network-online.target jtron-km-a2a.service
Wants=network-online.target jtron-km-a2a.service

[Service]
User=${RUN_USER}
WorkingDirectory=${UI_DIR}
# main.py loads .env itself via python-dotenv.
ExecStart=${UV_BIN} run main.py
Restart=on-failure
RestartSec=5
TimeoutStopSec=30

[Install]
WantedBy=multi-user.target
EOF

echo ">> Stopping any nohup copy"
pkill -u "${RUN_USER}" -f 'uv run main.py' 2>/dev/null || true
pkill -u "${RUN_USER}" -f "${UI_DIR}/.venv/bin/python main.py" 2>/dev/null || true
sleep 1

sudo systemctl daemon-reload
sudo systemctl enable --now "${SERVICE_NAME}"
sudo systemctl restart "${SERVICE_NAME}"
sleep 6

echo
echo "===== status ====="
sudo systemctl status --no-pager "${SERVICE_NAME}" | head -12 || true
echo
echo "===== log (look for [autoreg] registered ${KM_AGENT_URL}) ====="
sudo journalctl -u "${SERVICE_NAME}" -n 20 --no-pager || true
echo
curl -s -o /dev/null -w "login page HTTP %{http_code} (expect 200)\n" "http://127.0.0.1:${port}/login" || true

echo
echo "Tail logs: sudo journalctl -u ${SERVICE_NAME} -f"
