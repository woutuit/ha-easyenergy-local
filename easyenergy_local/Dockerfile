ARG BUILD_FROM=ghcr.io/home-assistant/aarch64-base:3.20
FROM ${BUILD_FROM}

RUN apk add --no-cache python3 py3-pip jq \
    && pip install --no-cache-dir --break-system-packages easyenergy

COPY fetch.py /fetch.py
COPY run.sh /etc/services.d/easyenergy/run
RUN chmod a+x /etc/services.d/easyenergy/run
