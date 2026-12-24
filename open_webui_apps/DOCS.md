# Open WebUI Apps (OA)

Runs the Open WebUI Extras apps server (app_runner + process_supervisor):
the apps that the Open WebUI app connects to (Channel Assistant, Personal
Assistant, ...).

This app is a runtime container. It ships Python 3.12, an OpenSSH server, git,
curl and jq; the app code, virtualenv, secrets and state live in the mapped
`/app` folder (Home Assistant's app config folder for this app), so they
survive updates.

On first start `/app` is empty: the app comes up with sshd only and waits.
Install the apps into `/app` (or copy them in), then restart the app — the
supervisor then starts:

- `app_runner` (uvicorn) on port 80 — the apps web interface
- `sshd` on port 22 — as configured below
- optionally a bundled Open Terminal on port 8000 (`enable_open_terminal`)

## Configuration

- **open_webui_api_url** — the Open WebUI chat-completions endpoint the apps
  call. Default: `http://1e69861d-open-webui:8080/api/chat/completions`
  (the Open WebUI app from this repository, internal network).
- **ssh_authorized_keys** — list of SSH public keys allowed to log in as root
  on port 22. Leave empty to disable sshd.
- **enable_open_terminal** — start the bundled Open Terminal child process
  (default true). Set false if you use the separate Open Terminal app.
- **ssl** — also serve HTTPS on port 8443 from the certificates in `/ssl`
  (default off).
- **certfile** — certificate file in `/ssl` (default `/ssl/fullchain.pem`; a bare file name is treated as inside `/ssl`).
- **keyfile** — private key file in `/ssl` (default `/ssl/privkey.pem`).

## HTTPS (optional)

With `ssl: true` the app runs nginx in front of app_runner, listening on port
8443 (HTTPS) and proxying to app_runner on 80. The certificate and key are
read from Home Assistant's `/ssl` folder (mounted read-only). The HTTP port
keeps working as before. If the files are missing or nginx fails to start, the
app logs a warning and continues without HTTPS.

## Secrets

Place these files under `/app/secrets` (mode 600):

- `open-webui-api-key` — API key for the apps' service account in Open WebUI
- `channel-assistant-api-key` — API key Channel Assistant authenticates its
  own API with
- `channel-assistant-private.pem` — its signing key
- `open-terminal.toml` — config for the bundled Open Terminal (when enabled)

## Ports

- `80/tcp` (host 8081) — apps web interface (HTTP). Optional: Open WebUI
  reaches OA on the internal app network as `http://1e69861d-open-webui-apps`.
- `8443/tcp` (host 8445) — HTTPS listener, active only with `ssl: true`.
- Host ports can be changed in the app's Network settings.
- 22 and 8000 are not published on the host.

## Backups

The app config folder is backed up (cold) with Home Assistant backups.
