# Extends the official Open WebUI image (amd64 + arm64). Keep UPSTREAM_VERSION
# equal to `version` in config.yaml and to the upstream release tag (CI bumps
# both). The image is stock Open WebUI; the opt-in Open WebUI Extras patches
# are applied by run.sh at app start for the patches selected in the
# `extras_patches` option (see DOCS.md). nginx is only used for the optional
# HTTPS listener (port 8443, certificates from /ssl).
ARG UPSTREAM_VERSION=0.14.3
FROM ghcr.io/open-webui/open-webui:v${UPSTREAM_VERSION}

RUN apt-get update \
    && apt-get install -y --no-install-recommends nginx \
    && rm -rf /var/lib/apt/lists/*

COPY patches/ /usr/local/share/owui-extras/patches/
RUN chmod 0755 /usr/local/share/owui-extras/patches/apply_patches.py

COPY run.sh /usr/local/bin/ha-run.sh
RUN chmod 0755 /usr/local/bin/ha-run.sh

# The app takes a while to become ready on small hardware and the first start
# after an update runs migrations; the start period keeps Supervisor from
# restarting it before it has listened.
HEALTHCHECK --interval=30s --timeout=10s --start-period=10m --retries=3 \
    CMD curl --silent --fail "http://localhost:${PORT:-8080}/health" | jq -ne 'input.status == true' || exit 1

CMD ["/usr/local/bin/ha-run.sh"]
