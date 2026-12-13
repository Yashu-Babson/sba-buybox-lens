"""Reusable searchable add/remove controls for selecting multiple values."""

from collections.abc import Callable
from typing import Any


INDUSTRY_SEARCH_ALIASES = {
    238220: ["HVAC"],
}


def industry_search_options(official_options: dict[str, int]) -> dict[str, int]:
    search_options = {}
    for label, code in official_options.items():
        aliases = INDUSTRY_SEARCH_ALIASES.get(code, [])
        search_label = label
        if aliases:
            search_label = f"{label} — {' / '.join(aliases)}"
        search_options[search_label] = code

    return search_options


def add_value(selected_values: list[Any], value: Any) -> list[Any]:
    updated_values = list(selected_values)
    if value is not None and value not in updated_values:
        updated_values.append(value)
    return updated_values


def remove_value(selected_values: list[Any], value: Any) -> list[Any]:
    updated_values = []
    for existing_value in selected_values:
        if existing_value != value:
            updated_values.append(existing_value)
    return updated_values


def group_display_label(group: dict[str, Any]) -> str:
    """Build the compact label for a broad-sector group, for example
    "Manufacturing (NAICS 31\u201333) \u2014 389 included industries"."""
    industry_word = "industry" if len(group["codes"]) == 1 else "industries"
    return (
        f"{group['name']} (NAICS {group['range_text']}) "
        f"\u2014 {len(group['codes'])} included {industry_word}"
    )


def compact_industries_summary(
    codes: list[Any],
    groups: list[dict[str, Any]],
    labels_by_code: dict[Any, str],
) -> tuple[str, list[str]]:
    """Build a compact "industries" summary for a submitted/applied set of
    NAICS codes, for display anywhere selected industries are summarized
    (for example applied search filters or a lender profile).

    Any code covered by a group (for example the hundreds of codes a broad
    AI-suggested NAICS sector prefix expanded to) is represented once via
    its compact group_display_label instead of one label per code. Codes
    that are not part of any group are listed individually, unchanged.

    Returns (summary_text, hidden_labels): summary_text is the compact,
    comma-joined summary (empty string if codes is empty); hidden_labels is
    the label for every grouped code, for a caller to show in a collapsed
    details expander instead of inline.
    """
    grouped_codes = set()
    for group in groups:
        grouped_codes.update(group["codes"])

    summary_parts = []
    for group in groups:
        if any(code in codes for code in group["codes"]):
            summary_parts.append(group_display_label(group))

    hidden_labels = []
    for code in codes:
        label = labels_by_code.get(code, str(code))
        if code in grouped_codes:
            hidden_labels.append(label)
        else:
            summary_parts.append(label)

    return ", ".join(summary_parts), hidden_labels


def resettable_search_dropdown(
    mo: Any,
    options: dict[str, Any] | list[Any],
    get_active_selector: Callable[[], int],
    set_active_selector: Callable[[int], None],
    on_add: Callable[[Any], bool],
    label: str,
) -> Any:
    def add_and_reset(value: Any) -> None:
        if on_add(value):
            set_active_selector(1 - get_active_selector())

    first_dropdown = mo.ui.dropdown(
        options=options,
        value=None,
        allow_select_none=True,
        searchable=True,
        label=label,
        full_width=True,
        on_change=add_and_reset,
    )
    second_dropdown = mo.ui.dropdown(
        options=options,
        value=None,
        allow_select_none=True,
        searchable=True,
        label=label,
        full_width=True,
        on_change=add_and_reset,
    )
    # Moving between output slots unmounts the prior widget and clears its local search text.
    if get_active_selector() == 0:
        active_dropdowns = [first_dropdown, mo.md("")]
    else:
        active_dropdowns = [mo.md(""), second_dropdown]
    return mo.vstack(active_dropdowns, gap=0)


def multi_choice_control(
    mo: Any,
    options: dict[str, Any] | list[Any],
    get_selected_values: Callable[[], list[Any]],
    set_selected_values: Callable[[list[Any]], None],
    item_label: str,
    selected_label: str,
    get_active_selector: Callable[[], int],
    set_active_selector: Callable[[int], None],
    search_options: dict[str, Any] | None = None,
    get_groups: Callable[[], list[dict[str, Any]]] | None = None,
    set_groups: Callable[[list[dict[str, Any]]], None] | None = None,
) -> Any:
    """Render selected values as removable rows, plus an add dropdown.

    When get_groups/set_groups are supplied, any selected value that belongs
    to a group (for example every database code a broad AI-suggested NAICS
    prefix expanded to) is shown once as a single compact, removable group
    instead of one row per value, with the individual values available in a
    collapsed "View/edit included industries" expander. Values that are not
    part of any group are shown exactly as before, so ordinary selections
    are unaffected.
    """
    if isinstance(options, dict):
        option_items = list(options.items())
    else:
        option_items = []
        for option in options:
            option_items.append((str(option), option))
    selected_values = get_selected_values()
    labels_by_value = {value: label for label, value in option_items}

    displayed_options = search_options if search_options is not None else options

    def add_choice(value: Any) -> bool:
        selected_values = get_selected_values()
        updated_values = add_value(selected_values, value)
        if updated_values != selected_values:
            set_selected_values(updated_values)
            return True
        return False

    choice = resettable_search_dropdown(
        mo,
        displayed_options,
        get_active_selector,
        set_active_selector,
        add_choice,
        f"Choose {item_label} to add",
    )

    active_groups = get_groups() if get_groups is not None else []
    grouped_values = set()
    for group in active_groups:
        grouped_values.update(group["codes"])

    selected_items = []
    for option_label, option_value in option_items:
        if option_value in selected_values and option_value not in grouped_values:
            def remove_choice(_button_value, value=option_value):
                current_values = get_selected_values()
                updated_values = remove_value(current_values, value)
                if updated_values != current_values:
                    set_selected_values(updated_values)

            selected_items.append(
                mo.hstack(
                    [
                        mo.md(option_label),
                        mo.ui.button(
                            on_click=remove_choice,
                            label=f"Remove {option_label}",
                        ),
                    ],
                    align="center",
                )
            )

    for group in active_groups:
        group_codes = list(group["codes"])
        group_name = group["name"]
        group_range_text = group["range_text"]
        group_label_text = group_display_label(group)

        def remove_group(
            _button_value,
            codes=tuple(group_codes),
            name=group_name,
            range_text=group_range_text,
        ):
            current_values = get_selected_values()
            updated_values = [
                value for value in current_values if value not in codes
            ]
            set_selected_values(updated_values)
            remaining_groups = [
                existing_group
                for existing_group in get_groups()
                if not (
                    existing_group["name"] == name
                    and existing_group["range_text"] == range_text
                )
            ]
            set_groups(remaining_groups)

        detail_rows = []
        for group_value in group_codes:
            group_value_label = labels_by_value.get(
                group_value, str(group_value)
            )

            def remove_group_member(
                _button_value,
                value=group_value,
                name=group_name,
                range_text=group_range_text,
            ):
                current_values = get_selected_values()
                updated_values = remove_value(current_values, value)
                set_selected_values(updated_values)
                updated_groups = []
                for existing_group in get_groups():
                    if (
                        existing_group["name"] == name
                        and existing_group["range_text"] == range_text
                    ):
                        remaining_codes = remove_value(
                            existing_group["codes"], value
                        )
                        if remaining_codes:
                            updated_groups.append(
                                {**existing_group, "codes": remaining_codes}
                            )
                    else:
                        updated_groups.append(existing_group)
                set_groups(updated_groups)

            detail_rows.append(
                mo.hstack(
                    [
                        mo.md(group_value_label),
                        mo.ui.button(
                            on_click=remove_group_member,
                            label=f"Remove {group_value_label}",
                        ),
                    ],
                    align="center",
                )
            )

        selected_items.append(
            mo.vstack(
                [
                    mo.hstack(
                        [
                            mo.md(f"**{group_label_text}**"),
                            mo.ui.button(
                                on_click=remove_group,
                                label=f"Remove {group_label_text}",
                            ),
                        ],
                        align="center",
                    ),
                    mo.accordion(
                        {"View/edit included industries": mo.vstack(detail_rows)}
                    ),
                ],
                gap=0.2,
            )
        )

    if not selected_items:
        selected_items.append(mo.md(f"No {selected_label.lower()} yet."))

    return mo.vstack(
        [
            mo.md(f"**{selected_label}**"),
            *selected_items,
            choice,
        ]
    )
