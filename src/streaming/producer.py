import argparse
import json
import logging
import time
from pathlib import Path

from confluent_kafka import Producer


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)


def delivery_report(error, message):
    if error is not None:
        logger.error("Falha ao publicar mensagem: %s", error)
    else:
        logger.debug(
            "Mensagem publicada em %s [partição %s]",
            message.topic(),
            message.partition(),
        )


def main():
    parser = argparse.ArgumentParser(
        description="Publica registros JSONL do ENADE no Kafka."
    )
    parser.add_argument(
        "--input",
        default="data/processed/questions.jsonl",
        help="Arquivo JSONL de entrada.",
    )
    parser.add_argument(
        "--topic",
        default="enade.questions",
        help="Tópico Kafka de destino.",
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {input_path}")

    producer = Producer({
        "bootstrap.servers": "kafka:9092",
        "security.protocol": "SASL_PLAINTEXT",
        "sasl.mechanism": "GSSAPI",
        "sasl.kerberos.service.name": "kafka",
        "sasl.kerberos.keytab": "/etc/security/keytabs/api.keytab",
        "sasl.kerberos.principal": "api/api@ENADE.LOCAL",
        "client.id": "enade-producer",
    })

    sent = 0
    started = time.monotonic()

    with input_path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"JSON inválido na linha {line_number}"
                ) from exc

            producer.produce(
                args.topic,
                key=str(record.get("source_sha256", line_number)),
                value=json.dumps(
                    record,
                    ensure_ascii=False,
                ).encode("utf-8"),
                callback=delivery_report,
            )
            producer.poll(0)
            sent += 1

    remaining = producer.flush(30)
    if remaining:
        raise RuntimeError(
            f"{remaining} mensagens não foram confirmadas pelo Kafka."
        )

    duration = time.monotonic() - started
    throughput = sent / duration if duration > 0 else 0.0
    logger.info(
        "Publicação concluída: mensagens=%s duração_s=%.3f vazão_docs_s=%.3f",
        sent, duration, throughput,
    )


if __name__ == "__main__":
    main()
