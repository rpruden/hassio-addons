#!/usr/bin/env bash
# Entry point for the Open WebUI Home Assistant app.
#
# Turns the app options in /data/options.json into environment variables for
# Open WebUI, keeps the secret key inside the mapped data folder, then hands
# over to the upstream start script.
set -euo pipefail

OPTIONS_FILE="${OPTIONS_FILE:-/data/options.json}"
DATA_DIR="${DATA_DIR:-/app/backend/data}"
BACKEND_DIR="${BACKEND_DIR:-/app/backend}"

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

cd "$BACKEND_DIR"
exec bash start.sh
