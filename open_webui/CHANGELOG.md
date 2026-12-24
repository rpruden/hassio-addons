# Changelog

## 0.14.3-1 (2026-12-24)

- The image is now stock Open WebUI. The six Open WebUI Extras patches are
  opt-in per instance via the new `extras_patches` option (list of patch IDs:
  `webui-name`, `same-origin-sessions`, `same-origin-mfa`, `threads-disabled`,
  `tool-gate`, `thread-guard`), applied by `run.sh` at app start instead of at
  build time.
- DOCS.md: added "Custom patches (opt-in)" listing each patch and how to
  enable it.

## 0.14.3 (2026-12-24)

- First release of the Open WebUI app in this repository (tracks Open WebUI
  0.14.3).
- Local patches applied at image build time: `WEBUI_NAME` suffix off, LAN
  same-origin logins (sessions + MFA), per-channel `threads_disabled`,
  tool-call gate, thread guard script.
- `webui_name`, `ollama_base_url` and `env_vars` options; secret key kept in
  the data folder; cold backups without model caches.
