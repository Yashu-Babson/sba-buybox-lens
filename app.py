import marimo

__generated_with = "0.25.1"
app = marimo.App(width="full")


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
    from selection_controls import multi_choice_control
    from market_overview import (
        DATA_SNAPSHOT_DATE,
        run_market_overview,
        validate_filters,
    )

    load_dotenv()
    openrouter_api_key = os.getenv("OPENROUTER_API_KEY")

    return (
        OPENROUTER_MODEL,
        DATA_SNAPSHOT_DATE,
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
        multi_choice_control,
        run_market_overview,
        validate_filters,
    )


@app.cell
def _(mo):
    mo.Html("""
    <style>
      .sba-brand { color: #12324a; font-size: 2rem; line-height: 1.15; margin: 0; }
      .sba-brand strong { font-weight: 750; }
      .sba-brand span { color: #087e8b; font-weight: 400; }
      .sba-subtitle { color: #405968; font-size: 1.05rem; margin: 0.45rem 0 1.5rem; }
      .sba-stat-card { background: #f2f7f8; border: 1px solid #d5e4e7;
        border-top: 3px solid #087e8b; border-radius: 0.55rem; padding: 0.85rem 1rem; }
      .sba-stat-card p { color: #405968; font-size: 0.9rem; margin: 0; }
      .sba-stat-card strong { color: #12324a; display: block; font-size: 1.5rem;
        line-height: 1.35; margin-top: 0.2rem; }
      .sba-note { border-left: 3px solid #087e8b; color: #344f5e;
        padding: 0.45rem 0.75rem; }
      .sba-overview-title { color: #12324a; font-size: 1.65rem; font-weight: 750;
        margin: 0 0 0.15rem; }
      .sba-overview-title::after { background: #087e8b; border-radius: 2px;
        content: ""; display: block; height: 3px; margin-top: 0.45rem; width: 2.4rem; }
      .sba-overview-intro { color: #405968; margin: 0 0 0.75rem; }
      @media (max-width: 700px) {
        header[aria-label="SBA 7(a) Buybox Lens"] { padding-top: 3rem; }
        .sba-brand { font-size: 1.65rem; overflow-wrap: anywhere; }
        .sba-brand strong { white-space: nowrap; }
        .sba-stat-card { padding: 0.7rem; }
      }
    </style>
    <header aria-label="SBA 7(a) Buybox Lens">
      <h1 class="sba-brand"><strong>SBA 7(a)</strong> <span>Buybox Lens</span></h1>
      <p class="sba-subtitle">Explore SBA lending patterns by industry, state, lender, and loan size.</p>
    </header>
    """)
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
    min_approval_date, max_approval_date = con.execute(
        "SELECT MIN(ApprovalDate), MAX(ApprovalDate) FROM loans"
    ).fetchone()
    min_amount, max_amount = int(min_amount), int(max_amount)
    # the inputs are typed in thousands of dollars, so divide the dollar bounds by 1,000.
    min_amount_thousands = min_amount / 1000
    max_amount_thousands = max_amount / 1000
    return (
        con,
        industry_options,
        max_approval_date,
        max_amount_thousands,
        min_approval_date,
        min_amount_thousands,
        state_options,
    )


@app.cell
def _(
    max_approval_date,
    max_amount_thousands,
    min_approval_date,
    min_amount_thousands,
    mo,
    thousands_to_dollars,
):
    overview_default_filters = {
        "start_date": min_approval_date,
        "end_date": max_approval_date,
        "industries": [],
        "states": [],
        "minimum": thousands_to_dollars(min_amount_thousands),
        "maximum": thousands_to_dollars(max_amount_thousands),
    }
    overview_applied_filters, set_overview_applied_filters = mo.state(
        overview_default_filters
    )
    overview_dates, set_overview_dates = mo.state(
        (min_approval_date, max_approval_date), allow_self_loops=True
    )
    overview_industries, set_overview_industries = mo.state(
        [], allow_self_loops=True
    )
    overview_states, set_overview_states = mo.state(
        [], allow_self_loops=True
    )
    overview_minimum, set_overview_minimum = mo.state(
        min_amount_thousands, allow_self_loops=True
    )
    overview_maximum, set_overview_maximum = mo.state(
        max_amount_thousands, allow_self_loops=True
    )
    overview_update_error, set_overview_update_error = mo.state(None)
    return (
        overview_applied_filters,
        overview_dates,
        overview_default_filters,
        overview_industries,
        overview_maximum,
        overview_minimum,
        overview_states,
        overview_update_error,
        set_overview_applied_filters,
        set_overview_dates,
        set_overview_industries,
        set_overview_maximum,
        set_overview_minimum,
        set_overview_states,
        set_overview_update_error,
    )


@app.cell
def _(
    industry_options,
    max_approval_date,
    max_amount_thousands,
    min_approval_date,
    min_amount_thousands,
    mo,
    multi_choice_control,
    overview_dates,
    overview_industries,
    overview_maximum,
    overview_minimum,
    overview_states,
    set_overview_applied_filters,
    set_overview_dates,
    set_overview_industries,
    set_overview_maximum,
    set_overview_minimum,
    set_overview_states,
    set_overview_update_error,
    overview_default_filters,
    state_options,
    thousands_to_dollars,
    validate_filters,
):
    def update_dates(value):
        set_overview_dates(value)

    def apply_overview(_):
        draft_filters = {
            "start_date": overview_dates()[0],
            "end_date": overview_dates()[1],
            "industries": list(overview_industries()),
            "states": list(overview_states()),
            "minimum": thousands_to_dollars(overview_minimum()),
            "maximum": thousands_to_dollars(overview_maximum()),
        }
        error = validate_filters(draft_filters)
        set_overview_update_error(error)
        if error is None:
            set_overview_applied_filters(draft_filters)

    def reset_overview(_):
        set_overview_dates((min_approval_date, max_approval_date))
        set_overview_industries([])
        set_overview_states([])
        set_overview_minimum(min_amount_thousands)
        set_overview_maximum(max_amount_thousands)
        set_overview_update_error(None)
        set_overview_applied_filters(dict(overview_default_filters))

    overview_date_input = mo.ui.date_range(
        start=min_approval_date,
        stop=max_approval_date,
        value=overview_dates(),
        label="Approval date range",
        full_width=True,
        on_change=update_dates,
    )
    overview_industry_control = multi_choice_control(
        mo,
        industry_options,
        overview_industries,
        set_overview_industries,
        "industry",
        "Selected industries (empty means all)",
    )
    overview_state_control = multi_choice_control(
        mo,
        state_options,
        overview_states,
        set_overview_states,
        "borrower state",
        "Selected borrower states (empty means all)",
    )
    overview_minimum_input = mo.ui.number(
        start=0,
        stop=max_amount_thousands,
        step=0.001,
        value=overview_minimum(),
        label="Minimum approved loan amount (thousands of $)",
        full_width=True,
        on_change=set_overview_minimum,
    )
    overview_maximum_input = mo.ui.number(
        start=0,
        stop=max_amount_thousands,
        step=0.001,
        value=overview_maximum(),
        label="Maximum approved loan amount (thousands of $)",
        full_width=True,
        on_change=set_overview_maximum,
    )
    overview_update_button = mo.ui.button(
        on_click=apply_overview,
        label="Update overview",
        kind="success",
    )
    overview_reset_button = mo.ui.button(
        on_click=reset_overview,
        label="Reset filters",
    )
    industry_metric_input = mo.ui.radio(
        options=["Loan count", "Total approved dollars"],
        value="Loan count",
        inline=True,
        label="Rank by",
    )
    industry_limit_input = mo.ui.radio(
        options=["10", "20"],
        value="10",
        inline=True,
        label="Show",
    )
    state_metric_input = mo.ui.radio(
        options=["Loan count", "Total approved dollars"],
        value="Loan count",
        inline=True,
        label="Rank by",
    )
    state_limit_input = mo.ui.radio(
        options=["10", "20"],
        value="10",
        inline=True,
        label="Show",
    )
    lender_metric_input = mo.ui.radio(
        options=["Loan count", "Total approved dollars"],
        value="Loan count",
        inline=True,
        label="Rank by",
    )
    lender_limit_input = mo.ui.radio(
        options=["10", "20"],
        value="10",
        inline=True,
        label="Show",
    )
    overview_controls = mo.vstack(
        [
            mo.md("### Market overview filters"),
            mo.md(
                "These controls affect Part 1 only. Optional—start with the national picture, then narrow your view."
            ),
            overview_date_input,
            overview_industry_control,
            overview_state_control,
            mo.hstack(
                [overview_minimum_input, overview_maximum_input],
                widths="equal",
                wrap=True,
            ),
            mo.hstack([overview_update_button, overview_reset_button]),
        ],
        gap=0.25,
    )
    return (
        industry_limit_input,
        industry_metric_input,
        lender_limit_input,
        lender_metric_input,
        overview_controls,
        state_limit_input,
        state_metric_input,
    )


@app.cell
def _(mo, overview_controls):
    mo.sidebar(overview_controls, width="24rem")
    return


@app.cell
def _(
    industry_options,
    overview_applied_filters,
    overview_dates,
    overview_industries,
    overview_maximum,
    overview_minimum,
    overview_states,
    overview_update_error,
    mo,
    thousands_to_dollars,
):
    applied_overview_filters = overview_applied_filters()
    draft_overview_filters = {
        "start_date": overview_dates()[0],
        "end_date": overview_dates()[1],
        "industries": list(overview_industries()),
        "states": list(overview_states()),
        "minimum": thousands_to_dollars(overview_minimum()),
        "maximum": thousands_to_dollars(overview_maximum()),
    }
    industry_labels_by_code = {
        code: label for label, code in industry_options.items()
    }
    applied_industry_labels = []
    for code in applied_overview_filters["industries"]:
        applied_industry_labels.append(
            industry_labels_by_code.get(code, str(code))
        )
    applied_industries_text = (
        ", ".join(applied_industry_labels) if applied_industry_labels else "All"
    )
    applied_states_text = (
        ", ".join(applied_overview_filters["states"])
        if applied_overview_filters["states"]
        else "All"
    )
    applied_filters_display = mo.md(
        f"""
        **Applied filters:** Approval dates {applied_overview_filters["start_date"]:%Y-%m-%d}
        to {applied_overview_filters["end_date"]:%Y-%m-%d}; industries
        {applied_industries_text}; borrower states {applied_states_text};
        approved loan amounts ${applied_overview_filters["minimum"]:,.0f}
        to ${applied_overview_filters["maximum"]:,.0f}.

        **Data snapshot:** {DATA_SNAPSHOT_DATE:%Y-%m-%d}.
        """
    )
    if overview_update_error() is not None:
        overview_filter_notice = mo.callout(
            overview_update_error(), kind="danger"
        )
    elif draft_overview_filters != applied_overview_filters:
        overview_filter_notice = mo.callout(
            "Filters changed—click Update overview.", kind="warn"
        )
    else:
        overview_filter_notice = mo.md("")
    overview_filter_context = mo.vstack(
        [applied_filters_display, overview_filter_notice]
    )
    return (overview_filter_context,)


@app.cell
def _(
    con,
    industry_limit_input,
    industry_metric_input,
    lender_limit_input,
    lender_metric_input,
    overview_applied_filters,
    run_market_overview,
    state_limit_input,
    state_metric_input,
):
    overview_results = run_market_overview(
        con,
        overview_applied_filters(),
        industry_metric_input.value,
        int(industry_limit_input.value),
        state_metric_input.value,
        int(state_limit_input.value),
        lender_metric_input.value,
        int(lender_limit_input.value),
    )
    if (
        overview_results["industry_join_counts"]["before_join"]
        != overview_results["industry_join_counts"]["after_join"]
    ):
        raise RuntimeError(
            "The industry lookup join changed the number of matching loans."
        )
    return (overview_results,)


@app.cell
def _(
    alt,
    DATA_SNAPSHOT_DATE,
    industry_metric_input,
    industry_limit_input,
    lender_metric_input,
    lender_limit_input,
    mo,
    overview_filter_context,
    overview_results,
    state_limit_input,
    state_metric_input,
):
    def compact_dollars(value):
        if value is None:
            return "—"
        if abs(value) >= 1_000_000_000:
            return f"${value / 1_000_000_000:.1f}B"
        if abs(value) >= 1_000_000:
            return f"${value / 1_000_000:.1f}M"
        if abs(value) >= 1_000:
            return f"${value / 1_000:.0f}K"
        return f"${value:,.0f}"

    overview_summary = overview_results["summary"]
    overview_summary_cards = mo.Html(
        f"""
        <section aria-label="National lending summary" style="display:grid;
          grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:0.8rem">
          <article class="sba-stat-card"><p>Loans</p><strong>{overview_summary["loan_count"]:,}</strong></article>
          <article class="sba-stat-card"><p>Total approved dollars</p><strong>{compact_dollars(overview_summary["total_approved"])}</strong></article>
          <article class="sba-stat-card"><p>Median approved loan</p><strong>{compact_dollars(overview_summary["median_approved"])}</strong></article>
          <article class="sba-stat-card"><p>Distinct lenders</p><strong>{overview_summary["lender_count"]:,}</strong></article>
        </section>
        """
    )
    if overview_summary["loan_count"] == 0:
        overview_empty_message = mo.callout(
            "No loans match the applied overview filters. Change the filters and click Update overview.",
            kind="neutral",
        )
    else:
        overview_empty_message = mo.md("")

    industry_rankings = overview_results["industry_rankings"]
    state_rankings = overview_results["state_rankings"]
    lender_rankings = overview_results["lender_rankings"]
    loan_size_distribution = overview_results["loan_size_distribution"]
    ranking_metrics = {
        "Loan count": ("Loan count", "Number of loans", None),
        "Total approved dollars": (
            "Total approved dollars",
            "Approved dollars",
            alt.Axis(format="$,.2s"),
        ),
    }
    industry_metric = industry_metric_input.value
    industry_field, industry_axis_title, industry_axis = ranking_metrics[industry_metric]
    state_metric = state_metric_input.value
    state_field, state_axis_title, state_axis = ranking_metrics[state_metric]
    lender_metric = lender_metric_input.value
    lender_field, lender_axis_title, lender_axis = ranking_metrics[lender_metric]

    chart_style = {
        "axis": {"labelColor": "#344f5e", "titleColor": "#12324a", "labelFontSize": 12},
        "view": {"stroke": None},
        "title": {"color": "#12324a", "fontSize": 16},
    }
    industry_tooltips = [
        alt.Tooltip("NAICS code:Q", title="NAICS code", format="d"),
        alt.Tooltip("Industry:N", title="Industry"),
        alt.Tooltip("Loan count:Q", title="Loan count", format=","),
        alt.Tooltip(
            "Total approved dollars:Q",
            title="Total approved dollars",
            format="$,.0f",
        ),
        alt.Tooltip(
            "Median loan size:Q", title="Median loan size", format="$,.0f"
        ),
    ]
    industry_chart = (
        alt.Chart(industry_rankings)
        .mark_bar(color="#12324a")
        .encode(
            x=alt.X(f"{industry_field}:Q", title=industry_axis_title, axis=industry_axis),
            y=alt.Y("Industry:N", sort="-x", title=None, axis=alt.Axis(labelLimit=420)),
            tooltip=industry_tooltips,
        )
        .properties(
            title=f"Industry ranking by {industry_metric.lower()}",
            width="container",
            height=max(240, industry_rankings.height * 24),
            description="Horizontal bar chart of the top selected industry rankings.",
        )
        .configure(**chart_style)
    )
    industry_panel = mo.vstack(
        [
            industry_chart if not industry_rankings.is_empty() else mo.md("No industry ranking rows match these filters."),
            mo.hstack([industry_metric_input, industry_limit_input], wrap=True),
            mo.accordion({"Detailed industry ranking": industry_rankings}),
        ]
    )

    state_chart = (
        alt.Chart(state_rankings)
        .mark_bar(color="#087e8b")
        .encode(
            x=alt.X(f"{state_field}:Q", title=state_axis_title, axis=state_axis),
            y=alt.Y("Borrower state:N", sort="-x", title=None),
            tooltip=[
                alt.Tooltip("Borrower state:N", title="Borrower state"),
                alt.Tooltip("Loan count:Q", title="Loan count", format=","),
                alt.Tooltip(
                    "Total approved dollars:Q",
                    title="Total approved dollars",
                    format="$,.0f",
                ),
                alt.Tooltip(
                    "Median loan size:Q", title="Median loan size", format="$,.0f"
                ),
                alt.Tooltip("Lender count:Q", title="Lender count", format=","),
            ],
        )
        .properties(
            title=f"Across all borrower states by {state_metric.lower()}",
            width="container",
            height=max(240, state_rankings.height * 24),
            description="Horizontal bar chart comparing all borrower states.",
        )
        .configure(**chart_style)
    )
    state_panel = mo.vstack(
        [
            state_chart if not state_rankings.is_empty() else mo.md("No state ranking rows match these filters."),
            mo.md("Across all borrower states: retains industry, date, and loan-range filters, but ignores the selected borrower states."),
            mo.hstack([state_metric_input, state_limit_input], wrap=True),
            mo.accordion({"Detailed state ranking": state_rankings}),
        ]
    )

    size_chart = (
        alt.Chart(loan_size_distribution)
        .mark_bar(color="#087e8b")
        .encode(
            x=alt.X("Loan count:Q", title="Number of loans", axis=alt.Axis(tickMinStep=1, format="d")),
            y=alt.Y("Approved loan amount band:N", sort=[
                "Under $150,000",
                "$150,000 to under $350,000",
                "$350,000 to under $750,000",
                "$750,000 to under $1,500,000",
                "$1,500,000 to under $3,000,000",
                "$3,000,000 and over",
            ], title=None),
            tooltip=[
                alt.Tooltip(
                    "Approved loan amount band:N",
                    title="Approved loan amount band",
                ),
                alt.Tooltip("Loan count:Q", title="Loan count", format=","),
                alt.Tooltip(
                    "Total approved dollars:Q",
                    title="Total approved dollars",
                    format="$,.0f",
                ),
            ],
        )
        .properties(
            title="Loan-size distribution",
            width="container",
            height=240,
            description="Horizontal bar chart of loans grouped into non-overlapping dollar bands.",
        )
        .configure(**chart_style)
    )
    size_panel = mo.vstack(
        [
            size_chart if not loan_size_distribution.is_empty() else mo.md("No loan-size bands match these filters."),
            mo.accordion({"Detailed loan-size distribution": loan_size_distribution}),
        ],
        gap=0.35,
    )

    lender_chart = (
        alt.Chart(lender_rankings)
        .mark_bar(color="#12324a")
        .encode(
            x=alt.X(f"{lender_field}:Q", title=lender_axis_title, axis=lender_axis),
            y=alt.Y("Lender:N", sort="-x", title=None, axis=alt.Axis(labelLimit=420)),
            tooltip=[
                alt.Tooltip("Lender:N", title="Lender"),
                alt.Tooltip("Loan count:Q", title="Loan count", format=","),
                alt.Tooltip(
                    "Total approved dollars:Q",
                    title="Total approved dollars",
                    format="$,.0f",
                ),
                alt.Tooltip(
                    "Median loan size:Q", title="Median loan size", format="$,.0f"
                ),
            ],
        )
        .properties(
            title=f"Lender ranking by {lender_metric.lower()}",
            width="container",
            height=max(240, lender_rankings.height * 24),
            description="Horizontal bar chart of the top selected lender rankings.",
        )
        .configure(**chart_style)
    )
    lender_panel = mo.vstack(
        [
            lender_chart if not lender_rankings.is_empty() else mo.md("No lender ranking rows match these filters."),
            mo.hstack([lender_metric_input, lender_limit_input], wrap=True),
            mo.accordion({"Detailed lender ranking": lender_rankings}),
        ]
    )
    overview_tabs = mo.ui.tabs(
        {
            "Industries": industry_panel,
            "States": state_panel,
            "Loan sizes": size_panel,
            "Lenders": lender_panel,
        },
        value="Industries",
        label="Market overview breakdown",
    )
    exact_median = "—"
    if overview_summary["median_approved"] is not None:
        exact_median = f'${overview_summary["median_approved"]:,.0f}'
    exact_summary_details = mo.accordion(
        {
            "Exact summary values": mo.md(
                f"""
                - Total approved dollars: **${overview_summary["total_approved"]:,.0f}**
                - Median approved loan: **{exact_median}**
                - Data snapshot: **{DATA_SNAPSHOT_DATE:%Y-%m-%d}**
                """
            )
        }
    )
    join_counts = overview_results["industry_join_counts"]
    about_data = mo.accordion(
        {
            "About the data": mo.md(
                f"""
                The overview uses the SBA 7(a) FOIA database snapshot dated
                **{DATA_SNAPSHOT_DATE:%Y-%m-%d}**. All recorded statuses are
                included: paid in full (`P I F`), cancelled (`CANCLD`), charged
                off (`CHGOFF`), committed (`COMMIT`), and exempt (`EXEMPT`).

                Lenders are counted by the exact source `BankName`; different
                names for one institution count separately. Industry descriptions
                are attached using a left join on NAICS code. For these applied
                filters, the row count was **{join_counts["before_join"]:,} before**
                and **{join_counts["after_join"]:,} after** that join. A differing
                count stops the overview rather than silently changing the results.

                State rankings compare all borrower states, retaining applied
                industry, date, and loan-amount filters but ignoring selected
                states. Loan-size bands do not overlap: under $150,000; $150,000
                to under $350,000; $350,000 to under $750,000; $750,000 to under
                $1,500,000; $1,500,000 to under $3,000,000; and $3,000,000 or more.
                These records describe lending activity, not approval odds,
                lender preference, or industry attractiveness. State totals also
                reflect market size.
                """
            )
        }
    )
    overview_notice = mo.md(
        '<p class="sba-note">Includes all recorded loan statuses. These figures describe lending activity, not approval odds.</p>'
    )
    overview_display = mo.vstack(
        [
            mo.Html(
                '<h2 class="sba-overview-title">01 · Market overview.</h2>'
                '<p class="sba-overview-intro">Start with the national picture, then narrow your view. Empty industry or borrower-state selections mean <strong>all</strong>.</p>'
            ),
            overview_summary_cards,
            overview_notice,
            overview_empty_message,
            overview_filter_context,
            overview_tabs,
            exact_summary_details,
            about_data,
        ],
        gap=0.35,
    )
    overview_display
    return compact_dollars, overview_tabs


@app.cell
def _(mo):
    mo.md("""
    <hr style="border:0;border-top:1px solid #d5e4e7;margin:2.5rem 0 2rem">
    ## 02 · Explore your financing landscape.

    Describe a business you’re considering—or choose your own filters—to discover recorded lending activity in that segment.

    ### Describe your target business
    """)
    return


@app.cell
def _(mo):
    search_request, set_search_request = mo.state(None)
    search_draft_changed, set_search_draft_changed = mo.state(False)
    ai_description, set_ai_description = mo.state(
        "", allow_self_loops=True
    )
    return (
        ai_description,
        search_draft_changed,
        search_request,
        set_ai_description,
        set_search_draft_changed,
        set_search_request,
    )


@app.cell
def _(ai_description, mo, set_ai_description, set_search_draft_changed):
    def mark_search_draft_changed(_):
        set_search_draft_changed(True)

    def fill_example_one(_):
        set_ai_description(
            "A plumbing and HVAC services business in Massachusetts seeking an SBA loan between $2 million and $4 million."
        )
        set_search_draft_changed(True)

    def fill_example_two(_):
        set_ai_description(
            "A small manufacturing business in California seeking an SBA loan around $1 million."
        )
        set_search_draft_changed(True)

    ai_request_form = mo.ui.text_area(
        value=ai_description(),
        label="Describe your target business in one sentence",
        placeholder="HVAC or plumbing services in Massachusetts, seeking an SBA loan around $3M.",
        rows=3,
        max_length=1000,
        full_width=True,
        on_change=set_ai_description,
    ).form(
        submit_button_label="Find relevant filters",
        bordered=False,
        on_change=mark_search_draft_changed,
    )
    example_one_button = mo.ui.button(
        on_click=fill_example_one,
        label="Plumbing & HVAC in Massachusetts",
    )
    example_two_button = mo.ui.button(
        on_click=fill_example_two,
        label="Manufacturing in California",
    )
    example_buttons = mo.hstack(
        [example_one_button, example_two_button],
        wrap=True,
    )
    description_panel = mo.vstack(
        [
            ai_request_form,
            mo.md("**Examples — choose one to fill the description:**"),
            example_buttons,
        ],
        gap=0.35,
    ).style(
        {
            "background-color": "#f2f7f8",
            "border": "1px solid #d5e4e7",
            "border-radius": "0.55rem",
            "padding": "1rem",
        }
    )
    return (
        ai_request_form,
        description_panel,
        example_one_button,
        example_two_button,
    )


@app.cell
def _(description_panel):
    description_panel
    return


@app.cell
def _(mo):
    manual_industries, set_manual_industries = mo.state(
        [], allow_self_loops=True
    )
    manual_states, set_manual_states = mo.state([], allow_self_loops=True)
    ai_industries, set_ai_industries = mo.state([], allow_self_loops=True)
    ai_states, set_ai_states = mo.state([], allow_self_loops=True)
    return (
        ai_industries,
        ai_states,
        set_ai_industries,
        set_ai_states,
        manual_industries,
        manual_states,
        set_manual_industries,
        set_manual_states,
    )


@app.cell
def _(
    ai_request_form,
    mo,
    openrouter_api_key,
    requests,
    set_search_draft_changed,
    set_ai_industries,
    set_ai_states,
    state_options,
    suggest_filters,
    industry_options,
):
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
                set_ai_industries(list(ai_suggestion["naics_codes"]))
                set_search_draft_changed(True)
                suggested_states = []
                if ai_suggestion["state"] is not None:
                    suggested_states.append(ai_suggestion["state"])
                set_ai_states(suggested_states)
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
                "Review or edit the suggested filters below, then apply them to explore this segment.",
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
def _(
    ai_suggestion,
    dollars_to_thousands,
    industry_options,
    max_amount_thousands,
    min_amount_thousands,
    ai_industries,
    ai_states,
    mo,
    search_draft_changed,
    set_search_request,
    set_search_draft_changed,
    set_ai_industries,
    set_ai_states,
    state_options,
):
    if ai_suggestion is not None:
        proposed_min_thousands = dollars_to_thousands(ai_suggestion["min_loan_amount"])
        proposed_max_thousands = dollars_to_thousands(ai_suggestion["max_loan_amount"])

        if proposed_min_thousands is None:
            proposed_min_thousands = min_amount_thousands
        if proposed_max_thousands is None:
            proposed_max_thousands = max_amount_thousands

        def mark_ai_filters_changed(_value):
            set_search_draft_changed(True)

        def set_ai_industries_and_mark(values):
            set_ai_industries(values)
            set_search_draft_changed(True)

        def set_ai_states_and_mark(values):
            set_ai_states(values)
            set_search_draft_changed(True)

        ai_minimum_filter = mo.ui.number(
            start=0,
            step=0.001,
            value=proposed_min_thousands,
            label="Minimum loan amount (thousands of $)",
            full_width=True,
            on_change=mark_ai_filters_changed,
        )
        ai_maximum_filter = mo.ui.number(
            start=0,
            step=0.001,
            value=proposed_max_thousands,
            label="Maximum loan amount (thousands of $)",
            full_width=True,
            on_change=mark_ai_filters_changed,
        )

        def apply_ai_filters(_):
            set_search_request(
                {
                    "source": "AI",
                    "industries": list(ai_industries()),
                    "states": list(ai_states()),
                    "minimum": ai_minimum_filter.value,
                    "maximum": ai_maximum_filter.value,
                }
            )
            set_search_draft_changed(False)

        ai_industry_control = multi_choice_control(
            mo,
            industry_options,
            ai_industries,
            set_ai_industries_and_mark,
            "industry",
            "Selected industries",
        )
        ai_state_control = multi_choice_control(
            mo,
            state_options,
            ai_states,
            set_ai_states_and_mark,
            "borrower state",
            "Selected borrower states",
        )
        ai_review_fields = mo.vstack(
            [
                mo.md("### Review your search"),
                ai_industry_control,
                ai_state_control,
                ai_minimum_filter,
                ai_maximum_filter,
            ]
        )
        ai_apply_button = mo.ui.button(
            on_click=apply_ai_filters,
            label="Apply filters and explore",
            kind="success",
            full_width=True,
        )
        ai_review_display = mo.vstack(
            [ai_review_fields, ai_apply_button],
            gap=0.4,
        )
    else:
        ai_review_display = None
    return (ai_review_display,)


@app.cell
def _(ai_review_display, mo):
    review_items = []
    if ai_review_display is not None:
        review_items.append(ai_review_display)
    review_items.append(mo.md('[Or choose filters yourself](#manual-filters)'))
    mo.vstack(review_items, gap=0.4)
    return


@app.cell
def _(mo):
    mo.Html('<h3 id="manual-filters">Or choose filters yourself</h3>')
    return


@app.cell
def _(
    industry_options,
    max_amount_thousands,
    min_amount_thousands,
    manual_industries,
    manual_states,
    multi_choice_control,
    mo,
    set_search_request,
    set_search_draft_changed,
    set_manual_industries,
    set_manual_states,
    state_options,
):
    def mark_manual_filters_changed(_value):
        set_search_draft_changed(True)

    minimum_filter = mo.ui.number(
        start=0,
        step=0.001,
        value=min_amount_thousands,
        label="Minimum loan amount (thousands of $)",
        full_width=True,
        on_change=mark_manual_filters_changed,
    )
    maximum_filter = mo.ui.number(
        start=0,
        step=0.001,
        value=max_amount_thousands,
        label="Maximum loan amount (thousands of $)",
        full_width=True,
        on_change=mark_manual_filters_changed,
    )

    def set_manual_industries_and_mark(values):
        set_manual_industries(values)
        set_search_draft_changed(True)

    def set_manual_states_and_mark(values):
        set_manual_states(values)
        set_search_draft_changed(True)

    def submit_manual_search(_):
        set_search_request(
            {
                "source": "manual",
                "industries": list(manual_industries()),
                "states": list(manual_states()),
                "minimum": minimum_filter.value,
                "maximum": maximum_filter.value,
            }
        )
        set_search_draft_changed(False)

    industry_control = multi_choice_control(
        mo,
        industry_options,
        manual_industries,
        set_manual_industries_and_mark,
        "industry",
        "Selected industries",
    )
    state_control = multi_choice_control(
        mo,
        state_options,
        manual_states,
        set_manual_states_and_mark,
        "borrower state",
        "Selected borrower states",
    )
    manual_filter_fields = mo.vstack(
        [
            industry_control,
            state_control,
            minimum_filter,
            maximum_filter,
        ]
    )
    manual_search_button = mo.ui.button(
        on_click=submit_manual_search,
        label="Explore this segment",
        kind="success",
        full_width=True,
    )
    manual_filter_display = mo.vstack(
        [manual_filter_fields, manual_search_button], gap=0.4
    )
    manual_filter_display
    return (
        manual_search_button,
        minimum_filter,
        maximum_filter,
        industry_control,
        state_control,
        set_manual_industries_and_mark,
        set_manual_states_and_mark,
    )


@app.cell
def _(
    search_request,
    mo,
    thousands_to_dollars,
):
    active_search_request = search_request()
    search_submitted = active_search_request is not None
    if search_submitted:
        selected_codes = active_search_request["industries"]
        selected_states = active_search_request["states"]
        low_thousands = active_search_request["minimum"]
        high_thousands = active_search_request["maximum"]
        low_amount = thousands_to_dollars(low_thousands)
        high_amount = thousands_to_dollars(high_thousands)
        amount_valid = (
            low_thousands is not None
            and high_thousands is not None
            and low_thousands <= high_thousands
        )
    else:
        selected_codes = []
        selected_states = []
        low_amount = None
        high_amount = None
        amount_valid = False

    if not search_submitted:
        amount_error = None
        amount_range_caption = mo.md("")
    elif amount_valid:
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
        search_submitted,
        selected_codes,
        selected_states,
    )


@app.cell
def _(amount_valid, high_amount, low_amount, search_submitted, selected_codes, selected_states):
    # Leaving a filter empty means "no restriction on that field", not "match nothing".
    conditions = []
    params = []

    if search_submitted and selected_codes:
        conditions.append("industries.NaicsCode = ANY(?)")
        params.append(selected_codes)

    if search_submitted and selected_states:
        conditions.append("loans.BorrState = ANY(?)")
        params.append(selected_states)

    if search_submitted and amount_valid:
        # BETWEEN is inclusive, so both the typed minimum and maximum amounts match.
        conditions.append("loans.GrossApproval BETWEEN ? AND ?")
        params.extend([low_amount, high_amount])

    where_clause = " AND ".join(conditions) if conditions else "TRUE"
    return params, where_clause


@app.cell
def _(amount_valid, con, params, search_submitted, where_clause):
    # loans joined to industries on NaicsCode; the join is 1:1 so no loan is
    # duplicated or dropped (checked when db/build.py built this database).
    if search_submitted and amount_valid:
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
def _(con, match_count, params, search_submitted, where_clause):
    # All of these stay as small, already-aggregated SQL results; the full
    # loans table (400k+ rows) is never pulled into Python.
    if search_submitted and match_count:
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
def _(
    amount_error,
    amount_valid,
    industry_options,
    match_count,
    median_amount,
    mo,
    search_draft_changed,
    search_submitted,
    selected_codes,
    selected_states,
    high_amount,
    low_amount,
):
    results_items = [
        mo.md("### Lenders and lending patterns in your segment")
    ]
    if search_submitted:
        labels_by_code = {}
        for _search_label, _search_code in industry_options.items():
            labels_by_code[_search_code] = _search_label
        applied_industries = []
        for _selected_code in selected_codes:
            applied_industries.append(
                labels_by_code.get(_selected_code, str(_selected_code))
            )
        industries_text = ", ".join(applied_industries) if applied_industries else "All"
        states_text = ", ".join(selected_states) if selected_states else "All"
        low_amount_text = "not set"
        high_amount_text = "not set"
        if low_amount is not None:
            low_amount_text = f"${low_amount:,.0f}"
        if high_amount is not None:
            high_amount_text = f"${high_amount:,.0f}"
        results_items.append(
            mo.md(
                f"""
                **Applied search filters:** Industries: {industries_text};
                borrower states: {states_text}; loan range:
                {low_amount_text}–{high_amount_text}.
                """
            )
        )
        if search_draft_changed():
            results_items.append(
                mo.callout(
                    "Draft filters have changed. Submit again to update these results.",
                    kind="warn",
                )
            )

    if not search_submitted:
        results_body = mo.md(
            "Use **Explore this segment** or **Apply filters and explore** to see matching loans."
        )
    elif not amount_valid:
        results_body = amount_error
    elif not match_count:
        results_body = mo.callout(
            "No loans match these filters. Try a different industry, borrower state, or amount range.",
            kind="neutral",
        )
    else:
        results_body = mo.md(
            f"""
            **{match_count:,} loans** match these filters.
            Median approved loan amount: **${median_amount:,.0f}**.

            Both numbers above include loans of every status recorded in this snapshot,
            including loans that were later **Cancelled** or **Charged off** — not just
            loans that paid in full. See the status breakdown below for how many loans
            fall into each category.
            """
        )
    results_items.append(results_body)
    search_results = mo.vstack(results_items, gap=0.4)
    search_results
    return


@app.cell
def _(match_count, mo, search_submitted, status_counts, top_lenders):
    mo.stop(not search_submitted or not match_count)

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
def _(alt, match_count, mo, search_submitted, top_lenders):
    mo.stop(not search_submitted or not match_count)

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
    ### Industry comparison

    Choose two industries you are considering, then compare them using the same
    borrower-state and approved loan amount filters. Search the selectors by
    industry description or NAICS code. Amounts are entered in thousands of dollars.

    All recorded loan statuses are included in each industry's loan count, median,
    and top-lender calculation, including cancelled and charged-off loans. The
    status breakdown shows every status recorded in the source data; these results
    are not limited to loans paid in full.
    """)
    return


@app.cell
def _(mo):
    compare_submission, set_compare_submission = mo.state(None)
    compare_states, set_compare_states = mo.state(
        [], allow_self_loops=True
    )
    return (
        compare_states,
        compare_submission,
        set_compare_states,
        set_compare_submission,
    )


@app.cell
def _(
    industry_options,
    max_amount_thousands,
    min_amount_thousands,
    compare_states,
    multi_choice_control,
    mo,
    set_compare_states,
    set_compare_submission,
    state_options,
):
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
    compare_state_control = multi_choice_control(
        mo,
        state_options,
        compare_states,
        set_compare_states,
        "borrower state",
        "Selected shared borrower states",
    )
    compare_minimum = mo.ui.number(
        start=0,
        step=0.001,
        value=min_amount_thousands,
        label="Shared minimum loan amount (thousands of $)",
        full_width=True,
    )
    compare_maximum = mo.ui.number(
        start=0,
        step=0.001,
        value=max_amount_thousands,
        label="Shared maximum loan amount (thousands of $)",
        full_width=True,
    )

    def submit_comparison(_):
        set_compare_submission(
            {
                "industry_one": compare_industry_one.value,
                "industry_two": compare_industry_two.value,
                "states": list(compare_states()),
                "minimum": compare_minimum.value,
                "maximum": compare_maximum.value,
            }
        )

    compare_fields = mo.vstack(
        [
            compare_industry_one,
            compare_industry_two,
            compare_state_control,
            compare_minimum,
            compare_maximum,
        ]
    )
    compare_button = mo.ui.button(
        on_click=submit_comparison,
        label="Compare industries",
        kind="success",
        full_width=True,
    )
    mo.vstack([compare_fields, compare_button])
    return


@app.cell
def _(compare_submission, mo):
    submitted = compare_submission()
    if submitted is None:
        compare_values = None
        compare_amounts_valid = False
        compare_ready = False
        compare_message = mo.callout(
            "Choose two industries you are considering, then click “Compare industries.”",
            kind="neutral",
        )
    else:
        compare_values = {
            "industry_one": submitted["industry_one"],
            "industry_two": submitted["industry_two"],
            "states": list(submitted["states"]),
            "minimum": submitted["minimum"],
            "maximum": submitted["maximum"],
        }
        compare_amounts_valid = (
            compare_values["minimum"] is not None
            and compare_values["maximum"] is not None
            and compare_values["minimum"] <= compare_values["maximum"]
        )

        if compare_values["industry_one"] is None or compare_values["industry_two"] is None:
            compare_ready = False
            compare_message = mo.callout(
                "Choose two industries before comparing.",
                kind="warn",
            )
        elif compare_values["industry_one"] == compare_values["industry_two"]:
            compare_ready = False
            compare_message = mo.callout(
                "Choose two different industries; the same industry cannot be compared against itself.",
                kind="warn",
            )
        elif not compare_amounts_valid:
            compare_ready = False
            compare_message = mo.callout(
                "The minimum loan amount must not be greater than the maximum.",
                kind="danger",
            )
        else:
            compare_ready = True
            compare_message = None

    compare_message
    return compare_amounts_valid, compare_message, compare_ready, compare_values


@app.cell
def _(
    compare_values,
    compare_ready,
    compare_industry,
    con,
):
    if compare_ready:
        compare_one_result = compare_industry(
            con,
            compare_values["industry_one"],
            compare_values["states"],
            compare_values["minimum"] * 1000,
            compare_values["maximum"] * 1000,
        )
        compare_two_result = compare_industry(
            con,
            compare_values["industry_two"],
            compare_values["states"],
            compare_values["minimum"] * 1000,
            compare_values["maximum"] * 1000,
        )
    else:
        compare_one_result = None
        compare_two_result = None
    return compare_one_result, compare_two_result


@app.cell
def _(
    compare_one_result,
    compare_two_result,
    compare_status_labels,
    compare_values,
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

        compare_one_label = compare_card_labels[compare_values["industry_one"]]
        compare_two_label = compare_card_labels[compare_values["industry_two"]]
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
    compare_one_result,
    compare_two_result,
    compare_values,
    industry_options,
    mo,
    pl,
):
    if compare_one_result is not None and compare_two_result is not None:
        compare_chart_labels = {}
        for _label, _code in industry_options.items():
            compare_chart_labels[_code] = _label

        compare_chart_data = pl.DataFrame(
            {
                "Industry": [
                    compare_chart_labels[compare_values["industry_one"]],
                    compare_chart_labels[compare_values["industry_two"]],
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
    if compare_chart is not None:
        comparison_takeaway = mo.vstack(
            [
                compare_chart,
                mo.callout(
                    "Small samples can be misleading. Loan counts reflect recorded SBA lending activity, not approval rates or industry attractiveness.",
                    kind="neutral",
                ),
            ]
        )
    else:
        comparison_takeaway = None
    comparison_takeaway
    return


if __name__ == "__main__":
    app.run()
