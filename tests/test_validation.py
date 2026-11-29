"""Tests that bad input is caught with a clear message, and good input is not."""

import unittest
from dataclasses import replace

from helpers import CLEARANCE, CONCEPTS, OPPORTUNITIES, PROJECT, case

from matcher import InputError, Preference, Verification, match
from matcher.models import load_opportunities, short_day
from matcher.validation import problems_with_opportunities, problems_with_verifications, problems_with_volunteer


class VolunteerInput(unittest.TestCase):

    def problems(self, volunteer):
        return problems_with_volunteer(volunteer)

    def test_both_cases_are_valid(self):
        self.assertEqual(self.problems(case("A")), [])
        self.assertEqual(self.problems(case("B")), [])

    def test_unknown_day_is_reported(self):
        volunteer = case("A")
        volunteer.days = ["Mon", "Monkey"]
        self.assertIn("'Monkey' is not a day of the week", self.problems(volunteer)[0])

    def test_day_names_are_tidied_but_not_guessed(self):
        self.assertEqual(short_day("thursday"), "Thu")
        self.assertEqual(short_day("Monkey"), "Monkey")

    def test_unknown_time_is_reported(self):
        volunteer = case("A")
        volunteer.times = ["night"]
        self.assertIn("'night' is not a known time", self.problems(volunteer)[0])

    def test_no_days_or_times_is_reported(self):
        volunteer = case("A")
        volunteer.days, volunteer.times = [], []
        self.assertEqual(len(self.problems(volunteer)), 2)

    def test_must_be_able_to_volunteer_somehow(self):
        volunteer = case("A")
        volunteer.online_ok = volunteer.in_person_ok = False
        self.assertIn("online, in person, or both", self.problems(volunteer)[0])

    def test_negative_or_text_miles_are_reported(self):
        for bad in [-1, "three", True]:
            with self.subTest(bad):
                volunteer = case("A")
                volunteer.max_travel_miles = bad
                self.assertIn("Furthest travel", self.problems(volunteer)[0])

    def test_clearance_status_must_be_yes_no_or_unknown(self):
        volunteer = case("A")
        volunteer.credentials = {CLEARANCE: "maybe"}
        self.assertIn("must be yes, no or unknown", self.problems(volunteer)[0])

    def test_empty_interest_and_bad_importance_are_reported(self):
        volunteer = case("A")
        volunteer.preferences = [Preference("", 0)]
        self.assertEqual(len(self.problems(volunteer)), 2)

    def test_match_refuses_bad_input_and_lists_every_problem(self):
        volunteer = case("A")
        volunteer.days = ["Funday"]
        volunteer.max_travel_miles = -5
        with self.assertRaises(InputError) as raised:
            match(volunteer, OPPORTUNITIES, CONCEPTS)
        self.assertEqual(len(raised.exception.problems), 2)


class BadFiles(unittest.TestCase):
    """A panel member editing a copy of a case file should get a clear message, never a crash."""

    def write(self, text):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as file:
            file.write(text)
        return file.name

    def test_missing_file(self):
        from matcher import load_volunteer
        with self.assertRaises(InputError) as raised:
            load_volunteer("no_such_file.json")
        self.assertIn("Could not find the file", raised.exception.problems[0])

    def test_broken_json_says_where(self):
        from matcher import load_volunteer
        with self.assertRaises(InputError) as raised:
            load_volunteer(self.write('{"name": "typo", "availability": {"days": ["Mon"'))
        self.assertIn("is not valid JSON", raised.exception.problems[0])
        self.assertIn("line", raised.exception.problems[0])

    def test_file_of_the_wrong_shape(self):
        from matcher import load_volunteer
        with self.assertRaises(InputError) as raised:
            load_volunteer(self.write("[1, 2, 3]"))
        self.assertIn("curly brackets", raised.exception.problems[0])

    def test_a_single_value_is_read_as_a_list_of_one(self):
        from matcher import load_volunteer
        volunteer = load_volunteer(self.write(
            '{"availability": {"days": "Mon", "times": "evening"}, "travel": {"in_person_ok": true, "max_miles": 3},'
            ' "preferences": ["help people one to one"]}'
        ))
        self.assertEqual((volunteer.days, volunteer.times), (["Mon"], ["evening"]))
        self.assertEqual(volunteer.preferences[0].text, "help people one to one")
        match(volunteer, OPPORTUNITIES, CONCEPTS)  # and it matches without problems


class CoordinatorRecords(unittest.TestCase):

    def test_a_record_for_an_unknown_role_is_reported(self):
        record = Verification("case_volunteer", CLEARANCE, "made_up_role")
        self.assertIn("'made_up_role', which is not a known role", problems_with_verifications([record], OPPORTUNITIES)[0])

    def test_a_record_for_a_role_that_does_not_need_it_is_reported(self):
        record = Verification("case_volunteer", CLEARANCE, "food_parcel_packer")
        self.assertIn("does not ask for one", problems_with_verifications([record], OPPORTUNITIES)[0])

    def test_match_refuses_a_bad_record(self):
        with self.assertRaises(InputError):
            match(case("A"), OPPORTUNITIES, CONCEPTS, verifications=[Verification("case_volunteer", CLEARANCE, "nowhere")])


class OpportunityRecords(unittest.TestCase):

    def test_the_supplied_records_are_valid(self):
        self.assertEqual(problems_with_opportunities(OPPORTUNITIES), [])

    def test_missing_values_are_allowed(self):
        incomplete = replace(OPPORTUNITIES[0], day=None, time=None, mode=None)
        self.assertEqual(problems_with_opportunities([incomplete]), [])

    def test_bad_values_are_reported(self):
        bad = replace(OPPORTUNITIES[0], day="Someday", mode="by post", distance_miles=-3)
        self.assertEqual(len(problems_with_opportunities([bad])), 3)

    def test_online_role_with_a_distance_is_reported(self):
        odd = replace(OPPORTUNITIES[0], distance_miles=2)
        self.assertIn("online but also has a distance", problems_with_opportunities([odd])[0])

    def test_duplicate_ids_are_reported(self):
        self.assertIn("more than one", problems_with_opportunities([OPPORTUNITIES[0], OPPORTUNITIES[0]])[0])

    def test_unknown_field_in_the_file_gives_a_clear_error(self):
        import json
        import tempfile
        data = {"opportunities": [{"id": "x", "title": "X", "description": "", "colour": "blue"}]}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as file:
            json.dump(data, file)
        with self.assertRaises(InputError) as raised:
            load_opportunities(file.name)
        self.assertIn("missing or unknown field", raised.exception.problems[0])

    def test_real_data_file_loads(self):
        self.assertEqual(len(load_opportunities(PROJECT / "data" / "opportunities.json")), 7)


if __name__ == "__main__":
    unittest.main()
