#!/usr/bin/env python3
"""Apply Open WebUI Extras patches to an Open WebUI installation (idempotent).

Usage:
    apply_patches.py --list
    apply_patches.py <patch-id> [<patch-id> ...]

Each patch is skipped when its marker is already present. Prints one JSON line
per patch: {"<id>": "<result>"} with result one of applied | already |
missing-file | anchor-missing | compile-failed: ... | error: ...
Exits 1 if any requested patch did not end up applied or already.
"""
import hashlib
import json
import os
import pathlib
import re
import sys

BASE = pathlib.Path(os.environ.get("OWUI_ROOT", "/app"))
ROOT = BASE / "backend" / "open_webui"
BUILD = BASE / "build"
GUARD_JS = pathlib.Path(__file__).resolve().parent / "thread-guard.js"

# ---------------------------------------------------------------------------
# webui-name: keep WEBUI_NAME exactly as configured (no " (Open WebUI)").
# ---------------------------------------------------------------------------
ENV_OLD = "if WEBUI_NAME != 'Open WebUI':\n    WEBUI_NAME += ' (Open WebUI)'\n"
ENV_NEW = "# if WEBUI_NAME != 'Open WebUI':\n    # WEBUI_NAME += ' (Open WebUI)'\n"
ENV_MARK = "# WEBUI_NAME += ' (Open WebUI)'"

# ---------------------------------------------------------------------------
# same-origin-sessions / same-origin-mfa: accept the host the request was
# addressed to (LAN IP / port forward) as same-origin, not only webui.url.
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

# ---------------------------------------------------------------------------
# threads-disabled: new_message_handler forces top-level messages in a
# channel whose meta has threads_disabled (covers users and model replies).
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

# ---------------------------------------------------------------------------
# tool-gate: after 32 tool-call rounds in one reply, pause and have the model
# summarise and ask the user whether to continue (per-chat approval).
# ---------------------------------------------------------------------------
TOOL_GATE_ANCHOR = """def _is_tool_result_error(value: Any) -> bool:"""
TOOL_GATE_HELPERS = """# ---- Local patch (2026-12-24): tool-call gate -------------------------------
# After TOOL_GATE_ROUNDS rounds of tool calls in one reply, tool use pauses and
# the model writes a short summary and asks the user whether to continue. Once
# the user answers the gate in a chat, that chat runs free (no more gate).
TOOL_GATE_ROUNDS = 32
TOOL_GATE_STATE = '/app/backend/data/tool_gate.json'
TOOL_GATE_PROMPT = (
    'TOOL GATE: tool use is paused for this reply - 32 tool steps have been used. '
    'Do not call any more tools. Write a short message to the user: '
    '1) what you have done, 2) what is still left to do, 3) anything left in a '
    'half-finished or changed state right now, and 4) what happens if they stop here. '
    'Then ask whether to continue.'
)


def _tool_gate_load():
    try:
        with open(TOOL_GATE_STATE, encoding='utf-8') as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            return {
                'approved': list(data.get('approved') or []),
                'pending': dict(data.get('pending') or {}),
            }
    except Exception:
        pass
    return {'approved': [], 'pending': {}}


def _tool_gate_save(data):
    try:
        tmp = TOOL_GATE_STATE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as handle:
            json.dump(data, handle)
        os.replace(tmp, TOOL_GATE_STATE)
    except Exception:
        log.exception('tool gate: could not save state')


def tool_gate_approved(chat_id):
    # True when this chat may run without the gate (already approved once).
    if not chat_id:
        return False
    data = _tool_gate_load()
    if chat_id in data['approved']:
        return True
    if chat_id in data['pending']:
        data['pending'].pop(chat_id, None)
        data['approved'].append(chat_id)
        _tool_gate_save(data)
        return True
    return False


def tool_gate_fired(chat_id):
    # Record that the gate paused this chat's reply, awaiting the user's answer.
    if not chat_id:
        return
    data = _tool_gate_load()
    if chat_id not in data['approved']:
        data['pending'][chat_id] = int(time.time())
        _tool_gate_save(data)


"""
TOOL_GATE_R1_OLD = """                final_answer_requested = form_data.get('tool_choice') == 'none'
                stop_reason = None
"""
TOOL_GATE_R1_NEW = """                tool_gate_off = tool_gate_approved(metadata.get('chat_id'))
                tool_gate_paused = False
                final_answer_requested = form_data.get('tool_choice') == 'none'
                stop_reason = None
"""
TOOL_GATE_R2_OLD = """                    round_error = stop_reason
                    if max_tool_call_iterations is not None and tool_call_iterations >= max_tool_call_iterations:
                        round_error = 'Tool-call iteration limit reached.'
"""
TOOL_GATE_R2_NEW = """                    round_error = stop_reason
                    if not tool_gate_off and not round_error and tool_call_iterations >= TOOL_GATE_ROUNDS:
                        round_error = 'Tool use paused by the tool gate - summarise and ask the user whether to continue.'
                        tool_gate_paused = True
                    if max_tool_call_iterations is not None and tool_call_iterations >= max_tool_call_iterations:
                        round_error = 'Tool-call iteration limit reached.'
"""
TOOL_GATE_R3_OLD = """                        final_answer_requested = bool(stop_reason) or (
                            max_tool_call_iterations is not None and tool_call_iterations >= max_tool_call_iterations
                        )
                        if final_answer_requested:
                            new_form_data = final_answer_payload(new_form_data)
"""
TOOL_GATE_R3_NEW = """                        final_answer_requested = bool(stop_reason) or (
                            max_tool_call_iterations is not None and tool_call_iterations >= max_tool_call_iterations
                        )
                        if final_answer_requested:
                            new_form_data = final_answer_payload(new_form_data)
                        if tool_gate_paused:
                            new_form_data['messages'].append(
                                {'role': 'user', 'content': TOOL_GATE_PROMPT}
                            )
                            tool_gate_fired(metadata.get('chat_id'))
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


def patch_tool_gate():
    rel = "utils/middleware.py"
    path = ROOT / rel
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return "missing-file"
    if "Local patch (2026-12-24): tool-call gate" in text:
        return "already"
    for old, new in (
        (TOOL_GATE_ANCHOR, TOOL_GATE_HELPERS + TOOL_GATE_ANCHOR),
        (TOOL_GATE_R1_OLD, TOOL_GATE_R1_NEW),
        (TOOL_GATE_R2_OLD, TOOL_GATE_R2_NEW),
        (TOOL_GATE_R3_OLD, TOOL_GATE_R3_NEW),
    ):
        if text.count(old) != 1:
            return "anchor-missing"
        text = text.replace(old, new, 1)
    try:
        compile(text, rel, "exec")
    except SyntaxError as exc:
        return "compile-failed: %s" % exc
    path.write_text(text, encoding="utf-8")
    return "applied"


def patch_thread_guard():
    try:
        guard = GUARD_JS.read_text(encoding="utf-8")
    except OSError:
        return "missing-guard-source"
    guard_hash = hashlib.sha256(guard.encode("utf-8")).hexdigest()[:12]
    tag = '<script src="/static/thread-guard.js?v=' + guard_hash + '"></script>'
    guard_path = BUILD / "static" / "thread-guard.js"
    index_path = BUILD / "index.html"
    statuses = []
    try:
        current = guard_path.read_text(encoding="utf-8") if guard_path.exists() else ""
        if current != guard:
            guard_path.parent.mkdir(parents=True, exist_ok=True)
            guard_path.write_text(guard, encoding="utf-8")
            statuses.append("applied")
        else:
            statuses.append("already")
        html = index_path.read_text(encoding="utf-8")
        tag_re = re.compile(r'<script src="/static/thread-guard\.js[^"]*"></script>\s*')
        found = tag_re.findall(html)
        if len(found) == 1 and found[0].strip() == tag:
            statuses.append("already")
        else:
            html2 = tag_re.sub("", html)
            if html2.count("</head>") != 1:
                return "anchor-missing"
            html2 = html2.replace("</head>", "\t\t" + tag + "\n\t</head>", 1)
            index_path.write_text(html2, encoding="utf-8")
            statuses.append("applied")
    except OSError as exc:
        return "error: %s" % exc
    return "applied" if "applied" in statuses else "already"


def patch_same_origin():
    # Session origin check + MFA challenge origin check: accept the Host the
    # request was addressed to, not only webui.url. Applied together or not at all.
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
    "threads-disabled": (
        "Force new messages top-level in channels whose meta has threads_disabled",
        lambda: _patch_text(
            "routers/channels.py",
            CHANNELS_OLD,
            CHANNELS_NEW,
            "Local patch (2026-12-23): threads_disabled",
        ),
    ),
    "tool-gate": (
        "Pause after 32 tool-call rounds and ask the user whether to continue",
        patch_tool_gate,
    ),
    "thread-guard": (
        "Browser-side guard: hide Reply in Thread / N Replies on threads_disabled channels",
        patch_thread_guard,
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
