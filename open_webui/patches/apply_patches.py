#!/usr/bin/env python3
"""Apply the bundled Open WebUI Extras patches to an Open WebUI installation.

Only the two native patches live here (webui-name, same-origin). Everything
else is fetched from the `patches_url` option as <id>.py and run by run.sh.

Usage:
    apply_patches.py --list
    apply_patches.py <patch-id> [<patch-id> ...]

Each patch is skipped when its marker is already present. Prints one JSON line
per patch: {"<id>": "<result>"} with result one of applied | already |
missing-file | anchor-missing | compile-failed: ... | error: ...
Exits 1 if any requested patch did not end up applied or already.
"""
import json
import os
import pathlib
import sys

BASE = pathlib.Path(os.environ.get("OWUI_ROOT", "/app"))
ROOT = BASE / "backend" / "open_webui"

# ---------------------------------------------------------------------------
# webui-name: keep WEBUI_NAME exactly as configured (no " (Open WebUI)").
# ---------------------------------------------------------------------------
ENV_OLD = "if WEBUI_NAME != 'Open WebUI':\n    WEBUI_NAME += ' (Open WebUI)'\n"
ENV_NEW = "# if WEBUI_NAME != 'Open WebUI':\n    # WEBUI_NAME += ' (Open WebUI)'\n"
ENV_MARK = "# WEBUI_NAME += ' (Open WebUI)'"

# ---------------------------------------------------------------------------
# same-origin: accept the host the request was addressed to (LAN IP / port
# forward / TLS proxy) as same-origin, not only webui.url. Session origin
# check + MFA challenge origin check, applied together or not at all.
# ---------------------------------------------------------------------------
SESS_OLD = """    expected = urlsplit(await Config.get('webui.url') or str(request.base_url))
    scheme = {'ws': 'http', 'wss': 'https'}.get(expected.scheme, expected.scheme)
    return origin == f'{scheme}://{expected.netloc}'
"""
SESS_NEW = """    expected = urlsplit(await Config.get('webui.url') or str(request.base_url))
    scheme = {'ws': 'http', 'wss': 'https'}.get(expected.scheme, expected.scheme)
    if origin == f'{scheme}://{expected.netloc}':
        return True
    # Local patch (2026-12-22): also accept the host the request was addressed
    # to (LAN IP / port forward), so a browser on that origin is same-origin.
    host = (request.headers.get('host') or '').strip().lower()
    return bool(host) and urlsplit(origin).netloc.lower() == host
"""

MFA_OLD = """    expected = urlsplit(configured or str(request.base_url))
    if origin != f'{expected.scheme}://{expected.netloc}':
        raise HTTPException(403, 'Invalid request origin.')
"""
MFA_NEW = """    expected = urlsplit(configured or str(request.base_url))
    host = (request.headers.get('host') or '').strip().lower()
    # Local patch (2026-12-22): also accept the request's own host as same-origin.
    if origin != f'{expected.scheme}://{expected.netloc}' and not (
        host and origin and urlsplit(origin).netloc.lower() == host
    ):
        raise HTTPException(403, 'Invalid request origin.')
"""


def _patch_text(rel, old, new, marker):
    path = ROOT / rel
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return "missing-file"
    if marker in text:
        return "already"
    if text.count(old) != 1:
        return "anchor-missing"
    updated = text.replace(old, new)
    try:
        compile(updated, rel, "exec")
    except SyntaxError as exc:
        return "compile-failed: %s" % exc
    path.write_text(updated, encoding="utf-8")
    return "applied"


def patch_same_origin():
    edits = [
        ("utils/sessions.py", SESS_OLD, SESS_NEW, "Local patch (2026-12-22)"),
        ("routers/mfa.py", MFA_OLD, MFA_NEW, "Local patch (2026-12-22)"),
    ]
    pending = []
    for rel, old, new, marker in edits:
        path = ROOT / rel
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            return "missing-file: %s" % rel
        if marker in text:
            continue
        if text.count(old) != 1:
            return "anchor-missing: %s" % rel
        updated = text.replace(old, new)
        try:
            compile(updated, rel, "exec")
        except SyntaxError as exc:
            return "compile-failed: %s" % exc
        pending.append((path, updated))
    for path, updated in pending:
        path.write_text(updated, encoding="utf-8")
    return "applied" if pending else "already"


PATCHES = {
    "webui-name": (
        "Keep WEBUI_NAME as configured (no ' (Open WebUI)' suffix)",
        lambda: _patch_text("env.py", ENV_OLD, ENV_NEW, ENV_MARK),
    ),
    "same-origin": (
        "Accept any host the browser used (LAN IP:port, alternate hostname) as same-origin for login and session checks",
        patch_same_origin,
    ),
}


def main(argv):
    if not argv or argv[0] in ("-l", "--list", "-h", "--help"):
        for name, (desc, _) in PATCHES.items():
            print("%s\t%s" % (name, desc))
        return 0
    failed = 0
    for name in argv:
        if name not in PATCHES:
            print(json.dumps({name: "unknown-patch"}))
            failed = 1
            continue
        result = PATCHES[name][1]()
        print(json.dumps({name: result}))
        if result not in ("applied", "already"):
            failed = 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
