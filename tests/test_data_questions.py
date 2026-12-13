import unittest
from datetime import date
from unittest.mock import Mock, patch

import duckdb

from data_questions import (
    ACTIVITY_NOT_ODDS_NOTE,
    ask_data_question,
    build_explanation,
    describe_filters,
    describe_warnings,
    fetch_year_trend,
    format_dollars,
    run_question,
    validate_question_request,
)


class AskDataQuestionTests(unittest.TestCase):
    @patch("data_questions.requests.post")
    def test_ask_data_question_parses_json_content(self, post):
        response = Mock()
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": '{"question_type": "summary", "industries": []}'
                    }
                }
            ]
        }
        post.return_value = response

        suggestion = ask_data_question("How many loans are there?", "test-key", None, None)

        self.assertEqual(suggestion["question_type"], "summary")
        response.raise_for_status.assert_called_once()

    @patch("data_questions.requests.post")
    def test_ask_data_question_includes_previous_context_for_follow_ups(self, post):
        response = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": '{"question_type": "ranking"}'}}]
        }
        post.return_value = response
        previous_request = {"industries": [561730], "states": ["MA"]}

        ask_data_question(
            "What about California?", "test-key", "Landscaping in MA?", previous_request
        )

        sent_messages = post.call_args.kwargs["json"]["messages"]
        user_message = sent_messages[-1]["content"]
        self.assertIn("Previous question: Landscaping in MA?", user_message)
        self.assertIn("561730", user_message)

    @patch("data_questions.requests.post")
    def test_ask_data_question_prompt_requires_naics_codes_not_bare_names(self, post):
        # Regression test: the prompt must tell the model to resolve industry
        # names/aliases to NAICS codes itself, matching the reliable pattern
        # already used by ai_filters.suggest_filters, instead of permitting it
        # to return a bare name our validator cannot match.
        response = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": '{"question_type": "summary"}'}}]
        }
        post.return_value = response

        ask_data_question("How many landscaping loans are there?", "test-key", None, None)

        system_prompt = post.call_args.kwargs["json"]["messages"][0]["content"]
        self.assertIn("resolve any industry name or alias", system_prompt)
        self.assertNotIn("industry names the question names", system_prompt)

    @patch("data_questions.requests.post")
    def test_ask_data_question_rejects_non_json_object(self, post):
        response = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": "[1, 2, 3]"}}]
        }
        post.return_value = response

        with self.assertRaises(ValueError):
            ask_data_question("How many loans?", "test-key", None, None)

    @patch("data_questions.requests.post")
    def test_ask_data_question_prompt_requires_is_follow_up(self, post):
        # Regression test: the model must explicitly decide is_follow_up so
        # a new standalone question (e.g. "nationwide") cannot silently
        # inherit an earlier, unrelated question's filters.
        response = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": '{"question_type": "summary"}'}}]
        }
        post.return_value = response

        ask_data_question("How many loans are there?", "test-key", None, None)

        system_prompt = post.call_args.kwargs["json"]["messages"][0]["content"]
        self.assertIn("is_follow_up", system_prompt)
        self.assertIn("nationwide", system_prompt)

    @patch("data_questions.requests.post")
    def test_ask_data_question_includes_pending_clarification_context(self, post):
        # Regression test: while a clarification is outstanding, a short
        # reply (e.g. "Loan count") must be combined with the original
        # question it belongs to, not interpreted as its own new question.
        response = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": '{"question_type": "trend"}'}}]
        }
        post.return_value = response
        pending_clarification = {
            "question": "How has manufacturing lending in California changed by year?",
            "clarification_question": "Would you like this by loan count or total approved dollars?",
        }

        ask_data_question(
            "Loan count", "test-key", None, None, pending_clarification
        )

        user_message = post.call_args.kwargs["json"]["messages"][-1]["content"]
        self.assertIn("How has manufacturing lending in California changed by year?", user_message)
        self.assertIn("Would you like this by loan count", user_message)
        self.assertIn("New question: Loan count", user_message)


class ValidateQuestionRequestTests(unittest.TestCase):
    def setUp(self):
        self.industry_codes = [561730, 238220, 336111]
        self.states = ["MA", "CA", "NY"]
        self.scope = {
            "industries": [],
            "industry_groups": [],
            "states": [],
            "min_amount": 1000,
            "max_amount": 5_000_000,
            "dataset_min_amount": 1000,
            "dataset_max_amount": 5_000_000,
        }

    def test_unsupported_question_type_is_flagged(self):
        result = validate_question_request(
            {"question_type": "eligibility", "unsupported_reason": "Not in this database."},
            self.industry_codes,
            self.states,
            self.scope,
            None,
        )
        self.assertTrue(result["is_unsupported"])
        self.assertEqual(result["unsupported_reason"], "Not in this database.")

    def test_unknown_question_type_falls_back_to_unsupported(self):
        result = validate_question_request(
            {"question_type": "weather"}, self.industry_codes, self.states, self.scope, None
        )
        self.assertTrue(result["is_unsupported"])

    def test_ai_clarification_question_is_passed_through(self):
        result = validate_question_request(
            {"question_type": "summary", "clarification_question": "Which state?"},
            self.industry_codes,
            self.states,
            self.scope,
            None,
        )
        self.assertTrue(result["needs_clarification"])
        self.assertEqual(result["clarification_question"], "Which state?")

    def test_ranking_without_rank_by_asks_for_clarification(self):
        result = validate_question_request(
            {"question_type": "ranking"}, self.industry_codes, self.states, self.scope, None
        )
        self.assertTrue(result["needs_clarification"])

    def test_comparison_with_fewer_than_two_industries_asks_for_clarification(self):
        result = validate_question_request(
            {
                "question_type": "comparison",
                "industries_mentioned": True,
                "industries": ["561730"],
            },
            self.industry_codes,
            self.states,
            self.scope,
            None,
        )
        self.assertTrue(result["needs_clarification"])

    def test_comparison_with_more_than_five_industries_is_truncated(self):
        result = validate_question_request(
            {
                "question_type": "comparison",
                "industries_mentioned": True,
                "industries": ["561730", "238220", "336111", "111000", "222000", "333000"],
            },
            [561730, 238220, 336111, 111000, 222000, 333000],
            self.states,
            self.scope,
            None,
        )
        self.assertEqual(len(result["industries"]), 5)

    def test_unmentioned_industries_fall_back_to_scope(self):
        scope = dict(self.scope, industries=[561730], industry_groups=[])
        result = validate_question_request(
            {"question_type": "summary", "industries_mentioned": False},
            self.industry_codes,
            self.states,
            scope,
            None,
        )
        self.assertEqual(result["industries"], [561730])

    def test_unmentioned_industries_reuse_previous_request_for_follow_ups(self):
        previous_request = {
            "industries": [238220],
            "industry_groups": [{"name": "X", "range_text": "1", "codes": [238220]}],
            "states": ["MA"],
            "min_amount": 1000,
            "max_amount": 5_000_000,
        }
        result = validate_question_request(
            {
                "question_type": "summary",
                "is_follow_up": True,
                "states_mentioned": True,
                "states": ["CA"],
            },
            self.industry_codes,
            self.states,
            self.scope,
            previous_request,
        )
        self.assertEqual(result["industries"], [238220])
        self.assertEqual(result["industry_groups"], previous_request["industry_groups"])
        # The mentioned field (states) is overridden; the unmentioned one (industries) carries over.
        self.assertEqual(result["states"], ["CA"])

    def test_standalone_question_does_not_reuse_previous_request(self):
        # Regression test: a new, standalone question (is_follow_up false)
        # must fall back to `scope`, never to an earlier unrelated question's
        # industries/states/amount, even if it omits an is_follow_up key
        # entirely (treated as false) or explicitly sets it to false.
        previous_request = {
            "industries": [238220],
            "industry_groups": [],
            "states": ["MA"],
            "min_amount": 1000,
            "max_amount": 5_000_000,
        }
        scope = dict(self.scope, industries=[], states=[])
        result = validate_question_request(
            {"question_type": "ranking", "rank_by": "industry", "is_follow_up": False},
            self.industry_codes,
            self.states,
            scope,
            previous_request,
        )
        self.assertEqual(result["industries"], [])
        self.assertEqual(result["states"], [])
        self.assertEqual(result["min_amount"], scope["min_amount"])
        self.assertEqual(result["max_amount"], scope["max_amount"])

    def test_nationwide_ranking_clears_previous_state_filter(self):
        # Regression test for the reported bug: a standalone "nationwide"
        # ranking question must clear a previous question's state filter
        # instead of silently keeping it.
        previous_request = {
            "industries": [561730, 238220],
            "industry_groups": [],
            "states": ["MA"],
            "min_amount": 1000,
            "max_amount": 5_000_000,
        }
        scope = dict(self.scope, industries=[], states=[])
        result = validate_question_request(
            {
                "question_type": "ranking",
                "rank_by": "industry",
                "is_follow_up": False,
                "states_mentioned": False,
                "industries_mentioned": False,
            },
            self.industry_codes,
            self.states,
            scope,
            previous_request,
        )
        self.assertEqual(result["states"], [])
        self.assertEqual(result["industries"], [])

    def test_mentioned_industries_are_validated_against_the_database(self):
        result = validate_question_request(
            {
                "question_type": "summary",
                "industries_mentioned": True,
                "industries": ["561730", "999999"],
            },
            self.industry_codes,
            self.states,
            self.scope,
            None,
        )
        self.assertEqual(result["industries"], [561730])
        self.assertEqual(result["invalid_industries"], ["999999"])

    def test_unresolved_industry_name_asks_for_clarification_instead_of_all_industries(self):
        # Regression test: the AI prompt now asks for NAICS codes only, but if
        # it ever still returns a bare name ("landscaping") that cannot be
        # matched, the question must not silently become "all industries."
        result = validate_question_request(
            {
                "question_type": "ranking",
                "rank_by": "lender",
                "industries_mentioned": True,
                "industries": ["landscaping"],
            },
            self.industry_codes,
            self.states,
            self.scope,
            None,
        )
        self.assertTrue(result["needs_clarification"])
        self.assertIn("landscaping", result["clarification_question"])
        # The failure response must not describe an "industries" scope at all,
        # so the app cannot mistake it for a successful all-industries answer.
        self.assertNotIn("industries", result)

    def test_unresolved_industry_name_does_not_overwrite_valid_previous_request(self):
        # The caller only promotes an answered turn's request to follow-up
        # context; a clarification response carries no "industries" field for
        # it to copy, so a prior successful landscaping request stays intact.
        previous_request = {
            "industries": [561730],
            "industry_groups": [],
            "states": ["MA"],
            "min_amount": 1000,
            "max_amount": 5_000_000,
        }
        result = validate_question_request(
            {
                "question_type": "ranking",
                "rank_by": "lender",
                "industries_mentioned": True,
                "industries": ["landscaping"],
            },
            self.industry_codes,
            self.states,
            self.scope,
            previous_request,
        )
        self.assertTrue(result["needs_clarification"])
        self.assertNotIn("industries", result)
        # The previous request dict itself is untouched by this failed turn.
        self.assertEqual(previous_request["industries"], [561730])

    def test_landscaping_code_resolves_and_follow_up_state_change_preserves_it(self):
        # End-to-end regression for the reported bug: a correctly resolved
        # landscaping question followed by a state-only follow-up must keep
        # the same industry and ranking type, changing only the state.
        first = validate_question_request(
            {
                "question_type": "ranking",
                "rank_by": "lender",
                "industries_mentioned": True,
                "industries": ["561730"],
                "states_mentioned": True,
                "states": ["MA"],
            },
            self.industry_codes,
            self.states,
            self.scope,
            None,
        )
        self.assertFalse(first["needs_clarification"])
        self.assertEqual(first["industries"], [561730])
        self.assertEqual(first["states"], ["MA"])

        follow_up = validate_question_request(
            {
                "question_type": "ranking",
                "rank_by": "lender",
                "is_follow_up": True,
                "states_mentioned": True,
                "states": ["CA"],
            },
            self.industry_codes,
            self.states,
            self.scope,
            first,
        )
        self.assertFalse(follow_up["needs_clarification"])
        self.assertEqual(follow_up["industries"], [561730])
        self.assertEqual(follow_up["rank_by"], "lender")
        self.assertEqual(follow_up["states"], ["CA"])

        explicit_california = validate_question_request(
            {
                "question_type": "ranking",
                "rank_by": "lender",
                "industries_mentioned": True,
                "industries": ["561730"],
                "states_mentioned": True,
                "states": ["CA"],
            },
            self.industry_codes,
            self.states,
            self.scope,
            None,
        )
        # The follow-up must match an explicit, differently-worded question
        # about the same industry, state, and ranking under identical filters.
        self.assertEqual(follow_up["industries"], explicit_california["industries"])
        self.assertEqual(follow_up["states"], explicit_california["states"])
        self.assertEqual(follow_up["rank_by"], explicit_california["rank_by"])
        self.assertEqual(follow_up["min_amount"], explicit_california["min_amount"])
        self.assertEqual(follow_up["max_amount"], explicit_california["max_amount"])

    def test_broad_prefix_expands_to_a_compact_group(self):
        result = validate_question_request(
            {
                "question_type": "summary",
                "industries_mentioned": True,
                "industries": ["3361"],
            },
            self.industry_codes,
            self.states,
            self.scope,
            None,
        )
        self.assertEqual(sorted(result["industries"]), [336111])
        self.assertEqual(len(result["industry_groups"]), 0)  # a single matched code is not a group

    def test_invalid_state_is_reported_and_dropped(self):
        result = validate_question_request(
            {
                "question_type": "summary",
                "states_mentioned": True,
                "states": ["MA", "ZZ"],
            },
            self.industry_codes,
            self.states,
            self.scope,
            None,
        )
        self.assertEqual(result["states"], ["MA"])
        self.assertEqual(result["invalid_states"], ["ZZ"])

    def test_one_sided_upper_amount_fills_lower_bound_from_dataset(self):
        result = validate_question_request(
            {"question_type": "summary", "amount_mentioned": True, "max_loan_amount": 500_000},
            self.industry_codes,
            self.states,
            self.scope,
            None,
        )
        self.assertEqual(result["min_amount"], self.scope["dataset_min_amount"])
        self.assertEqual(result["max_amount"], 500_000)

    def test_unmentioned_amount_reuses_previous_request_for_follow_ups(self):
        previous_request = {
            "industries": [],
            "industry_groups": [],
            "states": [],
            "min_amount": 200_000,
            "max_amount": 800_000,
        }
        result = validate_question_request(
            {"question_type": "summary", "is_follow_up": True},
            self.industry_codes,
            self.states,
            self.scope,
            previous_request,
        )
        self.assertEqual(result["min_amount"], 200_000)
        self.assertEqual(result["max_amount"], 800_000)

    def test_limit_above_default_rounds_up_to_the_supported_max(self):
        result = validate_question_request(
            {"question_type": "ranking", "rank_by": "lender", "limit": 15},
            self.industry_codes,
            self.states,
            self.scope,
            None,
        )
        self.assertEqual(result["limit"], 20)

    def test_metric_outside_chart_metrics_falls_back_to_loan_count(self):
        result = validate_question_request(
            {"question_type": "summary", "metric": "Something else"},
            self.industry_codes,
            self.states,
            self.scope,
            None,
        )
        self.assertEqual(result["metric"], "Loan count")


class RunQuestionAndTrendTests(unittest.TestCase):
    def setUp(self):
        self.con = duckdb.connect(":memory:")
        self.con.execute(
            """
            CREATE TABLE loans (
                NaicsCode BIGINT,
                BorrState VARCHAR,
                BankName VARCHAR,
                GrossApproval DOUBLE,
                ApprovalDate DATE,
                ApprovalFY BIGINT,
                LoanStatus VARCHAR
            )
            """
        )
        self.con.execute(
            "CREATE TABLE industries (NaicsCode BIGINT, NaicsDescription VARCHAR)"
        )
        self.con.executemany(
            "INSERT INTO industries VALUES (?, ?)",
            [(561730, "Landscaping Services"), (238220, "Plumbing and HVAC")],
        )
        self.con.executemany(
            "INSERT INTO loans VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (561730, "MA", "Bank A", 100000, date(2023, 11, 1), 2024, "P I F"),
                (561730, "MA", "Bank A", 200000, date(2024, 3, 1), 2024, "P I F"),
                (561730, "MA", "Bank B", 300000, date(2025, 1, 1), 2025, "COMMIT"),
            ],
        )
        self.dataset_min_date = date(2023, 10, 1)
        self.dataset_max_date = date(2025, 9, 30)

    def tearDown(self):
        self.con.close()

    def test_fetch_year_trend_groups_by_fiscal_year(self):
        rows = fetch_year_trend(
            self.con, [561730], [], 0, 5_000_000, "fiscal",
            self.dataset_min_date, self.dataset_max_date,
        )
        by_year = {row["Year"]: row for row in rows}
        self.assertEqual(by_year[2024]["Loan count"], 2)
        self.assertEqual(by_year[2025]["Loan count"], 1)

    def test_fetch_year_trend_groups_by_calendar_year(self):
        rows = fetch_year_trend(
            self.con, [561730], [], 0, 5_000_000, "calendar",
            self.dataset_min_date, self.dataset_max_date,
        )
        by_year = {row["Year"]: row for row in rows}
        self.assertEqual(by_year[2023]["Loan count"], 1)
        self.assertEqual(by_year[2024]["Loan count"], 1)
        self.assertEqual(by_year[2025]["Loan count"], 1)

    def test_partial_period_flag_marks_years_outside_dataset_bounds(self):
        rows = fetch_year_trend(
            self.con, [561730], [], 0, 5_000_000, "fiscal",
            self.dataset_min_date, self.dataset_max_date,
        )
        by_year = {row["Year"]: row for row in rows}
        # Fiscal year 2024 runs Oct 2023-Sep 2024, fully inside the dataset bounds.
        self.assertFalse(by_year[2024]["Partial period"])
        # Fiscal year 2025 runs Oct 2024-Sep 2025; the dataset max date is exactly
        # Sep 30, 2025, so this period is also fully covered.
        self.assertFalse(by_year[2025]["Partial period"])

    def test_fetch_year_trend_rejects_unsupported_year_type(self):
        with self.assertRaises(ValueError):
            fetch_year_trend(
                self.con, [], [], 0, 5_000_000, "lunar",
                self.dataset_min_date, self.dataset_max_date,
            )

    def test_run_question_summary_matches_direct_sql(self):
        request = {
            "question_type": "summary",
            "industries": [561730],
            "states": [],
            "min_amount": 0,
            "max_amount": 5_000_000,
        }
        results = run_question(self.con, request, self.dataset_min_date, self.dataset_max_date)
        self.assertEqual(results["summary"]["loan_count"], 3)
        self.assertEqual(results["summary"]["total_approved"], 600000)

    def test_run_question_ranking_dispatches_by_rank_by(self):
        request = {
            "question_type": "ranking",
            "industries": [561730],
            "states": [],
            "min_amount": 0,
            "max_amount": 5_000_000,
            "rank_by": "lender",
            "ranking_metric": "Loan count",
            "limit": 10,
        }
        results = run_question(self.con, request, self.dataset_min_date, self.dataset_max_date)
        lenders = results["rankings"]["Lender"].to_list()
        self.assertIn("Bank A", lenders)
        self.assertIn("Bank B", lenders)

    def test_run_question_comparison_dispatches_to_compare_industries(self):
        request = {
            "question_type": "comparison",
            "industries": [561730, 238220],
            "states": [],
            "min_amount": 0,
            "max_amount": 5_000_000,
        }
        results = run_question(self.con, request, self.dataset_min_date, self.dataset_max_date)
        codes = {row["naics_code"] for row in results["comparison"]["results"]}
        self.assertEqual(codes, {561730, 238220})

    def test_run_question_trend_dispatches_to_fetch_year_trend(self):
        request = {
            "question_type": "trend",
            "industries": [561730],
            "states": [],
            "min_amount": 0,
            "max_amount": 5_000_000,
            "year_type": "calendar",
        }
        results = run_question(self.con, request, self.dataset_min_date, self.dataset_max_date)
        self.assertEqual(len(results["trend"]), 3)

    def test_run_question_rejects_unsupported_question_type(self):
        request = {
            "question_type": "unsupported",
            "industries": [],
            "states": [],
            "min_amount": 0,
            "max_amount": 5_000_000,
        }
        with self.assertRaises(ValueError):
            run_question(self.con, request, self.dataset_min_date, self.dataset_max_date)


class FormatDollarsTests(unittest.TestCase):
    def test_dollar_sign_is_escaped_for_markdown_rendering(self):
        # Regression test: an unescaped "$" lets marimo's markdown renderer
        # pair two dollar signs on the same line (e.g. the filters summary
        # "$200,000 to $2,000,000") as a KaTeX inline-math span instead of
        # showing literal dollar signs.
        text = format_dollars(200_000)
        self.assertEqual(text, "\\$200,000")
        self.assertIn("$200,000", text)

    def test_unknown_amount_is_not_escaped(self):
        self.assertEqual(format_dollars(None), "unknown")


class DescribeFiltersAndWarningsTests(unittest.TestCase):
    def test_empty_industries_show_as_all(self):
        request = {
            "industries": [],
            "industry_groups": [],
            "states": [],
            "min_amount": 1000,
            "max_amount": 5_000_000,
        }
        summary, hidden = describe_filters(request, {})
        self.assertIn("Industries: all", summary)
        self.assertIn("Borrower states: all", summary)
        self.assertEqual(hidden, [])

    def test_broad_group_collapses_to_one_label_with_hidden_details(self):
        manufacturing_codes = [336111, 336112, 336411]
        group = {
            "name": "Manufacturing",
            "range_text": "31\u201333",
            "codes": manufacturing_codes,
        }
        labels = {code: f"Industry {code}" for code in manufacturing_codes}
        request = {
            "industries": manufacturing_codes,
            "industry_groups": [group],
            "states": ["CA"],
            "min_amount": 750_000,
            "max_amount": 1_250_000,
        }
        summary, hidden = describe_filters(request, labels)
        self.assertIn("Manufacturing (NAICS 31\u201333) \u2014 3 included industries", summary)
        self.assertNotIn("Industry 336111", summary)
        self.assertEqual(len(hidden), 3)

    def test_specific_industry_is_listed_by_name(self):
        request = {
            "industries": [561730],
            "industry_groups": [],
            "states": ["MA"],
            "min_amount": 1000,
            "max_amount": 5_000_000,
        }
        summary, hidden = describe_filters(request, {561730: "Landscaping Services"})
        self.assertIn("Landscaping Services", summary)
        self.assertEqual(hidden, [])

    def test_describe_warnings_lists_invalid_values(self):
        warnings = describe_warnings(
            {"invalid_industries": ["999999"], "invalid_states": ["ZZ"]}
        )
        self.assertEqual(len(warnings), 2)
        self.assertTrue(any("999999" in warning for warning in warnings))
        self.assertTrue(any("ZZ" in warning for warning in warnings))

    def test_describe_warnings_empty_when_nothing_was_dropped(self):
        warnings = describe_warnings({"invalid_industries": [], "invalid_states": []})
        self.assertEqual(warnings, [])


class BuildExplanationTests(unittest.TestCase):
    def test_summary_with_no_matches(self):
        request = {"question_type": "summary"}
        results = {
            "summary": {
                "loan_count": 0,
                "total_approved": 0,
                "median_approved": None,
                "lender_count": 0,
            }
        }
        self.assertEqual(
            build_explanation(request, results, {}), "No recorded loans matched this question."
        )

    def test_summary_with_matches(self):
        request = {"question_type": "summary"}
        results = {
            "summary": {
                "loan_count": 10,
                "total_approved": 1_000_000,
                "median_approved": 100_000,
                "lender_count": 4,
            }
        }
        text = build_explanation(request, results, {})
        self.assertIn("10", text)
        self.assertIn("$1,000,000", text)
        self.assertIn("$100,000", text)
        self.assertIn("4", text)

    def test_ranking_lists_top_three(self):
        import polars as pl

        request = {"question_type": "ranking", "rank_by": "lender", "ranking_metric": "Loan count"}
        rankings = pl.DataFrame(
            {"Lender": ["Bank A", "Bank B", "Bank C"], "Loan count": [74, 53, 32]}
        )
        text = build_explanation(request, {"rankings": rankings}, {})
        self.assertIn("1. Bank A (74)", text)
        self.assertIn("2. Bank B (53)", text)
        self.assertIn("3. Bank C (32)", text)

    def test_ranking_disambiguates_industries_sharing_a_display_name(self):
        # Regression test: a pre- and post-2022 NAICS reclassification can
        # leave two different NAICS codes with the identical industry name
        # (e.g. "Gasoline Stations with Convenience Stores" for both 447110
        # and 457110). The narrative must name each one's own code so two
        # distinct rows are never shown as if they were the same industry.
        import polars as pl

        request = {"question_type": "ranking", "rank_by": "industry", "ranking_metric": "Total approved dollars"}
        rankings = pl.DataFrame(
            {
                "NAICS code": [457110, 447110],
                "Industry": [
                    "Gasoline Stations with Convenience Stores",
                    "Gasoline Stations with Convenience Stores",
                ],
                "Total approved dollars": [1_090_622_700, 600_623_800],
            }
        )
        text = build_explanation(request, {"rankings": rankings}, {})
        self.assertIn("1. Gasoline Stations with Convenience Stores (457110) (\\$1,090,622,700)", text)
        self.assertIn("2. Gasoline Stations with Convenience Stores (447110) (\\$600,623,800)", text)

    def test_comparison_lists_each_industry(self):
        request = {"question_type": "comparison", "metric": "Loan count"}
        results = {
            "comparison": {
                "results": [
                    {"industry": "Landscaping Services", "loan_count": 50},
                    {"industry": "Plumbing and HVAC", "loan_count": 0},
                ]
            }
        }
        text = build_explanation(request, results, {})
        self.assertIn("Landscaping Services: 50", text)
        self.assertIn("Plumbing and HVAC: 0", text)

    def test_trend_flags_partial_periods(self):
        request = {"question_type": "trend", "metric": "Loan count", "year_type": "calendar"}
        results = {
            "trend": [
                {"Year": 2023, "Loan count": 5, "Partial period": True},
                {"Year": 2024, "Loan count": 20, "Partial period": False},
            ]
        }
        text = build_explanation(request, results, {})
        self.assertIn("went from 5 in 2023 to 20 in 2024", text)
        self.assertIn("Years marked partial", text)

    def test_trend_names_a_mid_series_peak_hidden_by_first_and_last_years(self):
        # Regression test for the reported chart/narrative mismatch: the
        # chart plots every year, so a rise-then-fall shape (e.g. a 2025
        # peak followed by a 2026 drop) is visible there, but the sentence
        # used to describe only the first and last years, implying a simple,
        # modest increase that did not match what the chart showed.
        request = {"question_type": "trend", "metric": "Loan count", "year_type": "fiscal"}
        results = {
            "trend": [
                {"Year": 2020, "Loan count": 319, "Partial period": False},
                {"Year": 2021, "Loan count": 389, "Partial period": False},
                {"Year": 2022, "Loan count": 296, "Partial period": False},
                {"Year": 2023, "Loan count": 365, "Partial period": False},
                {"Year": 2024, "Loan count": 472, "Partial period": False},
                {"Year": 2025, "Loan count": 569, "Partial period": False},
                {"Year": 2026, "Loan count": 409, "Partial period": False},
            ]
        }
        text = build_explanation(request, results, {})
        self.assertIn("went from 319 in 2020 to 409 in 2026", text)
        self.assertIn("peaked at 569 in 2025", text)
        self.assertIn("lowest at 296 in 2022", text)

    def test_trend_omits_extreme_note_when_endpoints_already_are_the_extremes(self):
        # A plain monotonic trend (endpoints are themselves the min and max)
        # should not gain a redundant "peaked"/"lowest" sentence.
        request = {"question_type": "trend", "metric": "Loan count", "year_type": "fiscal"}
        results = {
            "trend": [
                {"Year": 2023, "Loan count": 10, "Partial period": False},
                {"Year": 2024, "Loan count": 20, "Partial period": False},
                {"Year": 2025, "Loan count": 30, "Partial period": False},
            ]
        }
        text = build_explanation(request, results, {})
        self.assertIn("went from 10 in 2023 to 30 in 2025", text)
        self.assertNotIn("peaked", text)
        self.assertNotIn("lowest", text)

    def test_activity_not_odds_note_is_a_stable_constant(self):
        self.assertIn("not approval odds", ACTIVITY_NOT_ODDS_NOTE)


if __name__ == "__main__":
    unittest.main()
