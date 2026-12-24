# Generic Proxy

Gives you a Home Assistant sidebar panel that reverse-proxies to **one** URL on
your LAN — a web UI of some device or service that has no Home Assistant
integration. Traffic goes through Home Assistant's ingress, so you are
authenticated by Home Assistant before reaching the target.

## Configuration

- **server** — the URL to proxy to, including scheme and port, e.g.
  `http://192.168.1.50:8080` or `https://router.lan`.
- **proxy_pass_host** — forward the browser's `Host` header to the target
  (default on). Turn off for targets that reject unknown Host headers.
- **proxy_pass_real_ip** — add `X-Forwarded-For` / `X-Real-IP` headers (default
  on) so the target logs the real client address.

Change the option, save, and restart the app.

## Opening it

*Settings → Apps → Generic Proxy → Open* (or *Show in sidebar*), or open it
from the sidebar once added. The URL path inside the panel is proxied as-is:
`/` goes to `<server>/`, `/foo` to `<server>/foo`.

## Notes

- The ingress port (5500) is **not** published on the host; the panel is only
  reachable through Home Assistant (with HA auth).
- HTTPS upstreams with self-signed certificates are not trusted by nginx;
  use an HTTP target or a certificate nginx trusts.
- One target per app. To proxy a second system, change `server`, or add a
  second copy of this app once Supervisor multi-instance ingress is available.
- This app does not use a watchdog: Supervisor cannot health-check an
  ingress-only app, and probing the upstream would restart the app whenever
  the upstream is down.
