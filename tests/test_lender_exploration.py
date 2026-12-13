import unittest
from datetime import date

import duckdb

from app import app
from lender_exploration import fetch_lender_options, fetch_lender_profile


def find_elements(container, component_name):
    found = []
    if getattr(container, "_name", None) == component_name:
        found.append(container)
    if hasattr(container, "_live_children"):
        for child in container._live_children:
            found.extend(find_elements(child, component_name))
    return found


class LenderExplorationTests(unittest.TestCase):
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
                (1001, "CA", None, 150000, date(2024, 7, 1), None),
                (
                    1001,
                    "CA",
                    "Bank A, N.A.",
                    150000,
                    date(2024, 8, 1),
                    "CHGOFF",
                ),
                (
                    1001,
                    None,
                    "Bank Missing State",
                    250000,
                    date(2024, 9, 1),
                    None,
                ),
            ],
        )
        self.filters = {
            "industries": [],
            "states": [],
            "minimum": 0,
            "maximum": 5_000_000,
        }

    def tearDown(self):
        self.con.close()

    def test_options_include_every_exact_lender_name_in_submitted_segment(self):
        options = fetch_lender_options(self.con, self.filters)
        lenders = options["lenders"]
        names = lenders["Lender"].to_list()

        self.assertIn("Bank A", names)
        self.assertIn("Bank A, N.A.", names)
        self.assertIn("Bank Missing State", names)
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(
            options["join_counts"],
            {"before_join": 9, "after_join": 9},
        )

        for index in range(12):
            self.con.execute(
                "INSERT INTO loans VALUES (?, ?, ?, ?, ?, ?)",
                [
                    1001,
                    "CA",
                    f"Additional Bank {index:02}",
                    100000,
                    date(2024, 10, 1),
                    "P I F",
                ],
            )
        all_options = fetch_lender_options(self.con, self.filters)["lenders"]
        self.assertEqual(all_options.height, 17)
        self.assertIn("Additional Bank 11", all_options["Lender"].to_list())

    def test_profile_aggregates_share_and_categories_match_direct_sql(self):
        profile = fetch_lender_profile(self.con, self.filters, "Bank A")
        summary = profile["summary"]
        expected = self.con.execute(
            """
            SELECT COUNT(*),
                   COUNT(*) FILTER (WHERE BankName = ?),
                   SUM(GrossApproval) FILTER (WHERE BankName = ?),
                   MEDIAN(GrossApproval) FILTER (WHERE BankName = ?)
            FROM loans
            JOIN industries USING (NaicsCode)
            WHERE GrossApproval BETWEEN ? AND ?
            """,
            ["Bank A", "Bank A", "Bank A", 0, 5_000_000],
        ).fetchone()

        self.assertEqual(
            (
                summary["segment_loan_count"],
                summary["loan_count"],
                summary["total_approved_dollars"],
                summary["median_approved_loan"],
            ),
            expected,
        )
        self.assertEqual(summary["segment_loan_count"], 9)
        self.assertEqual(summary["loan_count"], 2)
        self.assertEqual(summary["segment_share"], 2 / 9)
        self.assertEqual(
            profile["join_counts"],
            {"before_join": 9, "after_join": 9},
        )
        self.assertEqual(
            profile["industry_rankings"]["NAICS code"].to_list(),
            ["1001"],
        )
        self.assertEqual(
            profile["state_rankings"]["Borrower state"].to_list(),
            ["CA", "NY"],
        )
        self.assertEqual(
            profile["status_breakdown"]["Status code"].to_list(),
            ["CHGOFF", "P I F"],
        )

        different_lender = fetch_lender_profile(
            self.con, self.filters, "Bank A, N.A."
        )
        self.assertEqual(different_lender["summary"]["loan_count"], 1)
        self.assertEqual(different_lender["summary"]["segment_share"], 1 / 9)

    def test_filter_scope_and_missing_borrower_state(self):
        filters = {
            "industries": [1002],
            "states": ["CA"],
            "minimum": 300000,
            "maximum": 500000,
        }
        options = fetch_lender_options(self.con, filters)["lenders"]
        self.assertEqual(options["Lender"].to_list(), ["Bank B"])
        profile = fetch_lender_profile(self.con, filters, "Bank B")
        self.assertEqual(profile["summary"]["segment_loan_count"], 1)
        self.assertEqual(
            profile["state_rankings"]["Borrower state"].to_list(),
            ["CA"],
        )

        missing_state_profile = fetch_lender_profile(
            self.con, self.filters, "Bank Missing State"
        )
        self.assertEqual(
            missing_state_profile["state_rankings"]["Borrower state"].to_list(),
            ["Missing borrower state"],
        )
        self.assertIsNone(
            missing_state_profile["status_breakdown"]["Status code"][0]
        )

    def test_empty_results_and_unmatched_industry_join(self):
        no_matches = dict(self.filters)
        no_matches["industries"] = [9999]
        options = fetch_lender_options(self.con, no_matches)
        self.assertTrue(options["lenders"].is_empty())
        profile = fetch_lender_profile(self.con, no_matches, "Bank A")
        self.assertEqual(profile["summary"]["segment_loan_count"], 0)
        self.assertIsNone(profile["summary"]["segment_share"])
        self.assertTrue(profile["industry_rankings"].is_empty())

        self.con.execute(
            "INSERT INTO loans VALUES (?, ?, ?, ?, ?, ?)",
            [9999, "CA", "Unmatched Bank", 100000, date(2024, 1, 1), "P I F"],
        )
        unmatched = dict(self.filters)
        unmatched["industries"] = [9999]
        with self.assertRaisesRegex(RuntimeError, "industry lookup join changed"):
            fetch_lender_options(self.con, unmatched)

    def test_submitting_a_new_search_clears_the_selected_lender(self):
        _, definitions = app.run()
        definitions["set_selected_lender"]("Previous lender")

        manufacturing_group = {
            "name": "Manufacturing",
            "range_text": "31\u201333",
            "codes": [336411, 311111],
        }
        definitions["set_search_industries"]([336411, 311111])
        definitions["set_search_industry_groups"]([manufacturing_group])

        for button in find_elements(
            definitions["shared_filter_editor"], "marimo-button"
        ):
            if "Search with these filters" in button.text:
                button._update(1)
                break
        else:
            self.fail("Search with these filters button was not found.")

        self.assertIsNone(definitions["selected_lender"]())
        self.assertEqual(
            definitions["search_request"]()["industries"],
            definitions["search_industries"](),
        )
        # The submitted snapshot keeps its own copy of the group metadata,
        # so compact "Applied search filters"/lender profile summaries can
        # still show "Manufacturing ... N included industries" even if the
        # live draft's groups later change.
        self.assertEqual(
            definitions["search_request"]()["industry_groups"],
            [manufacturing_group],
        )


if __name__ == "__main__":
    unittest.main()
