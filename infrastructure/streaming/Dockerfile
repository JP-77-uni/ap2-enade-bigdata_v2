FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    make \
    pkg-config \
    libsasl2-dev \
    librdkafka-dev \
    libsasl2-modules-gssapi-mit \
    libkrb5-dev \
    krb5-user \
    libssl-dev \
    zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements-streaming.txt .

RUN pip install --no-cache-dir \
    --no-binary=confluent-kafka \
    -r requirements-streaming.txt

COPY src/ ./src/
COPY infrastructure/streaming/entrypoint.sh /entrypoint.sh

RUN chmod 0755 /entrypoint.sh \
    && useradd --uid 1001 --create-home appuser \
    && mkdir -p /tmp \
    && chown -R appuser:appuser /app

USER 1001:1001

ENV PYTHONUNBUFFERED=1
ENV KRB5_CONFIG=/etc/krb5.conf
ENV KRB5CCNAME=FILE:/tmp/krb5cc_api

ENTRYPOINT ["/entrypoint.sh"]
CMD ["python", "-m", "src.streaming.consumer"]
