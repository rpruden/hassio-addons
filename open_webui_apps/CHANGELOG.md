# Changelog

## 0.1.2 (2026-12-24)

- Fixed HTTPS: `/ssl` is now actually mounted (`map: - type: ssl`) instead of
  the legacy `ssl: true` key. `certfile` / `keyfile` defaults are now
  `/ssl/fullchain.pem` and `/ssl/privkey.pem` (bare file names still work).

## 0.1.1 (2026-12-24)

- Optional HTTPS listener: `ssl`, `certfile`, `keyfile` options, port 8443,
  certificates read from Home Assistant's `/ssl` folder (nginx in front of
  app_runner). HTTP stays on 80.

## 0.1.0 (2026-12-24)

- First release: runtime container for the Open WebUI Extras apps server
  (Python 3.12, OpenSSH server, git, curl, jq).
- `/app` persisted through the app config folder; venv and requirements
  installed on start when `/app/process_supervisor.py` is present.
- Options: `open_webui_api_url`, `ssh_authorized_keys`,
  `enable_open_terminal`.
