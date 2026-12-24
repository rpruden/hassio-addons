#!/usr/bin/env python3
"""Open WebUI Extras patch: threads-disabled.

Fetched by the open_webui Home Assistant app from the ``patches_url`` option
when "threads-disabled" is listed in ``extras_patches``, then run inside the
app container as ``python3 threads-disabled.py`` with OWUI_ROOT (default
/app) pointing at the Open WebUI install.

Idempotent. Prints one JSON line ``{"threads-disabled": "<result>"}`` and
exits 0 when the result is "applied" or "already", 1 otherwise.
"""
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(os.environ.get("OWUI_ROOT", "/app")) / "backend" / "open_webui"

# ---------------------------------------------------------------------------
# new_message_handler forces top-level messages in a channel whose meta has
# threads_disabled (covers users and model replies).
# ---------------------------------------------------------------------------
CHANNELS_OLD = """async def new_message_handler(request: Request, id: str, form_data: MessageForm, user, db):
    channel = await Channels.get_channel_by_id(id, db=db)
    if not channel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=ERROR_MESSAGES.NOT_FOUND)
"""

CHANNELS_NEW = """async def new_message_handler(request: Request, id: str, form_data: MessageForm, user, db):
    channel = await Channels.get_channel_by_id(id, db=db)
    if not channel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=ERROR_MESSAGES.NOT_FOUND)

    # Local patch (2026-12-23): threads_disabled — force new messages top-level
    # (no thread replies, no quote replies) in a channel with threads disabled.
    if (channel.meta or {}).get('threads_disabled'):
        form_data.parent_id = None
        form_data.reply_to_id = None
"""

MARKER = "Local patch (2026-12-23): threads_disabled"


def report(result):
    print(json.dumps({"threads-disabled": result}))
    return 0 if result in ("applied", "already") else 1


def main():
    path = ROOT / "routers" / "channels.py"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return report("missing-file")
    if MARKER in text:
        return report("already")
    if text.count(CHANNELS_OLD) != 1:
        return report("anchor-missing")
    updated = text.replace(CHANNELS_OLD, CHANNELS_NEW)
    try:
        compile(updated, "routers/channels.py", "exec")
    except SyntaxError as exc:
        return report("compile-failed: %s" % exc)
    path.write_text(updated, encoding="utf-8")
    return report("applied")


if __name__ == "__main__":
    raise SystemExit(main())
