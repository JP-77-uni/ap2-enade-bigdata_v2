import unittest
from unittest.mock import patch, Mock

import requests
from fastapi import HTTPException

from src.api import main


class ApiTests(unittest.TestCase):

    @patch.object(main.redis_client, "ping")
    @patch.object(main.es_session, "get")
    def test_health_success(self, get, ping):
        response = Mock()
        response.json.return_value = {"username": "api-reader"}
        get.return_value = response

        result = main.health()

        self.assertEqual(result["status"], "healthy")
        self.assertEqual(result["authenticated_as"], "api-reader")
        self.assertEqual(result["redis"], "connected")
        ping.assert_called_once()

    @patch.object(main.es_session, "get")
    def test_health_unavailable(self, get):
        get.side_effect = requests.ConnectionError()

        with self.assertRaises(HTTPException) as error:
            main.health()

        self.assertEqual(error.exception.status_code, 503)

    @patch.object(main.es_session, "post")
    def test_questions_filters_and_pagination(self, post):
        response = Mock()
        response.json.return_value = {
            "hits": {
                "total": {"value": 25},
                "hits": [
                    {"_id": "abc", "_source": {"text": "Questão"}}
                ],
            }
        }
        post.return_value = response

        result = main.list_questions(
            q="biodiversidade",
            year=2014,
            document_type="prova",
            modality="regular",
            question_type="objetiva",
            record_type="question",
            page=2,
            per_page=10,
            user={"role": "professor"},
        )

        payload = post.call_args.kwargs["json"]
        filters = payload["query"]["bool"]["filter"]

        self.assertEqual(payload["from"], 10)
        self.assertEqual(payload["size"], 10)
        self.assertEqual(len(filters), 5)
        self.assertNotIn("must_not", payload["query"]["bool"])
        self.assertEqual(result["total"], 25)
        self.assertEqual(result["pages"], 3)
        self.assertEqual(result["items"][0]["id"], "abc")

    @patch.object(main.es_session, "post")
    def test_student_is_restricted_to_exam_source_role(self, post):
        response = Mock()
        response.json.return_value = {
            "hits": {
                "total": {"value": 1},
                "hits": [
                    {"_id": "exam-1", "_source": {"text": "Questão"}}
                ],
            }
        }
        post.return_value = response

        main.list_questions(
            document_type="gabarito",
            page=1,
            per_page=20,
            user={"role": "aluno"},
        )

        payload = post.call_args.kwargs["json"]
        filters = payload["query"]["bool"]["filter"]

        self.assertIn(
            {"term": {"source_role": "exam"}},
            filters,
        )

        # document_type continua sendo somente um filtro de pesquisa.
        self.assertIn(
            {"term": {"document_type": "gabarito"}},
            filters,
        )

        # A autorização não depende mais de document_type.
        self.assertNotIn("must_not", payload["query"]["bool"])

    @patch.object(main.es_session, "post")
    def test_professor_is_not_restricted_to_exam_source_role(self, post):
        response = Mock()
        response.json.return_value = {
            "hits": {
                "total": {"value": 0},
                "hits": [],
            }
        }
        post.return_value = response

        main.list_questions(
            page=1,
            per_page=20,
            user={"role": "professor"},
        )

        payload = post.call_args.kwargs["json"]
        filters = payload["query"]["bool"]["filter"]

        self.assertNotIn(
            {"term": {"source_role": "exam"}},
            filters,
        )


    @patch.object(main.redis_client, "setex")
    @patch.object(main.redis_client, "incr")
    @patch.object(main.redis_client, "get", return_value=None)
    @patch.object(main.es_session, "post")
    def test_questions_area_course_competency_and_highlight(self, post, cache_get, cache_incr, cache_set):
        response = Mock()
        response.json.return_value = {
            "hits": {"total": {"value": 1}, "hits": [
                {"_id": "q1", "_source": {"text": "Ética profissional"},
                 "highlight": {"text": ["<mark>Ética</mark> profissional"]}}
            ]}
        }
        post.return_value = response
        result = main.list_questions(
            q="ética", area="Computação", course="Sistemas de Informação",
            competency="analisar", knowledge_object="ética", user={"role": "professor"}
        )
        payload = post.call_args.kwargs["json"]
        filters = payload["query"]["bool"]["filter"]
        self.assertIn({"term": {"area": "Computação"}}, filters)
        self.assertIn({"term": {"course": "Sistemas de Informação"}}, filters)
        self.assertIn({"term": {"competencies": "analisar"}}, filters)
        self.assertIn({"term": {"knowledge_objects": "ética"}}, filters)
        self.assertIn("highlight", payload)
        self.assertEqual(result["items"][0]["highlights"]["text"][0], "<mark>Ética</mark> profissional")
        cache_set.assert_called_once()

    @patch.object(main.redis_client, "get", side_effect=["0", '{"total": 1, "page": 1, "per_page": 10, "pages": 1, "items": [], "cache": {"hit": false}}'])
    @patch.object(main.redis_client, "incr")
    @patch.object(main.es_session, "post")
    def test_questions_uses_redis_cache(self, post, cache_incr, cache_get):
        result = main.list_questions(user={"role": "professor"})
        self.assertTrue(result["cache"]["hit"])
        post.assert_not_called()

    @patch.object(main, "_get_document", return_value={"id": "answer1", "source_role": "answer_key"})
    def test_student_cannot_add_answer_key_to_cart(self, get_document):
        with self.assertRaises(HTTPException) as error:
            main.add_cart_item(
                main.CartItemRequest(document_id="answer1"),
                session_id="session123", user={"role": "aluno"}
            )
        self.assertEqual(error.exception.status_code, 403)

    @patch.object(main.redis_client, "expire")
    @patch.object(main.redis_client, "rpush")
    @patch.object(main.redis_client, "lrange", return_value=[])
    @patch.object(main, "_get_document", return_value={"id": "exam1", "source_role": "exam"})
    def test_student_can_add_exam_to_session_cart(self, get_document, lrange, rpush, expire):
        result = main.add_cart_item(
            main.CartItemRequest(document_id="exam1"),
            session_id="session123", user={"role": "aluno"}
        )
        self.assertTrue(result["added"])
        rpush.assert_called_once_with("cart:session123", "exam1")
        expire.assert_called_once()

    @patch.object(main.redis_client, "get", side_effect=["7", "3"])
    def test_cache_metrics_calculate_hit_rate(self, cache_get):
        result = main.get_cache_metrics(user={"role": "professor"})
        self.assertEqual(result["hits"], 7)
        self.assertEqual(result["misses"], 3)
        self.assertEqual(result["hit_rate"], 0.7)

    def test_invalid_role_is_forbidden(self):
        with self.assertRaises(HTTPException) as error:
            main.list_questions(user={"role": "visitante"})

        self.assertEqual(error.exception.status_code, 403)

    @patch.object(main.es_session, "post")
    def test_questions_elasticsearch_error(self, post):
        post.side_effect = requests.ConnectionError()

        with self.assertRaises(HTTPException) as error:
            main.list_questions(
                page=1,
                per_page=20,
                user={"role": "professor"},
            )

        self.assertEqual(error.exception.status_code, 502)

    @patch.object(main.es_session, "post")
    def test_analytics_totals_and_filters(self, post):
        response = Mock()
        response.json.return_value = {
            "hits": {"total": {"value": 3}},
            "aggregations": {
                "by_year": {
                    "buckets": [{"key": 2014, "doc_count": 3}]
                },
                "by_modality": {
                    "buckets": [{"key": "regular", "doc_count": 3}]
                },
                "by_document_type": {"buckets": []},
                "by_question_type": {"buckets": []},
                "by_record_type": {
                    "buckets": [
                        {"key": "question", "doc_count": 2},
                        {"key": "page", "doc_count": 1},
                    ]
                },
            },
        }
        post.return_value = response

        result = main.get_analytics(
            year=2014,
            modality="regular",
            document_type="prova",
            user={"role": "professor"},
        )

        payload = post.call_args.kwargs["json"]

        self.assertEqual(len(payload["query"]["bool"]["filter"]), 3)
        self.assertEqual(result["total_records"], 3)
        self.assertEqual(result["total_questions"], 2)
        self.assertEqual(result["total_pages"], 1)
        self.assertEqual(result["by_year"][0]["label"], 2014)

    @patch.object(main.es_session, "post")
    def test_analytics_elasticsearch_error(self, post):
        post.side_effect = requests.ConnectionError()

        with self.assertRaises(HTTPException) as error:
            main.get_analytics(user={"role": "professor"})

        self.assertEqual(error.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
