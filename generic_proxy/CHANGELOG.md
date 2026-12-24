# Changelog

## 1.3.2 (2026-12-24)

- Fix: `proxy_pass_real_ip` is now passed to the nginx template, so
  `X-Forwarded-For` / `X-Real-IP` are actually sent when the option is on.

## 1.3.1 (2026-12-24)

- `multi_instance: true`: the app can be added several times (one instance
  per upstream URL / panel).

## 1.3.0 (2026-12-24)

- Ingress only: removed the published port 5500, `webui` and `watchdog` (the
  watchdog polled the upstream through nginx and restart-looped the app when
  the upstream was down; publishing the port exposed the ingress vhost on the
  LAN without Home Assistant authentication).
- `server` option is now validated as a URL instead of `match(^https?://.+:\d+$)`,
  so ports are optional.
- Fixed `panel_title` (was "Nginx Proxy Manager").
- New documentation and changelog; removed editor/devcontainer leftovers.

## 1.2.2 and earlier

- Initial versions.
