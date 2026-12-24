# Changelog

## 0.14.3-3 (2026-12-24)

- Fixed HTTPS: `/ssl` is now actually mounted (`map: - type: ssl`) — the old
  top-level `ssl: true` key is no longer a Supervisor app key, so the app
  could not see `/ssl` and logged "certificate not found".
- `certfile` / `keyfile` defaults are now `/ssl/fullchain.pem` and
  `/ssl/privkey.pem` (same as the Omada app); a bare file name still works.
- Patches: only `webui-name` and `same-origin` are bundled with the app. The
  other three (`threads-disabled`, `tool-gate`, `thread-guard`) moved to the
  public `open_webui/extra_patches/` folder and are downloaded per ID at app
  start from the new `patches_url` option (default: this repo's raw folder
  URL; can point at any URL serving `<id>.py` scripts — see the README there).

## 0.14.3-2 (2026-12-24)

- Optional HTTPS listener: `ssl`, `certfile`, `keyfile` options, port 8443,
  certificates read from Home Assistant's `/ssl` folder (nginx in front of
  Open WebUI). HTTP stays on 8080.
- `same-origin-sessions` and `same-origin-mfa` merged into one `same-origin`
  patch (applied together or not at all); DOCS.md updated, better description.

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
