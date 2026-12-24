# Open WebUI

Runs [Open WebUI](https://github.com/open-webui/open-webui) as a Home Assistant
app. The image extends the official Open WebUI image and tracks its latest
release (a workflow bumps the version when upstream publishes a release).

This app also bakes in the local patches used by Open WebUI Extras (the name
suffix off, LAN same-origin logins, per-channel `threads_disabled`, the
tool-call gate and the thread guard), so nothing needs to be re-applied after
updates.

## Configuration

- **webui_name**: name shown in the interface (optional). Leave empty for the
  upstream default.
- **ollama_base_url**: URL of an Ollama server reachable from this app, e.g.
  `http://a0d7b954-ollama:11434` if you use the Ollama app from the community add-ons repository.
- **env_vars**: extra environment variables, e.g.
  `APP_ALLOWED_PRIVATE_ORIGINS = http://1e69861d-open-webui-apps` so the
  Open WebUI Apps app can be embedded.

The first account you create becomes the administrator.

## Ports

- `8080/tcp` — web interface (change the host port in the app's Network
  settings if it clashes).

## Data

The data folder (`/app/backend/data`: database, uploads, vector store) is
stored in Home Assistant's app config folder and is included in backups.
Model caches are excluded.

## Notes

- The add-on runs on Home Assistant's internal app network. Other apps in this
  repository reach it as `http://1e69861d-open-webui:8080`.
- Ingress is not supported by Open WebUI; use the published port.
