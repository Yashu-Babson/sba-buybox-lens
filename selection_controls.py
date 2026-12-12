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


def create_add_callback(
    get_selected_values: Callable[[], list[Any]],
    set_selected_values: Callable[[list[Any]], None],
) -> Callable[[Any], None]:
    def add_choice(value: Any) -> None:
        selected_values = get_selected_values()
        updated_values = add_value(selected_values, value)
        if updated_values != selected_values:
            set_selected_values(updated_values)

    return add_choice


def multi_choice_control(
    mo: Any,
    options: dict[str, Any] | list[Any],
    get_selected_values: Callable[[], list[Any]],
    set_selected_values: Callable[[list[Any]], None],
    item_label: str,
    selected_label: str,
    search_options: dict[str, Any] | None = None,
) -> Any:
    if isinstance(options, dict):
        option_items = list(options.items())
    else:
        option_items = []
        for option in options:
            option_items.append((str(option), option))
    selected_values = get_selected_values()

    choice = mo.ui.dropdown(
        options=search_options if search_options is not None else options,
        value=None,
        allow_select_none=True,
        searchable=True,
        label=f"Choose {item_label} to add",
        full_width=True,
        on_change=create_add_callback(
            get_selected_values,
            set_selected_values,
        ),
    )

    selected_items = []
    for option_label, option_value in option_items:
        if option_value in selected_values:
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

    if not selected_items:
        selected_items.append(mo.md(f"No {selected_label.lower()} yet."))

    return mo.vstack(
        [
            mo.md(f"**{selected_label}**"),
            *selected_items,
            choice,
        ]
    )
