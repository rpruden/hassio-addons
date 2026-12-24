#!/usr/bin/env python3
import base64, json, pathlib, re

root = pathlib.Path('/app/backend/open_webui')

ENV_OLD = "if WEBUI_NAME != 'Open WebUI':\n    WEBUI_NAME += ' (Open WebUI)'\n"
ENV_NEW = "# if WEBUI_NAME != 'Open WebUI':\n    # WEBUI_NAME += ' (Open WebUI)'\n"
ENV_MARK = "# WEBUI_NAME += ' (Open WebUI)'"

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


out = {}


def patch(rel, old, new, marker):
    path = root / rel
    try:
        text = path.read_text(encoding='utf-8')
    except OSError:
        out[rel] = 'missing-file'
        return
    if marker in text:
        out[rel] = 'already'
        return
    if text.count(old) != 1:
        out[rel] = 'anchor-missing'
        return
    updated = text.replace(old, new)
    try:
        compile(updated, rel, 'exec')
    except SyntaxError as exc:
        out[rel] = 'compile-failed: %s' % exc
        return
    path.write_text(updated, encoding='utf-8')
    out[rel] = 'applied'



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


def apply_tool_gate():
    rel = 'utils/middleware.py'
    path = root / rel
    try:
        text = path.read_text(encoding='utf-8')
    except OSError:
        out[rel] = 'missing-file'
        return
    if 'Local patch (2026-12-24): tool-call gate' in text:
        out[rel] = 'already'
        return
    for old, new in (
        (TOOL_GATE_ANCHOR, TOOL_GATE_HELPERS + TOOL_GATE_ANCHOR),
        (TOOL_GATE_R1_OLD, TOOL_GATE_R1_NEW),
        (TOOL_GATE_R2_OLD, TOOL_GATE_R2_NEW),
        (TOOL_GATE_R3_OLD, TOOL_GATE_R3_NEW),
    ):
        if text.count(old) != 1:
            out[rel] = 'anchor-missing'
            return
        text = text.replace(old, new, 1)
    try:
        compile(text, rel, 'exec')
    except SyntaxError as exc:
        out[rel] = 'compile-failed: %s' % exc
        return
    path.write_text(text, encoding='utf-8')
    out[rel] = 'applied'


patch('env.py', ENV_OLD, ENV_NEW, ENV_MARK)
patch('utils/sessions.py', SESS_OLD, SESS_NEW, 'Local patch (2026-12-22)')
patch('routers/mfa.py', MFA_OLD, MFA_NEW, 'Local patch (2026-12-22)')
apply_tool_gate()
patch('routers/channels.py', CHANNELS_OLD, CHANNELS_NEW, 'Local patch (2026-12-23): threads_disabled')

# Per-channel thread guard: a content-hashed script (the no-cache index page
# loads a new ?v= whenever the source changes, so immutable chunks can stay).
GUARD_SOURCE = base64.b64decode('LyogT3BlbiBXZWJVSSBsb2NhbCBwYXRjaCAoMjAyNi0xMi0yMyk6IHBlci1jaGFubmVsIHRocmVhZCBndWFyZC4KICogSW5zdGFsbGVkIGJ5IG93dWktcGF0Y2hrZWVwZXIuIEluIGEgY2hhbm5lbCB3aG9zZSBtZXRhIGhhcyB0aHJlYWRzX2Rpc2FibGVkCiAqIHRydWUgaXQgaGlkZXMgUmVwbHkgLyBSZXBseSBpbiBUaHJlYWQgY29udHJvbHMsIGhpZGVzIHRoZSAiTiBSZXBsaWVzIiBiYXIsCiAqIGJsb2NrcyBzd2lwZS10by1yZXBseSwgYW5kIHN0cmlwcyA/dGhyZWFkPSBmcm9tIHRoZSBVUkwuIFRoZSBiYWNrZW5kIGFsc28KICogZm9yY2VzIHBhcmVudF9pZC9yZXBseV90b19pZCB0byBudWxsIGZvciB0aG9zZSBjaGFubmVscy4KICovCihmdW5jdGlvbiAoKSB7CgkndXNlIHN0cmljdCc7CgoJdmFyIEFUVFIgPSAnZGF0YS1vd3VpLXRocmVhZHMtZGlzYWJsZWQnOwoJdmFyIEZMQUcgPSAndGhyZWFkc19kaXNhYmxlZCc7Cgl2YXIgSElEREVOID0gJ293dWktdGhyZWFkLWd1YXJkLWhpZGRlbic7Cgl2YXIgYWN0aXZlID0gZmFsc2U7Cgl2YXIgdHJhY2tlZElkID0gbnVsbDsKCXZhciBjYWNoZSA9IHt9OwoJdmFyIENBQ0hFX01TID0gNjAwMDA7CgoJdmFyIHN0eWxlID0gZG9jdW1lbnQuY3JlYXRlRWxlbWVudCgnc3R5bGUnKTsKCXN0eWxlLmlkID0gJ293dWktdGhyZWFkLWd1YXJkLXN0eWxlJzsKCXN0eWxlLnRleHRDb250ZW50ID0KCQknaHRtbFsnICsgQVRUUiArICc9InRydWUiXSBidXR0b25bYXJpYS1sYWJlbD0iUmVwbHkgaW4gVGhyZWFkIl0sJyArCgkJJ2h0bWxbJyArIEFUVFIgKyAnPSJ0cnVlIl0gYnV0dG9uW2FyaWEtbGFiZWw9IlJlcGx5Il17ZGlzcGxheTpub25lICFpbXBvcnRhbnR9JyArCgkJJ2h0bWxbJyArIEFUVFIgKyAnPSJ0cnVlIl0gLicgKyBISURERU4gKyAne2Rpc3BsYXk6bm9uZSAhaW1wb3J0YW50fSc7CgkoZG9jdW1lbnQuaGVhZCB8fCBkb2N1bWVudC5kb2N1bWVudEVsZW1lbnQpLmFwcGVuZENoaWxkKHN0eWxlKTsKCglmdW5jdGlvbiBjaGFubmVsSWQoKSB7CgkJdmFyIG0gPSAvXlwvY2hhbm5lbHNcLyhbXlwvPyNdKykvLmV4ZWMobG9jYXRpb24ucGF0aG5hbWUpOwoJCWlmICghbSkgcmV0dXJuIG51bGw7CgkJdHJ5IHsKCQkJcmV0dXJuIGRlY29kZVVSSUNvbXBvbmVudChtWzFdKTsKCQl9IGNhdGNoIChlKSB7CgkJCXJldHVybiBtWzFdOwoJCX0KCX0KCglmdW5jdGlvbiBpc1JlcGx5QmFyQnV0dG9uKGJ0bikgewoJCXZhciB0ZXh0ID0gKGJ0bi50ZXh0Q29udGVudCB8fCAnJykucmVwbGFjZSgvXHMrL2csICcgJykudHJpbSgpOwoJCXJldHVybiAvXGJSZXBsaWVzP1xiLy50ZXN0KHRleHQpICYmIC9MYXN0IHJlcGx5L2kudGVzdCh0ZXh0KTsKCX0KCglmdW5jdGlvbiBzY2FuKCkgewoJCWlmICghYWN0aXZlKSByZXR1cm47CgkJdmFyIGJ1dHRvbnMgPSBkb2N1bWVudC5nZXRFbGVtZW50c0J5VGFnTmFtZSgnYnV0dG9uJyk7CgkJZm9yICh2YXIgaSA9IDA7IGkgPCBidXR0b25zLmxlbmd0aDsgaSsrKSB7CgkJCXZhciBiID0gYnV0dG9uc1tpXTsKCQkJaWYgKGIuY2xhc3NMaXN0LmNvbnRhaW5zKEhJRERFTikpIGNvbnRpbnVlOwoJCQlpZiAoaXNSZXBseUJhckJ1dHRvbihiKSkgewoJCQkJYi5jbGFzc0xpc3QuYWRkKEhJRERFTik7CgkJCQl2YXIgcCA9IGIucGFyZW50RWxlbWVudDsKCQkJCWlmIChwICYmIHAuY2hpbGRyZW4gJiYgcC5jaGlsZHJlbi5sZW5ndGggPT09IDEpIHAuY2xhc3NMaXN0LmFkZChISURERU4pOwoJCQl9CgkJfQoJfQoKCXZhciBzY2FuU2NoZWR1bGVkID0gZmFsc2U7CglmdW5jdGlvbiBzY2hlZHVsZVNjYW4oKSB7CgkJaWYgKHNjYW5TY2hlZHVsZWQgfHwgIWFjdGl2ZSkgcmV0dXJuOwoJCXNjYW5TY2hlZHVsZWQgPSB0cnVlOwoJCXJlcXVlc3RBbmltYXRpb25GcmFtZShmdW5jdGlvbiAoKSB7CgkJCXNjYW5TY2hlZHVsZWQgPSBmYWxzZTsKCQkJc2NhbigpOwoJCX0pOwoJfQoKCXZhciBvYnNlcnZlciA9IG51bGw7CglmdW5jdGlvbiBzdGFydE9ic2VydmVyKCkgewoJCWlmIChvYnNlcnZlcikgcmV0dXJuOwoJCW9ic2VydmVyID0gbmV3IE11dGF0aW9uT2JzZXJ2ZXIoc2NoZWR1bGVTY2FuKTsKCQlvYnNlcnZlci5vYnNlcnZlKGRvY3VtZW50LmRvY3VtZW50RWxlbWVudCwgeyBjaGlsZExpc3Q6IHRydWUsIHN1YnRyZWU6IHRydWUgfSk7CgkJc2NoZWR1bGVTY2FuKCk7Cgl9CgoJZnVuY3Rpb24gc3RyaXBUaHJlYWRQYXJhbSgpIHsKCQl0cnkgewoJCQl2YXIgdSA9IG5ldyBVUkwobG9jYXRpb24uaHJlZik7CgkJCWlmICghdS5zZWFyY2hQYXJhbXMuaGFzKCd0aHJlYWQnKSkgcmV0dXJuOwoJCQl1LnNlYXJjaFBhcmFtcy5kZWxldGUoJ3RocmVhZCcpOwoJCQloaXN0b3J5LnJlcGxhY2VTdGF0ZShoaXN0b3J5LnN0YXRlLCAnJywgdS5wYXRobmFtZSArICh1LnNlYXJjaCB8fCAnJykgKyB1Lmhhc2gpOwoJCQlpZiAoZG9jdW1lbnQucmVhZHlTdGF0ZSAhPT0gJ2xvYWRpbmcnKSBsb2NhdGlvbi5yZWxvYWQoKTsKCQl9IGNhdGNoIChlKSB7fQoJfQoKCWZ1bmN0aW9uIGFjdGl2YXRlKCkgewoJCWlmIChhY3RpdmUpIHsKCQkJc3RyaXBUaHJlYWRQYXJhbSgpOwoJCQlyZXR1cm47CgkJfQoJCWFjdGl2ZSA9IHRydWU7CgkJZG9jdW1lbnQuZG9jdW1lbnRFbGVtZW50LnNldEF0dHJpYnV0ZShBVFRSLCAndHJ1ZScpOwoJCXN0YXJ0T2JzZXJ2ZXIoKTsKCQlzY2FuKCk7CgkJc3RyaXBUaHJlYWRQYXJhbSgpOwoJfQoKCWZ1bmN0aW9uIGRlYWN0aXZhdGUoKSB7CgkJYWN0aXZlID0gZmFsc2U7CgkJZG9jdW1lbnQuZG9jdW1lbnRFbGVtZW50LnJlbW92ZUF0dHJpYnV0ZShBVFRSKTsKCX0KCglmdW5jdGlvbiBmbGFnRnJvbUNoYW5uZWwoY2gpIHsKCQlyZXR1cm4gISEoY2ggJiYgY2gubWV0YSAmJiBjaC5tZXRhW0ZMQUddKTsKCX0KCglmdW5jdGlvbiBmZXRjaEZsYWcoaWQpIHsKCQl2YXIgYmFzZSA9ICcvYXBpL3YxL2NoYW5uZWxzLycgKyBlbmNvZGVVUklDb21wb25lbnQoaWQpOwoJCXJldHVybiBmZXRjaChiYXNlLCB7IGNyZWRlbnRpYWxzOiAnc2FtZS1vcmlnaW4nLCBoZWFkZXJzOiB7IEFjY2VwdDogJ2FwcGxpY2F0aW9uL2pzb24nIH0gfSkKCQkJLnRoZW4oZnVuY3Rpb24gKHIpIHsKCQkJCWlmICghci5vaykgdGhyb3cgbmV3IEVycm9yKCdzdGF0dXMgJyArIHIuc3RhdHVzKTsKCQkJCXJldHVybiByLmpzb24oKTsKCQkJfSkKCQkJLnRoZW4oZmxhZ0Zyb21DaGFubmVsKQoJCQkuY2F0Y2goZnVuY3Rpb24gKCkgewoJCQkJcmV0dXJuIGZldGNoKCcvYXBpL3YxL2NoYW5uZWxzLycsIHsKCQkJCQljcmVkZW50aWFsczogJ3NhbWUtb3JpZ2luJywKCQkJCQloZWFkZXJzOiB7IEFjY2VwdDogJ2FwcGxpY2F0aW9uL2pzb24nIH0KCQkJCX0pCgkJCQkJLnRoZW4oZnVuY3Rpb24gKHIpIHsKCQkJCQkJaWYgKCFyLm9rKSB0aHJvdyBuZXcgRXJyb3IoJ3N0YXR1cyAnICsgci5zdGF0dXMpOwoJCQkJCQlyZXR1cm4gci5qc29uKCk7CgkJCQkJfSkKCQkJCQkudGhlbihmdW5jdGlvbiAobGlzdCkgewoJCQkJCQlpZiAoIUFycmF5LmlzQXJyYXkobGlzdCkpIHJldHVybiBmYWxzZTsKCQkJCQkJZm9yICh2YXIgaSA9IDA7IGkgPCBsaXN0Lmxlbmd0aDsgaSsrKSB7CgkJCQkJCQlpZiAobGlzdFtpXSAmJiBsaXN0W2ldLmlkID09PSBpZCkgcmV0dXJuIGZsYWdGcm9tQ2hhbm5lbChsaXN0W2ldKTsKCQkJCQkJfQoJCQkJCQlyZXR1cm4gZmFsc2U7CgkJCQkJfSkKCQkJCQkuY2F0Y2goZnVuY3Rpb24gKCkgewoJCQkJCQlyZXR1cm4gZmFsc2U7CgkJCQkJfSk7CgkJCX0pOwoJfQoKCWZ1bmN0aW9uIGV2YWx1YXRlKGlkKSB7CgkJdmFyIGhpdCA9IGNhY2hlW2lkXTsKCQlpZiAoaGl0ICYmIERhdGUubm93KCkgLSBoaXQuYXQgPCBDQUNIRV9NUykgewoJCQlpZiAoaGl0LnZhbHVlKSBhY3RpdmF0ZSgpOwoJCQllbHNlIGRlYWN0aXZhdGUoKTsKCQkJcmV0dXJuOwoJCX0KCQlmZXRjaEZsYWcoaWQpLnRoZW4oZnVuY3Rpb24gKGZsYWcpIHsKCQkJY2FjaGVbaWRdID0geyB2YWx1ZTogZmxhZywgYXQ6IERhdGUubm93KCkgfTsKCQkJaWYgKGNoYW5uZWxJZCgpICE9PSBpZCB8fCB0cmFja2VkSWQgIT09IGlkKSByZXR1cm47CgkJCWlmIChmbGFnKSBhY3RpdmF0ZSgpOwoJCQllbHNlIGRlYWN0aXZhdGUoKTsKCQl9KTsKCX0KCglmdW5jdGlvbiBjaGVja0xvY2F0aW9uKCkgewoJCXZhciBpZCA9IGNoYW5uZWxJZCgpOwoJCWlmICghaWQpIHsKCQkJdHJhY2tlZElkID0gbnVsbDsKCQkJaWYgKGFjdGl2ZSkgZGVhY3RpdmF0ZSgpOwoJCQlyZXR1cm47CgkJfQoJCWlmIChpZCA9PT0gdHJhY2tlZElkKSByZXR1cm47CgkJdHJhY2tlZElkID0gaWQ7CgkJZXZhbHVhdGUoaWQpOwoJfQoKCWRvY3VtZW50LmFkZEV2ZW50TGlzdGVuZXIoCgkJJ2NsaWNrJywKCQlmdW5jdGlvbiAoZSkgewoJCQlpZiAoIWFjdGl2ZSkgcmV0dXJuOwoJCQl2YXIgdGFyZ2V0ID0gZS50YXJnZXQ7CgkJCXZhciBidG4gPSB0YXJnZXQgJiYgdGFyZ2V0LmNsb3Nlc3QgPyB0YXJnZXQuY2xvc2VzdCgnYnV0dG9uJykgOiBudWxsOwoJCQlpZiAoIWJ0bikgcmV0dXJuOwoJCQl2YXIgbGFiZWwgPSBidG4uZ2V0QXR0cmlidXRlKCdhcmlhLWxhYmVsJykgfHwgJyc7CgkJCWlmIChsYWJlbCA9PT0gJ1JlcGx5IGluIFRocmVhZCcgfHwgbGFiZWwgPT09ICdSZXBseScgfHwgaXNSZXBseUJhckJ1dHRvbihidG4pKSB7CgkJCQllLnByZXZlbnREZWZhdWx0KCk7CgkJCQllLnN0b3BQcm9wYWdhdGlvbigpOwoJCQkJZS5zdG9wSW1tZWRpYXRlUHJvcGFnYXRpb24oKTsKCQkJfQoJCX0sCgkJdHJ1ZQoJKTsKCglbJ3RvdWNoc3RhcnQnLCAndG91Y2htb3ZlJywgJ3RvdWNoZW5kJywgJ3RvdWNoY2FuY2VsJ10uZm9yRWFjaChmdW5jdGlvbiAodHlwZSkgewoJCWRvY3VtZW50LmFkZEV2ZW50TGlzdGVuZXIoCgkJCXR5cGUsCgkJCWZ1bmN0aW9uIChlKSB7CgkJCQlpZiAoIWFjdGl2ZSkgcmV0dXJuOwoJCQkJdmFyIHRhcmdldCA9IGUudGFyZ2V0OwoJCQkJaWYgKHRhcmdldCAmJiB0YXJnZXQuY2xvc2VzdCAmJiB0YXJnZXQuY2xvc2VzdCgnLnN3aXBlLXJlcGx5LXdyYXBwZXInKSkgewoJCQkJCWUuc3RvcFByb3BhZ2F0aW9uKCk7CgkJCQkJaWYgKGUuc3RvcEltbWVkaWF0ZVByb3BhZ2F0aW9uKSBlLnN0b3BJbW1lZGlhdGVQcm9wYWdhdGlvbigpOwoJCQkJfQoJCQl9LAoJCQl7IGNhcHR1cmU6IHRydWUsIHBhc3NpdmU6IHRydWUgfQoJCSk7Cgl9KTsKCgl3aW5kb3cuYWRkRXZlbnRMaXN0ZW5lcigncG9wc3RhdGUnLCBjaGVja0xvY2F0aW9uKTsKCXNldEludGVydmFsKGNoZWNrTG9jYXRpb24sIDQwMCk7CgljaGVja0xvY2F0aW9uKCk7Cn0pKCk7Cg==').decode('utf-8')
GUARD_HASH = '6749fab1c03a'
GUARD_TAG = '<script src="/static/thread-guard.js?v=' + GUARD_HASH + '"></script>'
guard_path = pathlib.Path('/app/build/static/thread-guard.js')
index_path = pathlib.Path('/app/build/index.html')
try:
    current = guard_path.read_text(encoding='utf-8') if guard_path.exists() else ''
    if current != GUARD_SOURCE:
        guard_path.parent.mkdir(parents=True, exist_ok=True)
        guard_path.write_text(GUARD_SOURCE, encoding='utf-8')
        out['thread_guard_js'] = 'applied'
    else:
        out['thread_guard_js'] = 'already'
    html = index_path.read_text(encoding='utf-8')
    tag_re = re.compile(r'<script src="/static/thread-guard\.js[^"]*"></script>\s*')
    found = tag_re.findall(html)
    if len(found) == 1 and found[0].strip() == GUARD_TAG:
        out['thread_guard_index'] = 'already'
    else:
        html2 = tag_re.sub('', html)
        if html2.count('</head>') != 1:
            out['thread_guard_index'] = 'anchor-missing'
        else:
            html2 = html2.replace('</head>', '\t\t' + GUARD_TAG + '\n\t</head>', 1)
            index_path.write_text(html2, encoding='utf-8')
            out['thread_guard_index'] = 'applied'
except OSError as exc:
    out['thread_guard'] = 'error: %s' % exc
print('PATCHAPPLY ' + json.dumps(out))
bad = {k: v for k, v in out.items() if v != 'applied'}
if bad:
    print('PATCHFAIL ' + json.dumps(bad))
    raise SystemExit(1)
