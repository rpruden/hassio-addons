FROM alpine:3.22

# Install dependencies
RUN apk add --no-cache radvd dnsmasq jq bash

# Copy run script
COPY run.sh /run.sh
RUN chmod +x /run.sh

CMD [ "/run.sh" ]
