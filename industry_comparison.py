"""Parameterized SQL aggregates for comparing a shortlist of industries."""

from typing import Any


STATUS_LABELS = {
    "P I F": "Paid in full",
    "CANCLD": "Cancelled",
    "CHGOFF": "Charged off",
    "COMMIT": "Undisbursed (committed)",
    "EXEMPT": "Exempt from disclosure (outcome not yet public)",
}


def compare_industries(
    con: Any,
    industry_codes: list[int],
    states: list[str],
    min_amount: float,
    max_amount: float,
) -> dict[str, Any]:
    if len(industry_codes) < 2:
        raise ValueError("Select at least two industries to compare.")
    if len(industry_codes) > 5:
        raise ValueError("Select no more than five industries to compare.")
    if len(industry_codes) != len(set(industry_codes)):
        raise ValueError("Each industry can be selected only once.")
    if min_amount > max_amount:
        raise ValueError("The minimum loan amount must not be greater than the maximum.")

    conditions = [
        "loans.NaicsCode = ANY(?)",
        "loans.GrossApproval BETWEEN ? AND ?",
    ]
    params: list[Any] = [
        industry_codes,
        min_amount,
        max_amount,
    ]
    if states:
        conditions.append("loans.BorrState = ANY(?)")
        params.append(states)
    where_clause = " AND ".join(conditions)

    summary_query = f"""
        WITH filtered_loans AS (
            SELECT loans.NaicsCode, loans.BankName, loans.GrossApproval
            FROM loans
            WHERE {where_clause}
        ),
        joined_loans AS (
            SELECT
                filtered_loans.NaicsCode,
                filtered_loans.BankName,
                filtered_loans.GrossApproval
            FROM filtered_loans
            JOIN industries ON filtered_loans.NaicsCode = industries.NaicsCode
        ),
        before_counts AS (
            SELECT NaicsCode, COUNT(*) AS row_count
            FROM filtered_loans
            GROUP BY NaicsCode
        ),
        after_counts AS (
            SELECT NaicsCode, COUNT(*) AS row_count
            FROM joined_loans
            GROUP BY NaicsCode
        ),
        lender_counts AS (
            SELECT NaicsCode, BankName, COUNT(*) AS lender_loan_count
            FROM joined_loans
            WHERE BankName IS NOT NULL
            GROUP BY NaicsCode, BankName
        ),
        ranked_lenders AS (
            SELECT
                NaicsCode,
                BankName,
                lender_loan_count,
                ROW_NUMBER() OVER (
                    PARTITION BY NaicsCode
                    ORDER BY lender_loan_count DESC, BankName ASC
                ) AS lender_rank
            FROM lender_counts
        )
        SELECT
            industries.NaicsDescription,
            industries.NaicsCode,
            COUNT(joined_loans.NaicsCode) AS loan_count,
            SUM(joined_loans.GrossApproval) AS total_approved_dollars,
            MEDIAN(joined_loans.GrossApproval) AS median_loan,
            COUNT(DISTINCT joined_loans.BankName) AS lender_count,
            ranked_lenders.BankName AS leading_lender,
            ranked_lenders.lender_loan_count AS leading_lender_loan_count,
            COALESCE(before_counts.row_count, 0) AS before_join_count,
            COALESCE(after_counts.row_count, 0) AS after_join_count
        FROM industries
        JOIN (SELECT UNNEST(?) AS NaicsCode) AS requested
            ON industries.NaicsCode = requested.NaicsCode
        LEFT JOIN joined_loans ON industries.NaicsCode = joined_loans.NaicsCode
        LEFT JOIN before_counts ON industries.NaicsCode = before_counts.NaicsCode
        LEFT JOIN after_counts ON industries.NaicsCode = after_counts.NaicsCode
        LEFT JOIN ranked_lenders
            ON industries.NaicsCode = ranked_lenders.NaicsCode
            AND ranked_lenders.lender_rank = 1
        GROUP BY
            industries.NaicsDescription,
            industries.NaicsCode,
            ranked_lenders.BankName,
            ranked_lenders.lender_loan_count,
            before_counts.row_count,
            after_counts.row_count
        ORDER BY industries.NaicsDescription, industries.NaicsCode
    """
    summary_params = [*params, industry_codes]
    summary_rows = con.execute(summary_query, summary_params).fetchall()

    status_query = f"""
        WITH filtered_loans AS (
            SELECT loans.NaicsCode, loans.LoanStatus
            FROM loans
            WHERE {where_clause}
        ),
        joined_loans AS (
            SELECT filtered_loans.NaicsCode, filtered_loans.LoanStatus
            FROM filtered_loans
            JOIN industries ON filtered_loans.NaicsCode = industries.NaicsCode
        )
        SELECT NaicsCode, LoanStatus, COUNT(*) AS loan_count
        FROM joined_loans
        GROUP BY NaicsCode, LoanStatus
        ORDER BY NaicsCode, loan_count DESC, LoanStatus ASC NULLS LAST
    """
    status_rows = con.execute(status_query, params).fetchall()

    row_counts = {}
    for row in summary_rows:
        industry_code = row[1]
        before_count = row[8]
        after_count = row[9]
        row_counts[industry_code] = {
            "before_join": before_count,
            "after_join": after_count,
        }
        if before_count != after_count:
            raise RuntimeError(
                f"Industry lookup join changed {industry_code} loan rows "
                f"from {before_count} to {after_count}."
            )

    status_breakdowns = {}
    for row in status_rows:
        industry_code = row[0]
        if industry_code not in status_breakdowns:
            status_breakdowns[industry_code] = []
        status_breakdowns[industry_code].append((row[1], row[2]))

    results = []
    for row in summary_rows:
        results.append(
            {
                "industry": row[0],
                "naics_code": row[1],
                "loan_count": row[2],
                "total_approved_dollars": row[3],
                "median_loan": row[4],
                "lender_count": row[5],
                "leading_lender": row[6],
                "leading_lender_loan_count": row[7],
                "before_join_count": row[8],
                "after_join_count": row[9],
                "status_breakdown": status_breakdowns.get(row[1], []),
            }
        )

    return {"results": results, "row_counts": row_counts}


def industry_loan_counts(
    con: Any,
    states: list[str],
    min_amount: float,
    max_amount: float,
) -> dict[int, int]:
    """Count loans per NAICS code under the given filters, in one query.

    Used to show a live "preview" loan count next to each industry choice
    in the comparison picker. A NAICS code with no matching loans is simply
    absent from the returned dict; callers should treat a missing code as 0.
    """
    conditions = ["GrossApproval BETWEEN ? AND ?"]
    params: list[Any] = [min_amount, max_amount]
    if states:
        conditions.append("BorrState = ANY(?)")
        params.append(states)
    where_clause = " AND ".join(conditions)

    query = f"""
        SELECT NaicsCode, COUNT(*) AS loan_count
        FROM loans
        WHERE {where_clause}
        GROUP BY NaicsCode
    """
    rows = con.execute(query, params).fetchall()
    return {row[0]: row[1] for row in rows}


def comparison_result_text(loan_count: int) -> str:
    """Build the explicit comparison-row result text, for example
    "0 matching loans" or "347 matching loans"."""
    loan_word = "loan" if loan_count == 1 else "loans"
    return f"{loan_count:,} matching {loan_word}"


def comparison_sample_note(loan_count: int) -> str:
    """Flag a comparison row with fewer than 10 matching loans (but more
    than zero, which is already explicit via comparison_result_text)."""
    if 0 < loan_count < 10:
        return "Small sample (fewer than 10 loans)"
    return ""


def should_offer_all_states(states: list[str], results: list[dict[str, Any]]) -> bool:
    """True when the comparison has a borrower-state filter applied and at
    least one selected industry has zero matching loans under it—the case
    where clearing the state filter may surface matches instead."""
    return bool(states) and any(result["loan_count"] == 0 for result in results)


def industry_options_with_preview_counts(
    search_options: dict[str, int],
    counts: dict[int, int] | None,
) -> dict[str, int]:
    """Append a live preview loan count to each industry option's label.

    `counts` should come from industry_loan_counts() under the comparison
    editor's current draft filters. Pass None when those filters are
    missing or invalid (for example minimum > maximum)—labels are then
    returned unchanged rather than showing a misleading count.
    """
    if counts is None:
        return dict(search_options)
    augmented_options = {}
    for label, code in search_options.items():
        count = counts.get(code, 0)
        loan_word = "loan" if count == 1 else "loans"
        augmented_label = f"{label} · {count:,} matching {loan_word} (preview)"
        augmented_options[augmented_label] = code
    return augmented_options
