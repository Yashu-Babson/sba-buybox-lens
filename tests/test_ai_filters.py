import unittest
from unittest.mock import Mock, patch

import requests

from ai_filters import (
    OPENROUTER_MODEL,
    dollars_to_thousands,
    openrouter_error_message,
    suggest_filters,
    thousands_to_dollars,
    validate_request_headers,
)


class SuggestFiltersTests(unittest.TestCase):
    @patch("ai_filters.requests.post")
    def test_suggest_filters_validates_codes_and_state(self, post):
        response = Mock()
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": (
                            '{"naics_codes":["238220","999999"],"state":"ma",'
                            '"min_loan_amount":2000000,"max_loan_amount":3000000}'
                        )
                    }
                }
            ]
        }
        post.return_value = response

        result = suggest_filters(
            "HVAC in Massachusetts around $3M",
            "test-key",
            ["238220"],
            ["MA", "CA"],
        )

        self.assertEqual(result["naics_codes"], ["238220"])
        self.assertEqual(result["invalid_naics_codes"], ["999999"])
        self.assertEqual(result["state"], "MA")
        self.assertEqual(result["min_loan_amount"], 2000000)
        self.assertEqual(result["max_loan_amount"], 3000000)
        self.assertEqual(post.call_args.kwargs["json"]["model"], OPENROUTER_MODEL)
        response.raise_for_status.assert_called_once()

    @patch("ai_filters.requests.post")
    def test_suggest_filters_accepts_inclusive_one_sided_upper_bound(self, post):
        response = Mock()
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": (
                            '{"naics_codes":["561730"],"state":"MA",'
                            '"min_loan_amount":null,"max_loan_amount":1000000}'
                        )
                    }
                }
            ]
        }
        post.return_value = response

        result = suggest_filters(
            "Landscaping services business in Massachusetts seeking an SBA loan "
            "no higher than $1M",
            "test-key",
            ["561730"],
            ["MA", "CA"],
        )

        self.assertEqual(result["naics_codes"], ["561730"])
        self.assertEqual(result["state"], "MA")
        self.assertIsNone(result["min_loan_amount"])
        self.assertEqual(result["max_loan_amount"], 1_000_000)
        system_prompt = post.call_args.kwargs["json"]["messages"][0]["content"]
        self.assertIn("no higher than", system_prompt)
        self.assertIn("inclusive upper bound", system_prompt)
        self.assertIn("null for min_loan_amount", system_prompt)

    @patch("ai_filters.requests.post")
    def test_suggest_filters_rejects_invalid_amount_range(self, post):
        response = Mock()
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": (
                            '{"naics_codes":[],"state":null,'
                            '"min_loan_amount":3000000,"max_loan_amount":2000000}'
                        )
                    }
                }
            ]
        }
        post.return_value = response

        with self.assertRaisesRegex(ValueError, "invalid loan amount range"):
            suggest_filters("target business", "test-key", [], ["MA"])

    @patch("ai_filters.requests.post")
    def test_suggest_filters_surfaces_request_failures(self, post):
        post.side_effect = requests.Timeout("timed out")

        with self.assertRaises(requests.Timeout):
            suggest_filters("target business", "test-key", [], ["MA"])

    @patch("ai_filters.requests.post")
    def test_invalid_authorization_header_is_named_without_value(self, post):
        invalid_key = "placeholder\nvalue"

        with self.assertRaises(ValueError) as context:
            suggest_filters("target business", invalid_key, [], ["MA"])

        message = str(context.exception)
        self.assertIn("Authorization", message)
        self.assertNotIn(invalid_key, message)
        self.assertNotIn("placeholder", message)
        post.assert_not_called()

    def test_all_request_headers_are_validated(self):
        header_names = ["Authorization", "Content-Type", "HTTP-Referer", "X-Title"]
        for header_name in header_names:
            with self.subTest(header_name=header_name):
                with self.assertRaises(ValueError) as context:
                    validate_request_headers({header_name: "bad\nvalue"})
                self.assertIn(header_name, str(context.exception))
                self.assertNotIn("bad", str(context.exception))

    def test_non_ascii_header_is_rejected_safely(self):
        with self.assertRaisesRegex(ValueError, "Authorization"):
            validate_request_headers({"Authorization": "Bearer placeholder\u2603"})

    def test_http_404_explains_model_guardrail(self):
        response = Mock(status_code=404)
        error = requests.HTTPError(response=response)

        message = openrouter_error_message(error)

        self.assertIn("HTTP 404", message)
        self.assertIn("workspace guardrails", message)
        self.assertIn("allowed models and providers", message)

    def test_request_failure_without_response_is_clear(self):
        message = openrouter_error_message(requests.Timeout("timed out"))

        self.assertIn("No HTTP response", message)
        self.assertIn("Timeout", message)

    def test_amount_conversions_round_trip_dollars(self):
        self.assertEqual(dollars_to_thousands(2500000), 2500)
        self.assertEqual(thousands_to_dollars(2500), 2500000)
        self.assertIsNone(dollars_to_thousands(None))
        self.assertIsNone(thousands_to_dollars(None))


if __name__ == "__main__":
    unittest.main()
