import marimo

__generated_with = "0.25.1"
app = marimo.App(width="full", html_head_file="head.html", app_title="SBA 7(a) Buybox Lens")


@app.cell
def _():
    import altair as alt
    import duckdb
    import marimo as mo
    import os
    import polars as pl
    from concurrent.futures import ThreadPoolExecutor

    import requests
    from dotenv import load_dotenv
    from industry_comparison import (
        STATUS_LABELS as compare_status_labels,
        compare_industries,
        comparison_result_text,
        comparison_sample_note,
        industry_loan_counts,
        industry_options_with_preview_counts,
        should_offer_all_states,
    )
    from lender_exploration import (
        fetch_lender_options,
        fetch_lender_profile,
    )

    from ai_filters import (
        OPENROUTER_MODEL,
        dollars_to_thousands,
        openrouter_error_message,
        suggest_filters,
        thousands_to_dollars,
    )
    from selection_controls import (
        add_value,
        compact_industries_summary,
        group_display_label,
        industry_search_options,
        multi_choice_control,
        remove_value,
        resettable_search_dropdown,
    )
    from market_overview import (
        DATA_SNAPSHOT_DATE,
        run_market_overview,
        validate_filters,
    )
    from data_questions import (
        ACTIVITY_NOT_ODDS_NOTE,
        COMPARISON_METRIC_KEYS,
        YEAR_TYPE_LABELS,
        ask_data_question,
        build_explanation,
        describe_filters,
        describe_warnings,
        run_question,
        validate_question_request,
    )

    load_dotenv()
    openrouter_api_key = os.getenv("OPENROUTER_API_KEY")
    suggestion_executor = ThreadPoolExecutor(max_workers=1)

    return (
        ACTIVITY_NOT_ODDS_NOTE,
        COMPARISON_METRIC_KEYS,
        OPENROUTER_MODEL,
        DATA_SNAPSHOT_DATE,
        YEAR_TYPE_LABELS,
        alt,
        ask_data_question,
        build_explanation,
        compare_industries,
        compare_status_labels,
        comparison_result_text,
        comparison_sample_note,
        describe_filters,
        describe_warnings,
        industry_loan_counts,
        industry_options_with_preview_counts,
        run_question,
        should_offer_all_states,
        validate_question_request,
        fetch_lender_options,
        fetch_lender_profile,
        dollars_to_thousands,
        duckdb,
        mo,
        openrouter_error_message,
        openrouter_api_key,
        pl,
        requests,
        suggest_filters,
        thousands_to_dollars,
        compact_industries_summary,
        group_display_label,
        multi_choice_control,
        industry_search_options,
        resettable_search_dropdown,
        run_market_overview,
        validate_filters,
        suggestion_executor,
    )


@app.cell
def _(mo):
    _header = mo.Html("""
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
      marimo-accordion { display: block; background: #f2f7f8; border: 1px solid #d5e4e7;
        border-radius: 0.45rem; padding: 0.1rem 0.75rem; }
      marimo-accordion button { color: #12324a; font-weight: 700; width: 100%; }
      marimo-accordion button svg { color: #087e8b; }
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

    def section_heading(title: str, subtitle: str, divider: bool = False):
        """The bold navy title, teal underline, and subtitle shared by every
        main section (01, 02, 03), so later sections match Market overview's
        look instead of each restyling its own heading over time."""
        divider_html = (
            '<hr style="border:0;border-top:1px solid #d5e4e7;margin:2.5rem 0 2rem">'
            if divider
            else ""
        )
        return mo.Html(
            f'{divider_html}'
            f'<h2 class="sba-overview-title">{title}</h2>'
            f'<p class="sba-overview-intro">{subtitle}</p>'
        )
    _header
    return (section_heading,)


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
    overview_industry_selector, set_overview_industry_selector = mo.state(
        0, allow_self_loops=True
    )
    overview_states, set_overview_states = mo.state(
        [], allow_self_loops=True
    )
    overview_state_selector, set_overview_state_selector = mo.state(
        0, allow_self_loops=True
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
        overview_industry_selector,
        overview_maximum,
        overview_minimum,
        overview_states,
        overview_state_selector,
        overview_update_error,
        set_overview_applied_filters,
        set_overview_dates,
        set_overview_industries,
        set_overview_industry_selector,
        set_overview_maximum,
        set_overview_minimum,
        set_overview_states,
        set_overview_state_selector,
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
    overview_industry_selector,
    overview_maximum,
    overview_minimum,
    overview_states,
    overview_state_selector,
    set_overview_applied_filters,
    set_overview_dates,
    set_overview_industries,
    set_overview_industry_selector,
    set_overview_maximum,
    set_overview_minimum,
    set_overview_states,
    set_overview_state_selector,
    set_overview_update_error,
    overview_default_filters,
    state_options,
    thousands_to_dollars,
    validate_filters,
):
    def update_start_date(value):
        # Each date field is independent, so typing in one can never force
        # marimo to reconstruct the other with an invalid (out-of-range or
        # reversed) combined value.
        set_overview_dates((value, overview_dates()[1]))

    def update_end_date(value):
        set_overview_dates((overview_dates()[0], value))

    def apply_overview(_):
        draft_filters = {
            "start_date": overview_dates()[0],
            "end_date": overview_dates()[1],
            "industries": list(overview_industries()),
            "states": list(overview_states()),
            "minimum": thousands_to_dollars(overview_minimum()),
            "maximum": thousands_to_dollars(overview_maximum()),
        }
        error = validate_filters(
            draft_filters,
            min_date=min_approval_date,
            max_date=max_approval_date,
        )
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

    # No start/stop bounds here: mo.ui.date_range validates its value against
    # those bounds (and start<=stop) on every keystroke, so a transient
    # mid-typing value (e.g. a single digit typed into the year) used to
    # crash the whole app. Two independent, unbounded date pickers can
    # never raise that way; real validation happens in validate_filters()
    # when the user clicks Update overview.
    overview_start_date_input = mo.ui.date(
        value=overview_dates()[0],
        label="Start date",
        full_width=True,
        on_change=update_start_date,
    )
    overview_end_date_input = mo.ui.date(
        value=overview_dates()[1],
        label="End date",
        full_width=True,
        on_change=update_end_date,
    )
    overview_industry_control = multi_choice_control(
        mo,
        industry_options,
        overview_industries,
        set_overview_industries,
        "industry",
        "Selected industries (empty means all)",
        search_options=industry_search_options(industry_options),
        get_active_selector=overview_industry_selector,
        set_active_selector=set_overview_industry_selector,
    )
    overview_state_control = multi_choice_control(
        mo,
        state_options,
        overview_states,
        set_overview_states,
        "borrower state",
        "Selected borrower states (empty means all)",
        get_active_selector=overview_state_selector,
        set_active_selector=set_overview_state_selector,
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
            mo.md("Approval date range"),
            mo.hstack(
                [overview_start_date_input, overview_end_date_input],
                widths="equal",
                wrap=True,
            ),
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

        **Data snapshot:** {DATA_SNAPSHOT_DATE:%Y-%m-%d}. This app uses a fixed SBA data snapshot, so approvals after this date are not included.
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
    pl,
    section_heading,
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
        "Loan count": (
            "Loan count",
            "Number of loans",
            alt.Axis(format=",d", tickMinStep=1),
        ),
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
        "axis": {
            "labelColor": "#344f5e",
            "titleColor": "#12324a",
            "labelFontSize": 12,
            "grid": False,
            "domainColor": "#c7d7dc",
            "tickColor": "#c7d7dc",
        },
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
            y=alt.Y("Industry:N", sort="-x", title=None, axis=alt.Axis(labelLimit=520)),
            tooltip=industry_tooltips,
        )
        .properties(
            title=f"Industry ranking by {industry_metric.lower()}",
            width="container",
            height=max(160, min(560, industry_rankings.height * 30)),
            description="Horizontal bar chart of the top selected industry rankings.",
        )
        .configure(**chart_style)
    )
    industry_detail_table = mo.ui.table(
        industry_rankings.with_columns(pl.col("NAICS code").cast(pl.String)),
        selection=None,
        pagination=None,
        show_column_summaries=True,
    )
    industry_panel = mo.vstack(
        [
            mo.hstack([industry_metric_input, industry_limit_input], wrap=True),
            industry_chart if not industry_rankings.is_empty() else mo.md("No industry ranking rows match these filters."),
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
            height=max(160, min(900, state_rankings.height * 28)),
            description="Horizontal bar chart comparing all borrower states.",
        )
        .configure(**chart_style)
    )
    state_detail_table = mo.ui.table(
        state_rankings,
        selection=None,
        pagination=None,
        show_column_summaries=True,
    )
    state_panel = mo.vstack(
        [
            mo.hstack([state_metric_input, state_limit_input], wrap=True),
            mo.md("Across all borrower states: retains industry, date, and loan-range filters, but ignores the selected borrower states."),
            state_chart if not state_rankings.is_empty() else mo.md("No state ranking rows match these filters."),
        ]
    )

    size_chart = (
        alt.Chart(loan_size_distribution)
        .mark_bar(color="#087e8b")
        .encode(
            x=alt.X("Loan count:Q", title="Number of loans", axis=alt.Axis(tickMinStep=1, format=",d")),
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
            height=max(160, min(260, loan_size_distribution.height * 40)),
            description="Horizontal bar chart of loans grouped into non-overlapping dollar bands.",
        )
        .configure(**chart_style)
    )
    size_detail_table = mo.ui.table(
        loan_size_distribution,
        selection=None,
        pagination=None,
        show_column_summaries=True,
    )
    size_panel = mo.vstack(
        [
            size_chart if not loan_size_distribution.is_empty() else mo.md("No loan-size bands match these filters."),
        ],
        gap=0.35,
    )

    lender_chart = (
        alt.Chart(lender_rankings)
        .mark_bar(color="#12324a")
        .encode(
            x=alt.X(f"{lender_field}:Q", title=lender_axis_title, axis=lender_axis),
            y=alt.Y("Lender:N", sort="-x", title=None, axis=alt.Axis(labelLimit=520)),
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
            height=max(160, min(560, lender_rankings.height * 30)),
            description="Horizontal bar chart of the top selected lender rankings.",
        )
        .configure(**chart_style)
    )
    lender_detail_table = mo.ui.table(
        lender_rankings,
        selection=None,
        pagination=None,
        show_column_summaries=True,
    )
    lender_panel = mo.vstack(
        [
            mo.hstack([lender_metric_input, lender_limit_input], wrap=True),
            lender_chart if not lender_rankings.is_empty() else mo.md("No lender ranking rows match these filters."),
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
            "**View exact summary figures**": mo.md(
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
            "**Understand the data and limitations**": mo.md(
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
    # Keyed by tab label so a detail-data accordion can be built below the tabs.
    # Note: all four detail tables are shown together here; switching to show
    # only the table for the active tab is a later cosmetic improvement.
    overview_detail_items = {
        "Industries": ("**View detailed industry data**", industry_detail_table),
        "States": ("**View detailed state data**", state_detail_table),
        "Loan sizes": ("**View detailed loan-size data**", size_detail_table),
        "Lenders": ("**View detailed lender data**", lender_detail_table),
    }
    overview_detail_accordion = mo.accordion(
        {label: table for label, table in overview_detail_items.values()}
    )
    overview_display = mo.vstack(
        [
            section_heading(
                "01 · Market overview.",
                "Start with the national picture, then narrow your view. Empty industry or borrower-state selections mean <strong>all</strong>.",
            ),
            overview_summary_cards,
            overview_notice,
            overview_empty_message,
            overview_filter_context,
            overview_tabs,
            overview_detail_accordion,
            exact_summary_details,
            about_data,
        ],
        gap=0.35,
    )
    overview_display
    return compact_dollars, overview_tabs


@app.cell
def _(mo, section_heading):
    mo.vstack(
        [
            mo.Html('<div aria-hidden="true" style="height: 1.5rem"></div>'),
            section_heading(
                "02 · Explore your financing landscape.",
                "Describe a business you’re considering—or choose your own filters—to discover recorded lending activity in that segment.",
                divider=True,
            ),
            mo.md("### 1 · Describe your business"),
        ],
        gap=0.35,
    )
    return


@app.cell
def _(mo):
    search_request, set_search_request = mo.state(None)
    search_draft_changed, set_search_draft_changed = mo.state(False)
    selected_lender, set_selected_lender = mo.state(
        None, allow_self_loops=True
    )
    ai_description, set_ai_description = mo.state(
        "", allow_self_loops=True
    )
    ai_job, set_ai_job = mo.state(None, allow_self_loops=True)
    ai_proposal, set_ai_proposal = mo.state(None, allow_self_loops=True)
    ai_error_message, set_ai_error_message = mo.state(
        None, allow_self_loops=True
    )
    return (
        ai_description,
        ai_error_message,
        ai_job,
        ai_proposal,
        search_draft_changed,
        search_request,
        selected_lender,
        set_ai_error_message,
        set_ai_description,
        set_ai_job,
        set_ai_proposal,
        set_search_draft_changed,
        set_search_request,
        set_selected_lender,
    )


@app.cell
def _(
    ai_description,
    ai_proposal,
    industry_options,
    mo,
    openrouter_api_key,
    search_request,
    set_ai_description,
    set_ai_error_message,
    set_ai_job,
    set_ai_proposal,
    set_search_draft_changed,
    state_options,
    suggestion_executor,
    suggest_filters,
):
    def update_description(value):
        set_ai_description(value)
        if ai_proposal() is not None or search_request() is not None:
            set_search_draft_changed(True)

    def submit_ai_suggestion(value):
        description = value.strip() if isinstance(value, str) else ""
        set_ai_job(None)
        set_ai_proposal(None)
        set_ai_error_message(None)
        set_search_draft_changed(True)

        if not description:
            set_ai_error_message(
                "Enter a sentence describing the business you want to buy."
            )
        elif not openrouter_api_key:
            set_ai_error_message(
                "OpenRouter is not configured. Add OPENROUTER_API_KEY to your local "
                ".env file or your Render environment settings."
            )
        else:
            future = suggestion_executor.submit(
                suggest_filters,
                description,
                openrouter_api_key,
                list(industry_options.values()),
                state_options,
            )
            set_ai_job((description, future))

    def fill_example_one(_):
        set_ai_description(
            "A plumbing and HVAC services business in Massachusetts seeking an SBA loan between $200,000 and $2 million."
        )
        set_search_draft_changed(True)

    def fill_example_two(_):
        set_ai_description(
            "A manufacturing business in California seeking an SBA loan around $1 million."
        )
        set_search_draft_changed(True)

    ai_request_form = mo.ui.text_area(
        value=ai_description(),
        label="Describe your target business in one sentence",
        placeholder="HVAC or plumbing services in Massachusetts, seeking an SBA loan around $3M.",
        rows=3,
        max_length=1000,
        full_width=True,
        on_change=update_description,
    ).form(
        submit_button_label="Suggest search filters",
        bordered=False,
        on_change=submit_ai_suggestion,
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
            mo.md(
                "Describe your business to get suggested filters, or choose filters yourself below."
            ),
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
        submit_ai_suggestion,
    )


@app.cell
def _(description_panel):
    description_panel
    return


@app.cell
def _(max_amount_thousands, min_amount_thousands, mo):
    search_industries, set_search_industries = mo.state(
        [], allow_self_loops=True
    )
    search_industry_groups, set_search_industry_groups = mo.state(
        [], allow_self_loops=True
    )
    search_industry_selector, set_search_industry_selector = mo.state(
        0, allow_self_loops=True
    )
    search_states, set_search_states = mo.state([], allow_self_loops=True)
    search_state_selector, set_search_state_selector = mo.state(
        0, allow_self_loops=True
    )
    search_minimum, set_search_minimum = mo.state(
        min_amount_thousands, allow_self_loops=True
    )
    search_maximum, set_search_maximum = mo.state(
        max_amount_thousands, allow_self_loops=True
    )
    return (
        search_industries,
        search_industry_groups,
        search_industry_selector,
        search_maximum,
        search_minimum,
        search_states,
        search_state_selector,
        set_search_industries,
        set_search_industry_groups,
        set_search_industry_selector,
        set_search_maximum,
        set_search_minimum,
        set_search_states,
        set_search_state_selector,
    )


@app.cell
def _(
    ai_job,
    mo,
):
    if ai_job() is not None:
        ai_progress_refresh = mo.ui.refresh(default_interval=0.5, label="")
        ai_progress_refresh_display = ai_progress_refresh.style(
            {"display": "none"}
        )
    else:
        ai_progress_refresh = None
        ai_progress_refresh_display = mo.md("")
    ai_progress_refresh_display
    return (ai_progress_refresh,)


@app.cell
def _(
    ai_description,
    ai_error_message,
    ai_job,
    ai_progress_refresh,
    ai_proposal,
    search_draft_changed,
    search_request,
    dollars_to_thousands,
    max_amount_thousands,
    min_amount_thousands,
    mo,
    openrouter_error_message,
    requests,
    set_ai_error_message,
    set_ai_job,
    set_ai_proposal,
    set_search_industries,
    set_search_industry_groups,
    set_search_maximum,
    set_search_minimum,
    set_search_states,
    set_search_draft_changed,
):
    if ai_progress_refresh is not None:
        refresh_tick = ai_progress_refresh.value

    def suggestion_search_status(has_submitted_search, has_pending_changes):
        if has_submitted_search and has_pending_changes:
            return (
                "Filters changed—your previous results and their applied-filter "
                "summary remain in place. Click Search with these filters to update them."
            )
        if has_submitted_search:
            return (
                "Your filters have been searched. Results below reflect the applied filters."
            )
        return "Your suggested filters are ready. Your search hasn’t run yet."

    def suggestion_failure_status(error_message):
        return mo.vstack(
            [
                mo.callout(
                    "We couldn’t create suggested filters. Your existing filters "
                    "are unchanged. Try again or choose filters manually.",
                    kind="danger",
                ),
                mo.accordion(
                    {"Technical details": mo.md(error_message)}
                ),
            ]
        )

    def apply_ai_suggestion_to_draft(suggestion):
        suggested_states = []
        if suggestion["state"] is not None:
            suggested_states.append(suggestion["state"])

        minimum = dollars_to_thousands(suggestion["min_loan_amount"])
        maximum = dollars_to_thousands(suggestion["max_loan_amount"])
        if minimum is None:
            minimum = min_amount_thousands
        if maximum is None:
            maximum = max_amount_thousands

        set_search_industries(list(suggestion["naics_codes"]))
        set_search_industry_groups(list(suggestion.get("naics_groups", [])))
        set_search_states(suggested_states)
        set_search_minimum(minimum)
        set_search_maximum(maximum)

    current_job = ai_job()
    if current_job is not None and current_job[1].done():
        description, future = current_job
        try:
            suggested_filters = future.result()
        except requests.RequestException as error:
            set_ai_error_message(openrouter_error_message(error))
            set_ai_job(None)
        except ValueError as error:
            set_ai_error_message(str(error))
            set_ai_job(None)
        else:
            set_ai_proposal(
                {"description": description, "filters": suggested_filters}
            )
            set_ai_error_message(None)
            apply_ai_suggestion_to_draft(suggested_filters)
            set_search_draft_changed(True)
            set_ai_job(None)

    current_proposal = ai_proposal()
    ai_suggestion = (
        current_proposal["filters"] if current_proposal is not None else None
    )
    if ai_job() is not None:
        ai_status = mo.callout("Generating suggestions…", kind="info")
    elif ai_error_message() is not None:
        ai_status = suggestion_failure_status(ai_error_message())
    elif ai_suggestion is not None:
        warnings = []
        _status_kind = "success"
        if search_request() is not None and search_draft_changed():
            _status_kind = "warn"
        if ai_suggestion["invalid_naics_codes"]:
            warnings.append(
                f"Ignored {len(ai_suggestion['invalid_naics_codes'])} NAICS code(s) not found in the database."
            )
        if ai_suggestion["invalid_state"] is not None:
            warnings.append("The suggested state is not in the database and was left unselected.")
        if warnings:
            ai_status = mo.vstack(
                [
                    mo.callout(
                        suggestion_search_status(
                            search_request() is not None,
                            search_draft_changed(),
                        ),
                        kind=_status_kind,
                    ),
                    mo.callout(" ".join(warnings), kind="warn"),
                ]
            )
        else:
            ai_status = mo.callout(
                suggestion_search_status(
                    search_request() is not None,
                    search_draft_changed(),
                ),
                kind=_status_kind,
            )
    else:
        ai_status = None

    proposal_is_stale = (
        current_proposal is not None
        and current_proposal["description"] != ai_description()
    )
    if ai_status is not None and proposal_is_stale:
        ai_status_display = mo.vstack(
            [
                ai_status,
                mo.callout(
                    "This proposal is for your previous description. Submit the updated description for a new suggestion.",
                    kind="warn",
                ),
            ]
        )
    elif ai_status is not None:
        ai_status_display = ai_status
    else:
        ai_status_display = mo.md("")
    return (
        ai_status_display,
        ai_suggestion,
        apply_ai_suggestion_to_draft,
        proposal_is_stale,
        suggestion_failure_status,
        suggestion_search_status,
    )


@app.cell
def _(
    ai_suggestion,
    ai_status_display,
    ai_proposal,
    group_display_label,
    industry_options,
    mo,
    OPENROUTER_MODEL,
    search_industries,
    search_industry_groups,
    search_industry_selector,
    search_maximum,
    search_minimum,
    search_states,
    search_state_selector,
    set_search_request,
    set_search_draft_changed,
    set_search_industries,
    set_search_industry_groups,
    set_search_industry_selector,
    set_search_maximum,
    set_search_minimum,
    set_search_states,
    set_search_state_selector,
    set_selected_lender,
    multi_choice_control,
    state_options,
):
    def set_minimum_and_mark(value):
        set_search_minimum(value)
        set_search_draft_changed(True)

    def set_maximum_and_mark(value):
        set_search_maximum(value)
        set_search_draft_changed(True)

    def set_industries_and_mark(values):
        set_search_industries(values)
        set_search_draft_changed(True)

    def set_states_and_mark(values):
        set_search_states(values)
        set_search_draft_changed(True)

    minimum_filter = mo.ui.number(
        start=0,
        step=0.001,
        value=search_minimum(),
        label="Minimum loan amount (thousands of $)",
        full_width=True,
        on_change=set_minimum_and_mark,
    )
    maximum_filter = mo.ui.number(
        start=0,
        step=0.001,
        value=search_maximum(),
        label="Maximum loan amount (thousands of $)",
        full_width=True,
        on_change=set_maximum_and_mark,
    )

    def submit_search(_):
        source = "AI" if ai_proposal() is not None else "manual"
        set_search_request(
            {
                "source": source,
                "industries": list(search_industries()),
                "industry_groups": list(search_industry_groups()),
                "states": list(search_states()),
                "minimum": search_minimum(),
                "maximum": search_maximum(),
            }
        )
        set_selected_lender(None)
        set_search_draft_changed(False)

    industry_control = multi_choice_control(
        mo,
        industry_options,
        search_industries,
        set_industries_and_mark,
        "industry",
        "Selected industries",
        search_options=industry_search_options(industry_options),
        get_active_selector=search_industry_selector,
        set_active_selector=set_search_industry_selector,
        get_groups=search_industry_groups,
        set_groups=set_search_industry_groups,
    )
    state_control = multi_choice_control(
        mo,
        state_options,
        search_states,
        set_states_and_mark,
        "borrower state",
        "Selected borrower states",
        get_active_selector=search_state_selector,
        set_active_selector=set_search_state_selector,
    )
    ai_proposal_summary = mo.md("")
    if ai_suggestion is not None:
        _proposal_labels_by_code = {}
        for label, _proposal_code in industry_options.items():
            _proposal_labels_by_code[_proposal_code] = label
        suggested_industry_parts = []
        _grouped_proposal_codes = set()
        for _proposal_group in ai_suggestion.get("naics_groups", []):
            _grouped_proposal_codes.update(_proposal_group["codes"])
            suggested_industry_parts.append(
                group_display_label(_proposal_group)
            )
        for _proposal_code in ai_suggestion["naics_codes"]:
            if _proposal_code in _grouped_proposal_codes:
                continue
            suggested_industry_parts.append(
                _proposal_labels_by_code.get(
                    _proposal_code, str(_proposal_code)
                )
            )
        suggested_industries = (
            ", ".join(suggested_industry_parts)
            if suggested_industry_parts
            else "Not specified"
        )
        suggested_states = (
            ai_suggestion["state"]
            if ai_suggestion["state"] is not None
            else "Not specified"
        )
        suggested_minimum = ai_suggestion["min_loan_amount"]
        suggested_maximum = ai_suggestion["max_loan_amount"]
        suggested_range = "Not specified"
        if suggested_minimum is not None or suggested_maximum is not None:
            minimum_text = (
                f"${suggested_minimum:,.0f}"
                if suggested_minimum is not None
                else "not specified"
            )
            maximum_text = (
                f"${suggested_maximum:,.0f}"
                if suggested_maximum is not None
                else "not specified"
            )
            suggested_range = f"{minimum_text} to {maximum_text}"
        ai_proposal_summary = mo.md(
            f"""
            **Original AI suggestion — industries:** {suggested_industries}<br>
            **Original AI suggestion — states:** {suggested_states}<br>
            **Original AI suggestion — loan range:** {suggested_range}
            """
        ).style(
            {
                "background-color": "#f2f7f8",
                "border-left": "3px solid #087e8b",
                "border-radius": "0.35rem",
                "padding": "0.7rem 0.9rem",
            }
        )

    search_button = mo.ui.button(
        on_click=submit_search,
        label="Search with these filters",
        kind="success",
        full_width=True,
    )
    shared_filter_editor = mo.vstack(
        [
            mo.md("### 2 · Review your filters"),
            ai_status_display,
            ai_proposal_summary,
            industry_control,
            state_control,
            minimum_filter,
            maximum_filter,
            search_button,
            mo.accordion(
                {
                    "Technical details": mo.md(
                        f"OpenRouter model: `{OPENROUTER_MODEL}`"
                    )
                }
            ),
        ],
        gap=0.4,
    )
    shared_filter_editor
    return (
        industry_control,
        maximum_filter,
        minimum_filter,
        search_button,
        set_industries_and_mark,
        set_states_and_mark,
        shared_filter_editor,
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
        selected_groups = active_search_request.get("industry_groups", [])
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
        selected_groups = []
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
        selected_groups,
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
    compact_industries_summary,
    industry_options,
    match_count,
    median_amount,
    mo,
    search_draft_changed,
    search_submitted,
    selected_codes,
    selected_groups,
    selected_states,
    high_amount,
    low_amount,
):
    results_items = [
        mo.md("### 3 · Explore your results"),
        mo.md("### Lenders and lending patterns in your segment")
    ]
    if search_submitted:
        labels_by_code = {}
        for _search_label, _search_code in industry_options.items():
            labels_by_code[_search_code] = _search_label
        industries_text, hidden_industry_labels = compact_industries_summary(
            selected_codes, selected_groups, labels_by_code
        )
        if not industries_text:
            industries_text = "All"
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
        if hidden_industry_labels:
            results_items.append(
                mo.accordion(
                    {
                        "View included industries": mo.md(
                            "\n".join(
                                f"- {label}" for label in hidden_industry_labels
                            )
                        )
                    }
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
            "Use **Search with these filters** to see matching loans."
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

    mo.accordion(
        {
            "**View exact lender and loan-status counts**": mo.hstack(
                [
                    mo.vstack([mo.md("**Top 10 lenders**"), top_lenders]),
                    mo.vstack(
                        [
                            mo.md("**Loan status counts**"),
                            status_counts_display[
                                ["Status", "Status code", "Loan count"]
                            ],
                        ]
                    ),
                ]
            )
        }
    )
    return


@app.cell
def _(alt, match_count, mo, search_submitted, top_lenders):
    mo.stop(not search_submitted or not match_count)

    chart = (
        alt.Chart(top_lenders)
        .mark_bar(color="#12324a")
        .encode(
            x=alt.X(
                "Loan count:Q",
                title="Number of loans",
                axis=alt.Axis(format=",d", tickMinStep=1, grid=False),
            ),
            y=alt.Y(
                "Lender:N",
                sort="-x",
                title=None,
                axis=alt.Axis(labelLimit=520, grid=False),
            ),
            tooltip=[
                alt.Tooltip("Lender:N", title="Lender"),
                alt.Tooltip("Loan count:Q", title="Loan count", format=","),
            ],
        )
        .properties(
            title="Top lenders by loan count",
            width="container",
            height=max(160, min(420, top_lenders.height * 32)),
        )
        .configure(
            axis={
                "labelColor": "#344f5e",
                "titleColor": "#12324a",
                "labelFontSize": 12,
                "domainColor": "#c7d7dc",
                "tickColor": "#c7d7dc",
            },
            view={"stroke": None},
            title={"color": "#12324a", "fontSize": 16},
        )
    )
    chart
    return


@app.cell
def _(
    alt,
    compact_industries_summary,
    compare_status_labels,
    con,
    fetch_lender_options,
    fetch_lender_profile,
    high_amount,
    industry_options,
    low_amount,
    match_count,
    mo,
    pl,
    search_submitted,
    amount_valid,
    selected_codes,
    selected_groups,
    selected_lender,
    selected_states,
    set_selected_lender,
):
    lender_filter_snapshot = {
        "industries": list(selected_codes),
        "states": list(selected_states),
        "minimum": low_amount,
        "maximum": high_amount,
    }
    if search_submitted and amount_valid:
        lender_options_result = fetch_lender_options(con, lender_filter_snapshot)
        lender_options_data = lender_options_result["lenders"]
    else:
        lender_options_data = pl.DataFrame(
            schema={"Lender": pl.String, "Loan count": pl.Int64}
        )

    lender_dropdown_options = {}
    for _lender_name in lender_options_data["Lender"].to_list():
        _label = _lender_name
        if not _label:
            _label = "(blank BankName source value)"
        lender_dropdown_options[_label] = _lender_name

    lender_selector = mo.ui.dropdown(
        options=lender_dropdown_options,
        value=selected_lender(),
        allow_select_none=True,
        searchable=True,
        label="Search lenders in this submitted segment",
        full_width=True,
        on_change=set_selected_lender,
    )
    lender_profile = None
    lender_profile_items = [
        mo.md("### Explore a lender"),
        mo.md(
            "Choose from every lender with matching loans in the submitted "
            "segment. Exact source BankName values are kept separate."
        ),
        lender_selector,
    ]

    if not search_submitted:
        lender_profile_items.append(
            mo.md("Submit a search to see lenders with matching loans.")
        )
    elif not amount_valid:
        lender_profile_items.append(
            mo.md("Submit a valid loan range before exploring a lender.")
        )
    elif match_count == 0:
        lender_profile_items.append(
            mo.md("No lenders have matching loans in this segment.")
        )
    elif lender_options_data.is_empty():
        lender_profile_items.append(
            mo.md("No lender names are available for the matching loans.")
        )
    elif selected_lender() is None:
        lender_profile_items.append(
            mo.md("Select a lender above to view its profile.")
        )
    else:
        selected_lender_name = selected_lender()
        lender_profile = fetch_lender_profile(
            con, lender_filter_snapshot, selected_lender_name
        )
        _profile_summary = lender_profile["summary"]
        _profile_industry_labels = {}
        for _label, _code in industry_options.items():
            _profile_industry_labels[_code] = _label
        _industries_text, _hidden_industry_labels = compact_industries_summary(
            selected_codes, selected_groups, _profile_industry_labels
        )
        if not _industries_text:
            _industries_text = "All industries"
        _states_text = ", ".join(selected_states)
        if not _states_text:
            _states_text = "All borrower states"
        _scope_text = (
            f"{_industries_text}; {_states_text}; "
            f"\\${low_amount:,.0f}–\\${high_amount:,.0f}"
        )

        def _exact_dollars(_value):
            if _value is None:
                return "Not available"
            return f"${_value:,.0f}"

        _share_text = "Not available"
        if _profile_summary["segment_share"] is not None:
            _share_percentage = _profile_summary["segment_share"] * 100
            if 0 < _share_percentage < 0.01:
                _share_text = "<0.01%"
            else:
                _share_text = f"{_share_percentage:.2f}%"
        lender_profile_items.extend(
            [
                mo.md(
                    f"""
                    ### {selected_lender_name}

                    **Applied segment:** {_scope_text}.<br>
                    This profile shows this lender’s recorded activity within your search.
                    """
                ),
                mo.Html(
                    f"""
                    <section aria-label="Lender summary" style="display:grid;
                      grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:0.8rem">
                      <article class="sba-stat-card"><p>Loans</p><strong>{_profile_summary["loan_count"]:,}</strong></article>
                      <article class="sba-stat-card"><p>Total approved dollars</p><strong>{_exact_dollars(_profile_summary["total_approved_dollars"])}</strong></article>
                      <article class="sba-stat-card"><p>Median approved loan</p><strong>{_exact_dollars(_profile_summary["median_approved_loan"])}</strong></article>
                      <article class="sba-stat-card"><p>Share of matching segment loans</p><strong>{_share_text}</strong></article>
                    </section>
                    """
                ),
                mo.md(
                    f"Share denominator: all **{_profile_summary['segment_loan_count']:,}** "
                    "matching segment loans, including records without a BankName."
                ),
            ]
        )
        if _hidden_industry_labels:
            lender_profile_items.append(
                mo.accordion(
                    {
                        "View included industries": mo.md(
                            "\n".join(
                                f"- {label}" for label in _hidden_industry_labels
                            )
                        )
                    }
                )
            )
        if _profile_summary["loan_count"] < 5:
            lender_profile_items.append(
                mo.callout(
                    f"Small sample: this profile includes only "
                    f"{_profile_summary['loan_count']:,} matching "
                    f"{'loan' if _profile_summary['loan_count'] == 1 else 'loans'}.",
                    kind="warn",
                )
            )
        if (
            _profile_summary["total_approved_dollars"] is None
            or _profile_summary["median_approved_loan"] is None
        ):
            lender_profile_items.append(
                mo.md(
                    "Some dollar figures are not available because matching "
                    "source records are missing approved amounts."
                )
            )

        _industry_chart_rows = []
        _industry_table_rows = []
        for _row in lender_profile["industry_rankings"].iter_rows(named=True):
            _code = _row["NAICS code"]
            _industry_name = _row["Industry"]
            _industry_chart_rows.append(
                {
                    "Industry": f"{_industry_name} ({_code})",
                    "NAICS code": _code,
                    "Loan count": _row["Loan count"],
                    "Total approved dollars": _row["Total approved dollars"],
                }
            )
            _industry_table_rows.append(
                {
                    "Industry": _industry_name,
                    "NAICS code": _code,
                    "Loan count": _row["Loan count"],
                    "Total approved dollars": _row["Total approved dollars"],
                }
            )
        if _industry_chart_rows:
            _industry_chart = (
                alt.Chart(pl.DataFrame(_industry_chart_rows))
                .mark_bar(color="#12324a")
                .encode(
                    x=alt.X(
                        "Loan count:Q",
                        title="Number of loans",
                        axis=alt.Axis(tickMinStep=1, format=",d", grid=False),
                    ),
                    y=alt.Y("Industry:N", sort="-x", title=None),
                    tooltip=[
                        alt.Tooltip("Industry:N", title="Industry"),
                        alt.Tooltip("NAICS code:N", title="NAICS code"),
                        alt.Tooltip("Loan count:Q", title="Loan count", format=","),
                        alt.Tooltip(
                            "Total approved dollars:Q",
                            title="Total approved dollars",
                            format="$,.0f",
                        ),
                    ],
                )
                .properties(
                    title="Top industries by loan count",
                    width="container",
                    height=max(
                        112, min(280, len(_industry_chart_rows) * 44)
                    ),
                )
            )
            _industry_chart = _industry_chart.configure(
                axis={"labelColor": "#344f5e", "labelFontSize": 12},
                view={"stroke": None},
            )
        else:
            _industry_chart = mo.md("No industry rows are available.")
        _industry_panel = mo.vstack(
            [
                _industry_chart,
                mo.accordion(
                    {
                        "**View exact industry values**": mo.ui.table(
                            pl.DataFrame(_industry_table_rows),
                            selection=None,
                            show_download=False,
                            show_column_summaries=True,
                            format_mapping={
                                "Loan count": "{:,}".format,
                                "Total approved dollars": _exact_dollars,
                            },
                        )
                    }
                ),
            ]
        )

        _state_chart_rows = []
        _state_table_rows = []
        for _row in lender_profile["state_rankings"].iter_rows(named=True):
            _state_chart_rows.append(
                {
                    "Borrower state": _row["Borrower state"],
                    "Loan count": _row["Loan count"],
                    "Total approved dollars": _row["Total approved dollars"],
                }
            )
            _state_table_rows.append(
                {
                    "Borrower state": _row["Borrower state"],
                    "Loan count": _row["Loan count"],
                    "Total approved dollars": _row["Total approved dollars"],
                }
            )
        if _state_chart_rows:
            _state_chart = (
                alt.Chart(pl.DataFrame(_state_chart_rows))
                .mark_bar(color="#087e8b")
                .encode(
                    x=alt.X(
                        "Loan count:Q",
                        title="Number of loans",
                        axis=alt.Axis(tickMinStep=1, format=",d", grid=False),
                    ),
                    y=alt.Y("Borrower state:N", sort="-x", title=None),
                    tooltip=[
                        alt.Tooltip("Borrower state:N", title="Borrower state"),
                        alt.Tooltip("Loan count:Q", title="Loan count", format=","),
                        alt.Tooltip(
                            "Total approved dollars:Q",
                            title="Total approved dollars",
                            format="$,.0f",
                        ),
                    ],
                )
                .properties(
                    title="Top borrower states by loan count",
                    width="container",
                    height=max(112, min(280, len(_state_chart_rows) * 44)),
                )
            )
            _state_chart = _state_chart.configure(
                axis={"labelColor": "#344f5e", "labelFontSize": 12},
                view={"stroke": None},
            )
        else:
            _state_chart = mo.md("No borrower-state rows are available.")
        _state_panel = mo.vstack(
            [
                _state_chart,
                mo.accordion(
                    {
                        "**View exact borrower-state values**": mo.ui.table(
                            pl.DataFrame(_state_table_rows),
                            selection=None,
                            show_download=False,
                            show_column_summaries=True,
                            format_mapping={
                                "Loan count": "{:,}".format,
                                "Total approved dollars": _exact_dollars,
                            },
                        )
                    }
                ),
            ]
        )

        _size_chart = (
            alt.Chart(lender_profile["loan_size_distribution"])
            .mark_bar(color="#087e8b")
            .encode(
                x=alt.X(
                    "Loan count:Q",
                    title="Number of loans",
                    axis=alt.Axis(tickMinStep=1, format=",d", grid=False),
                ),
                y=alt.Y(
                    "Approved loan amount band:N",
                    sort=[
                        "Under $150,000",
                        "$150,000 to under $350,000",
                        "$350,000 to under $750,000",
                        "$750,000 to under $1,500,000",
                        "$1,500,000 to under $3,000,000",
                        "$3,000,000 and over",
                    ],
                    title=None,
                ),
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
                height=max(
                    112,
                    min(240, lender_profile["loan_size_distribution"].height * 38),
                ),
            )
            .configure(
                axis={"labelColor": "#344f5e", "labelFontSize": 12},
                view={"stroke": None},
            )
        )
        _size_table_rows = []
        for _row in lender_profile["loan_size_distribution"].iter_rows(named=True):
            _size_table_rows.append(
                {
                    "Approved loan amount band": _row[
                        "Approved loan amount band"
                    ],
                    "Loan count": _row["Loan count"],
                    "Total approved dollars": _row["Total approved dollars"],
                }
            )
        _size_panel = mo.vstack(
            [
                _size_chart
                if _size_table_rows
                else mo.md("No loan-size bands are available."),
                mo.accordion(
                    {
                        "**View exact loan-size values**": mo.ui.table(
                            pl.DataFrame(_size_table_rows),
                            selection=None,
                            show_download=False,
                            show_column_summaries=True,
                            format_mapping={
                                "Loan count": "{:,}".format,
                                "Total approved dollars": _exact_dollars,
                            },
                        )
                    }
                ),
            ]
        )
        lender_profile_items.append(
            mo.ui.tabs(
                {
                    "Industries": _industry_panel,
                    "Borrower states": _state_panel,
                    "Loan sizes": _size_panel,
                },
                value="Industries",
                label="Lender profile breakdown",
            )
        )

        _status_labels = []
        for _row in lender_profile["status_breakdown"].iter_rows(named=True):
            _status_code = _row["Status code"]
            if _status_code is None:
                _status_label = "Missing status"
                _display_code = "NULL"
            else:
                _status_label = compare_status_labels.get(
                    _status_code, _status_code
                )
                _display_code = _status_code
            _status_labels.append(
                {
                    "Recorded status": f"{_status_label} ({_display_code})",
                    "Loan count": _row["Loan count"],
                    "What it means": {
                        "PIF": "The loan was repaid in full.",
                        "COMMIT": "The loan approved but not yet paid out.",
                        "CANCLD": "The loan was cancelled.",
                        "CHGOFF": "An unpaid balance was written off.",
                        "EXEMPT": "The loan outcome is not publicly disclosed.",
                        "NULL": "No status was recorded.",
                    }.get(_display_code.replace(" ", ""), "No explanation available for this code."),
                }
            )
        lender_profile_items.extend(
            [
                mo.accordion(
                    {
                        "**View loan-status breakdown**": mo.ui.table(
                            pl.DataFrame(_status_labels),
                            selection=None,
                            show_download=False,
                            show_column_summaries=False,
                            format_mapping={"Loan count": "{:,}".format},
                        ),
                    }
                ),
                mo.callout(
                    "All recorded statuses are included. This profile describes "
                    "lending activity; it does not establish approval odds or "
                    "lender preference.",
                    kind="neutral",
                ),
            ]
        )

    lender_exploration = mo.vstack(lender_profile_items, gap=0.5)
    lender_exploration
    return (
        lender_dropdown_options,
        lender_exploration,
        lender_filter_snapshot,
        lender_options_data,
        lender_profile,
        lender_selector,
    )


@app.cell
def _(mo):
    mo.md("""
    ---
    ### Compare industries side by side.

    Search combines your selected industries into one segment. Comparison shows each industry separately using the same filters.

    Empty borrower-state selection means all states. Loan amounts are entered in thousands of dollars. Figures include all recorded statuses and describe lending activity, not approval odds.
    """)
    return


@app.cell
def _(max_amount_thousands, min_amount_thousands, mo):
    compare_industries_selected, set_compare_industries_selected = mo.state(
        [], allow_self_loops=True
    )
    compare_industry_selector_index, set_compare_industry_selector_index = mo.state(
        0, allow_self_loops=True
    )
    compare_submission, set_compare_submission = mo.state(None)
    compare_has_results, set_compare_has_results = mo.state(False)
    compare_states, set_compare_states = mo.state(
        [], allow_self_loops=True
    )
    compare_state_selector, set_compare_state_selector = mo.state(
        0, allow_self_loops=True
    )
    compare_minimum, set_compare_minimum = mo.state(
        min_amount_thousands, allow_self_loops=True
    )
    compare_maximum, set_compare_maximum = mo.state(
        max_amount_thousands, allow_self_loops=True
    )
    compare_draft_changed, set_compare_draft_changed = mo.state(False)
    compare_selection_message, set_compare_selection_message = mo.state(
        None, allow_self_loops=True
    )
    return (
        compare_draft_changed,
        compare_has_results,
        compare_industry_selector_index,
        compare_industries_selected,
        compare_maximum,
        compare_minimum,
        compare_selection_message,
        compare_states,
        compare_state_selector,
        compare_submission,
        set_compare_draft_changed,
        set_compare_has_results,
        set_compare_industry_selector_index,
        set_compare_industries_selected,
        set_compare_maximum,
        set_compare_minimum,
        set_compare_selection_message,
        set_compare_states,
        set_compare_state_selector,
        set_compare_submission,
    )


@app.cell
def _(
    industry_options,
    max_amount_thousands,
    min_amount_thousands,
    compare_draft_changed,
    compare_has_results,
    compare_industry_selector_index,
    compare_industries_selected,
    compare_maximum,
    compare_minimum,
    compare_selection_message,
    compare_states,
    compare_state_selector,
    con,
    industry_loan_counts,
    industry_options_with_preview_counts,
    mo,
    set_compare_draft_changed,
    set_compare_has_results,
    set_compare_industry_selector_index,
    set_compare_industries_selected,
    set_compare_maximum,
    set_compare_minimum,
    set_compare_selection_message,
    set_compare_states,
    set_compare_state_selector,
    set_compare_submission,
    state_options,
):
    def add_comparison_industry(value):
        selected = compare_industries_selected()
        if value is not None and value not in selected:
            if len(selected) < 5:
                updated = add_value(selected, value)
                set_compare_industries_selected(updated)
                set_compare_draft_changed(True)
                set_compare_selection_message(None)
                return True
            else:
                set_compare_selection_message(
                    "You can compare up to five industries at a time."
                )
        return False

    def remove_comparison_industry(value):
        updated = remove_value(compare_industries_selected(), value)
        if updated != compare_industries_selected():
            set_compare_industries_selected(updated)
            set_compare_draft_changed(True)
            set_compare_selection_message(None)

    def fill_comparison_example(_):
        set_compare_industries_selected([238220, 561730, 236118])
        set_compare_draft_changed(True)
        set_compare_selection_message(None)

    compare_example_button = mo.ui.button(
        on_click=fill_comparison_example,
        label="Load example comparison",
        kind="success",
    )
    compare_example_helper_text = mo.md(
        "Plumbing/HVAC, landscaping, and residential remodeling. Loads "
        "selections; click Compare industries to see results."
    ).style({"color": "#405968", "font-size": "0.85rem", "margin-top": "0.35rem"})
    # marimo's button colors come from its own internal styling and can't be
    # overridden with custom CSS, so instead we wrap the button in the app's
    # existing teal-accented card look (background tint, teal left border) to
    # make it clearly stand out and tie it to the app's teal palette.
    compare_example_card = mo.vstack(
        [compare_example_button, compare_example_helper_text]
    ).style(
        {
            "background-color": "#f2f7f8",
            "border-left": "3px solid #087e8b",
            "border-radius": "0.45rem",
            "padding": "0.85rem 1rem",
        }
    )

    _compare_min = compare_minimum()
    _compare_max = compare_maximum()
    if (
        _compare_min is not None
        and _compare_max is not None
        and _compare_min <= _compare_max
    ):
        _compare_loan_counts = industry_loan_counts(
            con,
            compare_states(),
            _compare_min * 1000,
            _compare_max * 1000,
        )
    else:
        _compare_loan_counts = None

    compare_industry_search_options = industry_options_with_preview_counts(
        industry_search_options(industry_options), _compare_loan_counts
    )

    compare_industry_selector = resettable_search_dropdown(
        mo,
        compare_industry_search_options,
        compare_industry_selector_index,
        set_compare_industry_selector_index,
        add_comparison_industry,
        "Search industry description or NAICS code to add",
    )

    _compare_labels_by_code = {}
    for _compare_label, _compare_code in industry_options.items():
        _compare_labels_by_code[_compare_code] = _compare_label
    compare_selected_rows = []
    for _compare_code in compare_industries_selected():
        _compare_label = _compare_labels_by_code.get(
            _compare_code, str(_compare_code)
        )

        def remove_selected_industry(
            _button_value, selected_code=_compare_code
        ):
            remove_comparison_industry(selected_code)

        compare_selected_rows.append(
            mo.hstack(
                [
                    mo.md(_compare_label),
                    mo.ui.button(
                        on_click=remove_selected_industry,
                        label=f"Remove {_compare_label}",
                    ),
                ],
                align="center",
            )
        )
    if not compare_selected_rows:
        compare_selected_rows.append(mo.md("No industries selected yet."))

    compare_industry_count = mo.md(
        f"**{len(compare_industries_selected())} of 5 industries selected**"
    )

    def update_compare_states(values):
        set_compare_states(values)
        set_compare_draft_changed(True)

    compare_state_control = multi_choice_control(
        mo,
        state_options,
        compare_states,
        update_compare_states,
        "borrower state",
        "Selected shared borrower states",
        search_options=None,
        get_active_selector=compare_state_selector,
        set_active_selector=set_compare_state_selector,
    )

    def update_compare_minimum(value):
        set_compare_minimum(value)
        set_compare_draft_changed(True)

    def update_compare_maximum(value):
        set_compare_maximum(value)
        set_compare_draft_changed(True)

    compare_minimum_input = mo.ui.number(
        start=0,
        step=0.001,
        value=compare_minimum(),
        label="Minimum approved loan amount (thousands of dollars)",
        full_width=True,
        on_change=update_compare_minimum,
    )
    compare_maximum_input = mo.ui.number(
        start=0,
        step=0.001,
        value=compare_maximum(),
        label="Maximum approved loan amount (thousands of dollars)",
        full_width=True,
        on_change=update_compare_maximum,
    )

    def submit_comparison(_):
        minimum = compare_minimum()
        maximum = compare_maximum()
        industries = compare_industries_selected()
        valid_submission = (
            2 <= len(industries) <= 5
            and len(industries) == len(set(industries))
            and minimum is not None
            and maximum is not None
            and minimum <= maximum
        )
        set_compare_submission(
            {
                "industries": list(industries),
                "states": list(compare_states()),
                "minimum": minimum,
                "maximum": maximum,
            }
        )
        set_compare_has_results(valid_submission)
        set_compare_draft_changed(False)

    def comparison_pending_notice(has_results, draft_changed):
        if has_results and draft_changed:
            return "Comparison filters changed—click Compare industries to update results."
        return None

    def comparison_guidance(industry_count, has_results):
        if has_results:
            return None
        if industry_count < 2:
            return "Select at least two industries and click Compare industries."
        if industry_count > 5:
            return "Select no more than five industries before comparing."
        return "Ready to compare—click Compare industries."

    _comparison_guidance_text = comparison_guidance(
        len(compare_industries_selected()), compare_has_results()
    )
    compare_fields = mo.vstack(
        [
            compare_example_card,
            mo.md("**Selected industries**"),
            compare_industry_count,
            *compare_selected_rows,
            compare_industry_selector,
            mo.md(
                "Counts next to each industry are a live preview under the "
                "borrower state and loan amount filters below; they update as "
                "you change those filters and do not affect submitted results "
                "until you click Compare industries."
            ),
            compare_selection_message
            if compare_selection_message() is not None
            else mo.md(""),
            mo.callout(_comparison_guidance_text, kind="neutral")
            if _comparison_guidance_text is not None
            else mo.md(""),
            compare_state_control,
            compare_minimum_input,
            compare_maximum_input,
        ]
    )
    compare_button = mo.ui.button(
        on_click=submit_comparison,
        label="Compare industries",
        kind="success",
        full_width=True,
    )
    comparison_filters_display = mo.vstack(
        [
            compare_fields,
            compare_button,
            mo.callout(
                comparison_pending_notice(
                    compare_has_results(), compare_draft_changed()
                ),
                kind="warn",
            )
            if comparison_pending_notice(
                compare_has_results(), compare_draft_changed()
            )
            else mo.md(""),
        ]
    )
    comparison_filters_display
    return (
        add_comparison_industry,
        compare_button,
        compare_example_button,
        compare_has_results,
        compare_industries_selected,
        compare_industry_count,
        compare_industry_selector,
        compare_maximum_input,
        compare_minimum_input,
        comparison_guidance,
        comparison_pending_notice,
        comparison_filters_display,
        fill_comparison_example,
        remove_comparison_industry,
        submit_comparison,
    )


@app.cell
def _(compare_submission, mo):
    compare_values = compare_submission()
    if compare_values is None:
        compare_ready = False
        compare_message = None
    elif len(compare_values["industries"]) < 2:
        compare_ready = False
        compare_message = mo.callout(
            "Select at least two industries before comparing.",
            kind="warn",
        )
    elif len(compare_values["industries"]) > 5:
        compare_ready = False
        compare_message = mo.callout(
            "Select no more than five industries before comparing.",
            kind="warn",
        )
    elif len(compare_values["industries"]) != len(
        set(compare_values["industries"])
    ):
        compare_ready = False
        compare_message = mo.callout(
            "Each industry can be selected only once.",
            kind="warn",
        )
    elif (
        compare_values["minimum"] is None
        or compare_values["maximum"] is None
        or compare_values["minimum"] > compare_values["maximum"]
    ):
        compare_ready = False
        compare_message = mo.callout(
            "The minimum loan amount must not be greater than the maximum.",
            kind="danger",
        )
    else:
        compare_ready = True
        compare_message = None

    return compare_message, compare_ready, compare_values


@app.cell
def _(
    compare_values,
    compare_ready,
    compare_industries,
    con,
):
    if compare_ready:
        compare_results = compare_industries(
            con,
            compare_values["industries"],
            compare_values["states"],
            compare_values["minimum"] * 1000,
            compare_values["maximum"] * 1000,
        )
    else:
        compare_results = None
    return (compare_results,)


@app.cell
def _(compare_results, compare_values, mo):
    compare_metric_selector = mo.ui.dropdown(
        options=[
            "Loan count",
            "Total approved dollars",
            "Median loan size",
        ],
        value="Loan count",
        label="Chart metric",
    )
    if compare_results is not None:
        _comparison_applied_industries = []
        for _code in compare_values["industries"]:
            for _result in compare_results["results"]:
                if _result["naics_code"] == _code:
                    _comparison_applied_industries.append(
                        f'{_result["industry"]} ({_result["naics_code"]})'
                    )
                    break
        _compare_states_text = ", ".join(compare_values["states"])
        if not _compare_states_text:
            _compare_states_text = "All borrower states"
        compare_applied_filters = mo.md(
            f"""
            **Applied comparison filters:** {", ".join(_comparison_applied_industries)};
            borrower states: {_compare_states_text};
            loan range: ${compare_values["minimum"] * 1000:,.0f}–$
            {compare_values["maximum"] * 1000:,.0f}.
            """
        )
        comparison_chart_controls = mo.vstack(
            [compare_applied_filters, compare_metric_selector]
        )
    else:
        comparison_chart_controls = mo.md("")
    comparison_chart_controls
    return (compare_metric_selector,)


@app.cell
def _(
    alt,
    compare_message,
    compare_results,
    compare_values,
    compare_status_labels,
    compare_metric_selector,
    comparison_result_text,
    comparison_sample_note,
    mo,
    pl,
    set_compare_draft_changed,
    set_compare_states,
    should_offer_all_states,
):
    if compare_results is not None:

        def _dollars_or_na(_value):
            if _value is None:
                return "Not available"
            return f"${_value:,.0f}"

        def _count_or_dash(_value):
            if _value is None:
                return "—"
            return f"{_value:,}"

        comparison_rows = []
        status_details = {}
        validation_rows = []
        for _comparison_result in compare_results["results"]:
            has_matches = _comparison_result["loan_count"] > 0
            leading_lender_text = "Not available"
            if has_matches:
                total_dollars_value = _comparison_result["total_approved_dollars"]
                median_value = _comparison_result["median_loan"]
            else:
                total_dollars_value = None
                median_value = None
            if _comparison_result["leading_lender"] is not None:
                leading_lender_text = (
                    f'{_comparison_result["leading_lender"]} '
                    f'({_comparison_result["leading_lender_loan_count"]:,} loans)'
                )
            _loan_count = _comparison_result["loan_count"]
            comparison_rows.append(
                {
                    "Industry": _comparison_result["industry"],
                    "NAICS code": str(_comparison_result["naics_code"]),
                    "Result": comparison_result_text(_loan_count),
                    "Loan count": _loan_count,
                    "Total approved dollars": total_dollars_value,
                    "Median approved loan": median_value,
                    "Distinct lender count": _comparison_result["lender_count"],
                    "Leading lender by loan count": leading_lender_text,
                    "Sample size note": comparison_sample_note(_loan_count),
                }
            )

            status_rows = []
            for _status_code, _status_count in _comparison_result["status_breakdown"]:
                if _status_code is None:
                    _status_label = "Missing status"
                else:
                    _status_label = compare_status_labels.get(
                        _status_code, _status_code
                    )
                status_rows.append(
                    {
                        "Recorded status": (
                            f"{_status_label} ({_status_code or 'NULL'})"
                        ),
                        "Loan count": _status_count,
                    }
                )
            if not status_rows:
                status_rows.append(
                    {
                        "Recorded status": "No matching loans",
                        "Loan count": None,
                    }
                )
            status_details[
                f'{_comparison_result["industry"]} ({_comparison_result["naics_code"]}) — loan-status breakdown'
            ] = mo.ui.table(
                pl.DataFrame(status_rows),
                selection=None,
                show_download=False,
                show_column_summaries=True,
                format_mapping={"Loan count": _count_or_dash},
            )
            validation_rows.append(
                {
                    "Industry": _comparison_result["industry"],
                    "NAICS code": str(_comparison_result["naics_code"]),
                    "Rows before join": _comparison_result["before_join_count"],
                    "Rows after join": _comparison_result["after_join_count"],
                }
            )
        compare_chart_rows = []
        for _chart_result in compare_results["results"]:
            compare_chart_rows.append(
                {
                    "Industry": (
                        f'{_chart_result["industry"]} ({_chart_result["naics_code"]})'
                    ),
                    "Loan count": _chart_result["loan_count"],
                    "Total approved dollars": _chart_result[
                        "total_approved_dollars"
                    ],
                    "Median loan size": _chart_result["median_loan"],
                }
            )
        compare_chart_data = pl.DataFrame(compare_chart_rows).with_columns(
            pl.col("Total approved dollars").cast(pl.Float64),
            pl.col("Median loan size").cast(pl.Float64),
        )
        if compare_metric_selector.value == "Loan count":
            compare_chart_field = "Loan count"
            compare_chart_axis = alt.Axis(format=",d", tickMinStep=1, grid=False)
            compare_chart_tooltip = alt.Tooltip(
                "Loan count:Q", title="Loan count", format=","
            )
        elif compare_metric_selector.value == "Total approved dollars":
            compare_chart_field = "Total approved dollars"
            compare_chart_axis = alt.Axis(format="$,.2s", grid=False)
            compare_chart_tooltip = alt.Tooltip(
                "Total approved dollars:Q",
                title="Total approved dollars",
                format="$,.0f",
            )
        else:
            compare_chart_field = "Median loan size"
            compare_chart_axis = alt.Axis(format="$,.2s", grid=False)
            compare_chart_tooltip = alt.Tooltip(
                "Median loan size:Q", title="Median loan size", format="$,.0f"
            )
        compare_chart = (
            alt.Chart(compare_chart_data)
            .mark_bar(color="#087e8b")
            .encode(
                x=alt.X(
                    f"{compare_chart_field}:Q",
                    title=compare_chart_field,
                    scale=alt.Scale(domainMin=0),
                    axis=compare_chart_axis,
                ),
                y=alt.Y(
                    "Industry:N",
                    title=None,
                    sort="-x",
                    axis=alt.Axis(labelLimit=560, grid=False),
                ),
                tooltip=[
                    alt.Tooltip("Industry:N", title="Industry"),
                    compare_chart_tooltip,
                ],
            )
            .properties(
                title=f"{compare_chart_field} by industry",
                width="container",
                height=max(160, min(420, compare_chart_data.height * 56)),
            )
            .configure(
                axis={
                    "labelColor": "#344f5e",
                    "titleColor": "#12324a",
                    "labelFontSize": 12,
                    "domainColor": "#c7d7dc",
                    "tickColor": "#c7d7dc",
                },
                view={"stroke": None},
                title={"color": "#12324a", "fontSize": 16},
            )
        )
        comparison_chart_display = compare_chart
        comparison_table = mo.ui.table(
            pl.DataFrame(comparison_rows),
            selection=None,
            show_download=False,
            label="Industry comparison",
            show_column_summaries=True,
            format_mapping={
                "Loan count": _count_or_dash,
                "Total approved dollars": _dollars_or_na,
                "Median approved loan": _dollars_or_na,
                "Distinct lender count": _count_or_dash,
            },
        )
        compare_status_details = mo.accordion(status_details, multiple=True)
        compare_validation = mo.accordion(
            {
                "Technical validation: rows before and after each NAICS join": mo.ui.table(
                    pl.DataFrame(validation_rows),
                    selection=None,
                    show_download=False,
                    show_column_summaries=True,
                )
            }
        )

        def _use_all_comparison_states(_):
            set_compare_states([])
            set_compare_draft_changed(True)

        if should_offer_all_states(
            compare_values["states"], compare_results["results"]
        ):
            use_all_states_notice = mo.callout(
                mo.hstack(
                    [
                        mo.md(
                            "One or more selected industries have no matching "
                            "loans in the selected borrower state(s). Use all "
                            "states to clear the state filter, then click "
                            "Compare industries again to update results."
                        ),
                        mo.ui.button(
                            on_click=_use_all_comparison_states,
                            label="Use all states",
                        ),
                    ],
                    align="center",
                    justify="start",
                ),
                kind="warn",
            )
        else:
            use_all_states_notice = mo.md("")

        compare_results_display = mo.vstack(
            [
                use_all_states_notice,
                comparison_chart_display,
                mo.callout(
                    "All recorded loan statuses are included. These figures describe lending activity, not approval odds. When leading lenders tie, the alphabetically earliest BankName is shown.",
                    kind="neutral",
                ),
                mo.accordion(
                    {
                        "**View exact comparison values**": comparison_table
                    }
                ),
                compare_status_details,
                compare_validation,
            ]
        )
    else:
        compare_chart_data = None
        compare_results_display = compare_message
    compare_results_display
    return compare_chart_data, compare_metric_selector


@app.cell
def _(mo, section_heading):
    mo.vstack(
        [
            mo.Html('<div aria-hidden="true" style="height: 1.5rem"></div>'),
            section_heading(
                "03 · Ask about the data",
                "Ask about recorded SBA lending activity by industry, location, lender, loan size, or year.",
                divider=True,
            ),
        ],
        gap=0.35,
    )
    return


@app.cell
def _(mo):
    # allow_self_loops lets a callback (for example an example button) update
    # this same state that other cells also read, same as the search filters above.
    ask_history, set_ask_history = mo.state([], allow_self_loops=True)
    ask_question_text, set_ask_question_text = mo.state("", allow_self_loops=True)
    ask_job, set_ask_job = mo.state(None, allow_self_loops=True)
    ask_error_message, set_ask_error_message = mo.state(None, allow_self_loops=True)
    ask_previous_question, set_ask_previous_question = mo.state(None, allow_self_loops=True)
    ask_previous_request, set_ask_previous_request = mo.state(None, allow_self_loops=True)
    # Holds the original question text while a clarification is outstanding,
    # so a short reply like "Loan count" can be combined with it instead of
    # being interpreted as its own, incomplete standalone question.
    ask_pending_question, set_ask_pending_question = mo.state(None, allow_self_loops=True)
    return (
        ask_error_message,
        ask_history,
        ask_job,
        ask_pending_question,
        ask_previous_question,
        ask_previous_request,
        ask_question_text,
        set_ask_error_message,
        set_ask_history,
        set_ask_job,
        set_ask_pending_question,
        set_ask_previous_question,
        set_ask_previous_request,
        set_ask_question_text,
    )


@app.cell
def _(amount_valid, mo, search_submitted):
    if search_submitted and amount_valid:
        ask_scope_selector = mo.ui.radio(
            options=["Full dataset", "Use my submitted search"],
            value="Full dataset",
            label="Question scope",
            inline=True,
        )
    else:
        ask_scope_selector = mo.ui.radio(
            options=["Full dataset"],
            value="Full dataset",
            label="Question scope",
            inline=True,
        )
    return (ask_scope_selector,)


@app.cell
def _(
    ask_data_question,
    ask_history,
    ask_pending_question,
    ask_previous_question,
    ask_previous_request,
    ask_question_text,
    ask_scope_selector,
    mo,
    openrouter_api_key,
    set_ask_error_message,
    set_ask_history,
    set_ask_job,
    set_ask_pending_question,
    set_ask_previous_question,
    set_ask_previous_request,
    set_ask_question_text,
    suggestion_executor,
):
    def update_ask_question_text(value):
        set_ask_question_text(value)

    def submit_ask_question(value):
        question = value.strip() if isinstance(value, str) else ""
        set_ask_error_message(None)
        if not question:
            set_ask_error_message("Enter a question about the recorded lending data.")
        elif not openrouter_api_key:
            set_ask_error_message(
                "OpenRouter is not configured. Add OPENROUTER_API_KEY to your local "
                ".env file or your Render environment settings."
            )
        else:
            future = suggestion_executor.submit(
                ask_data_question,
                question,
                openrouter_api_key,
                ask_previous_question(),
                ask_previous_request(),
                ask_pending_question(),
            )
            set_ask_job((question, ask_scope_selector.value, future))

    def fill_ask_example_one(_click):
        set_ask_question_text(
            "Which lenders made the most landscaping loans in Massachusetts?"
        )

    def fill_ask_example_two(_click):
        set_ask_question_text(
            "Compare median loan sizes for plumbing/HVAC services and landscaping in Massachusetts."
        )

    def fill_ask_example_three(_click):
        # Spelling out "by loan count" keeps this example from landing on the
        # metric-clarification question, so clicking it produces a result.
        set_ask_question_text(
            "How has manufacturing lending in California changed by year, by loan count?"
        )

    def fill_ask_example_four(_click):
        set_ask_question_text(
            "Which industries had the most approved loan dollars nationwide?"
        )

    def clear_ask_conversation(_click):
        set_ask_history([])
        set_ask_job(None)
        set_ask_error_message(None)
        # Clearing also drops the follow-up context, so "What about California?"
        # after a Clear starts fresh instead of reusing the old conversation.
        set_ask_previous_question(None)
        set_ask_previous_request(None)
        set_ask_pending_question(None)
        set_ask_question_text("")

    ask_question_form = mo.ui.text(
        value=ask_question_text(),
        label="Your question",
        placeholder="Which lenders made the most landscaping loans in Massachusetts?",
        full_width=True,
        on_change=update_ask_question_text,
    ).form(
        submit_button_label="Ask",
        bordered=False,
        on_change=submit_ask_question,
    )

    ask_example_buttons = mo.vstack(
        [
            mo.ui.button(
                on_click=fill_ask_example_one,
                label="Which lenders made the most landscaping loans in Massachusetts?",
            ),
            mo.ui.button(
                on_click=fill_ask_example_two,
                label="Compare median loan sizes for plumbing/HVAC services and landscaping in Massachusetts.",
            ),
            mo.ui.button(
                on_click=fill_ask_example_three,
                label="How has manufacturing lending in California changed by year, by loan count?",
            ),
            mo.ui.button(
                on_click=fill_ask_example_four,
                label="Which industries had the most approved loan dollars nationwide?",
            ),
        ],
        gap=0.35,
    )

    ask_clear_button = mo.ui.button(
        on_click=clear_ask_conversation,
        label="Clear conversation",
        disabled=not ask_history(),
    )

    ask_panel = mo.vstack(
        [
            mo.md(
                "Ask a question, or choose an example below to fill the question box."
            ),
            ask_scope_selector,
            ask_question_form,
            mo.md("**Try a question:**"),
            ask_example_buttons,
            mo.md(
                "Include an industry, location, amount range, or time period. "
                "You can follow up with questions like “What about California?”"
            ),
            ask_clear_button,
        ],
        gap=0.4,
    ).style(
        {
            "background-color": "#f2f7f8",
            "border": "1px solid #d5e4e7",
            "border-radius": "0.55rem",
            "padding": "1rem",
        }
    )
    return (ask_panel,)


@app.cell
def _(ask_panel):
    ask_panel
    return


@app.cell
def _(ask_job, mo):
    if ask_job() is not None:
        ask_progress_refresh = mo.ui.refresh(default_interval=0.5, label="")
        ask_progress_refresh_display = ask_progress_refresh.style({"display": "none"})
    else:
        ask_progress_refresh = None
        ask_progress_refresh_display = mo.md("")
    ask_progress_refresh_display
    return (ask_progress_refresh,)


@app.cell
def _(ask_error_message, ask_job, mo):
    if ask_job() is not None:
        ask_status_display = mo.callout("Reading your question…", kind="info")
    elif ask_error_message() is not None:
        ask_status_display = mo.callout(ask_error_message(), kind="warn")
    else:
        ask_status_display = mo.md("")
    ask_status_display
    return


@app.cell
def _(
    amount_valid,
    ask_history,
    ask_job,
    ask_pending_question,
    ask_previous_request,
    ask_progress_refresh,
    con,
    high_amount,
    industry_options,
    low_amount,
    max_amount_thousands,
    max_approval_date,
    min_amount_thousands,
    min_approval_date,
    openrouter_error_message,
    requests,
    run_question,
    search_submitted,
    selected_codes,
    selected_groups,
    selected_states,
    set_ask_history,
    set_ask_job,
    set_ask_pending_question,
    set_ask_previous_question,
    set_ask_previous_request,
    state_options,
    thousands_to_dollars,
    validate_question_request,
):
    if ask_progress_refresh is not None:
        ask_refresh_tick = ask_progress_refresh.value

    ask_dataset_min_amount = thousands_to_dollars(min_amount_thousands)
    ask_dataset_max_amount = thousands_to_dollars(max_amount_thousands)

    def build_ask_scope(scope_choice):
        if scope_choice == "Use my submitted search" and search_submitted and amount_valid:
            scope = {
                "industries": list(selected_codes),
                "industry_groups": list(selected_groups),
                "states": list(selected_states),
                "min_amount": low_amount,
                "max_amount": high_amount,
                "dataset_min_amount": ask_dataset_min_amount,
                "dataset_max_amount": ask_dataset_max_amount,
            }
            return scope, "your submitted search filters"
        scope = {
            "industries": [],
            "industry_groups": [],
            "states": [],
            "min_amount": ask_dataset_min_amount,
            "max_amount": ask_dataset_max_amount,
            "dataset_min_amount": ask_dataset_min_amount,
            "dataset_max_amount": ask_dataset_max_amount,
        }
        return scope, "the full dataset"

    def append_ask_turn(turn):
        # Appending to history (rather than replacing it) is what keeps earlier
        # answers visible even when this question ends in an error.
        set_ask_history(ask_history() + [turn])

    current_ask_job = ask_job()
    if current_ask_job is not None and current_ask_job[2].done():
        ask_question_value, ask_scope_choice, ask_future = current_ask_job
        ask_scope, ask_scope_label = build_ask_scope(ask_scope_choice)

        try:
            ask_suggestion = ask_future.result()
        except requests.RequestException as error:
            append_ask_turn(
                {
                    "question": ask_question_value,
                    "scope_label": ask_scope_label,
                    "status": "error",
                    "error_message": "We couldn’t get an answer. Try again in a moment.",
                    "error_detail": openrouter_error_message(error),
                }
            )
            set_ask_job(None)
        except ValueError as error:
            append_ask_turn(
                {
                    "question": ask_question_value,
                    "scope_label": ask_scope_label,
                    "status": "error",
                    "error_message": "We couldn’t get an answer. Try again in a moment.",
                    "error_detail": str(error),
                }
            )
            set_ask_job(None)
        else:
            try:
                ask_validated = validate_question_request(
                    ask_suggestion,
                    list(industry_options.values()),
                    state_options,
                    ask_scope,
                    ask_previous_request(),
                )
            except ValueError as error:
                append_ask_turn(
                    {
                        "question": ask_question_value,
                        "scope_label": ask_scope_label,
                        "status": "error",
                        "error_message": "That question couldn’t be answered as asked.",
                        "error_detail": str(error),
                    }
                )
                set_ask_job(None)
            else:
                if ask_validated["needs_clarification"]:
                    append_ask_turn(
                        {
                            "question": ask_question_value,
                            "scope_label": ask_scope_label,
                            "status": "clarification",
                            "clarification_question": ask_validated["clarification_question"],
                        }
                    )
                    # Keep the original question text across repeated rounds of
                    # clarification (a pending question already in progress),
                    # so a later short reply still combines with the question
                    # that actually needed answering, not with an interim reply.
                    pending_original_question = (
                        ask_pending_question()["question"]
                        if ask_pending_question() is not None
                        else ask_question_value
                    )
                    set_ask_pending_question(
                        {
                            "question": pending_original_question,
                            "clarification_question": ask_validated["clarification_question"],
                        }
                    )
                    set_ask_job(None)
                elif ask_validated["is_unsupported"]:
                    append_ask_turn(
                        {
                            "question": ask_question_value,
                            "scope_label": ask_scope_label,
                            "status": "unsupported",
                            "unsupported_reason": ask_validated["unsupported_reason"],
                        }
                    )
                    set_ask_pending_question(None)
                    set_ask_job(None)
                else:
                    ask_results = run_question(
                        con, ask_validated, min_approval_date, max_approval_date
                    )
                    append_ask_turn(
                        {
                            "question": ask_question_value,
                            "scope_label": ask_scope_label,
                            "status": "answered",
                            "request": ask_validated,
                            "results": ask_results,
                        }
                    )
                    # Only a fully answered question becomes follow-up context, so a
                    # clarification or an error does not silently change the topic
                    # of the next "What about California?"-style question. When
                    # this answer completed a pending clarification, the original
                    # question (not the short reply, e.g. "Loan count") is kept as
                    # the follow-up topic, so the next question's prompt context
                    # stays meaningful.
                    previous_question_text = (
                        ask_pending_question()["question"]
                        if ask_pending_question() is not None
                        else ask_question_value
                    )
                    set_ask_previous_question(previous_question_text)
                    set_ask_previous_request(ask_validated)
                    # A fully answered question resolves any outstanding
                    # clarification, so the next short reply is not mistakenly
                    # combined with an already-settled question.
                    set_ask_pending_question(None)
                    set_ask_job(None)
    return


@app.cell
def _(
    ACTIVITY_NOT_ODDS_NOTE,
    COMPARISON_METRIC_KEYS,
    DATA_SNAPSHOT_DATE,
    YEAR_TYPE_LABELS,
    alt,
    ask_history,
    build_explanation,
    comparison_result_text,
    comparison_sample_note,
    describe_filters,
    describe_warnings,
    industry_options,
    mo,
    pl,
):
    ask_labels_by_code = {code: label for label, code in industry_options.items()}

    ask_chart_style = {
        "axis": {
            "labelColor": "#344f5e",
            "titleColor": "#12324a",
            "labelFontSize": 12,
            "grid": False,
            "domainColor": "#c7d7dc",
            "tickColor": "#c7d7dc",
        },
        "view": {"stroke": None},
        "title": {"color": "#12324a", "fontSize": 16},
    }

    def ask_dollars_or_na(value):
        return "Not available" if value is None else f"${value:,.0f}"

    def ask_count_or_dash(value):
        return "—" if value is None else f"{value:,}"

    def build_ask_chart(request, results):
        question_type = request["question_type"]
        if question_type == "ranking":
            rankings = results["rankings"]
            if rankings.height == 0:
                return None
            rank_by = request["rank_by"]
            label_column = {
                "lender": "Lender",
                "industry": "Industry",
                "state": "Borrower state",
            }[rank_by]
            metric = request["ranking_metric"]
            chart_data = rankings
            chart_label_column = label_column
            if rank_by == "industry":
                # Two different NAICS codes can share the same displayed
                # industry name (e.g. a pre- and post-2022 NAICS
                # reclassification both named "Gasoline Stations with
                # Convenience Stores"). Plotting by name alone lets
                # Vega-Lite's default bar stacking silently sum their two
                # bars into one, inflating and reordering that bar relative
                # to the table and narrative, which both already key off the
                # distinct NAICS code. Appending the code to the chart's
                # category label keeps every industry's identity distinct.
                chart_data = rankings.with_columns(
                    (
                        pl.col("Industry")
                        + " ("
                        + pl.col("NAICS code").cast(pl.String)
                        + ")"
                    ).alias("Industry label")
                )
                chart_label_column = "Industry label"
            axis = (
                alt.Axis(format=",d", tickMinStep=1)
                if metric == "Loan count"
                else alt.Axis(format="$,.2s")
            )
            return (
                alt.Chart(chart_data)
                .mark_bar(color="#087e8b")
                .encode(
                    x=alt.X(f"{metric}:Q", title=metric, axis=axis),
                    y=alt.Y(
                        f"{chart_label_column}:N",
                        sort="-x",
                        title=None,
                        axis=alt.Axis(labelLimit=420),
                    ),
                    tooltip=[
                        alt.Tooltip(f"{chart_label_column}:N", title=label_column),
                        alt.Tooltip(f"{metric}:Q", title=metric, format=","),
                    ],
                )
                .properties(
                    title=f"Top {label_column.lower()}s by {metric.lower()}",
                    width="container",
                    height=max(160, min(420, rankings.height * 36)),
                )
                .configure(**ask_chart_style)
            )
        if question_type == "comparison":
            comparison_rows = results["comparison"]["results"]
            if not comparison_rows:
                return None
            metric = request["metric"]
            metric_key = COMPARISON_METRIC_KEYS[metric]
            chart_rows = [
                {
                    "Industry": f'{row["industry"]} ({row["naics_code"]})',
                    metric: row[metric_key] if row[metric_key] is not None else 0,
                }
                for row in comparison_rows
            ]
            chart_data = pl.DataFrame(chart_rows)
            axis = (
                alt.Axis(format=",d", tickMinStep=1)
                if metric == "Loan count"
                else alt.Axis(format="$,.2s")
            )
            return (
                alt.Chart(chart_data)
                .mark_bar(color="#087e8b")
                .encode(
                    x=alt.X(f"{metric}:Q", title=metric, axis=axis),
                    y=alt.Y(
                        "Industry:N",
                        sort="-x",
                        title=None,
                        axis=alt.Axis(labelLimit=420),
                    ),
                    tooltip=[
                        alt.Tooltip("Industry:N", title="Industry"),
                        alt.Tooltip(f"{metric}:Q", title=metric, format=","),
                    ],
                )
                .properties(
                    title=f"{metric} by industry",
                    width="container",
                    height=max(160, min(420, chart_data.height * 56)),
                )
                .configure(**ask_chart_style)
            )
        if question_type == "trend":
            trend_rows = results["trend"]
            if not trend_rows:
                return None
            metric = request["metric"]
            trend_data = pl.DataFrame(trend_rows)
            axis = (
                alt.Axis(format=",d", tickMinStep=1)
                if metric == "Loan count"
                else alt.Axis(format="$,.2s")
            )
            return (
                alt.Chart(trend_data)
                .mark_line(color="#087e8b", point=True)
                .encode(
                    x=alt.X("Year:O", title="Year"),
                    y=alt.Y(f"{metric}:Q", title=metric, axis=axis),
                    tooltip=[
                        alt.Tooltip("Year:O", title="Year"),
                        alt.Tooltip(f"{metric}:Q", title=metric, format=","),
                        alt.Tooltip("Partial period:N", title="Partial period"),
                    ],
                )
                .properties(
                    title=f"{metric} by year",
                    width="container",
                    height=260,
                )
                .configure(**ask_chart_style)
            )
        return None

    def build_ask_table(request, results):
        question_type = request["question_type"]
        if question_type == "summary":
            summary = results["summary"]
            rows = [
                {
                    "Loan count": summary["loan_count"],
                    "Total approved dollars": summary["total_approved"],
                    "Median approved loan": summary["median_approved"],
                    "Distinct lenders": summary["lender_count"],
                }
            ]
            return mo.ui.table(
                pl.DataFrame(rows),
                selection=None,
                show_download=False,
                show_column_summaries=True,
                format_mapping={
                    "Total approved dollars": ask_dollars_or_na,
                    "Median approved loan": ask_dollars_or_na,
                },
            )
        if question_type == "ranking":
            rankings = results["rankings"]
            if rankings.height == 0:
                return None
            if "NAICS code" in rankings.columns:
                rankings = rankings.with_columns(pl.col("NAICS code").cast(pl.String))
            return mo.ui.table(
                rankings,
                selection=None,
                show_download=False,
                show_column_summaries=True,
            )
        if question_type == "comparison":
            comparison_rows = results["comparison"]["results"]
            if not comparison_rows:
                return None
            table_rows = []
            for row in comparison_rows:
                has_matches = row["loan_count"] > 0
                leading_lender_text = "Not available"
                if row["leading_lender"] is not None:
                    leading_lender_text = (
                        f'{row["leading_lender"]} '
                        f'({row["leading_lender_loan_count"]:,} loans)'
                    )
                table_rows.append(
                    {
                        "Industry": row["industry"],
                        "NAICS code": str(row["naics_code"]),
                        "Result": comparison_result_text(row["loan_count"]),
                        "Loan count": row["loan_count"],
                        "Total approved dollars": (
                            row["total_approved_dollars"] if has_matches else None
                        ),
                        "Median approved loan": row["median_loan"] if has_matches else None,
                        "Distinct lender count": row["lender_count"],
                        "Leading lender by loan count": leading_lender_text,
                        "Sample size note": comparison_sample_note(row["loan_count"]),
                    }
                )
            return mo.ui.table(
                pl.DataFrame(table_rows),
                selection=None,
                show_download=False,
                show_column_summaries=True,
                format_mapping={
                    "Loan count": ask_count_or_dash,
                    "Total approved dollars": ask_dollars_or_na,
                    "Median approved loan": ask_dollars_or_na,
                    "Distinct lender count": ask_count_or_dash,
                },
            )
        if question_type == "trend":
            trend_rows = results["trend"]
            if not trend_rows:
                return None
            return mo.ui.table(
                pl.DataFrame(trend_rows),
                selection=None,
                show_download=False,
                show_column_summaries=True,
            )
        return None

    def render_ask_turn(turn):
        question_line = mo.md(f"**Q: {turn['question']}**")

        if turn["status"] == "error":
            body = mo.vstack(
                [
                    mo.callout(turn["error_message"], kind="danger"),
                    mo.accordion({"Technical details": mo.md(turn["error_detail"])}),
                ]
            )
            return mo.vstack([question_line, body], gap=0.3)

        if turn["status"] == "clarification":
            body = mo.callout(turn["clarification_question"], kind="info")
            return mo.vstack([question_line, body], gap=0.3)

        if turn["status"] == "unsupported":
            body = mo.callout(turn["unsupported_reason"], kind="neutral")
            return mo.vstack([question_line, body], gap=0.3)

        request = turn["request"]
        results = turn["results"]
        answer_text = build_explanation(request, results, ask_labels_by_code)
        filters_text, hidden_labels = describe_filters(request, ask_labels_by_code)
        warnings = describe_warnings(request)

        items = [
            question_line,
            mo.md(f"*Scope: {turn['scope_label']}.*"),
            mo.md(answer_text),
        ]

        chart = build_ask_chart(request, results)
        if chart is not None:
            items.append(chart)

        table = build_ask_table(request, results)
        if table is not None:
            items.append(mo.accordion({"View supporting data": table}))

        items.append(mo.md(f"**Applied filters:** {filters_text}"))
        if hidden_labels:
            items.append(
                mo.accordion(
                    {
                        "View included industries": mo.md(
                            "\n".join(f"- {label}" for label in hidden_labels)
                        )
                    }
                )
            )

        if warnings:
            items.append(mo.callout(" ".join(warnings), kind="warn"))

        snapshot_note = f"Data snapshot: {DATA_SNAPSHOT_DATE:%Y-%m-%d}."
        if request["question_type"] == "trend":
            snapshot_note += (
                f" Years shown are {YEAR_TYPE_LABELS[request['year_type']].lower()}."
            )
        items.append(mo.md(snapshot_note))
        items.append(mo.md(f"*{ACTIVITY_NOT_ODDS_NOTE}*"))

        return mo.vstack(items, gap=0.3).style(
            {
                "background-color": "#ffffff",
                "border": "1px solid #d5e4e7",
                "border-radius": "0.55rem",
                "padding": "1rem",
            }
        )

    if ask_history():
        ask_conversation_display = mo.vstack(
            [render_ask_turn(turn) for turn in reversed(ask_history())],
            gap=0.6,
        )
    else:
        ask_conversation_display = mo.md(
            "*Your questions and answers will appear here.*"
        )
    ask_conversation_display
    return


if __name__ == "__main__":
    app.run()
