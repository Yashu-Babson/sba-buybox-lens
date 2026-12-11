"""Build db/database.duckdb from the downloaded SBA 7(a) FOIA CSV.

Run with: uv run python db/build.py
"""

from pathlib import Path

import duckdb

DATA_DIR = Path(__file__).parent / "data"
CSV_PATH = DATA_DIR / "FOIA_7a_FY2020_Present.csv"
DB_PATH = Path(__file__).parent / "database.duckdb"

# Columns the app's plan actually needs: industry, state, lender, loan size,
# approval date/year, loan status, and the charge-off fields for that share.
LOAN_COLUMNS = [
    "NaicsCode",
    "BorrState",
    "BankName",
    "GrossApproval",
    "ApprovalDate",
    "ApprovalFY",
    "LoanStatus",
    "ChargeOffDate",
    "GrossChargeOffAmount",
]


def main() -> None:
    con = duckdb.connect(str(DB_PATH))
    # ? is a parameter placeholder, so the file path is never pasted into the SQL text.
    con.execute("CREATE OR REPLACE TABLE raw AS SELECT * FROM read_csv_auto(?)", [str(CSV_PATH)])

    raw_count = con.execute("SELECT COUNT(*) FROM raw").fetchone()[0]
    print(f"Raw CSV rows: {raw_count:,}")

    print("\n--- Missing values in key columns ---")
    for col in ["NaicsCode", "NaicsDescription", "BorrState", "GrossApproval", "BankName", "ApprovalDate", "LoanStatus"]:
        n_missing = con.execute(f"SELECT COUNT(*) FROM raw WHERE {col} IS NULL").fetchone()[0]
        print(f"{col}: {n_missing:,} missing")

    print("\n--- Fully duplicate rows (every column identical) ---")
    distinct_count = con.execute("SELECT COUNT(*) FROM (SELECT DISTINCT * FROM raw)").fetchone()[0]
    n_dupe_rows = raw_count - distinct_count
    print(f"{n_dupe_rows:,} rows are exact duplicates of another row.")
    print("Not removed: the file has no loan ID column, so there is no way to tell a")
    print("true duplicate from two different loans that happen to share every value.")

    print("\n--- NAICS descriptions that disagree for the same code ---")
    n_whitespace = con.execute("SELECT COUNT(*) FROM raw WHERE NaicsDescription <> TRIM(NaicsDescription)").fetchone()[0]
    print(f"{n_whitespace:,} rows had a NaicsDescription with extra leading/trailing spaces (trimmed before comparing).")
    conflicts = con.execute(
        """
        SELECT NaicsCode
        FROM raw
        WHERE NaicsDescription IS NOT NULL
        GROUP BY NaicsCode
        HAVING COUNT(DISTINCT TRIM(NaicsDescription)) > 1
        ORDER BY NaicsCode
        """
    ).fetchall()
    print(f"{len(conflicts):,} NAICS codes still have more than one distinct (trimmed) description.")
    for (code,) in conflicts:
        options = con.execute(
            """
            SELECT TRIM(NaicsDescription), COUNT(*) AS n
            FROM raw
            WHERE NaicsCode = ?
            GROUP BY 1
            ORDER BY n DESC
            """,
            [code],
        ).fetchall()
        chosen = options[0][0]
        print(f"  {code}: keeping '{chosen}' ({options[0][1]:,} rows); dropping {options[1:]}")

    # One row per NaicsCode. For each code, keep whichever trimmed description is
    # most common in the data; ties are broken alphabetically so the result is repeatable.
    con.execute(
        """
        CREATE OR REPLACE TABLE industries AS
        WITH description_counts AS (
            SELECT NaicsCode, TRIM(NaicsDescription) AS NaicsDescription, COUNT(*) AS n
            FROM raw
            WHERE NaicsDescription IS NOT NULL
            GROUP BY NaicsCode, TRIM(NaicsDescription)
        ),
        ranked AS (
            SELECT
                NaicsCode,
                NaicsDescription,
                ROW_NUMBER() OVER (
                    PARTITION BY NaicsCode ORDER BY n DESC, NaicsDescription ASC
                ) AS rank
            FROM description_counts
        )
        SELECT DISTINCT raw.NaicsCode, ranked.NaicsDescription
        FROM raw
        LEFT JOIN ranked ON raw.NaicsCode = ranked.NaicsCode AND ranked.rank = 1
        """
    )
    n_industries = con.execute("SELECT COUNT(*) FROM industries").fetchone()[0]
    n_industries_no_desc = con.execute("SELECT COUNT(*) FROM industries WHERE NaicsDescription IS NULL").fetchone()[0]
    print(f"\nindustries table: {n_industries:,} rows (one per NAICS code), {n_industries_no_desc:,} with no description available.")

    columns_sql = ", ".join(LOAN_COLUMNS)
    con.execute(f"CREATE OR REPLACE TABLE loans AS SELECT {columns_sql} FROM raw")
    n_loans = con.execute("SELECT COUNT(*) FROM loans").fetchone()[0]
    print(f"loans table: {n_loans:,} rows (no rows excluded, LoanStatus values kept exactly as in the source file).")

    # LEFT JOIN so a loan is kept even if its NaicsCode were ever missing from industries.
    n_joined = con.execute(
        "SELECT COUNT(*) FROM loans LEFT JOIN industries ON loans.NaicsCode = industries.NaicsCode"
    ).fetchone()[0]
    print(f"\nloans rows before join: {n_loans:,}")
    print(f"loans rows after joining to industries: {n_joined:,}")
    if n_joined == n_loans:
        print("Match: the join neither multiplied nor dropped loan rows.")
    else:
        print("MISMATCH: investigate before using this join.")

    # raw was only a staging table; the database should keep just loans and industries.
    con.execute("DROP TABLE raw")
    con.close()


if __name__ == "__main__":
    main()
