"""SQL summary for comparing one industry with shared search filters."""

from typing import Any


STATUS_LABELS = {
    "P I F": "Paid in full",
    "CANCLD": "Cancelled",
    "CHGOFF": "Charged off",
    "COMMIT": "Undisbursed (committed)",
    "EXEMPT": "Exempt from disclosure (outcome not yet public)",
}


def compare_industry(
    con: Any,
    industry_code: Any,
    states: list[str],
    min_amount: float,
    max_amount: float,
) -> dict[str, Any]:
    conditions = [
        "loans.NaicsCode = ?",
        "loans.GrossApproval BETWEEN ? AND ?",
    ]
    params: list[Any] = [industry_code, min_amount, max_amount]

    if states:
        conditions.append("loans.BorrState = ANY(?)")
        params.append(states)

    where_clause = " AND ".join(conditions)
    rows = con.execute(
        f"""
        WITH filtered_loans AS (
            SELECT loans.NaicsCode, loans.BankName, loans.GrossApproval, loans.LoanStatus
            FROM loans
            WHERE {where_clause}
        ),
        joined_loans AS (
            SELECT filtered_loans.BankName, filtered_loans.GrossApproval, filtered_loans.LoanStatus
            FROM filtered_loans
            JOIN industries ON filtered_loans.NaicsCode = industries.NaicsCode
        ),
        row_counts AS (
            SELECT
                (SELECT COUNT(*) FROM filtered_loans) AS before_join_count,
                (SELECT COUNT(*) FROM joined_loans) AS after_join_count
        ),
        loan_stats AS (
            SELECT COUNT(*) AS loan_count, MEDIAN(GrossApproval) AS median_amount
            FROM joined_loans
        ),
        lender_counts AS (
            SELECT BankName, COUNT(*) AS lender_loan_count
            FROM joined_loans
            GROUP BY BankName
        ),
        top_lender AS (
            SELECT BankName, lender_loan_count
            FROM lender_counts
            ORDER BY lender_loan_count DESC, BankName ASC NULLS LAST
            LIMIT 1
        ),
        status_counts AS (
            SELECT LoanStatus, COUNT(*) AS status_loan_count
            FROM joined_loans
            GROUP BY LoanStatus
        )
        SELECT
            row_counts.before_join_count,
            row_counts.after_join_count,
            loan_stats.loan_count,
            loan_stats.median_amount,
            top_lender.BankName,
            top_lender.lender_loan_count,
            status_counts.LoanStatus,
            status_counts.status_loan_count
        FROM row_counts
        CROSS JOIN loan_stats
        LEFT JOIN top_lender ON TRUE
        LEFT JOIN status_counts ON TRUE
        ORDER BY status_counts.status_loan_count DESC NULLS LAST, status_counts.LoanStatus ASC NULLS LAST
        """,
        params,
    ).fetchall()

    first_row = rows[0]
    status_breakdown = []
    for row in rows:
        if row[7] is not None:
            status_breakdown.append((row[6], row[7]))

    return {
        "before_join_count": first_row[0],
        "after_join_count": first_row[1],
        "loan_count": first_row[2],
        "median_amount": first_row[3],
        "top_lender": first_row[4],
        "top_lender_count": first_row[5],
        "status_breakdown": status_breakdown,
    }
