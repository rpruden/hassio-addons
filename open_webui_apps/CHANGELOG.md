# Changelog

## 0.1.0 (2026-12-24)

- First release: runtime container for the Open WebUI Extras apps server
  (Python 3.12, OpenSSH server, git, curl, jq).
- `/app` persisted through the app config folder; venv and requirements
  installed on start when `/app/process_supervisor.py` is present.
- Options: `open_webui_api_url`, `ssh_authorized_keys`,
  `enable_open_terminal`.
