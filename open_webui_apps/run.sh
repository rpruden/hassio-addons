#!/usr/bin/env bash
# Entry point for the Open WebUI Apps (OA) Home Assistant app.
#
# /app is the persistent app config folder. It holds the app code, the venv,
# secrets/ and state files. When /app has no code yet the app stays up with
# sshd only, so the code can be installed over SSH; once
# /app/process_supervisor.py exists the supervisor (app_runner on :80,
# sshd on :22, optional Open Terminal on :8000) is started.
set -euo pipefail

APP_DIR=/app
SECRETS_DIR="$APP_DIR/secrets"
SSH_DIR="$SECRETS_DIR/ssh"
SSHD_CONFIG=/run/sshd-open-webui-apps.conf
OPTIONS_FILE="${OPTIONS_FILE:-/data/options.json}"

log() { printf '[ha-oa] %s\n' "$*"; }
opt() { jq -r "$1 // empty" "$OPTIONS_FILE" 2>/dev/null || true; }

mkdir -p "$APP_DIR" "$SECRETS_DIR" "$SSH_DIR" /run/sshd
chmod 700 "$SECRETS_DIR" "$SSH_DIR"

# --- environment for the apps ------------------------------------------------
if [ -f "$OPTIONS_FILE" ]; then
    api_url="$(opt '.open_webui_api_url')"
    [ -n "$api_url" ] && export OPEN_WEBUI_API_URL="$api_url"
    if [ "$(opt '.enable_open_terminal')" = "false" ]; then
        export ENABLE_OPEN_TERMINAL=0
    fi
fi
export OPEN_WEBUI_API_URL="${OPEN_WEBUI_API_URL:-http://1e69861d-open-webui:8080/api/chat/completions}"

# Secrets are files under /app/secrets, the same names the apps expect.
if [ -s "$SECRETS_DIR/open-webui-api-key" ]; then
    OPEN_WEBUI_API_KEY="$(tr -d '\r\n' < "$SECRETS_DIR/open-webui-api-key")"
    export OPEN_WEBUI_API_KEY
fi
if [ -s "$SECRETS_DIR/channel-assistant-api-key" ]; then
    CHANNEL_ASSISTANT_API_KEY="$(tr -d '\r\n' < "$SECRETS_DIR/channel-assistant-api-key")"
    export CHANNEL_ASSISTANT_API_KEY
fi
export CHANNEL_ASSISTANT_PRIVATE_KEY_FILE="$SECRETS_DIR/channel-assistant-private.pem"

# Optional HTTPS listener on 8443 using Home Assistant's /ssl certificates
# (mounted because the app declares `ssl: true`). nginx proxies to app_runner
# on 127.0.0.1:80.
start_https_proxy() {
    [ -f "$OPTIONS_FILE" ] || return 0
    [ "$(opt '.ssl')" = "true" ] || return 0
    local certfile keyfile
    certfile="$(opt '.certfile')"; certfile="${certfile:-/ssl/fullchain.pem}"
    keyfile="$(opt '.keyfile')"; keyfile="${keyfile:-/ssl/privkey.pem}"
    # Accept a full path (/ssl/fullchain.pem, like the Omada app) or a bare
    # file name inside /ssl.
    case "$certfile" in /*) ;; *) certfile="/ssl/${certfile}" ;; esac
    case "$keyfile" in /*) ;; *) keyfile="/ssl/${keyfile}" ;; esac
    case "$certfile" in /ssl/*) ;; *) log "WARNING: certfile must be under /ssl; HTTPS disabled"; return 0 ;; esac
    case "$keyfile" in /ssl/*) ;; *) log "WARNING: keyfile must be under /ssl; HTTPS disabled"; return 0 ;; esac
    case "$certfile" in *[!A-Za-z0-9._/-]*|*..*) log "WARNING: invalid certfile name; HTTPS disabled"; return 0 ;; esac
    case "$keyfile" in *[!A-Za-z0-9._/-]*|*..*) log "WARNING: invalid keyfile name; HTTPS disabled"; return 0 ;; esac
    if [ ! -s "$certfile" ] || [ ! -s "$keyfile" ]; then
        log "WARNING: ssl is enabled but ${certfile} or ${keyfile} not found; HTTPS disabled"
        return 0
    fi
    cat > /etc/nginx/ha-https.conf <<'EOF'
worker_processes auto;
pid /run/nginx-ha.pid;
error_log /dev/stderr warn;

events {
    worker_connections 1024;
}

http {
    client_max_body_size 0;
    proxy_buffering off;

    map $http_upgrade $connection_upgrade {
        default upgrade;
        ''      close;
    }

    server {
        listen 8443 ssl;
        server_name _;

        ssl_certificate     __CERTFILE__;
        ssl_certificate_key __KEYFILE__;

        location / {
            proxy_pass http://127.0.0.1:80;
            proxy_http_version 1.1;
            proxy_set_header Host $http_host;
            proxy_set_header X-Forwarded-Proto https;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection $connection_upgrade;
            proxy_read_timeout 3600s;
            proxy_send_timeout 3600s;
        }
    }
}
EOF
    sed -i -e "s#__CERTFILE__#${certfile}#g" -e "s#__KEYFILE__#${keyfile}#g" /etc/nginx/ha-https.conf
    if nginx -c /etc/nginx/ha-https.conf -t >/dev/null 2>&1 && nginx -c /etc/nginx/ha-https.conf; then
        log "HTTPS listener on 8443 (certificate ${certfile})"
    else
        log "WARNING: nginx failed to start; HTTPS disabled"
    fi
}
start_https_proxy

# --- sshd -------------------------------------------------------------------
write_sshd_config() {
    cat > "$SSHD_CONFIG" <<-EOF
		Port 22
		AddressFamily inet
		ListenAddress 0.0.0.0
		HostKey $SSH_DIR/ssh_host_ed25519_key
		PidFile /run/sshd-open-webui-apps.pid
		AuthorizedKeysFile $SSH_DIR/authorized_keys
		PermitRootLogin prohibit-password
		PubkeyAuthentication yes
		AuthenticationMethods publickey
		PasswordAuthentication no
		KbdInteractiveAuthentication no
		PermitEmptyPasswords no
		UsePAM yes
		AllowUsers root
		PermitTTY yes
		AllowAgentForwarding no
		AllowTcpForwarding no
		X11Forwarding no
		PermitTunnel no
		GatewayPorts no
		PrintMotd no
		UseDNS no
		LoginGraceTime 30
		MaxAuthTries 3
		MaxSessions 4
		Subsystem sftp internal-sftp
	EOF
}

ssh_enabled=0
if [ -f "$OPTIONS_FILE" ] && jq -e '.ssh_authorized_keys | length > 0' "$OPTIONS_FILE" >/dev/null 2>&1; then
    jq -r '.ssh_authorized_keys[]?' "$OPTIONS_FILE" | sed '/^[[:space:]]*$/d' > "$SSH_DIR/authorized_keys"
    chmod 600 "$SSH_DIR/authorized_keys"
    if [ ! -f "$SSH_DIR/ssh_host_ed25519_key" ]; then
        ssh-keygen -q -t ed25519 -N '' -f "$SSH_DIR/ssh_host_ed25519_key"
    fi
    write_sshd_config
    ssh_enabled=1
    log "sshd enabled (root, public key only)"
fi

# --- app code ---------------------------------------------------------------
if [ -f "$APP_DIR/process_supervisor.py" ]; then
    if [ ! -x "$APP_DIR/.venv/bin/python" ]; then
        log "Creating virtualenv in $APP_DIR/.venv"
        python3 -m venv "$APP_DIR/.venv"
    fi
    if [ -f "$APP_DIR/requirements.txt" ]; then
        req_hash="$(sha256sum "$APP_DIR/requirements.txt" | cut -d' ' -f1)"
        if [ "$(cat "$APP_DIR/.venv/.requirements.sha256" 2>/dev/null || true)" != "$req_hash" ]; then
            log "Installing Python requirements"
            "$APP_DIR/.venv/bin/pip" install --quiet --disable-pip-version-check --upgrade pip
            "$APP_DIR/.venv/bin/pip" install --quiet --disable-pip-version-check -r "$APP_DIR/requirements.txt"
            printf '%s\n' "$req_hash" > "$APP_DIR/.venv/.requirements.sha256"
        fi
    fi
    # uv for the embedded Open Terminal child (runs it with `uvx open-terminal`).
    if [ ! -x "$APP_DIR/.uv/bin/uvx" ]; then
        log "Installing uv into $APP_DIR/.uv"
        python3 -m pip install --quiet --disable-pip-version-check --target "$APP_DIR/.uv" uv
    fi
    cd "$APP_DIR"
    exec "$APP_DIR/.venv/bin/python" "$APP_DIR/process_supervisor.py"
fi

log "No app code in $APP_DIR yet (process_supervisor.py is missing)."
log "Install the Open WebUI Extras apps into $APP_DIR, then restart this app."
if [ "$ssh_enabled" = "1" ]; then
    log "Waiting for install over SSH..."
    exec /usr/sbin/sshd -D -e -f "$SSHD_CONFIG"
fi
log "Add ssh_authorized_keys in the app configuration to install over SSH."
exec sleep infinity
