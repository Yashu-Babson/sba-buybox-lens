"""Request and validate OpenRouter filter suggestions."""

import json
import math
import re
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


# Official 2022 NAICS sector names, keyed by their 2-digit sector code.
# Manufacturing (31-33), Retail Trade (44-45), and Transportation and
# Warehousing (48-49) are the only sectors that span more than one 2-digit
# code; every other sector is a single 2-digit code.
NAICS_SECTOR_NAMES = {
    "11": "Agriculture, Forestry, Fishing and Hunting",
    "21": "Mining, Quarrying, and Oil and Gas Extraction",
    "22": "Utilities",
    "23": "Construction",
    "31": "Manufacturing",
    "32": "Manufacturing",
    "33": "Manufacturing",
    "42": "Wholesale Trade",
    "44": "Retail Trade",
    "45": "Retail Trade",
    "48": "Transportation and Warehousing",
    "49": "Transportation and Warehousing",
    "51": "Information",
    "52": "Finance and Insurance",
    "53": "Real Estate and Rental and Leasing",
    "54": "Professional, Scientific, and Technical Services",
    "55": "Management of Companies and Enterprises",
    "56": "Administrative and Support and Waste Management and Remediation Services",
    "61": "Educational Services",
    "62": "Health Care and Social Assistance",
    "71": "Arts, Entertainment, and Recreation",
    "72": "Accommodation and Food Services",
    "81": "Other Services (except Public Administration)",
    "92": "Public Administration",
}


# Matches a two-digit NAICS sector hyphen/en-dash range such as "31-33" or
# "31\u201333", which the AI occasionally returns for a sector that spans
# multiple two-digit prefixes (Manufacturing, Retail Trade, Transportation
# and Warehousing) instead of listing each prefix as its own array entry.
_SECTOR_RANGE_PATTERN = re.compile(r"^(\d{2})\s*[-\u2013\u2014]\s*(\d{2})$")


def _expand_sector_range(normalized_code: str) -> list[str]:
    """Expand a two-digit sector range string into its individual two-digit
    prefixes, e.g. "31-33" -> ["31", "32", "33"]. Returns the code unchanged
    (as a single-item list) if it is not a small, well-formed range."""
    match = _SECTOR_RANGE_PATTERN.match(normalized_code)
    if not match:
        return [normalized_code]
    start, end = int(match.group(1)), int(match.group(2))
    # No official NAICS sector spans more than 3 two-digit codes; a wider
    # or reversed range is treated as unrecognized instead of guessed at.
    if start > end or end - start > 2:
        return [normalized_code]
    return [str(prefix).zfill(2) for prefix in range(start, end + 1)]


def _match_naics_codes(
    proposed_codes: list[Any], industry_codes: list[Any]
) -> tuple[list[Any], list[str], list[dict[str, Any]]]:
    """Match proposed NAICS codes against the database; also report groups.

    The AI sometimes proposes a broad NAICS sector prefix instead of a full
    code, for example "31" for the Manufacturing sector (NAICS sectors 31-33)
    rather than a specific industry like 336411 (Aircraft Manufacturing). A
    proposed code that is not an exact match but is a numeric prefix of one
    or more database codes is expanded to every matching database code,
    instead of being dropped. Each such expansion is also reported as a
    group (the proposed prefix and the database codes it matched) so a
    caller can present it as one compact item instead of one row per code.

    The AI sometimes instead collapses a multi-prefix sector into one
    hyphenated range string (e.g. "31-33"); that is expanded into its
    individual two-digit prefixes before matching, same as if the AI had
    listed each prefix separately.
    """
    known_codes = {}
    for code in industry_codes:
        known_codes[str(code).strip()] = code

    def _match_single_prefix(normalized_code):
        prefix_matches = [
            database_code
            for known_code, database_code in known_codes.items()
            if known_code.startswith(normalized_code)
        ]
        return prefix_matches

    valid_codes = []
    invalid_codes = []
    groups = []
    for code in proposed_codes:
        if isinstance(code, (str, int)) and not isinstance(code, bool):
            normalized_code = str(code).strip()
            if normalized_code in known_codes:
                database_code = known_codes[normalized_code]
                if database_code not in valid_codes:
                    valid_codes.append(database_code)
                continue
            expanded_prefixes = (
                [normalized_code]
                if normalized_code.isdigit()
                else _expand_sector_range(normalized_code)
            )
            matched_any_prefix = False
            for prefix in expanded_prefixes:
                prefix_matches = _match_single_prefix(prefix)
                if not prefix_matches:
                    continue
                matched_any_prefix = True
                group_codes = []
                for database_code in prefix_matches:
                    if database_code not in valid_codes:
                        valid_codes.append(database_code)
                    group_codes.append(database_code)
                groups.append({"prefix": prefix, "codes": group_codes})
            if not matched_any_prefix:
                invalid_codes.append(normalized_code)
        else:
            invalid_codes.append(str(code))

    return valid_codes, invalid_codes, groups


def validate_naics_codes(
    proposed_codes: list[Any], industry_codes: list[Any]
) -> tuple[list[Any], list[str]]:
    """Keep only NAICS codes that exist in the database; report the rest."""
    valid_codes, invalid_codes, _groups = _match_naics_codes(
        proposed_codes, industry_codes
    )
    return valid_codes, invalid_codes


def _sector_name_for_prefix(prefix: str) -> str | None:
    """Resolve a proposed NAICS prefix to its official sector name, if any."""
    if prefix in NAICS_SECTOR_NAMES:
        return NAICS_SECTOR_NAMES[prefix]
    matching_names = {
        name
        for sector_code, name in NAICS_SECTOR_NAMES.items()
        if sector_code.startswith(prefix)
    }
    if len(matching_names) == 1:
        return next(iter(matching_names))
    return None


def summarize_naics_groups(
    groups: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge per-prefix NAICS matches into compact, named sector groups.

    Several proposed prefixes can belong to the same official NAICS sector
    (for example "31", "32", and "33" are all Manufacturing); this combines
    them into a single group with the sector name, the NAICS range the
    matched prefixes cover, and the full set of matched database codes. A
    prefix that matched only one database code is left out of the result,
    since a single matched industry is better shown like any other specific
    selection rather than as a one-item group.
    """
    codes_by_sector: dict[str, list[Any]] = {}
    prefixes_by_sector: dict[str, list[str]] = {}
    for group in groups:
        sector_name = _sector_name_for_prefix(group["prefix"]) or group["prefix"]
        sector_codes = codes_by_sector.setdefault(sector_name, [])
        for code in group["codes"]:
            if code not in sector_codes:
                sector_codes.append(code)
        sector_prefixes = prefixes_by_sector.setdefault(sector_name, [])
        if group["prefix"] not in sector_prefixes:
            sector_prefixes.append(group["prefix"])

    sector_groups = []
    for sector_name, codes in codes_by_sector.items():
        if len(codes) < 2:
            continue
        prefixes = sorted(prefixes_by_sector[sector_name])
        if len(prefixes) == 1:
            range_text = prefixes[0]
        else:
            range_text = f"{prefixes[0]}\u2013{prefixes[-1]}"
        sector_groups.append(
            {"name": sector_name, "range_text": range_text, "codes": codes}
        )
    return sector_groups


def validate_naics_codes_with_groups(
    proposed_codes: list[Any], industry_codes: list[Any]
) -> tuple[list[Any], list[str], list[dict[str, Any]]]:
    """Like validate_naics_codes, but also reports compact sector groups
    for codes that came from expanding a broad NAICS prefix, so a caller can
    display them as one removable group instead of one row per industry.
    """
    valid_codes, invalid_codes, groups = _match_naics_codes(
        proposed_codes, industry_codes
    )
    return valid_codes, invalid_codes, summarize_naics_groups(groups)


def validate_state(
    proposed_state: Any, states: list[str]
) -> tuple[str | None, str | None]:
    """Keep a state only if it matches a database-backed borrower state."""
    if proposed_state is None:
        return None, None
    if not isinstance(proposed_state, str):
        return None, str(proposed_state)

    normalized_state = proposed_state.strip().upper()
    for state in states:
        if state.upper() == normalized_state:
            return state, None
    return None, normalized_state


def validate_optional_amount_range(
    min_amount: Any,
    max_amount: Any,
    error_message: str = "The AI returned an invalid loan amount range.",
) -> None:
    """Allow independent, nullable one-sided loan amount bounds; reject bad ones."""
    if min_amount is None and max_amount is None:
        return
    if (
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
        raise ValueError(error_message)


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

    valid_codes, invalid_codes, naics_groups = validate_naics_codes_with_groups(
        proposed_codes, industry_codes
    )
    valid_state, invalid_state = validate_state(suggestion.get("state"), states)

    min_amount = suggestion.get("min_loan_amount")
    max_amount = suggestion.get("max_loan_amount")
    validate_optional_amount_range(min_amount, max_amount)

    return {
        "naics_codes": valid_codes,
        "naics_groups": naics_groups,
        "invalid_naics_codes": invalid_codes,
        "state": valid_state,
        "invalid_state": invalid_state,
        "min_loan_amount": min_amount,
        "max_loan_amount": max_amount,
    }
