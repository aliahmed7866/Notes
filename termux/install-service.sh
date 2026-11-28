#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
APP_DIR="${NOTES_APP_DIR:-$HOME/Notes}"
PORT="${NOTES_PORT:-8086}"
CONFIG_DIR="${NOTES_CONFIG_DIR:-$HOME/.config/notes}"
ENV_FILE="$CONFIG_DIR/env"
VENV="$APP_DIR/.venv"
WEB_SERVICE="$PREFIX/var/service/notes"
REMINDER_SERVICE="$PREFIX/var/service/notes-reminders"
AYCF_REGISTRY="${AYCF_ADMIN_REGISTRY:-$HOME/.config/aycf/apps.json}"

# Respect saved endpoints. Migrate the old shared default only when it collides.
if [ -f "$ENV_FILE" ]; then . "$ENV_FILE"; PORT="$NOTES_PORT"; fi
PORT="$(python "$APP_DIR/termux/select-port.py" "$AYCF_REGISTRY" "${NOTES_NEW_PORT:-$PORT}")"
cd "$APP_DIR"
command -v flock >/dev/null 2>&1 || pkg install -y util-linux
command -v sv >/dev/null 2>&1 || pkg install -y termux-services
pkg install -y termux-api >/dev/null 2>&1 || true
[ -d "$VENV" ] || python -m venv "$VENV"
"$VENV/bin/python" -m pip install -q -r requirements.txt
mkdir -p "$CONFIG_DIR" "$WEB_SERVICE" "$REMINDER_SERVICE"
chmod 700 "$CONFIG_DIR"
if [ ! -f "$ENV_FILE" ]; then
  SECRET="$("$VENV/bin/python" -c 'import secrets; print(secrets.token_urlsafe(48))')"
  printf "export NOTES_SECRET_KEY='%s'\nexport NOTES_BIND_HOST='127.0.0.1'\nexport NOTES_PORT='%s'\nexport NOTES_TIMEZONE='Europe/London'\n" "$SECRET" "$PORT" > "$ENV_FILE"
  chmod 600 "$ENV_FILE"
fi
if [ "${NOTES_PORT:-$PORT}" != "$PORT" ]; then
  printf "export NOTES_PORT='%s'\n" "$PORT" >> "$ENV_FILE"
fi
cat > "$WEB_SERVICE/run.new" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
exec 2>&1
[ ! -e "$WEB_SERVICE/down" ] || { sv down "$WEB_SERVICE"; exit 0; }
cd "$APP_DIR"
. "$ENV_FILE"
exec "$VENV/bin/python" termux/run-web.py
EOF
cat > "$REMINDER_SERVICE/run.new" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
exec 2>&1
[ ! -e "$WEB_SERVICE/down" ] && [ ! -e "$REMINDER_SERVICE/down" ] || { sv down "$REMINDER_SERVICE"; exit 0; }
cd "$APP_DIR"
. "$ENV_FILE"
exec "$VENV/bin/python" reminder_worker.py
EOF
chmod +x "$WEB_SERVICE/run.new" "$REMINDER_SERVICE/run.new"
mv "$WEB_SERVICE/run.new" "$WEB_SERVICE/run"
mv "$REMINDER_SERVICE/run.new" "$REMINDER_SERVICE/run"
. "$ENV_FILE"
PORT="$NOTES_PORT"
"$VENV/bin/python" "$APP_DIR/termux/register-admin.py" "$AYCF_REGISTRY" "$PORT"
. "$APP_DIR/termux/service-control.sh"

# The reminder worker follows the web app's setting, including during deploys.
command -v flock >/dev/null || pkg install -y util-linux
exec 8>"$WEB_SERVICE/.control.lock"
flock -w 20 8
# Migrate a Stop issued by an older hub (runsv's wanted-state byte is "d").
if supervisor_ready "$WEB_SERVICE" && [ -r "$WEB_SERVICE/supervise/status" ] && [ "$(dd if="$WEB_SERVICE/supervise/status" bs=1 skip=17 count=1 2>/dev/null)" = d ]; then
  touch "$WEB_SERVICE/down"
fi
ensure_supervisor "$WEB_SERVICE"
if [ -e "$WEB_SERVICE/down" ]; then
  touch "$REMINDER_SERVICE/down"
  ensure_supervisor "$REMINDER_SERVICE"
  sv -w 10 stop "$WEB_SERVICE"
  sv -w 10 stop "$REMINDER_SERVICE"
  echo "Notes updated. Notes and reminders remain off."
  exit 0
fi
for name in notes notes-reminders; do
  ensure_supervisor "$PREFIX/var/service/$name"
  rm -f "$PREFIX/var/service/$name/down"
  sv -w 15 restart "$PREFIX/var/service/$name"
done
flock -u 8

for _ in $(seq 1 20); do
  if curl -fsS --max-time 3 "http://127.0.0.1:$PORT/health" 2>/dev/null | "$VENV/bin/python" -c 'import json,sys; sys.exit(json.load(sys.stdin).get("service") != "notes")' 2>/dev/null; then
    echo "[Notes] Ready at http://127.0.0.1:$PORT"
    exit 0
  fi
  sleep 0.5
done
echo "[Notes] Web service started but its health check failed." >&2
sv status notes || true
exit 1
