#!/usr/bin/env python3
"""Open WebUI Extras patch: tool-gate.

Fetched by the open_webui Home Assistant app from the ``patches_url`` option
when "tool-gate" is listed in ``extras_patches``, then run inside the app
container as ``python3 tool-gate.py`` with OWUI_ROOT (default /app) pointing
at the Open WebUI install.

After 32 tool-call rounds in one reply, tool use pauses and the model writes a
short summary and asks the user whether to continue (per-chat approval; state
in /app/backend/data/tool_gate.json).

Idempotent. Prints one JSON line ``{"tool-gate": "<result>"}`` and exits 0
when the result is "applied" or "already", 1 otherwise.
"""
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(os.environ.get("OWUI_ROOT", "/app")) / "backend" / "open_webui"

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

MARKER = "Local patch (2026-12-24): tool-call gate"


def report(result):
    print(json.dumps({"tool-gate": result}))
    return 0 if result in ("applied", "already") else 1


def main():
    rel = "utils/middleware.py"
    path = ROOT / rel
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return report("missing-file")
    if MARKER in text:
        return report("already")
    for old, new in (
        (TOOL_GATE_ANCHOR, TOOL_GATE_HELPERS + TOOL_GATE_ANCHOR),
        (TOOL_GATE_R1_OLD, TOOL_GATE_R1_NEW),
        (TOOL_GATE_R2_OLD, TOOL_GATE_R2_NEW),
        (TOOL_GATE_R3_OLD, TOOL_GATE_R3_NEW),
    ):
        if text.count(old) != 1:
            return report("anchor-missing")
        text = text.replace(old, new, 1)
    try:
        compile(text, rel, "exec")
    except SyntaxError as exc:
        return report("compile-failed: %s" % exc)
    path.write_text(text, encoding="utf-8")
    return report("applied")


if __name__ == "__main__":
    raise SystemExit(main())
