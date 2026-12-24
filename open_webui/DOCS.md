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
- **extras_patches**: list of the Open WebUI Extras patches to apply (empty =
  stock Open WebUI). See below.
- **ssl**: also serve HTTPS on port 8443 from the certificates in `/ssl`
  (default off).
- **certfile**: certificate file name in `/ssl` (default `fullchain.pem`).
- **keyfile**: private key file name in `/ssl` (default `privkey.pem`).

The first account you create becomes the administrator.

## HTTPS (optional)

With `ssl: true` the app runs nginx in front of Open WebUI, listening on port
8443 (HTTPS) and proxying to Open WebUI on 8080. The certificate and key are
read from Home Assistant's `/ssl` folder (the app mounts it read-only), using
the file names in `certfile` / `keyfile` — point them at the wildcard
certificate already in `/ssl`. The HTTP port keeps working as before.

If the files are missing or nginx fails to start, the app logs a warning and
continues without HTTPS.

The host ports can be changed per app under the app's Network settings (e.g.
8443 → 8543 for HTTPS, 8080 → 8090 for HTTP).

## Custom patches (opt-in)

There are five optional patches, each independent. Pick the ones you want by
adding their IDs to the `extras_patches` option, save, and restart the app.
The patches are applied to the app's own container on every start
(idempotent — already-applied patches are skipped). They are never applied at
image build time, so users who don't opt in get a vanilla Open WebUI.

| ID | What it changes |
| --- | --- |
| `webui-name` | Keeps `WEBUI_NAME` exactly as configured — stops Open WebUI appending " (Open WebUI)" to the name. |
| `same-origin` | Login and session checks accept any host the browser used (LAN IP:port, alternate hostname) as same-origin, not only the configured `webui.url`. Needed when WebUI URL is set and Open WebUI is opened from another address (or through a TLS-terminating proxy). |
| `threads-disabled` | Channels whose metadata has `threads_disabled: true` force new messages to the top level — no thread replies or quote-replies, also for model replies. |
| `tool-gate` | After 32 tool-call rounds in one reply, tool use pauses and the model summarises progress and asks whether to continue (state in `/app/backend/data/tool_gate.json`, once per chat). |
| `thread-guard` | Browser-side guard for the `threads-disabled` channels: hides Reply in Thread / Reply / "N Replies" buttons, blocks swipe-to-reply and strips `?thread=` from the URL. |

Example configuration with all five switched on:

```yaml
extras_patches:
  - webui-name
  - same-origin
  - threads-disabled
  - tool-gate
  - thread-guard
```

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
- The patch sources are in this repository under `open_webui/patches/`.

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
