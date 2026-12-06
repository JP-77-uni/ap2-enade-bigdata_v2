FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libkrb5-dev \
    krb5-user \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt

COPY src/ ./src/
COPY infrastructure/api/entrypoint.sh /entrypoint.sh

RUN chmod 0755 /entrypoint.sh \
    && useradd --uid 1002 --create-home apiuser \
    && mkdir -p /tmp \
    && chown -R apiuser:apiuser /app /tmp

USER 1002:1002

ENV PYTHONUNBUFFERED=1
ENV KRB5_CONFIG=/etc/krb5.conf
ENV KRB5CCNAME=FILE:/tmp/krb5cc_api_reader

ENTRYPOINT ["/entrypoint.sh"]
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
