#!/usr/bin/env python3
"""Open WebUI Extras patch: thread-guard.

Fetched by the open_webui Home Assistant app from the ``patches_url`` option
when "thread-guard" is listed in ``extras_patches``, then run inside the app
container as ``python3 thread-guard.py`` with OWUI_ROOT (default /app)
pointing at the Open WebUI install.

Installs /static/thread-guard.js and adds it to index.html: in a channel
whose meta has threads_disabled true it hides Reply / Reply in Thread
controls, hides the "N Replies" bar, blocks swipe-to-reply and strips
?thread= from the URL. UI half of the threads-disabled patch.

Idempotent. Prints one JSON line ``{"thread-guard": "<result>"}`` and exits 0
when the result is "applied" or "already", 1 otherwise.
"""
import hashlib
import json
import os
import pathlib
import re
import sys

BASE = pathlib.Path(os.environ.get("OWUI_ROOT", "/app"))
BUILD = BASE / "build"

GUARD_JS = r"""/* Open WebUI local patch (2026-12-23): per-channel thread guard.
 * Installed by owui-patchkeeper. In a channel whose meta has threads_disabled
 * true it hides Reply / Reply in Thread controls, hides the "N Replies" bar,
 * blocks swipe-to-reply, and strips ?thread= from the URL. The backend also
 * forces parent_id/reply_to_id to null for those channels.
 */
(function () {
	'use strict';

	var ATTR = 'data-owui-threads-disabled';
	var FLAG = 'threads_disabled';
	var HIDDEN = 'owui-thread-guard-hidden';
	var active = false;
	var trackedId = null;
	var cache = {};
	var CACHE_MS = 60000;

	var style = document.createElement('style');
	style.id = 'owui-thread-guard-style';
	style.textContent =
		'html[' + ATTR + '="true"] button[aria-label="Reply in Thread"],' +
		'html[' + ATTR + '="true"] button[aria-label="Reply"]{display:none !important}' +
		'html[' + ATTR + '="true"] .' + HIDDEN + '{display:none !important}';
	(document.head || document.documentElement).appendChild(style);

	function channelId() {
		var m = /^\/channels\/([^\/?#]+)/.exec(location.pathname);
		if (!m) return null;
		try {
			return decodeURIComponent(m[1]);
		} catch (e) {
			return m[1];
		}
	}

	function isReplyBarButton(btn) {
		var text = (btn.textContent || '').replace(/\s+/g, ' ').trim();
		return /\bReplies?\b/.test(text) && /Last reply/i.test(text);
	}

	function scan() {
		if (!active) return;
		var buttons = document.getElementsByTagName('button');
		for (var i = 0; i < buttons.length; i++) {
			var b = buttons[i];
			if (b.classList.contains(HIDDEN)) continue;
			if (isReplyBarButton(b)) {
				b.classList.add(HIDDEN);
				var p = b.parentElement;
				if (p && p.children && p.children.length === 1) p.classList.add(HIDDEN);
			}
		}
	}

	var scanScheduled = false;
	function scheduleScan() {
		if (scanScheduled || !active) return;
		scanScheduled = true;
		requestAnimationFrame(function () {
			scanScheduled = false;
			scan();
		});
	}

	var observer = null;
	function startObserver() {
		if (observer) return;
		observer = new MutationObserver(scheduleScan);
		observer.observe(document.documentElement, { childList: true, subtree: true });
		scheduleScan();
	}

	function stripThreadParam() {
		try {
			var u = new URL(location.href);
			if (!u.searchParams.has('thread')) return;
			u.searchParams.delete('thread');
			history.replaceState(history.state, '', u.pathname + (u.search || '') + u.hash);
			if (document.readyState !== 'loading') location.reload();
		} catch (e) {}
	}

	function activate() {
		if (active) {
			stripThreadParam();
			return;
		}
		active = true;
		document.documentElement.setAttribute(ATTR, 'true');
		startObserver();
		scan();
		stripThreadParam();
	}

	function deactivate() {
		active = false;
		document.documentElement.removeAttribute(ATTR);
	}

	function flagFromChannel(ch) {
		return !!(ch && ch.meta && ch.meta[FLAG]);
	}

	function fetchFlag(id) {
		var base = '/api/v1/channels/' + encodeURIComponent(id);
		return fetch(base, { credentials: 'same-origin', headers: { Accept: 'application/json' } })
			.then(function (r) {
				if (!r.ok) throw new Error('status ' + r.status);
				return r.json();
			})
			.then(flagFromChannel)
			.catch(function () {
				return fetch('/api/v1/channels/', {
					credentials: 'same-origin',
					headers: { Accept: 'application/json' }
				})
					.then(function (r) {
						if (!r.ok) throw new Error('status ' + r.status);
						return r.json();
					})
					.then(function (list) {
						if (!Array.isArray(list)) return false;
						for (var i = 0; i < list.length; i++) {
							if (list[i] && list[i].id === id) return flagFromChannel(list[i]);
						}
						return false;
					})
					.catch(function () {
						return false;
					});
			});
	}

	function evaluate(id) {
		var hit = cache[id];
		if (hit && Date.now() - hit.at < CACHE_MS) {
			if (hit.value) activate();
			else deactivate();
			return;
		}
		fetchFlag(id).then(function (flag) {
			cache[id] = { value: flag, at: Date.now() };
			if (channelId() !== id || trackedId !== id) return;
			if (flag) activate();
			else deactivate();
		});
	}

	function checkLocation() {
		var id = channelId();
		if (!id) {
			trackedId = null;
			if (active) deactivate();
			return;
		}
		if (id === trackedId) return;
		trackedId = id;
		evaluate(id);
	}

	document.addEventListener(
		'click',
		function (e) {
			if (!active) return;
			var target = e.target;
			var btn = target && target.closest ? target.closest('button') : null;
			if (!btn) return;
			var label = btn.getAttribute('aria-label') || '';
			if (label === 'Reply in Thread' || label === 'Reply' || isReplyBarButton(btn)) {
				e.preventDefault();
				e.stopPropagation();
				e.stopImmediatePropagation();
			}
		},
		true
	);

	['touchstart', 'touchmove', 'touchend', 'touchcancel'].forEach(function (type) {
		document.addEventListener(
			type,
			function (e) {
				if (!active) return;
				var target = e.target;
				if (target && target.closest && target.closest('.swipe-reply-wrapper')) {
					e.stopPropagation();
					if (e.stopImmediatePropagation) e.stopImmediatePropagation();
				}
			},
			{ capture: true, passive: true }
		);
	});

	window.addEventListener('popstate', checkLocation);
	setInterval(checkLocation, 400);
	checkLocation();
})();
"""


def report(result):
    print(json.dumps({"thread-guard": result}))
    return 0 if result in ("applied", "already") else 1


def main():
    guard_hash = hashlib.sha256(GUARD_JS.encode("utf-8")).hexdigest()[:12]
    tag = '<script src="/static/thread-guard.js?v=' + guard_hash + '"></script>'
    guard_path = BUILD / "static" / "thread-guard.js"
    index_path = BUILD / "index.html"
    statuses = []
    try:
        current = guard_path.read_text(encoding="utf-8") if guard_path.exists() else ""
        if current != GUARD_JS:
            guard_path.parent.mkdir(parents=True, exist_ok=True)
            guard_path.write_text(GUARD_JS, encoding="utf-8")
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
                return report("anchor-missing")
            html2 = html2.replace("</head>", "\t\t" + tag + "\n\t</head>", 1)
            index_path.write_text(html2, encoding="utf-8")
            statuses.append("applied")
    except OSError as exc:
        return report("error: %s" % exc)
    return report("applied" if "applied" in statuses else "already")


if __name__ == "__main__":
    raise SystemExit(main())
