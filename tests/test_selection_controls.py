import unittest
from types import SimpleNamespace

import marimo as mo

from marimo._runtime.runtime import Kernel
from selection_controls import (
    add_value,
    industry_search_options,
    multi_choice_control,
    remove_value,
)


def find_elements(container, component_name):
    found = []
    if getattr(container, "_name", None) == component_name:
        found.append(container)
    if hasattr(container, "_live_children"):
        for child in container._live_children:
            found.extend(find_elements(child, component_name))
    return found


def find_button(container, label):
    for button in find_elements(container, "marimo-button"):
        if label in button.text:
            return button
    raise AssertionError(f"Button not found: {label}")


class SelectionValueTests(unittest.TestCase):
    def test_industry_search_alias_preserves_official_label_and_code(self):
        official_options = {
            "Plumbing, Heating, and Air-Conditioning Contractors (238220)": 238220,
            "Other industry (123456)": 123456,
        }

        search_options = industry_search_options(official_options)

        alias_label = (
            "Plumbing, Heating, and Air-Conditioning Contractors (238220) — HVAC"
        )
        self.assertIn(alias_label, search_options)
        self.assertEqual(search_options[alias_label], 238220)
        self.assertEqual(search_options["Other industry (123456)"], 123456)

    def test_alias_selection_keeps_official_value_and_resets_dropdown(self):
        official_options = {
            "Plumbing, Heating, and Air-Conditioning Contractors (238220)": 238220,
        }
        search_options = industry_search_options(official_options)
        selected, set_selected = mo.state([], allow_self_loops=True)
        active_selector, set_active_selector = mo.state(
            0, allow_self_loops=True
        )

        def create_control():
            return multi_choice_control(
                mo,
                official_options,
                selected,
                set_selected,
                "industry",
                "Selected industries",
                search_options=search_options,
                get_active_selector=active_selector,
                set_active_selector=set_active_selector,
            )

        alias_label = (
            "Plumbing, Heating, and Air-Conditioning Contractors (238220) — HVAC"
        )
        control = create_control()
        dropdown = find_elements(control, "marimo-dropdown")[0]
        initial_dropdown_id = dropdown._id
        dropdown._update([alias_label])
        self.assertEqual(selected(), [238220])
        self.assertEqual(active_selector(), 1)

        control = create_control()
        dropdown = find_elements(control, "marimo-dropdown")[0]
        self.assertIsNone(dropdown.value)
        self.assertNotEqual(dropdown._id, initial_dropdown_id)
        self.assertIn(
            "Plumbing, Heating, and Air-Conditioning Contractors (238220)",
            control.text,
        )
        dropdown._update([alias_label])
        self.assertEqual(selected(), [238220])

    def test_add_preserves_choices_and_prevents_duplicates(self):
        selected = ["MA"]

        updated = add_value(selected, "CA")

        self.assertEqual(updated, ["MA", "CA"])
        self.assertEqual(add_value(updated, "MA"), ["MA", "CA"])
        self.assertEqual(add_value(updated, None), ["MA", "CA"])
        self.assertEqual(selected, ["MA"])

    def test_remove_preserves_other_choices(self):
        self.assertEqual(
            remove_value(["MA", "CA", "NY"], "CA"),
            ["MA", "NY"],
        )

    def test_marimo_reactive_state_reruns_its_own_selector_cell(self):
        selected, _ = mo.state([], allow_self_loops=True)
        kernel = SimpleNamespace(
            graph=SimpleNamespace(
                cells={
                    "selector_cell": SimpleNamespace(refs={"selected"})
                }
            ),
            globals={"selected": selected},
        )

        stale_cells = Kernel._find_cells_for_state(
            kernel, selected, "selector_cell"
        )

        self.assertEqual(stale_cells, {"selector_cell"})

        selected_without_self_loop, _ = mo.state([])
        kernel.globals["selected"] = selected_without_self_loop
        stale_cells = Kernel._find_cells_for_state(
            kernel, selected_without_self_loop, "selector_cell"
        )
        self.assertEqual(stale_cells, set())

    def test_industry_and_state_add_remove_readd_and_dropdown_reset(self):
        cases = [
            (
                {
                    "Plumbing (332913)": 332913,
                    "HVAC (238220)": 238220,
                },
                332913,
                238220,
                "industry",
                "Selected industries",
                "Plumbing (332913)",
                "HVAC (238220)",
            ),
            (
                {
                    "California (CA)": "CA",
                    "Massachusetts (MA)": "MA",
                },
                "CA",
                "MA",
                "borrower state",
                "Selected borrower states",
                "California (CA)",
                "Massachusetts (MA)",
            ),
        ]

        for (
            options,
            first_value,
            second_value,
            item_label,
            selected_label,
            first_label,
            second_label,
        ) in cases:
            selected, set_selected = mo.state(
                [], allow_self_loops=True
            )
            active_selector, set_active_selector = mo.state(
                0, allow_self_loops=True
            )

            def create_control():
                return multi_choice_control(
                    mo,
                    options,
                    selected,
                    set_selected,
                    item_label,
                    selected_label,
                    get_active_selector=active_selector,
                    set_active_selector=set_active_selector,
                )

            control = create_control()
            dropdown = find_elements(control, "marimo-dropdown")[0]
            initial_dropdown_id = dropdown._id
            dropdown._update([first_label])
            self.assertEqual(selected(), [first_value])
            self.assertEqual(active_selector(), 1)

            control = create_control()
            dropdown = find_elements(control, "marimo-dropdown")[0]
            self.assertIsNone(dropdown.value)
            self.assertNotEqual(dropdown._id, initial_dropdown_id)
            self.assertIn(first_label, control.text)
            dropdown._update([second_label])
            self.assertEqual(selected(), [first_value, second_value])

            control = create_control()
            self.assertIn(first_label, control.text)
            self.assertIn(second_label, control.text)
            dropdown = find_elements(control, "marimo-dropdown")[0]
            self.assertIsNone(dropdown.value)

            find_button(control, f"Remove {first_label}")._update(1)
            self.assertEqual(selected(), [second_value])

            control = create_control()
            self.assertNotIn(
                f"Remove {first_label}",
                " ".join(
                    button.text
                    for button in find_elements(control, "marimo-button")
                ),
            )
            self.assertIn(second_label, control.text)
            dropdown = find_elements(control, "marimo-dropdown")[0]
            self.assertIsNone(dropdown.value)

            dropdown._update([first_label])
            self.assertEqual(selected(), [second_value, first_value])
            dropdown._update([first_label])
            self.assertEqual(selected(), [second_value, first_value])


if __name__ == "__main__":
    unittest.main()
