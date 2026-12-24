/* Open WebUI local patch (2026-12-23): per-channel thread guard.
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
