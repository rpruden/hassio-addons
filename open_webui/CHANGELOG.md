# Changelog

## 0.14.3 (2026-12-24)

- First release of the Open WebUI app in this repository (tracks Open WebUI
  0.14.3).
- Local patches applied at image build time: `WEBUI_NAME` suffix off, LAN
  same-origin logins (sessions + MFA), per-channel `threads_disabled`,
  tool-call gate, thread guard script.
- `webui_name`, `ollama_base_url` and `env_vars` options; secret key kept in
  the data folder; cold backups without model caches.
