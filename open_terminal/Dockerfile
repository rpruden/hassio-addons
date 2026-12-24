# Open Terminal (alpine image, amd64 + arm64) as a Home Assistant app.
# Keep UPSTREAM_VERSION equal to `version` in config.yaml and to the upstream
# release tag (CI bumps both). The upstream image tag is "<version>-alpine".
ARG UPSTREAM_VERSION=0.19.4
FROM ghcr.io/open-webui/open-terminal:${UPSTREAM_VERSION}-alpine

# The upstream alpine image strips OpenSSH client; Open Terminal is used here
# as a jump box, so put the client back. nginx is only used for the optional
# HTTPS listener (port 8443, certificates from /ssl).
RUN apk add --no-cache openssh-client nginx

COPY run.sh /run.sh
RUN chmod 0755 /run.sh

EXPOSE 8000 8443
ENTRYPOINT ["/sbin/tini", "--", "/run.sh"]
