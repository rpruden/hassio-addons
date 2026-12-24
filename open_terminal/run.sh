#!/bin/sh
# Entry point for the Open Terminal Home Assistant app.
#
# Prepares persistent storage and the API key, optionally starts an HTTPS
# listener (nginx on 8443 using Home Assistant's /ssl certificates), then
# hands over to the upstream entrypoint (which fixes the home directory,
# optionally applies the egress firewall, drops privileges and runs
# `open-terminal run`).
set -eu

OPTIONS_FILE="${OPTIONS_FILE:-/data/options.json}"
HTTPS_CONF=/etc/nginx/ha-https.conf
export OPTIONS_FILE

log() { printf '[ha-open-terminal] %s\n' "$*"; }

opt() {
    python3 -c 'import json, os, sys
try:
    with open(os.environ.get("OPTIONS_FILE", "/data/options.json")) as fh:
        data = json.load(fh)
except Exception:
    sys.exit(0)
value = data.get(sys.argv[1])
if value is None:
    sys.exit(0)
print(str(value).lower() if isinstance(value, bool) else value)' "$1" 2>/dev/null || true
}

# /home/user is rebuilt on every update; keep it on the persistent /data volume.
mkdir -p /data/home
chown 1000:1000 /data/home 2>/dev/null || true
if [ ! -L /home/user ]; then
    rm -rf /home/user
    ln -s /data/home /home/user
fi

# API key: keep it in a file under /data so it never shows in ps or the env.
key="$(opt api_key)"
if [ -n "$key" ]; then
    umask 077
    printf '%s' "$key" > /data/api_key
    export OPEN_TERMINAL_API_KEY_FILE=/data/api_key
    unset key
fi

# Optional HTTPS listener on 8443 (certificates in /ssl, mounted because the
# app declares `ssl: true`). nginx proxies to Open Terminal on 127.0.0.1:8000.
start_https_proxy() {
    [ -f "$OPTIONS_FILE" ] || return 0
    [ "$(opt ssl)" = "true" ] || return 0
    certfile="$(opt certfile)"; [ -n "$certfile" ] || certfile=/ssl/fullchain.pem
    keyfile="$(opt keyfile)"; [ -n "$keyfile" ] || keyfile=/ssl/privkey.pem
    # Accept a full path (/ssl/fullchain.pem, like the Omada app) or a bare
    # file name inside /ssl.
    case "$certfile" in /*) ;; *) certfile="/ssl/$certfile" ;; esac
    case "$keyfile" in /*) ;; *) keyfile="/ssl/$keyfile" ;; esac
    case "$certfile" in /ssl/*) ;; *) log "WARNING: certfile must be under /ssl; HTTPS disabled"; return 0 ;; esac
    case "$keyfile" in /ssl/*) ;; *) log "WARNING: keyfile must be under /ssl; HTTPS disabled"; return 0 ;; esac
    case "$certfile" in *[!A-Za-z0-9._/-]*|*..*) log "WARNING: invalid certfile name; HTTPS disabled"; return 0 ;; esac
    case "$keyfile" in *[!A-Za-z0-9._/-]*|*..*) log "WARNING: invalid keyfile name; HTTPS disabled"; return 0 ;; esac
    if [ ! -s "$certfile" ] || [ ! -s "$keyfile" ]; then
        log "WARNING: ssl is enabled but $certfile or $keyfile not found; HTTPS disabled"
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

        ssl_certificate     __CERTFILE__;
        ssl_certificate_key __KEYFILE__;

        location / {
            proxy_pass http://127.0.0.1:8000;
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
    sed -i -e "s#__CERTFILE__#$certfile#g" -e "s#__KEYFILE__#$keyfile#g" "$HTTPS_CONF"
    if nginx -c "$HTTPS_CONF" -t >/dev/null 2>&1 && nginx -c "$HTTPS_CONF"; then
        log "HTTPS listener on 8443 (certificate $certfile)"
    else
        log "WARNING: nginx failed to start; HTTPS disabled"
    fi
}
start_https_proxy

exec /app/entrypoint-slim.sh run
