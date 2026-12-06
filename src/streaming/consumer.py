import base64
import hashlib
import json
import logging
import os
import signal
import time
from datetime import datetime, timezone

import requests
from confluent_kafka import Consumer, Producer
from requests_gssapi import HTTPSPNEGOAuth, OPTIONAL
import redis


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)

RUNNING = True
ELASTICSEARCH_INDEX = os.getenv("ELASTICSEARCH_INDEX", "enade-questions-v2")
REDIS_URL = os.getenv("REDIS_URL", "redis://:redis_dev_password@redis:6379/0")
redis_client = redis.Redis.from_url(REDIS_URL, socket_connect_timeout=2, socket_timeout=2)


def invalidate_query_cache():
    try:
        redis_client.incr("cache:questions:version")
    except redis.RedisError as exc:
        logger.warning("Não foi possível invalidar a geração do cache: %s", exc)


def observed_consumer_lag(consumer):
    """Return the sum of observed lag for the currently assigned partitions."""
    assignments = consumer.assignment()
    if not assignments:
        return None
    positions = consumer.position(assignments)
    total_lag = 0
    for position in positions:
        low, high = consumer.get_watermark_offsets(
            position, timeout=2.0, cached=False
        )
        current = position.offset if position.offset >= 0 else low
        total_lag += max(0, high - current)
    return total_lag


class PermanentMessageError(Exception):
    """Erro definitivo no conteúdo ou na aceitação do registro."""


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
            {"index": {"_index": ELASTICSEARCH_INDEX, "_id": doc_id}},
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

    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        status = response.status_code
        if 400 <= status < 500 and status not in (408, 429):
            raise PermanentMessageError(
                f"Elasticsearch rejeitou a requisição HTTP ({status}): {exc}"
            ) from exc
        raise

    result = response.json()

    if result.get("errors"):
        failures = [
            item.get("index", {})
            for item in result.get("items", [])
            if item.get("index", {}).get("error")
        ]

        statuses = [
            item.get("status")
            for item in failures
        ]

        if statuses and all(
            isinstance(status, int)
            and 400 <= status < 500
            and status not in (408, 429)
            for status in statuses
        ):
            raise PermanentMessageError(
                f"Elasticsearch rejeitou definitivamente o registro: "
                f"{failures[:3]}"
            )

        raise RuntimeError(
            f"Falha temporária ou não classificada na indexação: {failures[:3]}"
        )


def kafka_security_config():
    return {
        "bootstrap.servers": os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"),
        "security.protocol": "SASL_PLAINTEXT",
        "sasl.mechanism": "GSSAPI",
        "sasl.kerberos.service.name": "kafka",
        "sasl.kerberos.keytab": "/etc/security/keytabs/api.keytab",
        "sasl.kerberos.principal": "api/api@ENADE.LOCAL",
    }


def publish_to_dlq(producer, dlq_topic, message, error):
    original_value = message.value()

    envelope = {
        "original_topic": message.topic(),
        "original_partition": message.partition(),
        "original_offset": message.offset(),
        "original_key": (
            message.key().decode("utf-8", errors="replace")
            if message.key() is not None
            else None
        ),
        "original_value_base64": base64.b64encode(
            original_value
        ).decode("ascii"),
        "error_type": type(error).__name__,
        "error_message": str(error),
        "failed_at": datetime.now(timezone.utc).isoformat(),
    }

    delivery_errors = []

    def on_delivery(err, delivered_message):
        if err is not None:
            delivery_errors.append(str(err))
            logger.error("Falha ao publicar mensagem na DLQ: %s", err)
        else:
            logger.info(
                "Mensagem publicada na DLQ: tópico=%s partição=%s offset=%s",
                delivered_message.topic(),
                delivered_message.partition(),
                delivered_message.offset(),
            )

    producer.produce(
        dlq_topic,
        key=message.key(),
        value=json.dumps(envelope, ensure_ascii=False).encode("utf-8"),
        callback=on_delivery,
    )

    remaining = producer.flush(30)

    if remaining != 0:
        raise RuntimeError(
            f"Timeout ao publicar na DLQ: {remaining} mensagem(ns) pendente(s)"
        )

    if delivery_errors:
        raise RuntimeError(
            f"Kafka não confirmou a publicação na DLQ: {delivery_errors}"
        )


def process_message(message, session, producer, consumer, index_url, dlq_topic):
    try:
        try:
            record = json.loads(message.value().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PermanentMessageError(
                f"Mensagem não contém JSON UTF-8 válido: {exc}"
            ) from exc

        if not isinstance(record, dict):
            raise PermanentMessageError(
                "O conteúdo JSON precisa ser um objeto."
            )

        index_record(session, record, index_url)
        invalidate_query_cache()

        logger.info(
            "Registro indexado: partição=%s offset=%s",
            message.partition(),
            message.offset(),
        )

    except PermanentMessageError as exc:
        logger.error(
            "Mensagem permanente; encaminhando para DLQ: partição=%s offset=%s erro=%s",
            message.partition(),
            message.offset(),
            exc,
        )
        publish_to_dlq(producer, dlq_topic, message, exc)

    # Só confirma depois da indexação ou da confirmação da publicação na DLQ.
    consumer.commit(message=message, asynchronous=False)

    logger.info(
        "Offset confirmado: tópico=%s partição=%s offset=%s",
        message.topic(),
        message.partition(),
        message.offset(),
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
    dlq_topic = os.getenv("KAFKA_DLQ_TOPIC", "enade.questions.dlq")
    group_id = os.getenv(
        "KAFKA_GROUP_ID",
        "enade-elasticsearch-indexer",
    )

    session = requests.Session()
    session.auth = HTTPSPNEGOAuth(mutual_authentication=OPTIONAL)
    session.verify = ca_cert

    health = session.get(
        f"{index_url}/_security/_authenticate",
        timeout=20,
    )
    health.raise_for_status()
    logger.info("Autenticado no Elasticsearch como principal de serviço.")

    security = kafka_security_config()

    consumer_config = {
        **security,
        "group.id": group_id,
        "client.id": "enade-indexer",
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    }

    consumer = Consumer(consumer_config)
    producer = Producer({
        **security,
        "client.id": "enade-dlq-producer",
    })

    consumer.subscribe([topic])
    logger.info(
        "Consumindo tópico %s; mensagens permanentes serão encaminhadas para %s.",
        topic,
        dlq_topic,
    )

    processed_count = 0
    started = time.monotonic()
    window_started = started
    window_count = 0

    try:
        while RUNNING:
            message = consumer.poll(1.0)

            if message is None:
                continue

            if message.error():
                raise RuntimeError(f"Erro Kafka: {message.error()}")

            process_message(
                message,
                session,
                producer,
                consumer,
                index_url,
                dlq_topic,
            )
            processed_count += 1
            window_count += 1
            if window_count >= 100:
                elapsed = time.monotonic() - window_started
                throughput = window_count / elapsed if elapsed > 0 else 0.0
                try:
                    lag = observed_consumer_lag(consumer)
                except Exception as exc:
                    lag = None
                    logger.warning("Não foi possível observar lag Kafka: %s", exc)
                logger.info(
                    "Métrica consumidor: mensagens_janela=%s vazão_docs_s=%.3f total_processado=%s lag_observado=%s",
                    window_count, throughput, processed_count, lag,
                )
                window_count = 0
                window_started = time.monotonic()

    finally:
        total_elapsed = time.monotonic() - started
        logger.info(
            "Resumo consumidor: total_processado=%s duração_s=%.3f vazão_docs_s=%.3f",
            processed_count, total_elapsed,
            processed_count / total_elapsed if total_elapsed > 0 else 0.0,
        )
        consumer.close()
        producer.flush(30)
        session.close()


if __name__ == "__main__":
    while True:
        try:
            main()
            break
        except Exception:
            logger.exception(
                "Falha no consumidor; nova tentativa em 10 segundos."
            )
            if not RUNNING:
                break
            time.sleep(10)
