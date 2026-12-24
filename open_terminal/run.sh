#!/bin/sh
# Entry point for the Open Terminal Home Assistant app.
#
# Prepares persistent storage and the API key, then hands over to the upstream
# entrypoint (which fixes the home directory, optionally applies the egress
# firewall, drops privileges and runs `open-terminal run`).
set -eu

# /home/user is rebuilt on every update; keep it on the persistent /data volume.
mkdir -p /data/home
chown 1000:1000 /data/home 2>/dev/null || true
if [ ! -L /home/user ]; then
    rm -rf /home/user
    ln -s /data/home /home/user
fi

# API key: keep it in a file under /data so it never shows in ps or the env.
if [ -f /data/options.json ]; then
    key="$(jq -r '.api_key // empty' /data/options.json)"
    if [ -n "$key" ]; then
        umask 077
        printf '%s' "$key" > /data/api_key
        export OPEN_TERMINAL_API_KEY_FILE=/data/api_key
        unset key
    fi
fi

exec /app/entrypoint-slim.sh run
