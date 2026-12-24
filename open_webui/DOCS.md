# Open WebUI

Runs [Open WebUI](https://github.com/open-webui/open-webui) as a Home Assistant
app. The image extends the official Open WebUI image and tracks its latest
release (a workflow bumps the version when upstream publishes a release).

Out of the box this is **stock Open WebUI**. Optionally, the Open WebUI Extras
patches (the modifications used on this family's Open WebUI setup) can be
switched on per app instance with the `extras_patches` option — see
*Custom patches (opt-in)* below. An optional HTTPS listener (using the
certificates in Home Assistant's `/ssl` folder) can be enabled too.

## Configuration

- **webui_name**: name shown in the interface (optional). Leave empty for the
  upstream default.
- **ollama_base_url**: URL of an Ollama server reachable from this app, e.g.
  `http://a0d7b954-ollama:11434` if you use the Ollama app from the community
  add-ons repository.
- **env_vars**: extra environment variables, e.g.
  `APP_ALLOWED_PRIVATE_ORIGINS = http://1e69861d-open-webui-apps` so the
  Open WebUI Apps app can be embedded.
- **extras_patches**: list of the Open WebUI Extras patch IDs to apply (empty
  = stock Open WebUI). Two are bundled with the app (`webui-name`,
  `same-origin`); any other ID is fetched from `patches_url`. See below.
- **patches_url**: base URL of a folder of extra patch scripts
  (`<patches_url>/<id>.py`). The default points at this repository's
  `open_webui/extra_patches` folder, which serves `threads-disabled`,
  `tool-gate` and `thread-guard`. Change it to use your own patches.
- **ssl**: also serve HTTPS on port 8443 from the certificates in `/ssl`
  (default off).
- **certfile**: certificate file in `/ssl` (default `/ssl/fullchain.pem`, the
  same default as the Omada app). A bare file name is treated as inside `/ssl`.
- **keyfile**: private key file in `/ssl` (default `/ssl/privkey.pem`).

The first account you create becomes the administrator.

## HTTPS (optional)

With `ssl: true` the app runs nginx in front of Open WebUI, listening on port
8443 (HTTPS) and proxying to Open WebUI on 8080. The certificate and key are
read from Home Assistant's `/ssl` folder (the app mounts it read-only), using
the paths in `certfile` / `keyfile` — by default the wildcard certificate
already in `/ssl`, named the same way the Omada app expects it. The HTTP port
keeps working as before.

If the files are missing or nginx fails to start, the app logs a warning and
continues without HTTPS.

The host ports can be changed per app under the app's Network settings (e.g.
8443 → 8543 for HTTPS, 8080 → 8090 for HTTP).

## Custom patches (opt-in)

Two native patches are bundled with the app:

| ID | What it changes |
| --- | --- |
| `webui-name` | Keeps `WEBUI_NAME` exactly as configured — stops Open WebUI appending " (Open WebUI)" to the name. |
| `same-origin` | Login and session checks accept any host the browser used (LAN IP:port, alternate hostname) as same-origin, not only the configured `webui.url`. Needed when WebUI URL is set and Open WebUI is opened from another address (or through a TLS-terminating proxy). |

All other patches live outside the image as single-file scripts
(`<id>.py`), served from the `patches_url` option. The default URL is this
repository's `open_webui/extra_patches` folder, which currently has:

| ID | What it changes |
| --- | --- |
| `threads-disabled` | Channels whose metadata has `threads_disabled: true` force new messages to the top level — no thread replies or quote-replies, also for model replies. |
| `tool-gate` | After 32 tool-call rounds in one reply, tool use pauses and the model summarises progress and asks whether to continue (state in `/app/backend/data/tool_gate.json`, once per chat). |
| `thread-guard` | Browser-side guard for the `threads-disabled` channels: hides Reply in Thread / Reply / "N Replies" buttons, blocks swipe-to-reply and strips `?thread=` from the URL. |

Pick the patches you want by adding their IDs to `extras_patches`, save, and
restart the app:

```yaml
extras_patches:
  - webui-name
  - same-origin
  - threads-disabled
  - tool-gate
  - thread-guard
```

At every app start each selected ID is applied to the app's own container
(idempotent — already-applied patches are skipped; nothing is patched at
image build time, so users who don't opt in get a vanilla Open WebUI):

- Native IDs (`webui-name`, `same-origin`) run from the bundled patcher.
- Any other ID is downloaded from `<patches_url>/<id>.py`, cached in the app
  data folder (`.patches/`, reused if the download fails) and run with
  `python3` inside the container. Exit 0 means applied or already applied.

Notes:

- `thread-guard` is the UI half of `threads-disabled`; enable `thread-guard`
  alone only if you want the buttons hidden without enforcing it in the
  backend.
- The patches are written against the pinned Open WebUI version. After an
  upstream update a patch whose anchor no longer matches logs
  `WARNING: patch <id> did not apply cleanly` and is skipped — the app still
  starts (vanilla behaviour for that patch).
- A patch already applied stays until the app image is recreated (reinstall
  or the next app update). Removing an ID from the option and restarting does
  not undo it by itself.
- To use your own patches, point `patches_url` at any HTTP(S) folder that
  serves `<id>.py` files following the short contract in
  `open_webui/extra_patches/README.md`. Fetched scripts run with the app's
  privileges — only use a URL you trust.

## Ports

- `8080/tcp` — web interface (HTTP).
- `8443/tcp` — HTTPS listener, active only with `ssl: true`.
- Both host ports can be changed in the app's Network settings.

## Data

The data folder (`/app/backend/data`: database, uploads, vector store) is
stored in Home Assistant's app config folder and is included in backups.
Model caches are excluded.

## Notes

- The app runs on Home Assistant's internal app network. Other apps in this
  repository reach it as `http://1e69861d-open-webui:8080`.
- Ingress is not supported by Open WebUI; use the published ports.
