import unittest
from unittest.mock import Mock, patch

import requests

from ai_filters import (
    OPENROUTER_MODEL,
    dollars_to_thousands,
    openrouter_error_message,
    suggest_filters,
    summarize_naics_groups,
    thousands_to_dollars,
    validate_naics_codes,
    validate_naics_codes_with_groups,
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

    def test_validate_naics_codes_expands_a_broad_sector_prefix(self):
        # The AI sometimes proposes a NAICS sector prefix (here "33", for
        # part of the Manufacturing sector 31-33) instead of a full 6-digit
        # code. A prefix should resolve to every matching database code
        # rather than being dropped as unrecognized.
        industry_codes = [336411, 336412, 541320, 561730]

        valid, invalid = validate_naics_codes(["33"], industry_codes)

        self.assertEqual(sorted(valid), [336411, 336412])
        self.assertEqual(invalid, [])

    def test_validate_naics_codes_expands_a_hyphenated_sector_range(self):
        # Regression test: the AI sometimes collapses a multi-prefix sector
        # into one hyphenated range string (e.g. "31-33" for Manufacturing)
        # instead of listing "31", "32", "33" separately. That range must
        # still resolve to every matching database code, not be dropped as
        # unrecognized (which previously forced a spurious clarification
        # question for a manufacturing-trend "Ask about the data" question).
        industry_codes = [336411, 311111, 327910, 541320, 561730]

        valid, invalid = validate_naics_codes(["31-33"], industry_codes)

        self.assertEqual(sorted(valid), [311111, 327910, 336411])
        self.assertEqual(invalid, [])

    def test_validate_naics_codes_rejects_an_oversized_or_reversed_range(self):
        # A range wider than any real NAICS sector, or a reversed range, is
        # not guessed at; it is reported as unrecognized like any other
        # unmatched code.
        industry_codes = [336411, 311111]

        valid, invalid = validate_naics_codes(["10-99", "40-20"], industry_codes)

        self.assertEqual(valid, [])
        self.assertEqual(sorted(invalid), ["10-99", "40-20"])

    def test_validate_naics_codes_still_rejects_unmatched_codes(self):
        industry_codes = [336411, 541320]

        valid, invalid = validate_naics_codes(["99", "999999"], industry_codes)

        self.assertEqual(valid, [])
        self.assertEqual(invalid, ["99", "999999"])

    def test_validate_naics_codes_keeps_exact_matches_and_dedupes(self):
        industry_codes = [336411, 541320]

        valid, invalid = validate_naics_codes(
            ["336411", 336411, "541320"], industry_codes
        )

        self.assertEqual(valid, [336411, 541320])
        self.assertEqual(invalid, [])

    @patch("ai_filters.requests.post")
    def test_suggest_filters_resolves_manufacturing_sector_prefixes(self, post):
        # Reproduces the "Manufacturing in California" suggestion: the AI
        # returns the three Manufacturing sector prefixes ("31", "32", "33")
        # instead of full codes, and all matching database industries should
        # be selected rather than leaving naics_codes empty (which the app
        # treats as "all industries").
        response = Mock()
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": (
                            '{"naics_codes":["31","32","33"],"state":"CA",'
                            '"min_loan_amount":750000,"max_loan_amount":1250000}'
                        )
                    }
                }
            ]
        }
        post.return_value = response
        industry_codes = [336411, 311111, 327910, 111998, 541320]

        result = suggest_filters(
            "A small manufacturing business in California seeking an SBA loan "
            "around $1 million.",
            "test-key",
            industry_codes,
            ["CA", "MA"],
        )

        self.assertEqual(sorted(result["naics_codes"]), [311111, 327910, 336411])
        self.assertEqual(result["invalid_naics_codes"], [])
        self.assertEqual(result["state"], "CA")
        self.assertEqual(len(result["naics_groups"]), 1)
        self.assertEqual(result["naics_groups"][0]["name"], "Manufacturing")
        self.assertEqual(result["naics_groups"][0]["range_text"], "31\u201333")
        self.assertEqual(
            sorted(result["naics_groups"][0]["codes"]), [311111, 327910, 336411]
        )

    def test_validate_naics_codes_with_groups_reports_a_compact_sector_group(self):
        # "31", "32", and "33" are all proposed prefixes within the official
        # Manufacturing sector (NAICS 31-33); they should merge into a single
        # compact group covering every matched code, for display as one
        # removable item instead of one row per industry.
        industry_codes = [336411, 311111, 327910, 541320, 561730]

        valid, invalid, groups = validate_naics_codes_with_groups(
            ["31", "32", "33"], industry_codes
        )

        self.assertEqual(sorted(valid), [311111, 327910, 336411])
        self.assertEqual(invalid, [])
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["name"], "Manufacturing")
        self.assertEqual(groups[0]["range_text"], "31\u201333")
        self.assertEqual(sorted(groups[0]["codes"]), [311111, 327910, 336411])

    def test_validate_naics_codes_with_groups_leaves_single_matches_ungrouped(self):
        # A prefix that only matches one database code should not be reported
        # as a group; a single matched industry is better shown like any
        # other specific selection.
        industry_codes = [336411, 541320]

        valid, invalid, groups = validate_naics_codes_with_groups(
            ["3364"], industry_codes
        )

        self.assertEqual(valid, [336411])
        self.assertEqual(invalid, [])
        self.assertEqual(groups, [])

    def test_summarize_naics_groups_combines_prefixes_from_one_proposal(self):
        groups = summarize_naics_groups(
            [
                {"prefix": "31", "codes": [311111]},
                {"prefix": "32", "codes": [327910]},
                {"prefix": "33", "codes": [336411, 336412]},
            ]
        )

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["name"], "Manufacturing")
        self.assertEqual(groups[0]["range_text"], "31\u201333")
        self.assertEqual(
            sorted(groups[0]["codes"]), [311111, 327910, 336411, 336412]
        )

    def test_summarize_naics_groups_keeps_an_unofficial_prefix_as_its_own_label(self):
        # A prefix with no official NAICS sector mapping (for example a
        # single-digit prefix spanning more than one sector) still forms a
        # group when it matches multiple codes, labeled with the raw prefix.
        groups = summarize_naics_groups(
            [{"prefix": "5", "codes": [541320, 561730]}]
        )

        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["name"], "5")
        self.assertEqual(groups[0]["range_text"], "5")
        self.assertEqual(sorted(groups[0]["codes"]), [541320, 561730])


if __name__ == "__main__":
    unittest.main()
