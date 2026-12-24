# Open Terminal

Runs [Open Terminal](https://github.com/open-webui/open-terminal) — the
sandboxed terminal server Open WebUI talks to — as a Home Assistant app. It
follows the upstream release (currently the upstream `alpine` image, which is
also extended with an OpenSSH client so the terminal can be used as a jump box).

## Configuration

- **api_key**: API key Open WebUI must present. Set a long random string here.
  If left empty, Open Terminal generates one and prints it in the app log on
  first start (look for "API key").

## Connecting Open WebUI

In Open WebUI: *Admin Settings → Integrations → Open Terminal → Add connection*.

- URL: `http://1e69861d-open-terminal:8000` (the app's hostname on Home
  Assistant's internal app network — this works from the Open WebUI app in
  this repository without publishing any port)
- API key: the key above.

Do **not** add it as a tool server; use the Open Terminal integration.

## Ports and data

- `8000/tcp` — API (published on the host for convenience; not needed for
  Open WebUI, which reaches the app on the internal app network).
- `/home/user` is stored on the persistent `/data` volume (`/data/home`), so
  files survive updates.

## Notes

- Open Terminal's own egress firewall (`OPEN_TERMINAL_ALLOWED_DOMAINS`) is not
  wired up in this app; the container runs with full outbound access.
- The upstream docs are at <https://docs.openwebui.com/features/open-terminal/>.
