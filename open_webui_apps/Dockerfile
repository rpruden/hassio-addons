# Runtime image for the Open WebUI Apps server (OA).
# Python 3.12 + OpenSSH server + git/curl/jq (+ nginx for the optional HTTPS
# listener on 8443). The app code itself lives in the mapped /app folder
# (app config), not in this image.
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        git \
        jq \
        nginx \
        openssh-server \
        procps \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /run/sshd

COPY run.sh /run.sh
RUN chmod 0755 /run.sh

EXPOSE 22 80 8000 8443
CMD ["/run.sh"]
