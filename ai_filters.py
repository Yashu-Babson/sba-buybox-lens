"""Request and validate OpenRouter filter suggestions."""

import json
import math
from typing import Any

import requests

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = "deepseek/deepseek-v4.1-flash-1017"


def validate_request_headers(headers: dict[str, str]) -> None:
    for name, value in headers.items():
        try:
            requests.utils.check_header_validity((name, value))
            value.encode("ascii")
        except (requests.exceptions.InvalidHeader, UnicodeEncodeError):
            raise ValueError(
                f"Invalid OpenRouter request header: {name}. "
                "Check its value for line breaks or unsupported characters."
            ) from None


def openrouter_error_message(error: requests.RequestException) -> str:
    response = error.response
    if response is None:
        return (
            f"No HTTP response from OpenRouter ({type(error).__name__}). "
            "Check the connection and try again."
        )

    status_code = response.status_code
    if status_code == 400:
        detail = "The request was rejected; check the request format and model settings."
    elif status_code == 401:
        detail = "The API key was rejected; check OPENROUTER_API_KEY."
    elif status_code == 402:
        detail = "The account needs available credits or billing."
    elif status_code == 403:
        detail = "The account or workspace does not permit this request."
    elif status_code == 404:
        detail = (
            "The selected model or provider is unavailable under the current "
            "workspace guardrails. Check the allowed models and providers."
        )
    elif status_code == 429:
        detail = "The account is rate-limited; wait briefly before trying again."
    else:
        detail = "Check the OpenRouter account settings and try again."

    return f"OpenRouter returned HTTP {status_code}. {detail}"


def dollars_to_thousands(amount: int | float | None) -> float | None:
    if amount is None:
        return None
    return amount / 1000


def thousands_to_dollars(amount: int | float | None) -> float | None:
    if amount is None:
        return None
    return amount * 1000


def suggest_filters(
    description: str,
    api_key: str,
    industry_codes: list[Any],
    states: list[str],
) -> dict[str, Any]:
    """Ask the selected model for filters and keep only database-backed values."""
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/Yashu-Babson/sba-buybox-lens",
        "X-Title": "SBA 7(a) Buybox lens",
    }
    validate_request_headers(headers)

    response = requests.post(
        OPENROUTER_URL,
        headers=headers,
        json={
            "model": OPENROUTER_MODEL,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Interpret a business acquisition target as SBA 7(a) loan search filters. "
                        "Return only a JSON object with naics_codes (array of NAICS code strings), "
                        "state (two-letter US postal abbreviation or null), min_loan_amount "
                        "(number of dollars or null), and max_loan_amount (number of dollars or null). "
                        "A phrase such as 'no higher than', 'up to', or 'at most' "
                        "sets max_loan_amount to the stated amount as an inclusive upper bound; "
                        "use null for min_loan_amount if no lower bound is stated. "
                        "Use the user's stated amount bounds when given. For a single approximate "
                        "amount, suggest a reasonable lower and upper range around it. If an amount "
                        "is not mentioned, use null for both amounts. Do not invent a location; use "
                        "null when the user does not provide one."
                    ),
                },
                {"role": "user", "content": description},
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
        raise ValueError("The AI returned an unreadable filter suggestion.") from error

    if not isinstance(suggestion, dict):
        raise ValueError("The AI response must be a JSON object.")

    proposed_codes = suggestion.get("naics_codes")
    if not isinstance(proposed_codes, list):
        raise ValueError("The AI response did not include a NAICS code list.")

    known_codes = {}
    for code in industry_codes:
        known_codes[str(code).strip()] = code

    valid_codes = []
    invalid_codes = []
    for code in proposed_codes:
        if isinstance(code, (str, int)) and not isinstance(code, bool):
            normalized_code = str(code).strip()
            if normalized_code in known_codes:
                database_code = known_codes[normalized_code]
                if database_code not in valid_codes:
                    valid_codes.append(database_code)
            else:
                invalid_codes.append(normalized_code)
        else:
            invalid_codes.append(str(code))

    proposed_state = suggestion.get("state")
    valid_state = None
    invalid_state = None
    if proposed_state is not None:
        if not isinstance(proposed_state, str):
            invalid_state = str(proposed_state)
        else:
            normalized_state = proposed_state.strip().upper()
            for state in states:
                if state.upper() == normalized_state:
                    valid_state = state
                    break
            if valid_state is None:
                invalid_state = normalized_state

    min_amount = suggestion.get("min_loan_amount")
    max_amount = suggestion.get("max_loan_amount")
    if min_amount is None and max_amount is None:
        pass
    elif (
        isinstance(min_amount, bool)
        or (
            min_amount is not None
            and not isinstance(min_amount, (int, float))
        )
        or isinstance(max_amount, bool)
        or (
            max_amount is not None
            and not isinstance(max_amount, (int, float))
        )
        or (
            min_amount is not None
            and (not math.isfinite(min_amount) or min_amount < 0)
        )
        or (
            max_amount is not None
            and (not math.isfinite(max_amount) or max_amount < 0)
        )
        or (
            min_amount is not None
            and max_amount is not None
            and max_amount < min_amount
        )
    ):
        raise ValueError("The AI returned an invalid loan amount range.")

    return {
        "naics_codes": valid_codes,
        "invalid_naics_codes": invalid_codes,
        "state": valid_state,
        "invalid_state": invalid_state,
        "min_loan_amount": min_amount,
        "max_loan_amount": max_amount,
    }
