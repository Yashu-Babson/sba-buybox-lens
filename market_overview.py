"""Parameterized SQL summaries for the national SBA lending overview."""

from datetime import date
from typing import Any


DATA_SNAPSHOT_DATE = date(2026, 9, 30)
RANKING_METRICS = ("Loan count", "Total approved dollars")
RANKING_LIMITS = {"Top 10": 10, "Top 20": 20}
LOAN_SIZE_BAND_CASE = """
    CASE
        WHEN GrossApproval < 150000 THEN 'Under $150,000'
        WHEN GrossApproval < 350000 THEN '$150,000 to under $350,000'
        WHEN GrossApproval < 750000 THEN '$350,000 to under $750,000'
        WHEN GrossApproval < 1500000 THEN '$750,000 to under $1,500,000'
        WHEN GrossApproval < 3000000 THEN '$1,500,000 to under $3,000,000'
        ELSE '$3,000,000 and over'
    END
"""


def validate_filters(
    filters: dict[str, Any],
    *,
    min_date: date | None = None,
    max_date: date | None = None,
) -> str | None:
    start_date = filters["start_date"]
    end_date = filters["end_date"]
    minimum = filters["minimum"]
    maximum = filters["maximum"]

    if start_date is None or end_date is None:
        return "Choose both ends of the approval-date range."
    if start_date > end_date:
        return "The approval start date must not be after the end date."
    if min_date is not None and max_date is not None:
        if start_date < min_date or end_date > max_date:
            return (
                f"Approval dates must fall between {min_date.isoformat()} "
                f"and {max_date.isoformat()} (the dataset's recorded range)."
            )
    if minimum is None or maximum is None:
        return "Enter both minimum and maximum loan amounts."
    if minimum < 0 or maximum < 0:
        return "Loan amounts cannot be negative."
    if minimum > maximum:
        return "Minimum loan amount must not be greater than the maximum."
    return None


def _where_clause(
    filters: dict[str, Any],
    *,
    include_industries: bool = True,
    include_states: bool = True,
) -> tuple[str, list[Any]]:
    conditions = ["ApprovalDate BETWEEN ? AND ?", "GrossApproval BETWEEN ? AND ?"]
    params: list[Any] = [
        filters["start_date"],
        filters["end_date"],
        filters["minimum"],
        filters["maximum"],
    ]

    industries = filters["industries"]
    if include_industries and industries:
        conditions.append("NaicsCode = ANY(?)")
        params.append(industries)

    states = filters["states"]
    if include_states and states:
        conditions.append("BorrState = ANY(?)")
        params.append(states)

    return " AND ".join(conditions), params


def fetch_summary(con: Any, filters: dict[str, Any]) -> dict[str, Any]:
    where_clause, params = _where_clause(filters)
    row = con.execute(
        f"""
        SELECT
            COUNT(*) AS loan_count,
            COALESCE(SUM(GrossApproval), 0) AS total_approved,
            MEDIAN(GrossApproval) AS median_approved,
            COUNT(DISTINCT BankName) AS lender_count
        FROM loans
        WHERE {where_clause}
        """,
        params,
    ).fetchone()
    return {
        "loan_count": row[0],
        "total_approved": row[1],
        "median_approved": row[2],
        "lender_count": row[3],
    }


def fetch_industry_rankings(
    con: Any,
    filters: dict[str, Any],
    metric: str,
    limit: int,
) -> tuple[Any, dict[str, int]]:
    if metric not in RANKING_METRICS or limit not in RANKING_LIMITS.values():
        raise ValueError("Choose a supported ranking metric and top-10 or top-20 limit.")

    where_clause, params = _where_clause(filters)
    row_counts = con.execute(
        f"""
        WITH filtered_loans AS (
            SELECT NaicsCode
            FROM loans
            WHERE {where_clause}
        )
        SELECT
            (SELECT COUNT(*) FROM filtered_loans) AS before_join,
            (
                SELECT COUNT(*)
                FROM filtered_loans
                LEFT JOIN industries USING (NaicsCode)
            ) AS after_join
        """,
        params,
    ).fetchone()

    rows = con.execute(
        f"""
        WITH filtered_loans AS (
            SELECT NaicsCode, GrossApproval
            FROM loans
            WHERE {where_clause}
        )
        SELECT
            filtered_loans.NaicsCode AS "NAICS code",
            COALESCE(industries.NaicsDescription, 'Unknown industry') AS Industry,
            COUNT(*) AS "Loan count",
            CAST(ROUND(SUM(filtered_loans.GrossApproval)) AS BIGINT) AS "Total approved dollars",
            CAST(ROUND(MEDIAN(filtered_loans.GrossApproval)) AS BIGINT) AS "Median loan size"
        FROM filtered_loans
        LEFT JOIN industries USING (NaicsCode)
        GROUP BY filtered_loans.NaicsCode, industries.NaicsDescription
        ORDER BY "{metric}" DESC, Industry ASC
        LIMIT ?
        """,
        [*params, limit],
    ).pl()
    return rows, {"before_join": row_counts[0], "after_join": row_counts[1]}


def fetch_state_rankings(
    con: Any,
    filters: dict[str, Any],
    metric: str,
    limit: int,
) -> Any:
    if metric not in RANKING_METRICS or limit not in RANKING_LIMITS.values():
        raise ValueError("Choose a supported ranking metric and top-10 or top-20 limit.")

    where_clause, params = _where_clause(filters, include_states=False)
    return con.execute(
        f"""
        SELECT
            BorrState AS "Borrower state",
            COUNT(*) AS "Loan count",
            CAST(ROUND(SUM(GrossApproval)) AS BIGINT) AS "Total approved dollars",
            CAST(ROUND(MEDIAN(GrossApproval)) AS BIGINT) AS "Median loan size",
            COUNT(DISTINCT BankName) AS "Lender count"
        FROM loans
        WHERE {where_clause}
          AND BorrState IS NOT NULL
        GROUP BY BorrState
        ORDER BY "{metric}" DESC, "Borrower state" ASC
        LIMIT ?
        """,
        [*params, limit],
    ).pl()


def fetch_loan_size_distribution(con: Any, filters: dict[str, Any]) -> Any:
    where_clause, params = _where_clause(filters)
    return con.execute(
        f"""
        SELECT
            {LOAN_SIZE_BAND_CASE} AS "Approved loan amount band",
            COUNT(*) AS "Loan count",
            CAST(ROUND(SUM(GrossApproval)) AS BIGINT) AS "Total approved dollars"
        FROM loans
        WHERE {where_clause}
        GROUP BY 1
        ORDER BY MIN(GrossApproval)
        """,
        params,
    ).pl()


def fetch_lender_rankings(
    con: Any,
    filters: dict[str, Any],
    metric: str,
    limit: int,
) -> Any:
    if metric not in RANKING_METRICS or limit not in RANKING_LIMITS.values():
        raise ValueError("Choose a supported ranking metric and top-10 or top-20 limit.")

    where_clause, params = _where_clause(filters)
    return con.execute(
        f"""
        SELECT
            BankName AS Lender,
            COUNT(*) AS "Loan count",
            CAST(ROUND(SUM(GrossApproval)) AS BIGINT) AS "Total approved dollars",
            CAST(ROUND(MEDIAN(GrossApproval)) AS BIGINT) AS "Median loan size"
        FROM loans
        WHERE {where_clause}
          AND BankName IS NOT NULL
        GROUP BY BankName
        ORDER BY "{metric}" DESC, Lender ASC
        LIMIT ?
        """,
        [*params, limit],
    ).pl()


def run_market_overview(
    con: Any,
    filters: dict[str, Any],
    industry_metric: str,
    industry_limit: int,
    state_metric: str,
    state_limit: int,
    lender_metric: str,
    lender_limit: int,
) -> dict[str, Any]:
    error = validate_filters(filters)
    if error is not None:
        raise ValueError(error)

    industry_rankings, industry_join_counts = fetch_industry_rankings(
        con, filters, industry_metric, industry_limit
    )
    return {
        "summary": fetch_summary(con, filters),
        "industry_rankings": industry_rankings,
        "industry_join_counts": industry_join_counts,
        "state_rankings": fetch_state_rankings(
            con, filters, state_metric, state_limit
        ),
        "loan_size_distribution": fetch_loan_size_distribution(con, filters),
        "lender_rankings": fetch_lender_rankings(
            con, filters, lender_metric, lender_limit
        ),
    }
