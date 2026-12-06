import hashlib
import json
import logging
import os
import signal
import time

import requests
from confluent_kafka import Consumer
from requests_gssapi import HTTPSPNEGOAuth, OPTIONAL


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)

RUNNING = True


def stop_handler(_signum, _frame):
    global RUNNING
    RUNNING = False


def document_id(record):
    identity = {
        "source_sha256": record.get("source_sha256"),
        "page_start": record.get("page_start"),
        "page_end": record.get("page_end"),
        "question_number": record.get("question_number"),
        "text": record.get("text"),
    }
    raw = json.dumps(
        identity,
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def index_record(session, record, index_url):
    doc_id = document_id(record)

    payload = (
        json.dumps(
            {"index": {"_index": "enade-questions", "_id": doc_id}},
            ensure_ascii=False,
        )
        + "\n"
        + json.dumps(record, ensure_ascii=False)
        + "\n"
    )

    response = session.post(
        f"{index_url}/_bulk",
        data=payload.encode("utf-8"),
        headers={"Content-Type": "application/x-ndjson"},
        timeout=30,
    )
    response.raise_for_status()

    result = response.json()
    if result.get("errors"):
        failures = [
            item.get("index", {})
            for item in result.get("items", [])
            if item.get("index", {}).get("error")
        ]
        raise RuntimeError(
            f"Elasticsearch rejeitou a indexação: {failures[:3]}"
        )


def main():
    signal.signal(signal.SIGTERM, stop_handler)
    signal.signal(signal.SIGINT, stop_handler)

    ca_cert = os.getenv(
        "ELASTICSEARCH_CA",
        "/etc/ssl/certs/enade-http-ca.crt",
    )
    index_url = os.getenv(
        "ELASTICSEARCH_URL",
        "https://elasticsearch:9200",
    ).rstrip("/")
    topic = os.getenv("KAFKA_TOPIC", "enade.questions")
    group_id = os.getenv("KAFKA_GROUP_ID", "enade-elasticsearch-indexer")

    session = requests.Session()
    session.auth = HTTPSPNEGOAuth(mutual_authentication=OPTIONAL)
    session.verify = ca_cert

    health = session.get(f"{index_url}/_security/_authenticate", timeout=20)
    health.raise_for_status()
    logger.info("Autenticado no Elasticsearch como principal de serviço.")

    consumer = Consumer({
        "bootstrap.servers": "kafka:9092",
        "group.id": group_id,
        "client.id": "enade-indexer",
        "security.protocol": "SASL_PLAINTEXT",
        "sasl.mechanism": "GSSAPI",
        "sasl.kerberos.service.name": "kafka",
        "sasl.kerberos.keytab": "/etc/security/keytabs/api.keytab",
        "sasl.kerberos.principal": "api/api@ENADE.LOCAL",
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    })

    consumer.subscribe([topic])
    logger.info("Consumindo tópico %s.", topic)

    try:
        while RUNNING:
            message = consumer.poll(1.0)

            if message is None:
                continue

            if message.error():
                raise RuntimeError(f"Erro Kafka: {message.error()}")

            record = json.loads(message.value().decode("utf-8"))

            # Só confirma o offset depois da indexação bem-sucedida.
            index_record(session, record, index_url)
            consumer.commit(message=message, asynchronous=False)

            logger.info(
                "Registro indexado e confirmado: partição=%s offset=%s",
                message.partition(),
                message.offset(),
            )

    finally:
        consumer.close()
        session.close()


if __name__ == "__main__":
    while True:
        try:
            main()
            break
        except Exception:
            logger.exception("Falha no consumidor; nova tentativa em 10 segundos.")
            if not RUNNING:
                break
            time.sleep(10)
