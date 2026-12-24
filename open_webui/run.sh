#!/usr/bin/env bash
# Entry point for the Open WebUI Home Assistant app.
#
# Turns the app options in /data/options.json into environment variables for
# Open WebUI, keeps the secret key inside the mapped data folder, applies the
# opt-in Extras patches, optionally starts an HTTPS listener (nginx on 8443
# using Home Assistant's /ssl certificates), then hands over to the upstream
# start script.
set -euo pipefail

OPTIONS_FILE="${OPTIONS_FILE:-/data/options.json}"
DATA_DIR="${DATA_DIR:-/app/backend/data}"
BACKEND_DIR="${BACKEND_DIR:-/app/backend}"
HTTPS_CONF=/etc/nginx/ha-https.conf

log() { printf '[ha-open-webui] %s\n' "$*"; }

# Upstream generates its secret key next to start.sh, inside the image, so
# logins would be lost on every update. Keep it in the data folder instead.
export WEBUI_SECRET_KEY_FILE="${DATA_DIR}/.webui_secret_key"

opt() { jq -r --arg k "$1" '.[$k] // empty' "$OPTIONS_FILE" 2>/dev/null || true; }

if [ -f "$OPTIONS_FILE" ]; then
    webui_name="$(opt webui_name)"
    if [ -n "$webui_name" ]; then
        export WEBUI_NAME="$webui_name"
        log "WEBUI_NAME=${WEBUI_NAME}"
    fi

    ollama_base_url="$(opt ollama_base_url)"
    if [ -n "$ollama_base_url" ]; then
        export OLLAMA_BASE_URL="$ollama_base_url"
        log "OLLAMA_BASE_URL=${OLLAMA_BASE_URL}"
    fi

    # env_vars is applied last, so it can override the options above. Names and
    # values are NUL-delimited so values may contain any character. Values are
    # never logged: they often hold API keys.
    env_file="$(mktemp)"
    jq -j '.env_vars[]? | .name, "\u0000", (.value | tostring), "\u0000"' "$OPTIONS_FILE" > "$env_file"
    while IFS= read -r -d '' name && IFS= read -r -d '' value; do
        if [[ ! "$name" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
            log "Skipping invalid environment variable name: $name"
            continue
        fi
        export "$name=$value"
        log "Set environment variable ${name}"
    done < "$env_file"
    rm -f "$env_file"
fi

# Opt-in Open WebUI Extras patches (see DOCS.md). Applied on every start;
# idempotent — a patch already present is reported as "already".
PATCH_TOOL="/usr/local/share/owui-extras/patches/apply_patches.py"
if [ -x "$PATCH_TOOL" ] && [ -f "$OPTIONS_FILE" ]; then
    if jq -e '(.extras_patches // []) | length > 0' "$OPTIONS_FILE" >/dev/null 2>&1; then
        jq -r '.extras_patches[]' "$OPTIONS_FILE" | while IFS= read -r patch; do
            [ -z "$patch" ] && continue
            log "Applying Open WebUI Extras patch: ${patch}"
            if out="$(python3 "$PATCH_TOOL" "$patch" 2>&1)"; then
                log "  ${out}"
            else
                log "  WARNING: patch ${patch} did not apply cleanly: ${out}"
            fi
        done
    else
        log "No extras patches selected (vanilla Open WebUI)."
    fi
fi

# Optional HTTPS listener on 8443 using the Home Assistant certificates in
# /ssl (read-only, mounted because the app declares `ssl: true`). nginx
# terminates TLS and proxies to Open WebUI on 127.0.0.1:8080.
start_https_proxy() {
    [ -f "$OPTIONS_FILE" ] || return 0
    [ "$(opt ssl)" = "true" ] || return 0
    local certfile keyfile
    certfile="$(opt certfile)"; certfile="${certfile:-fullchain.pem}"
    keyfile="$(opt keyfile)"; keyfile="${keyfile:-privkey.pem}"
    case "$certfile" in *[!A-Za-z0-9._-]*) log "WARNING: invalid certfile name; HTTPS disabled"; return 0 ;; esac
    case "$keyfile" in *[!A-Za-z0-9._-]*) log "WARNING: invalid keyfile name; HTTPS disabled"; return 0 ;; esac
    if [ ! -s "/ssl/${certfile}" ] || [ ! -s "/ssl/${keyfile}" ]; then
        log "WARNING: ssl is enabled but /ssl/${certfile} or /ssl/${keyfile} not found; HTTPS disabled"
        return 0
    fi
    cat > "$HTTPS_CONF" <<'EOF'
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

        ssl_certificate     /ssl/__CERTFILE__;
        ssl_certificate_key /ssl/__KEYFILE__;

        location / {
            proxy_pass http://127.0.0.1:8080;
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
    sed -i -e "s#__CERTFILE__#${certfile}#g" -e "s#__KEYFILE__#${keyfile}#g" "$HTTPS_CONF"
    if nginx -c "$HTTPS_CONF" -t >/dev/null 2>&1 && nginx -c "$HTTPS_CONF"; then
        log "HTTPS listener on 8443 (certificate /ssl/${certfile})"
    else
        log "WARNING: nginx failed to start; HTTPS disabled"
    fi
}
start_https_proxy

cd "$BACKEND_DIR"
exec bash start.sh
