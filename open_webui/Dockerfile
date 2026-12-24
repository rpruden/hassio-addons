# Extends the official Open WebUI image (amd64 + arm64) with the local
# patches applied at build time. Keep UPSTREAM_VERSION equal to `version` in
# config.yaml and to the upstream release tag (CI bumps both).
ARG UPSTREAM_VERSION=0.14.3
FROM ghcr.io/open-webui/open-webui:v${UPSTREAM_VERSION}

# Local patches: WEBUI_NAME suffix off, LAN same-origin (sessions + MFA),
# threads_disabled backend, tool-call gate, per-channel thread guard.
# A patch whose anchor no longer matches fails the build (PATCHFAIL).
COPY patches/ /tmp/patches/
RUN python3 /tmp/patches/apply_patches.py && rm -rf /tmp/patches

COPY run.sh /usr/local/bin/ha-run.sh
RUN chmod 0755 /usr/local/bin/ha-run.sh

# The app takes a while to become ready on small hardware and the first start
# after an update runs migrations; the start period keeps Supervisor from
# restarting it before it has listened.
HEALTHCHECK --interval=30s --timeout=10s --start-period=10m --retries=3 \
    CMD curl --silent --fail "http://localhost:${PORT:-8080}/health" | jq -ne 'input.status == true' || exit 1

CMD ["/usr/local/bin/ha-run.sh"]
