"""Tests for the web form and the terminal output."""

import unittest

from helpers import CLEARANCE, CONCEPTS, OPPORTUNITIES, PROJECT, case, titles

from interface.terminal import format_result
from interface.web_form import VolunteerForm
from interface.web_page import render_page
from matcher import InputError, match


class WebForm(unittest.TestCase):

    def test_case_file_in_form_same_result(self):
        form = VolunteerForm.from_case_file(PROJECT / "cases" / "case_a.json")
        volunteer, problems = form.to_volunteer()

        self.assertEqual(problems, [])
        from_form = match(volunteer, OPPORTUNITIES, CONCEPTS)
        from_file = match(case("A"), OPPORTUNITIES, CONCEPTS)
        self.assertEqual(titles(from_form.shortlist), titles(from_file.shortlist))
        self.assertEqual(titles(from_form.to_check), titles(from_file.to_check))

    def test_posted_fields_become_a_volunteer(self):
        fields = {
            "days": ["Mon", "Thu"],
            "times": ["evening"],
            "in_person": ["yes"],
            "max_miles": ["2"],
            "clearance_held": ["yes"],
            "verified_for": ["youth_reading_mentor"],
            "interest_0": ["help with reading"],
            "importance_0": ["high"],
        }
        volunteer, problems = VolunteerForm.from_posted_fields(fields).to_volunteer()

        self.assertEqual(problems, [])
        self.assertEqual(volunteer.days, ["Mon", "Thu"])
        self.assertFalse(volunteer.online_ok)
        self.assertEqual(volunteer.max_travel_miles, 2)
        self.assertEqual(volunteer.credentials[CLEARANCE], "yes")  # what the volunteer says, nothing more
        self.assertEqual(volunteer.preferences[0].weight, 3)

        # verified_for from the page is ignored, the mentor still needs a coordinator
        result = match(volunteer, OPPORTUNITIES, CONCEPTS)
        self.assertEqual(titles(result.shortlist), [])
        self.assertEqual(titles(result.to_check), ["Youth reading mentor"])

    def test_miles_that_are_not_a_number_are_reported(self):
        form = VolunteerForm.from_posted_fields({"days": ["Mon"], "times": ["evening"], "max_miles": ["abc"]})
        _, problems = form.to_volunteer()
        self.assertIn("should be a number", problems[0])

    def test_problems_are_shown_on_the_page(self):
        form = VolunteerForm.from_posted_fields({"times": ["evening"]})  # no days, no way to volunteer
        volunteer, _ = form.to_volunteer()
        with self.assertRaises(InputError) as raised:
            match(volunteer, OPPORTUNITIES, CONCEPTS)

        page = render_page(form, OPPORTUNITIES, CONCEPTS, problems=raised.exception.problems)
        self.assertIn("Something needs fixing", page)
        self.assertIn("Choose at least one day", page)

    def test_typed_text_is_escaped_on_the_page(self):
        form = VolunteerForm.from_posted_fields({
            "days": ["Mon"], "times": ["evening"], "in_person": ["yes"], "interest_0": ["<script>x</script>"],
        })
        volunteer, _ = form.to_volunteer()
        page = render_page(form, OPPORTUNITIES, CONCEPTS, result=match(volunteer, OPPORTUNITIES, CONCEPTS))
        self.assertNotIn("<script>", page)

    def test_page_after_reading(self):
        from interface.statement_reader import read_statement
        form = VolunteerForm.from_case_file(PROJECT / "cases" / "case_a.json")
        reading = read_statement("I can no longer volunteer online.", CONCEPTS)
        form.fill_from(reading)

        page = render_page(form, OPPORTUNITIES, CONCEPTS, reading=reading)
        self.assertIn("picked up from the text", page)
        self.assertIn("cannot volunteer online", page)
        self.assertIn('name="note"', page)
        self.assertNotIn("<h2>Recommended</h2>", page)  # nothing is matched until the person checks

    def test_comparison_shows_each_method_and_its_reasons(self):
        from matcher.baselines import compare_with_simple_search
        result = match(case("A"), OPPORTUNITIES, CONCEPTS)
        page = render_page(VolunteerForm(), OPPORTUNITIES, CONCEPTS, result=result,
                           comparisons=compare_with_simple_search(result, OPPORTUNITIES))
        self.assertIn("Ranks roles by how many of the volunteer", page)
        self.assertIn("Friday evening, 1 mile", page)
        self.assertIn("matching words: one, support", page)

    def test_blank_form_page_renders(self):
        page = render_page(VolunteerForm(), OPPORTUNITIES, CONCEPTS)
        self.assertIn("Find matches", page)
        self.assertNotIn("Coordinator only", page)  # the page is the volunteer's view


class TerminalOutput(unittest.TestCase):

    def test_check_first_is_separate(self):
        text = format_result(match(case("B"), OPPORTUNITIES, CONCEPTS))
        recommended = text.split("RECOMMENDED")[1].split("CHECK FIRST")[0]
        check_first = text.split("CHECK FIRST")[1].split("OTHER ROLES")[0]

        self.assertIn("Digital skills facilitator", recommended)
        self.assertNotIn("Form-filling volunteer", recommended)
        self.assertIn("Form-filling volunteer", check_first)

    def test_every_listed_role_has_both_notes(self):
        text = format_result(match(case("A"), OPPORTUNITIES, CONCEPTS))
        self.assertEqual(text.count("For the volunteer:"), 4)  # 2 recommended + 2 to check first
        self.assertEqual(text.count("For the coordinator:"), 4)


if __name__ == "__main__":
    unittest.main()
