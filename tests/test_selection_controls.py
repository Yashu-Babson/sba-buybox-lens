import unittest
from types import SimpleNamespace

import marimo as mo

from marimo._runtime.runtime import Kernel
from selection_controls import (
    add_value,
    compact_industries_summary,
    group_display_label,
    industry_search_options,
    multi_choice_control,
    remove_value,
)


def find_elements(container, component_name, deep=False):
    """Find components by name. With deep=True, also looks inside a
    collapsed mo.accordion's contents (its "_children", rather than
    "_live_children"), so tests can reach controls a user would only see
    after expanding it."""
    found = []
    if getattr(container, "_name", None) == component_name:
        found.append(container)
    if hasattr(container, "_live_children"):
        for child in container._live_children:
            found.extend(find_elements(child, component_name, deep=deep))
    elif deep and getattr(container, "_children", None):
        for child in container._children:
            found.extend(find_elements(child, component_name, deep=deep))
    return found


def find_button(container, label, deep=False):
    for button in find_elements(container, "marimo-button", deep=deep):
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


class MultiChoiceGroupTests(unittest.TestCase):
    """Covers the compact-group display used for broad AI-suggested NAICS
    sectors (for example Manufacturing, NAICS 31-33): many matched
    industries should render as one removable group with a collapsed
    detail expander, not one row per industry."""

    def setUp(self):
        self.manufacturing_codes = [336411, 336414, 311111, 327910, 339999]
        self.options = {
            "Aircraft Manufacturing (336411)": 336411,
            "Guided Missile Manufacturing (336414)": 336414,
            "Food Manufacturing (311111)": 311111,
            "Furniture Manufacturing (327910)": 327910,
            "Misc Manufacturing (339999)": 339999,
            "Consulting Services (541320)": 541320,
        }
        self.manufacturing_group = {
            "name": "Manufacturing",
            "range_text": "31\u201333",
            "codes": list(self.manufacturing_codes),
        }
        self.group_label = group_display_label(self.manufacturing_group)

    def _create_control(self, selected, set_selected, groups, set_groups):
        active_selector, set_active_selector = mo.state(
            0, allow_self_loops=True
        )
        return multi_choice_control(
            mo,
            self.options,
            selected,
            set_selected,
            "industry",
            "Selected industries",
            get_active_selector=active_selector,
            set_active_selector=set_active_selector,
            get_groups=groups,
            set_groups=set_groups,
        )

    def test_group_renders_one_compact_row_instead_of_one_per_industry(self):
        selected, set_selected = mo.state(
            self.manufacturing_codes + [541320], allow_self_loops=True
        )
        groups, set_groups = mo.state(
            [self.manufacturing_group], allow_self_loops=True
        )

        control = self._create_control(
            selected, set_selected, groups, set_groups
        )

        self.assertEqual(
            self.group_label,
            "Manufacturing (NAICS 31\u201333) \u2014 5 included industries",
        )
        self.assertIn(self.group_label, control.text)

        top_level_remove_buttons = [
            button.text for button in find_elements(control, "marimo-button")
        ]
        self.assertTrue(
            any(
                f"Remove {self.group_label}" in text
                for text in top_level_remove_buttons
            )
        )
        self.assertTrue(
            any(
                "Remove Consulting Services (541320)" in text
                for text in top_level_remove_buttons
            )
        )
        # None of the five manufacturing industries should get their own
        # top-level row/button; they are only reachable inside the
        # collapsed "View/edit included industries" expander.
        deep_remove_buttons = [
            button.text
            for button in find_elements(control, "marimo-button", deep=True)
        ]
        for label in [
            "Aircraft Manufacturing (336411)",
            "Guided Missile Manufacturing (336414)",
            "Food Manufacturing (311111)",
            "Furniture Manufacturing (327910)",
            "Misc Manufacturing (339999)",
        ]:
            self.assertFalse(
                any(f"Remove {label}" in text for text in top_level_remove_buttons)
            )
            self.assertTrue(
                any(label in text for text in deep_remove_buttons),
                f"{label} should still be reachable inside the expander",
            )

    def test_removing_the_group_clears_its_codes_but_keeps_other_selections(self):
        selected, set_selected = mo.state(
            self.manufacturing_codes + [541320], allow_self_loops=True
        )
        groups, set_groups = mo.state(
            [self.manufacturing_group], allow_self_loops=True
        )
        control = self._create_control(
            selected, set_selected, groups, set_groups
        )

        find_button(control, f"Remove {self.group_label}")._update(1)

        self.assertEqual(selected(), [541320])
        self.assertEqual(groups(), [])

    def test_removing_one_industry_inside_the_expander_shrinks_the_group(self):
        selected, set_selected = mo.state(
            self.manufacturing_codes + [541320], allow_self_loops=True
        )
        groups, set_groups = mo.state(
            [self.manufacturing_group], allow_self_loops=True
        )
        control = self._create_control(
            selected, set_selected, groups, set_groups
        )

        find_button(
            control,
            "Remove Guided Missile Manufacturing (336414)",
            deep=True,
        )._update(1)

        self.assertEqual(
            selected(), [336411, 311111, 327910, 339999, 541320]
        )
        self.assertEqual(len(groups()), 1)
        self.assertEqual(
            groups()[0]["codes"], [336411, 311111, 327910, 339999]
        )

        control = self._create_control(
            selected, set_selected, groups, set_groups
        )
        self.assertIn(
            "Manufacturing (NAICS 31\u201333) \u2014 4 included industries",
            control.text,
        )

    def test_a_single_matched_industry_stays_an_ordinary_row(self):
        # Mirrors suggest_filters/validate_naics_codes_with_groups behavior:
        # a prefix that matches only one database industry is never wrapped
        # in a group, so it keeps the same row-and-remove-button display as
        # any other ordinary selection.
        selected, set_selected = mo.state([336411], allow_self_loops=True)
        groups, set_groups = mo.state([], allow_self_loops=True)

        control = self._create_control(
            selected, set_selected, groups, set_groups
        )

        find_button(control, "Remove Aircraft Manufacturing (336411)")._update(1)
        self.assertEqual(selected(), [])


class CompactIndustriesSummaryTests(unittest.TestCase):
    """Covers the shared helper that compacts a submitted search's or a
    lender profile's industries list, the same way the review editor
    already compacts broad AI-suggested sectors. This is what "Applied
    search filters" and the lender profile summary use so a 389-industry
    Manufacturing group shows as one label there too, instead of 389
    comma-joined names."""

    def setUp(self):
        self.labels_by_code = {
            336411: "Aircraft Manufacturing (336411)",
            311111: "Food Manufacturing (311111)",
            541320: "Consulting Services (541320)",
        }
        self.manufacturing_group = {
            "name": "Manufacturing",
            "range_text": "31\u201333",
            "codes": [336411, 311111],
        }

    def test_grouped_codes_collapse_to_one_label_and_their_names_are_hidden(self):
        text, hidden = compact_industries_summary(
            [336411, 311111], [self.manufacturing_group], self.labels_by_code
        )
        self.assertEqual(
            text, "Manufacturing (NAICS 31\u201333) \u2014 2 included industries"
        )
        self.assertEqual(
            sorted(hidden),
            ["Aircraft Manufacturing (336411)", "Food Manufacturing (311111)"],
        )

    def test_ungrouped_codes_keep_their_individual_label_inline(self):
        text, hidden = compact_industries_summary(
            [336411, 311111, 541320],
            [self.manufacturing_group],
            self.labels_by_code,
        )
        self.assertIn("Consulting Services (541320)", text)
        self.assertIn("Manufacturing (NAICS 31\u201333) \u2014 2 included industries", text)
        self.assertNotIn("Aircraft Manufacturing", text)
        self.assertEqual(len(hidden), 2)

    def test_no_groups_behaves_like_a_plain_comma_joined_list(self):
        text, hidden = compact_industries_summary(
            [336411, 541320], [], self.labels_by_code
        )
        self.assertEqual(
            text, "Aircraft Manufacturing (336411), Consulting Services (541320)"
        )
        self.assertEqual(hidden, [])

    def test_empty_codes_returns_empty_summary(self):
        text, hidden = compact_industries_summary(
            [], [self.manufacturing_group], self.labels_by_code
        )
        self.assertEqual(text, "")
        self.assertEqual(hidden, [])


if __name__ == "__main__":
    unittest.main()
