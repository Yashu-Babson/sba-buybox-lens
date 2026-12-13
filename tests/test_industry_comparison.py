import unittest
from datetime import date

import duckdb

from app import app
from industry_comparison import (
    compare_industries,
    comparison_result_text,
    comparison_sample_note,
    industry_loan_counts,
    industry_options_with_preview_counts,
    should_offer_all_states,
)


def find_elements(container, component_name):
    found = []
    if getattr(container, "_name", None) == component_name:
        found.append(container)
    if hasattr(container, "_live_children"):
        for child in container._live_children:
            found.extend(find_elements(child, component_name))
    return found


class IndustryComparisonTests(unittest.TestCase):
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
            [(1001, "Industry A"), (1002, "Industry B"), (1003, "Industry C")],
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

    def tearDown(self):
        self.con.close()

    def test_summary_metrics_match_direct_sql_and_join_counts(self):
        result = compare_industries(
            self.con,
            [1001, 1002],
            [],
            0,
            5_000_000,
        )
        actual_by_code = {
            row["naics_code"]: row for row in result["results"]
        }
        expected_rows = self.con.execute(
            """
            SELECT loans.NaicsCode, COUNT(*), SUM(loans.GrossApproval),
                   MEDIAN(loans.GrossApproval), COUNT(DISTINCT loans.BankName)
            FROM loans
            JOIN industries ON loans.NaicsCode = industries.NaicsCode
            WHERE loans.NaicsCode = ANY(?)
              AND loans.GrossApproval BETWEEN ? AND ?
            GROUP BY loans.NaicsCode
            ORDER BY loans.NaicsCode
            """,
            [[1001, 1002], 0, 5_000_000],
        ).fetchall()

        for expected in expected_rows:
            row = actual_by_code[expected[0]]
            self.assertEqual(
                (
                    row["loan_count"],
                    row["total_approved_dollars"],
                    row["median_loan"],
                    row["lender_count"],
                ),
                expected[1:],
            )
            self.assertEqual(row["before_join_count"], row["after_join_count"])
        self.assertEqual(result["row_counts"][1001], {"before_join": 2, "after_join": 2})
        self.assertEqual(result["row_counts"][1002], {"before_join": 4, "after_join": 4})

    def test_shared_filters_keep_zero_result_industries_visible(self):
        result = compare_industries(
            self.con,
            [1001, 1002],
            ["MA"],
            0,
            2_000_000,
        )
        by_code = {row["naics_code"]: row for row in result["results"]}

        self.assertEqual(len(result["results"]), 2)
        self.assertEqual(by_code[1001]["loan_count"], 0)
        self.assertIsNone(by_code[1001]["total_approved_dollars"])
        self.assertIsNone(by_code[1001]["median_loan"])
        self.assertEqual(by_code[1001]["lender_count"], 0)
        self.assertEqual(by_code[1001]["status_breakdown"], [])
        self.assertEqual(by_code[1002]["loan_count"], 1)
        self.assertEqual(by_code[1002]["status_breakdown"], [("P I F", 1)])

    def test_leading_lender_ties_use_alphabetical_bank_name(self):
        self.con.executemany(
            "INSERT INTO loans VALUES (?, ?, ?, ?, ?, ?)",
            [
                (1001, "CA", "Bank Z", 150000, date(2024, 7, 1), "P I F"),
                (1001, "CA", "Bank Z", 250000, date(2024, 8, 1), "P I F"),
            ],
        )
        result = compare_industries(self.con, [1001, 1002], [], 0, 5_000_000)
        industry_a = result["results"][0]
        self.assertEqual(industry_a["leading_lender"], "Bank A")
        self.assertEqual(industry_a["leading_lender_loan_count"], 2)

    def test_shortlist_limits_duplicates_and_amount_range_are_validated(self):
        for codes, message in (
            ([1001], "at least two"),
            ([1001, 1002, 1003, 1001, 1002, 1003], "no more than five"),
            ([1001, 1001], "only once"),
        ):
            with self.subTest(codes=codes):
                with self.assertRaisesRegex(ValueError, message):
                    compare_industries(self.con, codes, [], 0, 5_000_000)

        with self.assertRaisesRegex(ValueError, "minimum loan amount"):
            compare_industries(self.con, [1001, 1002], [], 5_000_000, 0)

    def test_industry_loan_counts_groups_by_code_with_one_query(self):
        counts = industry_loan_counts(self.con, [], 0, 5_000_000)
        # 1003 has no loans at all, so it is simply absent from the dict.
        self.assertEqual(counts, {1001: 2, 1002: 4})
        self.assertNotIn(1003, counts)

    def test_industry_loan_counts_applies_state_and_amount_filters(self):
        ca_counts = industry_loan_counts(self.con, ["CA"], 0, 5_000_000)
        self.assertEqual(ca_counts, {1001: 1, 1002: 2})

        narrow_counts = industry_loan_counts(self.con, [], 500_000, 5_000_000)
        self.assertEqual(narrow_counts, {1001: 1, 1002: 2})

    def test_comparison_result_text_is_explicit_including_zero(self):
        self.assertEqual(comparison_result_text(0), "0 matching loans")
        self.assertEqual(comparison_result_text(1), "1 matching loan")
        self.assertEqual(comparison_result_text(347), "347 matching loans")

    def test_comparison_sample_note_flags_only_small_nonzero_samples(self):
        self.assertEqual(comparison_sample_note(0), "")
        self.assertEqual(comparison_sample_note(9), "Small sample (fewer than 10 loans)")
        self.assertEqual(comparison_sample_note(10), "")
        self.assertEqual(comparison_sample_note(500), "")

    def test_should_offer_all_states(self):
        zero_match_results = [{"loan_count": 0}, {"loan_count": 5}]
        all_match_results = [{"loan_count": 3}, {"loan_count": 5}]
        self.assertTrue(should_offer_all_states(["MA"], zero_match_results))
        self.assertFalse(should_offer_all_states([], zero_match_results))
        self.assertFalse(should_offer_all_states(["MA"], all_match_results))

    def test_industry_options_with_preview_counts(self):
        search_options = {"Industry A (1001)": 1001, "Industry B (1002)": 1002}
        counts = {1001: 2}
        augmented = industry_options_with_preview_counts(search_options, counts)
        self.assertEqual(
            set(augmented.keys()),
            {
                "Industry A (1001) · 2 matching loans (preview)",
                "Industry B (1002) · 0 matching loans (preview)",
            },
        )
        self.assertEqual(
            augmented["Industry A (1001) · 2 matching loans (preview)"], 1001
        )
        # None signals the filters are invalid/unknown; labels pass through
        # unchanged rather than showing a misleading count.
        self.assertEqual(
            industry_options_with_preview_counts(search_options, None),
            search_options,
        )

    def test_app_shortlist_add_remove_readd_and_independent_filters(self):
        _, definitions = app.run()
        self.assertEqual(definitions["compare_industries_selected"](), [])
        self.assertEqual(definitions["compare_states"](), [])
        self.assertIsNone(definitions["compare_submission"]())
        self.assertIn("0 of 5 industries selected", definitions["compare_industry_count"].text)

        codes = list(definitions["industry_options"].values())
        add = definitions["add_comparison_industry"]
        remove = definitions["remove_comparison_industry"]
        add(codes[0])
        add(codes[1])
        add(codes[0])
        self.assertEqual(definitions["compare_industries_selected"](), codes[:2])
        remove(codes[0])
        self.assertEqual(definitions["compare_industries_selected"](), [codes[1]])
        add(codes[0])
        self.assertEqual(
            definitions["compare_industries_selected"](),
            [codes[1], codes[0]],
        )

        for code in codes[2:5]:
            add(code)
        self.assertEqual(len(definitions["compare_industries_selected"]()), 5)
        add(codes[5])
        self.assertEqual(len(definitions["compare_industries_selected"]()), 5)
        self.assertIn("up to five", definitions["compare_selection_message"]())

        self.assertIsNone(definitions["search_request"]())
        definitions["set_search_request"](
            {"source": "manual", "industries": [], "states": [], "minimum": 0, "maximum": 1}
        )
        submitted_search = definitions["search_request"]()
        definitions["set_compare_states"](["MA"])
        self.assertEqual(definitions["search_request"](), submitted_search)
        self.assertEqual(definitions["compare_states"](), ["MA"])

    def test_comparison_example_button_fills_shortlist_without_submitting(self):
        _, definitions = app.run()
        self.assertIn(
            "Try a comparison: local service businesses.",
            definitions["compare_example_button"].text,
        )
        self.assertIsNone(definitions["compare_submission"]())

        definitions["fill_comparison_example"](1)

        # The real NAICS codes for Plumbing/HVAC, Landscaping, and
        # Residential Remodelers, confirmed to exist in the industries table.
        self.assertEqual(
            definitions["compare_industries_selected"](),
            [238220, 561730, 236118],
        )
        self.assertTrue(definitions["compare_draft_changed"]())
        # Filling the example only populates the draft shortlist; it must
        # not submit/run the comparison itself.
        self.assertIsNone(definitions["compare_submission"]())
        self.assertFalse(definitions["compare_has_results"]())

    def test_comparison_hvac_alias_and_status_messages(self):
        _, definitions = app.run()
        # The default comparison filters span the database's full loan-amount
        # range with no state filter, so the preview count equals the plain
        # unfiltered loan count for the code.
        unfiltered_count = definitions["con"].execute(
            "SELECT COUNT(*) FROM loans WHERE NaicsCode = 238220"
        ).fetchone()[0]
        alias_label = (
            "Plumbing, Heating, and Air-Conditioning Contractors (238220) — HVAC"
            f" · {unfiltered_count:,} matching loans (preview)"
        )
        selector = find_elements(
            definitions["compare_industry_selector"], "marimo-dropdown"
        )[0]
        self.assertIn(alias_label, selector.options)
        selector._update([alias_label])
        self.assertEqual(definitions["compare_industries_selected"](), [238220])
        self.assertEqual(selector.value, 238220)
        self.assertEqual(definitions["compare_industry_selector_index"](), 1)
        definitions["add_comparison_industry"](238220)
        self.assertEqual(definitions["compare_industries_selected"](), [238220])

        instruction = "Select at least two industries and click Compare industries."
        self.assertEqual(
            definitions["comparison_filters_display"].text.count(instruction),
            1,
        )
        self.assertIsNone(definitions["compare_message"])
        pending_notice = definitions["comparison_pending_notice"]
        self.assertIsNone(pending_notice(False, False))
        self.assertIsNone(pending_notice(False, True))
        self.assertIsNone(pending_notice(True, False))
        self.assertEqual(
            pending_notice(True, True),
            "Comparison filters changed—click Compare industries to update results.",
        )
        comparison_guidance = definitions["comparison_guidance"]
        self.assertIn("at least two", comparison_guidance(1, False))
        self.assertEqual(
            comparison_guidance(2, False),
            "Ready to compare—click Compare industries.",
        )
        self.assertIsNone(comparison_guidance(2, True))
        self.assertFalse(definitions["compare_has_results"]())
        available_codes = list(definitions["industry_options"].values())
        definitions["add_comparison_industry"](available_codes[0])
        definitions["add_comparison_industry"](available_codes[1])
        self.assertTrue(definitions["compare_draft_changed"]())
        definitions["submit_comparison"](1)
        self.assertTrue(definitions["compare_has_results"]())
        self.assertFalse(definitions["compare_draft_changed"]())
        definitions["remove_comparison_industry"](available_codes[0])
        self.assertTrue(
            pending_notice(
                definitions["compare_has_results"](),
                definitions["compare_draft_changed"](),
            )
        )

    def test_chart_metric_selector_offers_all_requested_metrics(self):
        _, definitions = app.run()
        metric_selector = definitions["compare_metric_selector"]
        for metric in ("Loan count", "Total approved dollars", "Median loan size"):
            self.assertIn(metric, metric_selector.text)
        metric_selector._update(["Total approved dollars"])
        self.assertEqual(metric_selector.value, "Total approved dollars")
        metric_selector._update(["Median loan size"])
        self.assertEqual(metric_selector.value, "Median loan size")


if __name__ == "__main__":
    unittest.main()
