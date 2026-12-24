# Changelog

## 0.19.4-2 (2026-12-24)

- Fixed HTTPS: `/ssl` is now actually mounted (`map: - type: ssl`) instead of
  the legacy `ssl: true` key. `certfile` / `keyfile` defaults are now
  `/ssl/fullchain.pem` and `/ssl/privkey.pem` (bare file names still work).

## 0.19.4-1 (2026-12-24)

- Optional HTTPS listener: `ssl`, `certfile`, `keyfile` options, port 8443,
  certificates read from Home Assistant's `/ssl` folder (nginx in front of
  Open Terminal). HTTP stays on 8000.
- Options are parsed with python3 instead of jq (jq is not in the upstream
  alpine image).

## 0.19.4 (2026-12-24)

- First release of the Open Terminal app (tracks Open Terminal 0.19.4,
  upstream alpine image).
- `api_key` option stored in a file under `/data`; home directory persisted in
  `/data/home`; OpenSSH client added to the image.
