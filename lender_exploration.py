"""Parameterized SQL aggregates for lender profiles within a submitted segment."""

from typing import Any

from market_overview import LOAN_SIZE_BAND_CASE


def _segment_where(filters: dict[str, Any]) -> tuple[str, list[Any]]:
    conditions = []
    params: list[Any] = []

    industries = filters["industries"]
    if industries:
        conditions.append("loans.NaicsCode = ANY(?)")
        params.append(industries)

    states = filters["states"]
    if states:
        conditions.append("loans.BorrState = ANY(?)")
        params.append(states)

    minimum = filters["minimum"]
    maximum = filters["maximum"]
    if minimum is None or maximum is None:
        raise ValueError("Both submitted loan-range values are required.")
    if minimum > maximum:
        raise ValueError("The minimum loan amount must not exceed the maximum.")
    conditions.append("loans.GrossApproval BETWEEN ? AND ?")
    params.extend([minimum, maximum])

    return (" AND ".join(conditions) if conditions else "TRUE"), params


def _join_row_counts(con: Any, where_clause: str, params: list[Any]) -> dict[str, int]:
    row = con.execute(
        f"""
        WITH filtered_loans AS (
            SELECT loans.NaicsCode
            FROM loans
            WHERE {where_clause}
        ),
        joined_loans AS (
            SELECT filtered_loans.NaicsCode
            FROM filtered_loans
            JOIN industries ON filtered_loans.NaicsCode = industries.NaicsCode
        )
        SELECT
            (SELECT COUNT(*) FROM filtered_loans),
            (SELECT COUNT(*) FROM joined_loans)
        """,
        params,
    ).fetchone()
    counts = {"before_join": row[0], "after_join": row[1]}
    if counts["before_join"] != counts["after_join"]:
        raise RuntimeError(
            "The industry lookup join changed lender-profile loan rows "
            f"from {counts['before_join']} to {counts['after_join']}."
        )
    return counts


def fetch_lender_options(con: Any, filters: dict[str, Any]) -> dict[str, Any]:
    where_clause, params = _segment_where(filters)
    join_counts = _join_row_counts(con, where_clause, params)
    lenders = con.execute(
        f"""
        SELECT loans.BankName AS Lender, COUNT(*) AS "Loan count"
        FROM loans
        JOIN industries ON loans.NaicsCode = industries.NaicsCode
        WHERE {where_clause}
          AND loans.BankName IS NOT NULL
        GROUP BY loans.BankName
        ORDER BY "Loan count" DESC, Lender ASC
        """,
        params,
    ).pl()
    return {"lenders": lenders, "join_counts": join_counts}


def fetch_lender_profile(
    con: Any,
    filters: dict[str, Any],
    lender_name: str,
) -> dict[str, Any]:
    where_clause, params = _segment_where(filters)
    join_counts = _join_row_counts(con, where_clause, params)
    selected_params = [*params, lender_name]

    summary_row = con.execute(
        f"""
        SELECT
            COUNT(*) AS segment_count,
            COUNT(*) FILTER (WHERE loans.BankName = ?) AS lender_loan_count,
            SUM(loans.GrossApproval) FILTER (WHERE loans.BankName = ?)
                AS total_approved_dollars,
            MEDIAN(loans.GrossApproval) FILTER (WHERE loans.BankName = ?)
                AS median_approved_loan
        FROM loans
        JOIN industries ON loans.NaicsCode = industries.NaicsCode
        WHERE {where_clause}
        """,
        [lender_name, lender_name, lender_name, *params],
    ).fetchone()
    segment_count, lender_loan_count, total_approved, median_approved = summary_row

    industry_rankings = con.execute(
        f"""
        SELECT
            CAST(industries.NaicsCode AS VARCHAR) AS "NAICS code",
            COALESCE(industries.NaicsDescription, 'Unknown industry') AS Industry,
            COUNT(*) AS "Loan count",
            CAST(ROUND(SUM(loans.GrossApproval)) AS BIGINT)
                AS "Total approved dollars"
        FROM loans
        JOIN industries ON loans.NaicsCode = industries.NaicsCode
        WHERE {where_clause}
          AND loans.BankName = ?
        GROUP BY industries.NaicsCode, industries.NaicsDescription
        ORDER BY "Loan count" DESC, Industry ASC, "NAICS code" ASC
        LIMIT ?
        """,
        [*selected_params, 10],
    ).pl()

    state_rankings = con.execute(
        f"""
        SELECT
            COALESCE(loans.BorrState, 'Missing borrower state') AS "Borrower state",
            COUNT(*) AS "Loan count",
            CAST(ROUND(SUM(loans.GrossApproval)) AS BIGINT)
                AS "Total approved dollars"
        FROM loans
        JOIN industries ON loans.NaicsCode = industries.NaicsCode
        WHERE {where_clause}
          AND loans.BankName = ?
        GROUP BY loans.BorrState
        ORDER BY "Loan count" DESC, "Borrower state" ASC
        LIMIT ?
        """,
        [*selected_params, 10],
    ).pl()

    loan_sizes = con.execute(
        f"""
        SELECT
            {LOAN_SIZE_BAND_CASE} AS "Approved loan amount band",
            COUNT(*) AS "Loan count",
            CAST(ROUND(SUM(loans.GrossApproval)) AS BIGINT)
                AS "Total approved dollars"
        FROM loans
        JOIN industries ON loans.NaicsCode = industries.NaicsCode
        WHERE {where_clause}
          AND loans.BankName = ?
        GROUP BY 1
        ORDER BY MIN(loans.GrossApproval)
        """,
        selected_params,
    ).pl()

    status_breakdown = con.execute(
        f"""
        SELECT loans.LoanStatus AS "Status code", COUNT(*) AS "Loan count"
        FROM loans
        JOIN industries ON loans.NaicsCode = industries.NaicsCode
        WHERE {where_clause}
          AND loans.BankName = ?
        GROUP BY loans.LoanStatus
        ORDER BY "Loan count" DESC, loans.LoanStatus ASC NULLS LAST
        """,
        selected_params,
    ).pl()

    share = None
    if segment_count:
        share = lender_loan_count / segment_count

    return {
        "summary": {
            "segment_loan_count": segment_count,
            "loan_count": lender_loan_count,
            "total_approved_dollars": total_approved,
            "median_approved_loan": median_approved,
            "segment_share": share,
        },
        "industry_rankings": industry_rankings,
        "state_rankings": state_rankings,
        "loan_size_distribution": loan_sizes,
        "status_breakdown": status_breakdown,
        "join_counts": join_counts,
    }
