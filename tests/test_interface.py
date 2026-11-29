"""Tests for the web form and the terminal output."""

import unittest

from helpers import CLEARANCE, CONCEPTS, OPPORTUNITIES, PROJECT, case, titles

from interface.terminal import format_result
from interface.web_form import VolunteerForm
from interface.web_page import render_page
from matcher import InputError, match


class WebForm(unittest.TestCase):

    def test_a_case_loaded_into_the_form_gives_the_same_result(self):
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

        # The coordinator's tick comes out as a separate restricted record.
        form = VolunteerForm.from_posted_fields(fields)
        self.assertEqual([v.role_id for v in form.to_verifications()], ["youth_reading_mentor"])
        result = match(volunteer, OPPORTUNITIES, CONCEPTS, verifications=form.to_verifications())
        self.assertEqual(titles(result.shortlist), ["Youth reading mentor"])

    def test_miles_that_are_not_a_number_are_reported(self):
        form = VolunteerForm.from_posted_fields({"days": ["Mon"], "times": ["evening"], "max_miles": ["abc"]})
        _, problems = form.to_volunteer()
        self.assertIn("must be a number", problems[0])

    def test_problems_are_shown_on_the_page(self):
        form = VolunteerForm.from_posted_fields({"times": ["evening"]})  # no days, no way to volunteer
        volunteer, _ = form.to_volunteer()
        with self.assertRaises(InputError) as raised:
            match(volunteer, OPPORTUNITIES, CONCEPTS)

        page = render_page(form, OPPORTUNITIES, CONCEPTS, problems=raised.exception.problems)
        self.assertIn("Please fix the following", page)
        self.assertIn("Choose at least one day", page)

    def test_typed_text_is_escaped_on_the_page(self):
        form = VolunteerForm.from_posted_fields({
            "days": ["Mon"], "times": ["evening"], "in_person": ["yes"], "interest_0": ["<script>x</script>"],
        })
        volunteer, _ = form.to_volunteer()
        page = render_page(form, OPPORTUNITIES, CONCEPTS, result=match(volunteer, OPPORTUNITIES, CONCEPTS))
        self.assertNotIn("<script>", page)

    def test_page_after_reading_shows_the_words_and_carries_the_notes(self):
        from interface.statement_reader import read_statement
        form = VolunteerForm.from_case_file(PROJECT / "cases" / "case_a.json")
        reading = read_statement("I can no longer volunteer online.", CONCEPTS)
        form.fill_from(reading)

        page = render_page(form, OPPORTUNITIES, CONCEPTS, reading=reading)
        self.assertIn("Read from the text", page)
        self.assertIn("cannot volunteer online", page)
        self.assertIn('name="note"', page)
        self.assertNotIn("<h2>Recommended</h2>", page)  # nothing is matched until the person checks

    def test_blank_form_page_renders(self):
        page = render_page(VolunteerForm(), OPPORTUNITIES, CONCEPTS)
        self.assertIn("Find matches", page)
        self.assertIn("Youth reading mentor", page)  # offered as a role the clearance can be verified for


class TerminalOutput(unittest.TestCase):

    def test_recommended_and_check_first_are_separate_sections(self):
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
