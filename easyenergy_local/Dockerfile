FROM alpine:3.20

ENV TZ=Europe/Amsterdam

RUN apk add --no-cache python3 py3-pip jq tzdata \
    && pip install --no-cache-dir --break-system-packages easyenergy

COPY fetch.py /fetch.py
COPY run.sh /run.sh
RUN chmod a+x /run.sh

CMD ["/run.sh"]
