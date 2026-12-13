"""Interpret a lending question into a validated request, then answer it with
predefined, parameterized DuckDB queries. The AI never writes SQL and never
supplies the final numbers; it only proposes which supported question this is
and which filters apply, and every proposed value is checked against the
database before any query runs.
"""

from datetime import date
from typing import Any

import json

import requests

from ai_filters import (
    OPENROUTER_MODEL,
    OPENROUTER_URL,
    validate_naics_codes_with_groups,
    validate_optional_amount_range,
    validate_request_headers,
    validate_state,
)
from industry_comparison import compare_industries
from market_overview import (
    RANKING_METRICS,
    fetch_industry_rankings,
    fetch_lender_rankings,
    fetch_state_rankings,
    fetch_summary,
)
from selection_controls import INDUSTRY_SEARCH_ALIASES, compact_industries_summary


QUESTION_TYPES = ("summary", "ranking", "comparison", "trend", "unsupported")
RANK_BY_OPTIONS = ("lender", "industry", "state")
YEAR_TYPES = ("calendar", "fiscal")
# The same three metric names used by the industry-comparison chart, reused here
# so every chart in the app labels the same figure the same way.
CHART_METRICS = ("Loan count", "Total approved dollars", "Median loan size")
DEFAULT_RANKING_LIMIT = 10
MAX_RANKING_LIMIT = 20

YEAR_TYPE_LABELS = {
    "calendar": "Calendar year (Jan–Dec)",
    "fiscal": "Federal fiscal year (Oct–Sep)",
}

# A short, repeated reminder: recorded lending activity is not an approval odds
# estimate. Every answer below shows this same sentence.
ACTIVITY_NOT_ODDS_NOTE = (
    "This reflects recorded lending activity, not approval odds, lender "
    "preference, or eligibility for a loan."
)


def _naics_alias_hints() -> str:
    hints = []
    for code, aliases in INDUSTRY_SEARCH_ALIASES.items():
        for alias in aliases:
            hints.append(f"{alias} = NAICS {code}")
    if not hints:
        return ""
    return "Known industry aliases: " + "; ".join(hints) + "."


def _fiscal_year_period(year: int) -> tuple[date, date]:
    # The SBA's federal fiscal year runs October 1 of the prior calendar year
    # through September 30 of the named year.
    return date(year - 1, 10, 1), date(year, 9, 30)


def _calendar_year_period(year: int) -> tuple[date, date]:
    return date(year, 1, 1), date(year, 12, 31)


def _period_is_partial(
    year: int,
    year_type: str,
    dataset_min_date: date,
    dataset_max_date: date,
) -> bool:
    if year_type == "fiscal":
        start, end = _fiscal_year_period(year)
    else:
        start, end = _calendar_year_period(year)
    return start < dataset_min_date or end > dataset_max_date


def _scope_where(
    industries: list[Any], states: list[str], min_amount: float, max_amount: float
) -> tuple[str, list[Any]]:
    conditions = ["GrossApproval BETWEEN ? AND ?"]
    params: list[Any] = [min_amount, max_amount]
    if industries:
        conditions.append("NaicsCode = ANY(?)")
        params.append(industries)
    if states:
        conditions.append("BorrState = ANY(?)")
        params.append(states)
    return " AND ".join(conditions), params


def fetch_year_trend(
    con: Any,
    industries: list[Any],
    states: list[str],
    min_amount: float,
    max_amount: float,
    year_type: str,
    dataset_min_date: date,
    dataset_max_date: date,
) -> Any:
    if year_type not in YEAR_TYPES:
        raise ValueError("Choose a supported year type (calendar or fiscal).")

    where_clause, params = _scope_where(industries, states, min_amount, max_amount)
    year_expression = "ApprovalFY" if year_type == "fiscal" else "EXTRACT(YEAR FROM ApprovalDate)"
    rows = con.execute(
        f"""
        SELECT
            CAST({year_expression} AS BIGINT) AS "Year",
            COUNT(*) AS "Loan count",
            CAST(ROUND(SUM(GrossApproval)) AS BIGINT) AS "Total approved dollars",
            CAST(ROUND(MEDIAN(GrossApproval)) AS BIGINT) AS "Median loan size"
        FROM loans
        WHERE {where_clause}
        GROUP BY 1
        ORDER BY 1
        """,
        params,
    ).fetchall()

    trend_rows = []
    for year, loan_count, total_dollars, median_loan in rows:
        trend_rows.append(
            {
                "Year": year,
                "Loan count": loan_count,
                "Total approved dollars": total_dollars,
                "Median loan size": median_loan,
                "Partial period": _period_is_partial(
                    year, year_type, dataset_min_date, dataset_max_date
                ),
            }
        )
    return trend_rows


def _validate_states(
    proposed_states: list[Any], states: list[str]
) -> tuple[list[str], list[str]]:
    valid_states = []
    invalid_states = []
    for proposed_state in proposed_states:
        valid_state, invalid_state = validate_state(proposed_state, states)
        if valid_state is not None and valid_state not in valid_states:
            valid_states.append(valid_state)
        elif invalid_state is not None:
            invalid_states.append(invalid_state)
    return valid_states, invalid_states


def _resolve_scoped_field(
    mentioned: bool,
    resolved_value: Any,
    previous_request: dict[str, Any] | None,
    scope_value: Any,
    previous_key: str,
) -> Any:
    """Tri-state merge: an explicitly mentioned value always wins; otherwise a
    follow-up keeps the previous validated request's value, and a fresh
    question keeps the chosen scope's value."""
    if mentioned:
        return resolved_value
    if previous_request is not None:
        return previous_request[previous_key]
    return scope_value


def ask_data_question(
    question: str,
    api_key: str,
    previous_question: str | None,
    previous_request: dict[str, Any] | None,
    pending_clarification: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Call the configured OpenRouter model and return its raw, unvalidated JSON.

    `pending_clarification`, when not None, is {"question": the original
    question that needed clarification, "clarification_question": the
    question we asked back}. It is only set while a clarification is still
    outstanding, so the model can combine a short reply (for example "Loan
    count") with the original question it belongs to, instead of that reply
    being interpreted as its own unrelated, incomplete question.
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/Yashu-Babson/sba-buybox-lens",
        "X-Title": "SBA 7(a) Buybox lens",
    }
    validate_request_headers(headers)

    context_lines = []
    if previous_question is not None and previous_request is not None:
        context_lines.append(f"Previous question: {previous_question}")
        context_lines.append(
            "Previous validated request (JSON), for follow-up questions: "
            + json.dumps(previous_request)
        )
    if pending_clarification is not None:
        context_lines.append(
            "The question \""
            + pending_clarification["question"]
            + "\" needed clarification: \""
            + pending_clarification["clarification_question"]
            + "\". If the new question below answers that clarification (for "
            "example a single word like \"Loan count\" or \"Massachusetts\"), "
            "combine it with that original question to build one complete, "
            "standalone structured request for the original question, and set "
            "is_follow_up to false, since the combined request fully "
            "re-describes its own scope. If the new question below is clearly "
            "unrelated to that pending clarification, ignore this note and "
            "interpret it as its own new question instead."
        )
    context_lines.append(f"New question: {question}")

    system_prompt = (
        "Interpret a question about a recorded SBA 7(a) lending database as one "
        "validated, structured request. Return only a JSON object with these keys: "
        "question_type (one of \"summary\", \"ranking\", \"comparison\", \"trend\", "
        "or \"unsupported\"), clarification_question (a short string asking the "
        "person to clarify an ambiguous industry, metric, or follow-up, or null if "
        "not needed), unsupported_reason (a short string explaining why the "
        "question cannot be answered from this database, or null), metric (one of "
        "\"Loan count\", \"Total approved dollars\", \"Median loan size\", or null), "
        "rank_by (one of \"lender\", \"industry\", \"state\", or null, required for "
        "ranking), limit (a small integer for how many ranked results to show, or "
        "null to use the default of 10), year_type (\"calendar\" or \"fiscal\", or "
        "null to use the fiscal year), is_follow_up (boolean, required), "
        "industries_mentioned (true if the question "
        "names specific industries, else false), industries (array of NAICS code "
        "strings; resolve any industry name or alias the question uses to its "
        "matching NAICS code yourself, using your own knowledge of NAICS "
        "classifications and the aliases below; empty array means all "
        "industries), states_mentioned (true if the question names specific "
        "borrower states, else false), states (array of two-letter state "
        "abbreviations the question names; empty array means all states), "
        "amount_mentioned (true if the question states a loan amount bound, else "
        "false), min_loan_amount (number of dollars or null), and max_loan_amount "
        "(number of dollars or null). "
        "A comparison needs two to five industries. A phrase such as 'no higher "
        "than', 'up to', or 'at most' sets max_loan_amount to the stated amount as "
        "an inclusive upper bound; use null for min_loan_amount if no lower bound "
        "is stated. The federal fiscal year runs October 1 through September 30 "
        "and is named for the calendar year it ends in; use it unless the question "
        "clearly asks for calendar years. "
        + _naics_alias_hints()
        + " is_follow_up must be true only when this question continues the same "
        "topic as the previous question without restating its own full criteria "
        "(for example 'What about California?' or 'Only loans between $200,000 "
        "and $2 million'). Set is_follow_up to false for a new, standalone "
        "question, even right after another one — including one that says "
        "'nationwide' or 'across the country' (which must clear any previous "
        "state filter), or a new ranking across industries, lenders, or states "
        "that does not name the same industries as before (which must not keep "
        "industries from a previous comparison unless this question repeats "
        "them). When is_follow_up is true and a follow-up question (for example "
        "'What about California?') does not restate the industries, states, or "
        "amount, set the matching _mentioned flag to false so the app reuses "
        "the previous validated request; set it to true only for the value the "
        "question actually changes. When is_follow_up is false, set every "
        "_mentioned flag from this question alone — never from the previous "
        "one. Ask a clarification_question instead of guessing when the "
        "industry, metric, or follow-up reference is ambiguous. Use "
        "question_type \"unsupported\" for anything this database cannot answer, "
        "such as eligibility, approval odds, or topics unrelated to recorded SBA "
        "7(a) lending activity."
    )

    response = requests.post(
        OPENROUTER_URL,
        headers=headers,
        json={
            "model": OPENROUTER_MODEL,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": "\n".join(context_lines)},
            ],
        },
        timeout=30,
    )
    response.raise_for_status()

    try:
        response_data = response.json()
        content = response_data["choices"][0]["message"]["content"]
        suggestion = json.loads(content)
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise ValueError("The AI returned an unreadable question interpretation.") from error

    if not isinstance(suggestion, dict):
        raise ValueError("The AI response must be a JSON object.")
    return suggestion


def validate_question_request(
    suggestion: dict[str, Any],
    industry_codes: list[Any],
    states: list[str],
    scope: dict[str, Any],
    previous_request: dict[str, Any] | None,
) -> dict[str, Any]:
    """Keep only database-backed, well-formed values from a raw AI suggestion.

    `scope` is the baseline used when this question does not mention its own
    industries, states, or amounts: {"industries": [...], "industry_groups":
    [...], "states": [...], "min_amount": dollars, "max_amount": dollars,
    "dataset_min_amount": dollars, "dataset_max_amount": dollars}. The last
    two are always the full dataset's own bounds, used to fill an open end of
    a one-sided amount the question did mention (e.g. "no higher than
    $500,000"). "industry_groups" is usually an empty list, unless the scope
    itself came from a submitted search that already included a broad sector.

    `previous_request` is only ever used to fill in an unmentioned value when
    the suggestion's own "is_follow_up" flag is true. A standalone question
    (is_follow_up is false) always falls back to `scope`, so a brand-new
    question never silently inherits industries, states, or an amount range
    from an earlier, unrelated question.
    """
    question_type = suggestion.get("question_type")
    if question_type not in QUESTION_TYPES:
        question_type = "unsupported"

    # A standalone new question (is_follow_up false) must never inherit an
    # unmentioned industry, state, or amount from an earlier, unrelated
    # question; it falls back to `scope` instead, same as the very first
    # question of a conversation.
    is_follow_up = bool(suggestion.get("is_follow_up"))
    effective_previous_request = previous_request if is_follow_up else None

    clarification_question = suggestion.get("clarification_question")
    if not isinstance(clarification_question, str) or not clarification_question.strip():
        clarification_question = None

    unsupported_reason = suggestion.get("unsupported_reason")
    if not isinstance(unsupported_reason, str) or not unsupported_reason.strip():
        unsupported_reason = None

    if clarification_question is not None:
        return {
            "needs_clarification": True,
            "clarification_question": clarification_question,
            "is_unsupported": False,
            "unsupported_reason": None,
            "question_type": question_type,
        }

    if question_type == "unsupported":
        return {
            "needs_clarification": False,
            "clarification_question": None,
            "is_unsupported": True,
            "unsupported_reason": unsupported_reason
            or "This database only answers questions about recorded SBA 7(a) lending activity.",
            "question_type": "unsupported",
        }

    metric = suggestion.get("metric")
    if metric not in CHART_METRICS:
        metric = "Loan count"

    rank_by = suggestion.get("rank_by")
    if rank_by not in RANK_BY_OPTIONS:
        rank_by = None
    if question_type == "ranking" and rank_by is None:
        return {
            "needs_clarification": True,
            "clarification_question": (
                "Which ranking would you like: lenders, industries, or borrower states?"
            ),
            "is_unsupported": False,
            "unsupported_reason": None,
            "question_type": question_type,
        }
    # Ranking order (as opposed to the extra columns always shown) only
    # supports the same two metrics as the overview rankings.
    ranking_metric = metric if metric in RANKING_METRICS else RANKING_METRICS[0]

    limit = suggestion.get("limit")
    if not isinstance(limit, (int, float)) or isinstance(limit, bool) or limit < 1:
        limit = DEFAULT_RANKING_LIMIT
    # The reused ranking queries only accept a top-10 or top-20 limit.
    limit = DEFAULT_RANKING_LIMIT if limit <= DEFAULT_RANKING_LIMIT else MAX_RANKING_LIMIT

    year_type = suggestion.get("year_type")
    if year_type not in YEAR_TYPES:
        year_type = "fiscal"

    proposed_industries = suggestion.get("industries")
    if not isinstance(proposed_industries, list):
        proposed_industries = []
    valid_industries, invalid_industries, industry_groups = validate_naics_codes_with_groups(
        proposed_industries, industry_codes
    )
    industries_mentioned = bool(suggestion.get("industries_mentioned"))
    # A question that names an industry but resolves to nothing must not
    # silently fall back to "all industries"; ask instead of guessing, and
    # leave any existing follow-up context (a prior validated request)
    # untouched by not returning a full request here.
    if industries_mentioned and proposed_industries and not valid_industries:
        named = ", ".join(str(code) for code in proposed_industries)
        return {
            "needs_clarification": True,
            "clarification_question": (
                f"I couldn't match \"{named}\" to a specific industry in this "
                "database. Which industry did you mean?"
            ),
            "is_unsupported": False,
            "unsupported_reason": None,
            "question_type": question_type,
        }
    industries = _resolve_scoped_field(
        industries_mentioned,
        valid_industries,
        effective_previous_request,
        scope["industries"],
        "industries",
    )
    # A broad sector (for example "manufacturing") can expand to hundreds of
    # codes; carry its compact group alongside the codes so every display of
    # this request can show one group label instead of hundreds of names.
    if not industries_mentioned:
        if effective_previous_request is not None:
            industry_groups = effective_previous_request.get("industry_groups", [])
        else:
            industry_groups = scope.get("industry_groups", [])

    proposed_states = suggestion.get("states")
    if not isinstance(proposed_states, list):
        proposed_states = []
    valid_states, invalid_states = _validate_states(proposed_states, states)
    states_mentioned = bool(suggestion.get("states_mentioned"))
    resolved_states = _resolve_scoped_field(
        states_mentioned, valid_states, effective_previous_request, scope["states"], "states"
    )

    amount_mentioned = bool(suggestion.get("amount_mentioned"))
    proposed_min = suggestion.get("min_loan_amount")
    proposed_max = suggestion.get("max_loan_amount")
    if amount_mentioned:
        validate_optional_amount_range(
            proposed_min, proposed_max, "The AI returned an invalid loan amount range."
        )
        # A one-sided bound (e.g. "no higher than $500,000") fills the open end
        # with the dataset's own min or max dollar amount.
        min_amount = proposed_min if proposed_min is not None else scope["dataset_min_amount"]
        max_amount = proposed_max if proposed_max is not None else scope["dataset_max_amount"]
    elif effective_previous_request is not None:
        min_amount = effective_previous_request["min_amount"]
        max_amount = effective_previous_request["max_amount"]
    else:
        min_amount = scope["min_amount"]
        max_amount = scope["max_amount"]

    if question_type == "comparison" and len(industries) < 2:
        return {
            "needs_clarification": True,
            "clarification_question": (
                "Comparing industries needs at least two. Which industries would "
                "you like to compare?"
            ),
            "is_unsupported": False,
            "unsupported_reason": None,
            "question_type": question_type,
        }
    if question_type == "comparison" and len(industries) > 5:
        industries = industries[:5]

    return {
        "needs_clarification": False,
        "clarification_question": None,
        "is_unsupported": False,
        "unsupported_reason": None,
        "question_type": question_type,
        "metric": metric,
        "ranking_metric": ranking_metric,
        "rank_by": rank_by,
        "limit": limit,
        "year_type": year_type,
        "industries": industries,
        "industry_groups": industry_groups,
        "invalid_industries": invalid_industries,
        "states": resolved_states,
        "invalid_states": invalid_states,
        "min_amount": min_amount,
        "max_amount": max_amount,
    }


def run_question(
    con: Any,
    request: dict[str, Any],
    dataset_min_date: date,
    dataset_max_date: date,
) -> dict[str, Any]:
    """Run the predefined query matching a validated request's question type."""
    question_type = request["question_type"]
    industries = request["industries"]
    resolved_states = request["states"]
    min_amount = request["min_amount"]
    max_amount = request["max_amount"]

    if question_type == "summary":
        filters = {
            "start_date": dataset_min_date,
            "end_date": dataset_max_date,
            "minimum": min_amount,
            "maximum": max_amount,
            "industries": industries,
            "states": resolved_states,
        }
        return {"summary": fetch_summary(con, filters)}

    if question_type == "ranking":
        filters = {
            "start_date": dataset_min_date,
            "end_date": dataset_max_date,
            "minimum": min_amount,
            "maximum": max_amount,
            "industries": industries,
            "states": resolved_states,
        }
        rank_by = request["rank_by"]
        metric = request["ranking_metric"]
        limit = request["limit"]
        if rank_by == "lender":
            rankings = fetch_lender_rankings(con, filters, metric, limit)
            join_counts = None
        elif rank_by == "state":
            rankings = fetch_state_rankings(con, filters, metric, limit)
            join_counts = None
        else:
            rankings, join_counts = fetch_industry_rankings(con, filters, metric, limit)
        return {"rankings": rankings, "join_counts": join_counts}

    if question_type == "comparison":
        return {
            "comparison": compare_industries(
                con, industries, resolved_states, min_amount, max_amount
            )
        }

    if question_type == "trend":
        trend_rows = fetch_year_trend(
            con,
            industries,
            resolved_states,
            min_amount,
            max_amount,
            request["year_type"],
            dataset_min_date,
            dataset_max_date,
        )
        return {"trend": trend_rows}

    raise ValueError(f"Unsupported question type: {question_type}")


COMPARISON_METRIC_KEYS = {
    "Loan count": "loan_count",
    "Total approved dollars": "total_approved_dollars",
    "Median loan size": "median_loan",
}


def escape_markdown_dollars(text: str) -> str:
    """Escape a literal "$" so marimo's markdown renderer (mo.md) shows it as
    a dollar sign instead of treating two of them on the same line as a
    $...$ inline-math span (for example "$200,000 to $2,000,000" was being
    rendered as a broken equation)."""
    return text.replace("$", "\\$")


def format_dollars(amount: float | int | None) -> str:
    if amount is None:
        return "unknown"
    return escape_markdown_dollars(f"${amount:,.0f}")


def _format_metric_value(metric: str, value: Any) -> str:
    if metric == "Total approved dollars" or metric == "Median loan size":
        return format_dollars(value)
    return f"{value:,}"


def describe_filters(
    request: dict[str, Any], industry_labels_by_code: dict[Any, str]
) -> tuple[str, list[str]]:
    """Build the plain-language 'applied filters' line shown with every answer.

    Returns (summary_text, hidden_industry_labels): hidden_industry_labels is
    every individual industry name folded into a compact group label (for
    example a broad sector), for a caller to show in a collapsed expander
    instead of printing hundreds of names inline.
    """
    parts = []
    industries = request["industries"]
    industry_groups = request.get("industry_groups", [])
    industries_text, hidden_industry_labels = compact_industries_summary(
        industries, industry_groups, industry_labels_by_code
    )
    parts.append("Industries: " + (industries_text if industries_text else "all"))

    resolved_states = request["states"]
    if resolved_states:
        parts.append("Borrower states: " + ", ".join(resolved_states))
    else:
        parts.append("Borrower states: all")

    parts.append(
        f"Approved loan amount: {format_dollars(request['min_amount'])} to "
        f"{format_dollars(request['max_amount'])}"
    )
    return "; ".join(parts), hidden_industry_labels


def describe_warnings(request: dict[str, Any]) -> list[str]:
    """List any AI-proposed values that failed database validation and were
    dropped, so the person can see what was ignored."""
    warnings = []
    if request.get("invalid_industries"):
        warnings.append(
            "Ignored unrecognized industries: " + ", ".join(request["invalid_industries"])
        )
    if request.get("invalid_states"):
        warnings.append(
            "Ignored unrecognized states: " + ", ".join(request["invalid_states"])
        )
    return warnings


def _trend_extreme_note(
    trend_rows: list[dict[str, Any]],
    metric: str,
    first_row: dict[str, Any],
    last_row: dict[str, Any],
) -> str:
    """Describe a peak or trough that falls strictly between the first and
    last year, so a rise-then-fall (or fall-then-rise) shape visible on the
    trend chart is not silently dropped from the "went from X to Y" sentence,
    which otherwise only ever describes the two endpoints.
    """
    middle_rows = trend_rows[1:-1]
    middle_values = [row[metric] for row in middle_rows if row[metric] is not None]
    if not middle_values:
        return ""

    endpoint_values = [
        value for value in (first_row[metric], last_row[metric]) if value is not None
    ]
    if not endpoint_values:
        return ""

    note = ""
    peak_row = max(middle_rows, key=lambda row: (row[metric] is not None, row[metric]))
    if peak_row[metric] is not None and peak_row[metric] > max(endpoint_values):
        note += (
            f" It peaked at {_format_metric_value(metric, peak_row[metric])} "
            f"in {peak_row['Year']}."
        )

    trough_row = min(
        middle_rows,
        key=lambda row: (row[metric] is None, row[metric] if row[metric] is not None else 0),
    )
    if (
        trough_row[metric] is not None
        and trough_row[metric] < min(endpoint_values)
        and trough_row["Year"] != peak_row["Year"]
    ):
        note += (
            f" It was lowest at {_format_metric_value(metric, trough_row[metric])} "
            f"in {trough_row['Year']}."
        )
    return note


def build_explanation(
    request: dict[str, Any],
    results: dict[str, Any],
    industry_labels_by_code: dict[Any, str],
) -> str:
    """Build a short explanation from the computed results only, so every
    number shown came directly from a database query, never from the AI."""
    question_type = request["question_type"]

    if question_type == "summary":
        summary = results["summary"]
        if summary["loan_count"] == 0:
            return "No recorded loans matched this question."
        return (
            f"There are {summary['loan_count']:,} recorded loans totaling "
            f"{format_dollars(summary['total_approved'])}, with a median approved "
            f"loan of {format_dollars(summary['median_approved'])} from "
            f"{summary['lender_count']:,} lenders."
        )

    if question_type == "ranking":
        rankings = results["rankings"]
        if rankings.height == 0:
            return "No recorded loans matched this question."
        rank_by = request["rank_by"]
        metric = request["ranking_metric"]
        label_column = {
            "lender": "Lender",
            "industry": "Industry",
            "state": "Borrower state",
        }[rank_by]
        top_rows = rankings.head(3).to_dicts()

        def _leader_label(row):
            # Two different NAICS codes can share the same industry name
            # (e.g. a pre- and post-2022 NAICS reclassification). Naming the
            # code too keeps this sentence's industry identities distinct
            # and consistent with the table, which already shows the code.
            if rank_by == "industry":
                return f'{row[label_column]} ({row["NAICS code"]})'
            return row[label_column]

        leaders = "; ".join(
            f"{index + 1}. {_leader_label(row)} ({_format_metric_value(metric, row[metric])})"
            for index, row in enumerate(top_rows)
        )
        return f"Ranked by {metric.lower()}, the top results are: {leaders}."

    if question_type == "comparison":
        comparison_rows = results["comparison"]["results"]
        if not comparison_rows:
            return "No recorded loans matched this question."
        metric_key = COMPARISON_METRIC_KEYS[request["metric"]]
        pieces = [
            f"{row['industry']}: {_format_metric_value(request['metric'], row[metric_key])}"
            for row in comparison_rows
        ]
        return f"By {request['metric'].lower()}, " + "; ".join(pieces) + "."

    if question_type == "trend":
        trend_rows = results["trend"]
        if not trend_rows:
            return "No recorded loans matched this question."
        metric = request["metric"]
        year_label = YEAR_TYPE_LABELS[request["year_type"]]
        first_row = trend_rows[0]
        last_row = trend_rows[-1]
        partial_note = ""
        if first_row["Partial period"] or last_row["Partial period"]:
            partial_note = (
                " Years marked partial do not cover a full period in this dataset."
            )
        extreme_note = _trend_extreme_note(trend_rows, metric, first_row, last_row)
        return (
            f"By {year_label.lower()}, {metric.lower()} went from "
            f"{_format_metric_value(metric, first_row[metric])} in {first_row['Year']} to "
            f"{_format_metric_value(metric, last_row[metric])} in {last_row['Year']}."
            f"{extreme_note}{partial_note}"
        )

    return "No recorded loans matched this question."
