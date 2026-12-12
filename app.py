import marimo

__generated_with = "0.25.1"
app = marimo.App(width="medium")


@app.cell
def _():
    import altair as alt
    import duckdb
    import marimo as mo
    import os
    import polars as pl

    import requests
    from dotenv import load_dotenv
    from industry_comparison import (
        STATUS_LABELS as compare_status_labels,
        compare_industry,
    )

    from ai_filters import (
        OPENROUTER_MODEL,
        dollars_to_thousands,
        openrouter_error_message,
        suggest_filters,
        thousands_to_dollars,
    )

    load_dotenv()
    openrouter_api_key = os.getenv("OPENROUTER_API_KEY")

    return (
        OPENROUTER_MODEL,
        alt,
        compare_industry,
        compare_status_labels,
        dollars_to_thousands,
        duckdb,
        mo,
        openrouter_error_message,
        openrouter_api_key,
        pl,
        requests,
        suggest_filters,
        thousands_to_dollars,
    )


@app.cell
def _(mo):
    mo.md("""
    # SBA 7(a) Buybox lens

    Describe your target business for suggested filters, or choose the filters
    yourself to see how SBA 7(a) lending looks for that slice.
    """)
    return


@app.cell
def _(mo):
    mo.md("""
    ## Suggest filters with AI

    The suggestion is a starting point. Review and edit the NAICS codes, state,
    and loan range before applying it to the search.
    """)
    return


@app.cell
def _(mo):
    ai_request_form = mo.ui.text_area(
        label="Describe your target business in one sentence",
        placeholder="HVAC or plumbing services in Massachusetts, seeking an SBA loan around $3M.",
        rows=3,
        max_length=1000,
        full_width=True,
    ).form(
        submit_button_label="Suggest filters",
        bordered=False,
    )
    return (ai_request_form,)


@app.cell
def _(ai_request_form):
    ai_request_form
    return


@app.cell
def _(duckdb):
    # Read-only: this notebook only looks at db/database.duckdb, never writes to it.
    # Leave memory for Python and the web server on Render's 512 MB free instance.
    con = duckdb.connect(
        "db/database.duckdb",
        read_only=True,
        config={"memory_limit": "256MB", "threads": "1"},
    )

    industry_rows = con.execute(
        """
        SELECT NaicsCode, NaicsDescription
        FROM industries
        WHERE NaicsDescription IS NOT NULL
        ORDER BY NaicsDescription
        """
    ).fetchall()
    # dict maps the dropdown label a person reads to the NAICS code SQL needs.
    industry_options = {f"{desc} ({code})": code for code, desc in industry_rows}

    state_options = [
        row[0]
        for row in con.execute(
            "SELECT DISTINCT BorrState FROM loans WHERE BorrState IS NOT NULL ORDER BY BorrState"
        ).fetchall()
    ]

    min_amount, max_amount = con.execute(
        "SELECT MIN(GrossApproval), MAX(GrossApproval) FROM loans"
    ).fetchone()
    min_amount, max_amount = int(min_amount), int(max_amount)
    # the inputs are typed in thousands of dollars, so divide the dollar bounds by 1,000.
    min_amount_thousands = min_amount / 1000
    max_amount_thousands = max_amount / 1000
    return (
        con,
        industry_options,
        max_amount_thousands,
        min_amount_thousands,
        state_options,
    )


@app.cell
def _(ai_request_form, mo, openrouter_api_key, requests, state_options, suggest_filters, industry_options):
    ai_suggestion = None
    ai_error = None

    if ai_request_form.value is not None:
        description = ai_request_form.value.strip()
        if not description:
            ai_error = "Enter a sentence describing the business you want to buy."
        elif not openrouter_api_key:
            ai_error = (
                "OpenRouter is not configured. Add OPENROUTER_API_KEY to your local "
                ".env file or your Render environment settings."
            )
        else:
            industry_codes = list(industry_options.values())
            try:
                ai_suggestion = suggest_filters(
                    description,
                    openrouter_api_key,
                    industry_codes,
                    state_options,
                )
            except requests.RequestException as error:
                ai_error = openrouter_error_message(error)
            except ValueError as error:
                ai_error = str(error)

    if ai_error:
        ai_status = mo.callout(ai_error, kind="danger")
    elif ai_suggestion is not None:
        warnings = []
        if ai_suggestion["invalid_naics_codes"]:
            warnings.append(
                f"Ignored {len(ai_suggestion['invalid_naics_codes'])} NAICS code(s) not found in the database."
            )
        if ai_suggestion["invalid_state"] is not None:
            warnings.append("The suggested state is not in the database and was left unselected.")
        if warnings:
            ai_status = mo.callout(" ".join(warnings), kind="warn")
        else:
            ai_status = mo.callout(
                "Review or edit the suggested filters below, then apply them.",
                kind="success",
            )
    else:
        ai_status = None
    return ai_status, ai_suggestion


@app.cell
def _(ai_status, ai_suggestion, mo, OPENROUTER_MODEL):
    ai_status_items = []
    if ai_status is not None:
        ai_status_items.append(ai_status)
    if ai_suggestion is not None:
        ai_status_items.append(mo.md(f"Model: `{OPENROUTER_MODEL}`"))
    if ai_status_items:
        ai_status_display = mo.vstack(ai_status_items)
    else:
        ai_status_display = mo.md("")
    ai_status_display
    return


@app.cell
def _(mo):
    filter_mode, set_filter_mode = mo.state("manual")
    return filter_mode, set_filter_mode


@app.cell
def _(
    ai_suggestion,
    dollars_to_thousands,
    industry_options,
    max_amount_thousands,
    min_amount_thousands,
    mo,
    set_filter_mode,
    state_options,
):
    if ai_suggestion is not None:
        proposed_min_thousands = dollars_to_thousands(ai_suggestion["min_loan_amount"])
        proposed_max_thousands = dollars_to_thousands(ai_suggestion["max_loan_amount"])

        if proposed_min_thousands is None:
            proposed_min_thousands = min_amount_thousands
        if proposed_max_thousands is None:
            proposed_max_thousands = max_amount_thousands

        def activate_ai_filters(value):
            set_filter_mode("ai")

        ai_review_fields = mo.md(
            """
            {industries}

            {state}

            {minimum}

            {maximum}
            """
        ).batch(
            industries=mo.ui.multiselect(
                options=industry_options,
                value=ai_suggestion["naics_codes"],
                label="Suggested industries (NAICS)",
                full_width=True,
            ),
            state=mo.ui.dropdown(
                options=state_options,
                value=ai_suggestion["state"],
                allow_select_none=True,
                label="Suggested borrower state",
                full_width=True,
            ),
            minimum=mo.ui.number(
                start=0,
                step=0.001,
                value=proposed_min_thousands,
                label="Minimum loan amount (thousands of $)",
                full_width=True,
            ),
            maximum=mo.ui.number(
                start=0,
                step=0.001,
                value=proposed_max_thousands,
                label="Maximum loan amount (thousands of $)",
                full_width=True,
            ),
        )
        ai_review_form = ai_review_fields.form(
            submit_button_label="Apply suggested filters",
            on_change=activate_ai_filters,
        )
    else:
        ai_review_form = None
    return (ai_review_form,)


@app.cell
def _(ai_review_form):
    if ai_review_form is not None:
        ai_review_display = ai_review_form
    else:
        ai_review_display = None
    ai_review_display
    return


@app.cell
def _(mo, set_filter_mode, using_ai_filters):
    def use_manual_filters(_):
        set_filter_mode("manual")

    manual_filter_button = mo.ui.button(
        on_click=use_manual_filters,
        label="Use manual filters",
    )
    if using_ai_filters:
        filter_source_display = mo.hstack(
            [mo.md("**Filter source:** AI suggestions"), manual_filter_button]
        )
    else:
        filter_source_display = mo.md("**Filter source:** Manual filters")
    filter_source_display
    return (manual_filter_button,)


@app.cell
def _(mo):
    mo.md("""
    ## Filters
    """)
    return


@app.cell
def _(industry_options, max_amount_thousands, min_amount_thousands, mo, state_options):
    industry_filter = mo.ui.multiselect(
        options=industry_options,
        label="Industry (NAICS)",
    )
    state_filter = mo.ui.multiselect(
        options=state_options,
        label="Borrower state",
    )
    # step=0.001 lets a person type fractions of a thousand, i.e. precise to the dollar.
    min_amount_filter = mo.ui.number(
        start=0,
        step=0.001,
        value=min_amount_thousands,
        label="Minimum loan amount (thousands of $)",
        full_width=True,
    )
    max_amount_filter = mo.ui.number(
        start=0,
        step=0.001,
        value=max_amount_thousands,
        label="Maximum loan amount (thousands of $)",
        full_width=True,
    )
    return industry_filter, max_amount_filter, min_amount_filter, state_filter


@app.cell
def _(industry_filter, max_amount_filter, min_amount_filter, mo, state_filter):
    mo.hstack([industry_filter, state_filter, min_amount_filter, max_amount_filter])
    return


@app.cell
def _(max_amount_filter, min_amount_filter):
    manual_low_thousands = min_amount_filter.value
    manual_high_thousands = max_amount_filter.value

    manual_low_amount = manual_low_thousands * 1000 if manual_low_thousands is not None else None
    manual_high_amount = manual_high_thousands * 1000 if manual_high_thousands is not None else None
    return manual_high_amount, manual_low_amount


@app.cell
def _(
    ai_review_form,
    filter_mode,
    industry_filter,
    manual_high_amount,
    manual_low_amount,
    mo,
    state_filter,
    thousands_to_dollars,
):
    using_ai_filters = (
        filter_mode == "ai"
        and ai_review_form is not None
        and ai_review_form.value is not None
    )
    if using_ai_filters:
        review_values = ai_review_form.value
        selected_codes = list(review_values["industries"])
        selected_states = []
        if review_values["state"] is not None:
            selected_states.append(review_values["state"])
        ai_low_thousands = review_values["minimum"]
        ai_high_thousands = review_values["maximum"]
        low_amount = thousands_to_dollars(ai_low_thousands)
        high_amount = thousands_to_dollars(ai_high_thousands)
        amount_valid = (
            ai_low_thousands is not None
            and ai_high_thousands is not None
            and ai_low_thousands <= ai_high_thousands
        )
    else:
        selected_codes = list(industry_filter.value)
        selected_states = list(state_filter.value)
        amount_valid = (
            manual_low_amount is not None
            and manual_high_amount is not None
            and manual_low_amount <= manual_high_amount
        )
        low_amount = manual_low_amount
        high_amount = manual_high_amount

    if amount_valid:
        amount_error = None
        amount_range_caption = mo.md(
            f"Interpreted range: **\\${low_amount:,.0f}** to **\\${high_amount:,.0f}**."
        )
    else:
        amount_error = mo.callout(
            "Minimum loan amount must not be greater than the maximum loan amount.",
            kind="danger",
        )
        amount_range_caption = mo.md("Interpreted range: unavailable until the inputs are valid.")

    return (
        amount_error,
        amount_range_caption,
        amount_valid,
        high_amount,
        low_amount,
        selected_codes,
        selected_states,
        using_ai_filters,
    )


@app.cell
def _(amount_range_caption):
    amount_range_caption
    return


@app.cell
def _(amount_valid, high_amount, low_amount, selected_codes, selected_states):
    # Leaving a filter empty means "no restriction on that field", not "match nothing".
    conditions = []
    params = []

    if selected_codes:
        conditions.append("industries.NaicsCode = ANY(?)")
        params.append(selected_codes)

    if selected_states:
        conditions.append("loans.BorrState = ANY(?)")
        params.append(selected_states)

    if amount_valid:
        # BETWEEN is inclusive, so both the typed minimum and maximum amounts match.
        conditions.append("loans.GrossApproval BETWEEN ? AND ?")
        params.extend([low_amount, high_amount])

    where_clause = " AND ".join(conditions) if conditions else "TRUE"
    return params, where_clause


@app.cell
def _(amount_valid, con, params, where_clause):
    # loans joined to industries on NaicsCode; the join is 1:1 so no loan is
    # duplicated or dropped (checked when db/build.py built this database).
    if amount_valid:
        match_count = con.execute(
            f"""
            SELECT COUNT(*)
            FROM loans
            JOIN industries ON loans.NaicsCode = industries.NaicsCode
            WHERE {where_clause}
            """,
            params,
        ).fetchone()[0]
    else:
        match_count = None
    return (match_count,)


@app.cell
def _(con, match_count, params, where_clause):
    # All of these stay as small, already-aggregated SQL results; the full
    # loans table (400k+ rows) is never pulled into Python.
    if match_count:
        median_amount = con.execute(
            f"""
            SELECT MEDIAN(loans.GrossApproval)
            FROM loans
            JOIN industries ON loans.NaicsCode = industries.NaicsCode
            WHERE {where_clause}
            """,
            params,
        ).fetchone()[0]

        top_lenders = con.execute(
            f"""
            SELECT loans.BankName AS "Lender", COUNT(*) AS "Loan count"
            FROM loans
            JOIN industries ON loans.NaicsCode = industries.NaicsCode
            WHERE {where_clause}
            GROUP BY loans.BankName
            ORDER BY "Loan count" DESC
            LIMIT 10
            """,
            params,
        ).pl()

        status_counts = con.execute(
            f"""
            SELECT loans.LoanStatus AS "Status code", COUNT(*) AS "Loan count"
            FROM loans
            JOIN industries ON loans.NaicsCode = industries.NaicsCode
            WHERE {where_clause}
            GROUP BY loans.LoanStatus
            ORDER BY "Loan count" DESC
            """,
            params,
        ).pl()
    else:
        median_amount = None
        top_lenders = None
        status_counts = None
    return median_amount, status_counts, top_lenders


@app.cell
def _(amount_error, amount_valid, match_count, median_amount, mo):
    mo.stop(not amount_valid, amount_error)
    mo.stop(
        not match_count,
        mo.md("**No loans match these filters.** Try widening the loan amount range or clearing a filter."),
    )

    mo.md(
        f"""
        ## Results

        **{match_count:,} loans** match these filters.
        Median approved loan amount: **${median_amount:,.0f}**.

        Both numbers above include loans of every status recorded in this snapshot,
        including loans that were later **Cancelled** or **Charged off** — not just
        loans that paid in full. See the status breakdown below for how many loans
        fall into each category.
        """
    )
    return


@app.cell
def _(match_count, mo, status_counts, top_lenders):
    mo.stop(not match_count)

    STATUS_LABELS = {
        "P I F": "Paid in full",
        "CANCLD": "Cancelled",
        "CHGOFF": "Charged off",
        "COMMIT": "Undisbursed (committed)",
        "EXEMPT": "Exempt from disclosure (outcome not yet public)",
    }
    status_counts_display = status_counts.with_columns(
        status_counts["Status code"].replace(STATUS_LABELS).alias("Status")
    )

    mo.hstack(
        [
            mo.vstack([mo.md("**Top 10 lenders**"), top_lenders]),
            mo.vstack(
                [
                    mo.md("**Loan status counts**"),
                    status_counts_display[["Status", "Status code", "Loan count"]],
                ]
            ),
        ]
    )
    return


@app.cell
def _(alt, match_count, mo, top_lenders):
    mo.stop(not match_count)

    chart = (
        alt.Chart(top_lenders)
        .mark_bar()
        .encode(
            x=alt.X("Loan count:Q", title="Number of loans"),
            y=alt.Y("Lender:N", sort="-x", title="Lender"),
        )
        .properties(title="Top 10 lenders by loan count")
    )
    chart
    return


@app.cell
def _(mo):
    mo.md("""
    ---
    ## Compare two industries

    Choose two different NAICS industries and compare them using the same state
    and approved loan amount filters. Amounts are entered in thousands of dollars.

    All recorded loan statuses are included in each industry's loan count, median,
    and top-lender calculation, including cancelled and charged-off loans. The
    status breakdown shows every status recorded in the source data; these results
    are not limited to loans paid in full.
    """)
    return


@app.cell
def _(industry_options, max_amount_thousands, min_amount_thousands, mo, state_options):
    compare_industry_one = mo.ui.dropdown(
        options=industry_options,
        value=None,
        allow_select_none=True,
        searchable=True,
        label="First industry",
        full_width=True,
    )
    compare_industry_two = mo.ui.dropdown(
        options=industry_options,
        value=None,
        allow_select_none=True,
        searchable=True,
        label="Second industry",
        full_width=True,
    )
    compare_states = mo.ui.multiselect(
        options=state_options,
        label="Shared borrower state (leave empty for all states)",
        full_width=True,
    )
    compare_min_thousands = mo.ui.number(
        start=0,
        step=0.001,
        value=min_amount_thousands,
        label="Shared minimum loan amount (thousands of $)",
        full_width=True,
    )
    compare_max_thousands = mo.ui.number(
        start=0,
        step=0.001,
        value=max_amount_thousands,
        label="Shared maximum loan amount (thousands of $)",
        full_width=True,
    )
    mo.vstack(
        [
            mo.hstack([compare_industry_one, compare_industry_two]),
            compare_states,
            mo.hstack([compare_min_thousands, compare_max_thousands]),
        ]
    )
    return (
        compare_industry_one,
        compare_industry_two,
        compare_max_thousands,
        compare_min_thousands,
        compare_states,
    )


@app.cell
def _(
    compare_industry_one,
    compare_industry_two,
    compare_max_thousands,
    compare_min_thousands,
    compare_states,
    mo,
):
    compare_amounts_valid = (
        compare_min_thousands.value is not None
        and compare_max_thousands.value is not None
        and compare_min_thousands.value <= compare_max_thousands.value
    )
    compare_ready = (
        compare_industry_one.value is not None
        and compare_industry_two.value is not None
        and compare_industry_one.value != compare_industry_two.value
        and compare_amounts_valid
    )

    if compare_industry_one.value is None or compare_industry_two.value is None:
        compare_message = mo.callout(
            "Choose two industries to see their comparison.",
            kind="neutral",
        )
    elif compare_industry_one.value == compare_industry_two.value:
        compare_message = mo.callout(
            "Choose two different industries; the same industry cannot be compared against itself.",
            kind="warn",
        )
    elif not compare_amounts_valid:
        compare_message = mo.callout(
            "The minimum loan amount must not be greater than the maximum.",
            kind="danger",
        )
    else:
        compare_message = None

    compare_message
    return compare_ready,


@app.cell
def _(
    compare_industry_one,
    compare_industry_two,
    compare_max_thousands,
    compare_min_thousands,
    compare_ready,
    compare_states,
    compare_industry,
    con,
):
    if compare_ready:
        compare_one_result = compare_industry(
            con,
            compare_industry_one.value,
            list(compare_states.value),
            compare_min_thousands.value * 1000,
            compare_max_thousands.value * 1000,
        )
        compare_two_result = compare_industry(
            con,
            compare_industry_two.value,
            list(compare_states.value),
            compare_min_thousands.value * 1000,
            compare_max_thousands.value * 1000,
        )
    else:
        compare_one_result = None
        compare_two_result = None
    return compare_one_result, compare_two_result


@app.cell
def _(
    compare_industry_one,
    compare_industry_two,
    compare_one_result,
    compare_two_result,
    compare_status_labels,
    industry_options,
    mo,
):
    if compare_one_result is not None and compare_two_result is not None:
        compare_card_labels = {}
        for _label, _code in industry_options.items():
            compare_card_labels[_code] = _label

        def industry_card(label, result):
            if result["top_lender"] is None:
                top_lender_text = "Not available"
            else:
                top_lender_text = (
                    f"{result['top_lender']} ({result['top_lender_count']:,} loans)"
                )

            status_rows = []
            for status_code, status_count in result["status_breakdown"]:
                if status_code is None:
                    status_label = "Missing status"
                else:
                    status_label = compare_status_labels.get(status_code, status_code)
                status_rows.append(
                    {
                        "Recorded status": f"{status_label} ({status_code or 'NULL'})",
                        "Loan count": status_count,
                    }
                )

            if result["median_amount"] is None:
                median_text = "Not available"
            else:
                median_text = f"${result['median_amount']:,.0f}"

            panel_items = [
                mo.md(f"### {label}"),
                mo.ui.table(
                    [
                        {
                            "Measure": "Matching loans",
                            "Value": f"{result['loan_count']:,}",
                        },
                        {
                            "Measure": "Median approved loan",
                            "Value": median_text,
                        },
                        {
                            "Measure": "Top lender",
                            "Value": top_lender_text,
                        },
                    ],
                    selection=None,
                    show_download=False,
                    label="Summary",
                ),
                mo.md("**Loan status breakdown**"),
            ]

            if status_rows:
                panel_items.append(
                    mo.ui.table(
                        status_rows,
                        selection=None,
                        show_download=False,
                        label="Recorded status counts",
                    )
                )
            else:
                panel_items.append(
                    mo.callout(
                        "No loans match these shared filters.",
                        kind="neutral",
                    )
                )

            return mo.vstack(panel_items)

        compare_one_label = compare_card_labels[compare_industry_one.value]
        compare_two_label = compare_card_labels[compare_industry_two.value]
        compare_cards = mo.hstack(
            [
                industry_card(compare_one_label, compare_one_result),
                industry_card(compare_two_label, compare_two_result),
            ],
            widths="equal",
            align="start",
        )

        validation_rows = [
            {
                "Industry": compare_one_label,
                "Rows before join": compare_one_result["before_join_count"],
                "Rows after join": compare_one_result["after_join_count"],
            },
            {
                "Industry": compare_two_label,
                "Rows before join": compare_two_result["before_join_count"],
                "Rows after join": compare_two_result["after_join_count"],
            },
        ]
        compare_validation = mo.accordion(
            {
                "Technical validation: rows before and after the NAICS join": mo.ui.table(
                    validation_rows,
                    selection=None,
                    show_download=False,
                )
            }
        )
        compare_results_display = mo.vstack([compare_cards, compare_validation])
    else:
        compare_results_display = mo.md("")
    compare_results_display
    return


@app.cell
def _(
    alt,
    compare_industry_one,
    compare_industry_two,
    compare_one_result,
    compare_two_result,
    industry_options,
    pl,
):
    if compare_one_result is not None and compare_two_result is not None:
        compare_chart_labels = {}
        for _label, _code in industry_options.items():
            compare_chart_labels[_code] = _label

        compare_chart_data = pl.DataFrame(
            {
                "Industry": [
                    compare_chart_labels[compare_industry_one.value],
                    compare_chart_labels[compare_industry_two.value],
                ],
                "Loan count": [
                    compare_one_result["loan_count"],
                    compare_two_result["loan_count"],
                ],
            }
        )
        compare_chart = (
            alt.Chart(compare_chart_data)
            .mark_bar()
            .encode(
                x=alt.X(
                    "Loan count:Q",
                    title="Matching loan count",
                    scale=alt.Scale(domainMin=0),
                    axis=alt.Axis(tickMinStep=1, format="d"),
                ),
                y=alt.Y(
                    "Industry:N",
                    title="Industry",
                    sort="-x",
                    axis=alt.Axis(labelLimit=500),
                ),
                tooltip=["Industry:N", "Loan count:Q"],
            )
            .properties(
                title="Loan count by industry",
                width="container",
                height=300,
            )
        )
    else:
        compare_chart = None
    compare_chart
    return


if __name__ == "__main__":
    app.run()
