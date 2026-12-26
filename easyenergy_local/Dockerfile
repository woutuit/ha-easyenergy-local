ARG BUILD_FROM
FROM 

RUN apk add --no-cache python3 py3-pip jq \
    && pip install --no-cache-dir --break-system-packages easyenergy

COPY fetch.py /fetch.py
COPY run.sh /run.sh
RUN chmod a+x /run.sh

CMD ["/run.sh"]
