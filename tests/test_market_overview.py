import unittest
from datetime import date
from unittest.mock import patch

import duckdb

from app import app
from market_overview import (
    fetch_industry_rankings,
    fetch_lender_rankings,
    fetch_loan_size_distribution,
    fetch_state_rankings,
    fetch_summary,
    run_market_overview,
    validate_filters,
)


def find_elements(container, component_name):
    found = []
    if getattr(container, "_name", None) == component_name:
        found.append(container)
    if hasattr(container, "_live_children"):
        for child in container._live_children:
            found.extend(find_elements(child, component_name))
    return found


def find_button(container, label):
    for button in find_elements(container, "marimo-button"):
        if label in button.text:
            return button
    raise AssertionError(f"Button not found: {label}")


class MarketOverviewTests(unittest.TestCase):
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
                LoanStatus VARCHAR
            )
            """
        )
        self.con.execute(
            """
            CREATE TABLE industries (
                NaicsCode BIGINT,
                NaicsDescription VARCHAR
            )
            """
        )
        self.con.executemany(
            "INSERT INTO industries VALUES (?, ?)",
            [(1001, "Industry A"), (1002, "Industry B")],
        )
        self.con.executemany(
            "INSERT INTO loans VALUES (?, ?, ?, ?, ?, ?)",
            [
                (1001, "CA", "Bank A", 100000, date(2024, 1, 1), "P I F"),
                (1001, "NY", "Bank A", 3200000, date(2024, 2, 1), "CHGOFF"),
                (1002, "CA", "Bank B", 200000, date(2024, 3, 1), "EXEMPT"),
                (1002, "CA", "Bank B", 400000, date(2024, 4, 1), "CANCLD"),
                (1002, "NY", "Bank C", 800000, date(2024, 5, 1), "COMMIT"),
                (1002, "MA", "Bank B", 1600000, date(2024, 6, 1), "P I F"),
            ],
        )
        self.filters = {
            "start_date": date(2024, 1, 1),
            "end_date": date(2024, 12, 31),
            "industries": [],
            "states": [],
            "minimum": 0,
            "maximum": 5000000,
        }

    def tearDown(self):
        self.con.close()

    def test_summary_matches_direct_sql_and_all_statuses_are_included(self):
        actual = fetch_summary(self.con, self.filters)
        expected = self.con.execute(
            """
            SELECT COUNT(*), SUM(GrossApproval), MEDIAN(GrossApproval),
                   COUNT(DISTINCT BankName)
            FROM loans
            WHERE ApprovalDate BETWEEN ? AND ?
              AND GrossApproval BETWEEN ? AND ?
            """,
            [
                self.filters["start_date"],
                self.filters["end_date"],
                self.filters["minimum"],
                self.filters["maximum"],
            ],
        ).fetchone()

        self.assertEqual(
            (
                actual["loan_count"],
                actual["total_approved"],
                actual["median_approved"],
                actual["lender_count"],
            ),
            expected,
        )
        self.assertEqual(actual["loan_count"], 6)
        self.assertEqual(actual["total_approved"], 6300000)
        self.assertEqual(actual["median_approved"], 600000)
        self.assertEqual(actual["lender_count"], 3)

    def test_filter_submission_limits_state_rankings_to_other_filters(self):
        filtered = dict(self.filters)
        filtered["industries"] = [1002]
        filtered["states"] = ["CA"]

        self.assertEqual(fetch_summary(self.con, filtered)["loan_count"], 2)
        states = fetch_state_rankings(
            self.con, filtered, "Loan count", 10
        )
        self.assertEqual(
            states["Borrower state"].to_list(), ["CA", "MA", "NY"]
        )
        self.assertEqual(states["Loan count"].to_list(), [2, 1, 1])
        self.assertEqual(states["Lender count"].to_list(), [1, 1, 1])

    def test_industry_rankings_use_left_join_without_changing_row_count(self):
        rows, counts = fetch_industry_rankings(
            self.con, self.filters, "Loan count", 10
        )
        self.assertEqual(counts, {"before_join": 6, "after_join": 6})
        self.assertEqual(rows["Industry"].to_list(), ["Industry B", "Industry A"])
        self.assertEqual(rows["Loan count"].to_list(), [4, 2])

    def test_ranking_metric_switches_and_top_10_top_20(self):
        by_count, _ = fetch_industry_rankings(
            self.con, self.filters, "Loan count", 10
        )
        by_dollars, _ = fetch_industry_rankings(
            self.con, self.filters, "Total approved dollars", 20
        )
        self.assertEqual(by_count["Industry"][0], "Industry B")
        self.assertEqual(by_dollars["Industry"][0], "Industry A")

        for index in range(21):
            code = 2000 + index
            self.con.execute(
                "INSERT INTO industries VALUES (?, ?)",
                [code, f"Extra industry {index:02}"],
            )
            self.con.execute(
                "INSERT INTO loans VALUES (?, ?, ?, ?, ?, ?)",
                [
                    code,
                    f"ST{index:02}",
                    f"Bank {index:02}",
                    1000,
                    date(2024, 7, 1),
                    "P I F",
                ],
            )

        all_dates = dict(self.filters)
        industries_10, _ = fetch_industry_rankings(
            self.con, all_dates, "Loan count", 10
        )
        industries_20, _ = fetch_industry_rankings(
            self.con, all_dates, "Loan count", 20
        )
        lenders_10 = fetch_lender_rankings(
            self.con, all_dates, "Loan count", 10
        )
        lenders_20 = fetch_lender_rankings(
            self.con, all_dates, "Loan count", 20
        )
        states_10 = fetch_state_rankings(
            self.con, all_dates, "Loan count", 10
        )
        states_20 = fetch_state_rankings(
            self.con, all_dates, "Loan count", 20
        )
        self.assertEqual((industries_10.height, industries_20.height), (10, 20))
        self.assertEqual((lenders_10.height, lenders_20.height), (10, 20))
        self.assertEqual((states_10.height, states_20.height), (10, 20))

    def test_distribution_bands_are_disjoint_and_cover_all_loans(self):
        distribution = fetch_loan_size_distribution(self.con, self.filters)
        self.assertEqual(distribution.height, 6)
        self.assertEqual(distribution["Loan count"].sum(), 6)
        self.assertEqual(
            distribution["Approved loan amount band"].to_list(),
            [
                "Under $150,000",
                "$150,000 to under $350,000",
                "$350,000 to under $750,000",
                "$750,000 to under $1,500,000",
                "$1,500,000 to under $3,000,000",
                "$3,000,000 and over",
            ],
        )

    def test_empty_results_and_parameterized_filter_values(self):
        no_matches = dict(self.filters)
        no_matches["industries"] = [9999]
        results = run_market_overview(
            self.con,
            no_matches,
            "Loan count",
            10,
            "Loan count",
            10,
            "Loan count",
            10,
        )
        self.assertEqual(results["summary"]["loan_count"], 0)
        self.assertEqual(results["industry_rankings"].height, 0)
        self.assertEqual(results["state_rankings"].height, 0)
        self.assertEqual(results["lender_rankings"].height, 0)

        unusual_state = dict(self.filters)
        unusual_state["states"] = ["CA' OR TRUE"]
        self.assertEqual(fetch_summary(self.con, unusual_state)["loan_count"], 0)

    def test_invalid_date_and_amount_ranges_are_rejected(self):
        reversed_dates = dict(self.filters)
        reversed_dates["start_date"] = date(2025, 1, 1)
        self.assertIn("start date", validate_filters(reversed_dates))

        reversed_amounts = dict(self.filters)
        reversed_amounts["minimum"] = 4000000
        reversed_amounts["maximum"] = 400000
        self.assertIn("Minimum loan amount", validate_filters(reversed_amounts))

    def test_dates_outside_the_dataset_range_are_rejected_only_when_bounds_are_given(
        self,
    ):
        out_of_range = dict(self.filters)
        out_of_range["start_date"] = date(2, 10, 1)

        # Without bounds (existing callers, e.g. run_market_overview's own
        # safety check), an out-of-dataset date is not rejected.
        self.assertIsNone(validate_filters(out_of_range))

        # With bounds (app.py's apply_overview), it is rejected with a
        # message naming the dataset's actual recorded range.
        message = validate_filters(
            out_of_range,
            min_date=date(2019, 10, 1),
            max_date=date(2026, 9, 30),
        )
        self.assertIn("2019-10-01", message)
        self.assertIn("2026-09-30", message)

        in_range = dict(self.filters)
        self.assertIsNone(
            validate_filters(
                in_range,
                min_date=date(2019, 10, 1),
                max_date=date(2026, 9, 30),
            )
        )

    def test_app_update_and_reset_buttons_keep_applied_filters_explicit(self):
        _, definitions = app.run()
        controls = definitions["overview_controls"]
        applied_filters = definitions["overview_applied_filters"]
        default_filters = definitions["overview_default_filters"]

        self.assertEqual(applied_filters(), default_filters)

        definitions["set_overview_dates"](
            (date(2020, 1, 1), date(2024, 12, 31))
        )
        definitions["set_overview_industries"]([238220])
        definitions["set_overview_states"](["MA"])
        definitions["set_overview_minimum"](2000)
        definitions["set_overview_maximum"](4000)
        self.assertEqual(applied_filters(), default_filters)

        find_button(controls, "Update overview")._update(1)
        self.assertEqual(
            applied_filters(),
            {
                "start_date": date(2020, 1, 1),
                "end_date": date(2024, 12, 31),
                "industries": [238220],
                "states": ["MA"],
                "minimum": 2000000,
                "maximum": 4000000,
            },
        )

        find_button(controls, "Reset filters")._update(1)
        self.assertEqual(applied_filters(), default_filters)
        self.assertEqual(definitions["overview_industries"](), [])
        self.assertEqual(definitions["overview_states"](), [])
        self.assertEqual(
            definitions["overview_dates"](),
            (default_filters["start_date"], default_filters["end_date"]),
        )

    def test_typing_an_out_of_range_or_reversed_date_does_not_crash_the_app(
        self,
    ):
        # Regression test: typing into the approval-date fields used to
        # rebuild a single mo.ui.date_range widget on every keystroke, and
        # any transient value outside the dataset's min/max (e.g. a lone
        # digit typed into the year) or a reversed start/end pair raised a
        # ValueError that crashed the whole sidebar and overview.
        _, definitions = app.run()
        controls = definitions["overview_controls"]
        applied_filters = definitions["overview_applied_filters"]
        update_error = definitions["overview_update_error"]

        # A year far outside the dataset's recorded range (as if a single
        # digit had just been typed into the year segment).
        definitions["set_overview_dates"]((date(2, 1, 1), date(2026, 9, 30)))
        self.assertIsNotNone(definitions["overview_controls"])
        find_button(controls, "Update overview")._update(1)
        self.assertIsNotNone(update_error())
        self.assertIn("between", update_error())
        # The last successfully applied overview must stay in place.
        self.assertEqual(applied_filters(), definitions["overview_default_filters"])

        # A reversed pair (end date typed before the start date is fixed).
        definitions["set_overview_dates"](
            (date(2025, 6, 1), date(2024, 1, 1))
        )
        self.assertIsNotNone(definitions["overview_controls"])
        find_button(controls, "Update overview")._update(1)
        self.assertIsNotNone(update_error())
        self.assertIn("start date", update_error())
        self.assertEqual(applied_filters(), definitions["overview_default_filters"])

    def test_market_overview_tabs_and_ranking_controls(self):
        _, definitions = app.run()
        tabs = definitions["overview_tabs"]
        industry_metric = definitions["industry_metric_input"]
        industry_limit = definitions["industry_limit_input"]

        self.assertEqual(tabs.value, "Industries")
        for label in ("Industries", "States", "Loan sizes", "Lenders"):
            self.assertIn(label, tabs.text)
        self.assertEqual(industry_metric.value, "Loan count")
        self.assertEqual(industry_limit.value, "10")
        self.assertEqual(
            definitions["compact_dollars"](213134387218),
            "$213.1B",
        )

        tabs._update("1")
        industry_metric._update("Total approved dollars")
        industry_limit._update("20")
        self.assertEqual(tabs.value, "States")
        self.assertEqual(industry_metric.value, "Total approved dollars")
        self.assertEqual(industry_limit.value, "20")

    def test_examples_fill_description_without_submitting_ai(self):
        _, definitions = app.run()
        self.assertIsNone(definitions["ai_request_form"].value)
        self.assertIsNone(definitions["search_request"]())

        definitions["example_one_button"]._update(1)

        self.assertEqual(
            definitions["ai_description"](),
            "A plumbing and HVAC services business in Massachusetts seeking an SBA loan between $200,000 and $2 million.",
        )
        self.assertIsNone(definitions["ai_request_form"].value)
        self.assertIsNone(definitions["search_request"]())

        definitions["example_two_button"]._update(1)
        self.assertIn("manufacturing business in California", definitions["ai_description"]())
        self.assertIsNone(definitions["ai_request_form"].value)

    def test_presentation_uses_discoverable_overview_and_three_search_steps(self):
        outputs, definitions = app.run()
        rendered_text = "\n".join(
            getattr(output, "text", "") for output in outputs
        )

        self.assertIn("Suggest search filters", definitions["ai_request_form"].text)
        for label in (
            "1 · Describe your business",
            "2 · Review your filters",
            "3 · Explore your results",
            "View exact summary figures",
            "Understand the data and limitations",
            "View detailed industry data",
        ):
            self.assertIn(label, rendered_text)
        self.assertIn(
            "Describe your business to get suggested filters, or choose filters yourself below.",
            definitions["description_panel"].text,
        )
        self.assertEqual(
            definitions["shared_filter_editor"].text.count(
                "Search with these filters"
            ),
            1,
        )

    def test_ai_submission_replaces_proposal_without_running_live_request(self):
        suggestion = {
            "naics_codes": [238220],
            "state": "MA",
            "min_loan_amount": 2_000_000,
            "max_loan_amount": 4_000_000,
            "invalid_naics_codes": [],
            "invalid_state": None,
        }
        with patch.dict("os.environ", {"OPENROUTER_API_KEY": "test-placeholder"}):
            with patch("ai_filters.suggest_filters", return_value=suggestion) as mocked:
                _, definitions = app.run()
                previous_search = {
                    "source": "manual",
                    "industries": [238220],
                    "states": ["MA"],
                    "minimum": 2_000,
                    "maximum": 4_000,
                }
                definitions["set_search_request"](previous_search)
                definitions["set_ai_proposal"](
                    {"description": "older description", "filters": suggestion}
                )
                definitions["set_search_industries"]([1001])
                definitions["set_search_states"](["CA"])
                definitions["set_search_minimum"](500)
                definitions["set_search_maximum"](600)

                definitions["submit_ai_suggestion"](
                    "A new business description in Massachusetts."
                )
                description, future = definitions["ai_job"]()
                self.assertEqual(
                    description,
                    "A new business description in Massachusetts.",
                )
                self.assertEqual(future.result(timeout=2), suggestion)
                mocked.assert_called_once()
                self.assertIsNone(definitions["ai_proposal"]())
                self.assertEqual(definitions["search_request"](), previous_search)
                self.assertEqual(definitions["search_industries"](), [1001])
                self.assertEqual(definitions["search_states"](), ["CA"])

                definitions["apply_ai_suggestion_to_draft"](suggestion)
                definitions["set_ai_proposal"](
                    {
                        "description": "A new business description in Massachusetts.",
                        "filters": suggestion,
                    }
                )
                self.assertEqual(definitions["search_industries"](), [238220])
                self.assertEqual(definitions["search_states"](), ["MA"])
                self.assertEqual(definitions["search_minimum"](), 2_000)
                self.assertEqual(definitions["search_maximum"](), 4_000)
                self.assertEqual(
                    definitions["shared_filter_editor"].text.count(
                        "Search with these filters"
                    ),
                    1,
                )
                definitions["search_button"]._update(1)
                ai_submitted = definitions["search_request"]()
                self.assertEqual(ai_submitted["source"], "AI")
                self.assertEqual(ai_submitted["industries"], [238220])
                self.assertEqual(ai_submitted["states"], ["MA"])
                self.assertEqual(ai_submitted["minimum"], 2_000)
                self.assertEqual(ai_submitted["maximum"], 4_000)
                self.assertIn(
                    "Your filters have been searched",
                    definitions["suggestion_search_status"](True, False),
                )
                pending_message = definitions["suggestion_search_status"](
                    True, True
                )
                self.assertIn("previous results", pending_message)
                self.assertIn("applied-filter summary", pending_message)
                self.assertIn(
                    "Your suggested filters are ready",
                    definitions["suggestion_search_status"](False, False),
                )

                definitions["set_industries_and_mark"]([1001])
                self.assertEqual(definitions["search_request"](), ai_submitted)
                self.assertTrue(definitions["search_draft_changed"]())
                definitions["suggestion_executor"].shutdown(wait=True)

    def test_one_sided_ai_upper_bound_populates_supported_thousands_input(self):
        _, definitions = app.run()
        suggestion = {
            "naics_codes": [561730],
            "state": "MA",
            "min_loan_amount": None,
            "max_loan_amount": 1_000_000,
            "invalid_naics_codes": [],
            "invalid_state": None,
        }

        definitions["apply_ai_suggestion_to_draft"](suggestion)

        self.assertEqual(definitions["search_industries"](), [561730])
        self.assertEqual(definitions["search_states"](), ["MA"])
        self.assertEqual(
            definitions["search_minimum"](),
            definitions["min_amount_thousands"],
        )
        self.assertEqual(definitions["search_maximum"](), 1_000)
        definitions["search_button"]._update(1)
        self.assertEqual(
            definitions["search_request"]()["maximum"],
            1_000,
        )

    def test_ai_failure_guidance_is_explicit_and_details_are_collapsed(self):
        _, definitions = app.run()
        status = definitions["suggestion_failure_status"](
            "The AI returned an invalid loan amount range."
        )

        self.assertIn(
            "We couldn’t create suggested filters. Your existing filters are "
            "unchanged. Try again or choose filters manually.",
            status.text,
        )
        technical_details = status._live_children[1]
        self.assertIn(
            "The AI returned an invalid loan amount range.",
            technical_details.text,
        )

    def test_shared_editor_supports_manual_search_without_ai(self):
        _, definitions = app.run()
        first_label, first_code = next(iter(definitions["industry_options"].items()))
        industry_dropdown = find_elements(
            definitions["industry_control"], "marimo-dropdown"
        )[0]
        state_dropdown = find_elements(
            definitions["state_control"], "marimo-dropdown"
        )[0]
        industry_dropdown._update([first_label])
        state_dropdown._update(["MA"])
        self.assertEqual(definitions["search_industries"](), [first_code])
        self.assertEqual(definitions["search_states"](), ["MA"])
        definitions["minimum_filter"]._update(2_000)
        definitions["maximum_filter"]._update(4_000)

        self.assertIn("Selected industries", definitions["shared_filter_editor"].text)
        self.assertIn(
            "Selected borrower states",
            definitions["shared_filter_editor"].text,
        )
        self.assertEqual(
            definitions["shared_filter_editor"].text.count(
                "Search with these filters"
            ),
            1,
        )
        self.assertNotIn("Manual filters", definitions["shared_filter_editor"].text)
        definitions["search_button"]._update(1)
        submitted = definitions["search_request"]()
        self.assertEqual(submitted["source"], "manual")
        self.assertEqual(submitted["industries"], [first_code])
        self.assertEqual(submitted["states"], ["MA"])
        self.assertEqual(submitted["minimum"], 2_000)
        self.assertEqual(submitted["maximum"], 4_000)
        self.assertFalse(definitions["search_draft_changed"]())

        second_code = list(definitions["industry_options"].values())[1]
        definitions["set_industries_and_mark"]([first_code, second_code])
        self.assertEqual(definitions["search_request"](), submitted)
        self.assertTrue(definitions["search_draft_changed"]())

    def test_hvac_alias_adds_official_industry_in_overview_and_search(self):
        _, definitions = app.run()
        alias_label = (
            "Plumbing, Heating, and Air-Conditioning Contractors (238220) — HVAC"
        )
        self.assertEqual(
            definitions["industry_search_options"](
                {"Plumbing, Heating, and Air-Conditioning Contractors (238220)": 238220}
            )[alias_label],
            238220,
        )

        overview_dropdown = find_elements(
            definitions["overview_industry_control"], "marimo-dropdown"
        )[0]
        self.assertIn(alias_label, overview_dropdown.options)
        overview_dropdown._update([alias_label])
        self.assertEqual(definitions["overview_industries"](), [238220])

        search_dropdown = find_elements(
            definitions["industry_control"], "marimo-dropdown"
        )[0]
        self.assertIn(alias_label, search_dropdown.options)
        search_dropdown._update([alias_label])
        self.assertEqual(definitions["search_industries"](), [238220])
        self.assertIsNone(definitions["ai_job"]())
        self.assertIsNone(definitions["search_request"]())


if __name__ == "__main__":
    unittest.main()
