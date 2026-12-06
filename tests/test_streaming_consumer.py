import unittest
from unittest.mock import Mock, patch

import requests

from src.streaming.consumer import (
    PermanentMessageError,
    document_id,
    process_message,
    observed_consumer_lag,
)


class StreamingConsumerTests(unittest.TestCase):
    def setUp(self):
        self.message = Mock()
        self.message.topic.return_value = "enade.questions"
        self.message.partition.return_value = 0
        self.message.offset.return_value = 10
        self.message.key.return_value = b"test-key"
        self.message.value.return_value = b'{"text": "questao de teste"}'

        self.session = Mock()
        self.producer = Mock()
        self.producer.flush.return_value = 0
        self.consumer = Mock()

        self.index_url = "https://elasticsearch:9200"
        self.dlq_topic = "enade.questions.dlq"

    @patch("src.streaming.consumer.index_record")
    def test_successful_indexing_commits_offset(self, index_record):
        process_message(
            self.message,
            self.session,
            self.producer,
            self.consumer,
            self.index_url,
            self.dlq_topic,
        )

        index_record.assert_called_once()
        self.producer.produce.assert_not_called()
        self.consumer.commit.assert_called_once_with(
            message=self.message,
            asynchronous=False,
        )

    @patch("src.streaming.consumer.index_record")
    def test_invalid_json_is_sent_to_dlq(self, index_record):
        self.message.value.return_value = b"{json invalido"

        def produce_with_success(topic, key, value, callback):
            delivered = Mock()
            delivered.topic.return_value = topic
            delivered.partition.return_value = 0
            delivered.offset.return_value = 20
            callback(None, delivered)

        self.producer.produce.side_effect = produce_with_success

        process_message(
            self.message,
            self.session,
            self.producer,
            self.consumer,
            self.index_url,
            self.dlq_topic,
        )

        index_record.assert_not_called()
        self.producer.produce.assert_called_once()
        self.assertEqual(
            self.producer.produce.call_args.args[0],
            self.dlq_topic,
        )
        self.consumer.commit.assert_called_once()

    @patch("src.streaming.consumer.index_record")
    def test_transient_elasticsearch_error_does_not_commit(
        self,
        index_record,
    ):
        index_record.side_effect = requests.ConnectionError(
            "Elasticsearch indisponivel"
        )

        with self.assertRaises(requests.ConnectionError):
            process_message(
                self.message,
                self.session,
                self.producer,
                self.consumer,
                self.index_url,
                self.dlq_topic,
            )

        self.producer.produce.assert_not_called()
        self.consumer.commit.assert_not_called()

    @patch("src.streaming.consumer.index_record")
    def test_dlq_publish_failure_does_not_commit(self, index_record):
        index_record.side_effect = PermanentMessageError(
            "Registro rejeitado"
        )
        self.producer.flush.return_value = 1

        with self.assertRaises(RuntimeError):
            process_message(
                self.message,
                self.session,
                self.producer,
                self.consumer,
                self.index_url,
                self.dlq_topic,
            )

        self.producer.produce.assert_called_once()
        self.consumer.commit.assert_not_called()

    def test_observed_consumer_lag_sums_partition_offsets(self):
        consumer = Mock()
        partition_a = Mock(offset=10)
        partition_b = Mock(offset=20)
        consumer.assignment.return_value = [partition_a, partition_b]
        consumer.position.return_value = [partition_a, partition_b]
        consumer.get_watermark_offsets.side_effect = [(0, 15), (0, 27)]
        self.assertEqual(observed_consumer_lag(consumer), 12)

    def test_document_id_is_deterministic(self):
        record = {
            "source_sha256": "abc123",
            "page_start": 1,
            "page_end": 1,
            "question_number": 2,
            "text": "Questão de teste",
        }

        self.assertEqual(document_id(record), document_id(record))
        self.assertEqual(len(document_id(record)), 64)


if __name__ == "__main__":
    unittest.main()
