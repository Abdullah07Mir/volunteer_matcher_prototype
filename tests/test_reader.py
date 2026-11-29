"""Tests for reading a volunteer's own words into the form.

The most important rule: anything the text does not say is left alone. The
reader must never fill a gap with a guess.
"""

import unittest

from helpers import CONCEPTS, OPPORTUNITIES, PROJECT, case, titles

from interface.statement_reader import read_statement
from interface.web_form import VolunteerForm
from matcher import match

CASE_A_STATEMENT = (
    "I’d like to help people one to one, ideally using the digital support skills I already have. "
    "I can only volunteer on weekday evenings. Online is fine, but I can’t travel more than three miles. "
    "I don’t know if my safeguarding clearance is valid for a new role."
)


def read(text):
    return read_statement(text, CONCEPTS)


def value(found):
    return found.value if found else None


class TheTwoCases(unittest.TestCase):

    def test_case_a_statement_fills_every_field_as_entered_by_hand(self):
        reading = read(CASE_A_STATEMENT)

        self.assertEqual(value(reading.days), ["Mon", "Tue", "Wed", "Thu", "Fri"])
        self.assertEqual(value(reading.times), ["evening"])
        self.assertIs(value(reading.online_ok), True)
        self.assertIs(value(reading.in_person_ok), True)
        self.assertEqual(value(reading.max_miles), 3)
        self.assertEqual(value(reading.clearance_held), "yes")
        self.assertEqual([i.value[1] for i in reading.interests], ["high", "medium"])
        self.assertEqual(reading.not_found(), [])

    def test_case_a_statement_gives_the_same_result_as_the_case_file(self):
        form = VolunteerForm()
        form.statement = CASE_A_STATEMENT
        form.fill_from(read(CASE_A_STATEMENT))
        volunteer, problems = form.to_volunteer()

        self.assertEqual(problems, [])
        from_text = match(volunteer, OPPORTUNITIES, CONCEPTS)
        from_file = match(case("A"), OPPORTUNITIES, CONCEPTS)
        self.assertEqual(titles(from_text.shortlist), titles(from_file.shortlist))
        self.assertEqual(titles(from_text.to_check), titles(from_file.to_check))

    def test_case_a_plus_one_sentence_becomes_case_b(self):
        form = VolunteerForm.from_case_file(PROJECT / "cases" / "case_a.json")
        form.fill_from(read("I can no longer volunteer online."))
        volunteer, _ = form.to_volunteer()

        case_b = case("B")
        self.assertFalse(volunteer.online_ok)
        self.assertEqual(
            (volunteer.days, volunteer.times, volunteer.in_person_ok, volunteer.max_travel_miles),
            (case_b.days, case_b.times, case_b.in_person_ok, case_b.max_travel_miles),
        )

        from_text = match(volunteer, OPPORTUNITIES, CONCEPTS)
        from_file = match(case_b, OPPORTUNITIES, CONCEPTS)
        self.assertEqual(titles(from_text.shortlist), titles(from_file.shortlist))
        self.assertEqual(titles(from_text.to_check), titles(from_file.to_check))


class NeverGuesses(unittest.TestCase):

    def test_nothing_is_filled_that_the_text_does_not_mention(self):
        reading = read("I want to help at a food bank.")
        for field in ["days", "times", "online_ok", "in_person_ok", "max_miles", "clearance_held"]:
            with self.subTest(field):
                self.assertIsNone(getattr(reading, field))
        self.assertEqual(len(reading.interests), 1)

    def test_fields_the_text_does_not_mention_keep_their_values(self):
        form = VolunteerForm(days=["Mon"], times=["evening"], max_miles="3", in_person=True)
        form.fill_from(read("I'm free at weekends."))
        self.assertEqual(form.days, ["Sat", "Sun"])
        self.assertEqual(form.max_miles, "3")
        self.assertEqual(form.times, ["evening"])

    def test_only_saying_which_days_do_not_work_leaves_days_empty(self):
        reading = read("I can't do Mondays.")
        self.assertIsNone(reading.days)
        self.assertTrue(any("days were left for you" in remark for remark in reading.remarks))

    def test_a_clearance_is_never_verified_from_text(self):
        form = VolunteerForm()
        form.fill_from(read("My DBS has been verified for the youth reading mentor role."))
        self.assertEqual(form.clearance_held, "yes")
        self.assertEqual(form.clearance_verified_for, [])

    def test_unsure_whether_they_have_a_clearance_is_unknown(self):
        self.assertEqual(value(read("I'm not sure whether I have a DBS check.").clearance_held), "unknown")

    def test_helping_people_get_online_is_not_about_volunteering_online(self):
        reading = read("I'd like to help people get online.")
        self.assertIsNone(reading.online_ok)
        self.assertEqual(len(reading.interests), 1)


class DifferentWays_of_saying_it(unittest.TestCase):

    def test_days_times_distance_and_clearance_in_other_words(self):
        reading = read("Free Mondays and Thursdays after work, happy to go up to 5 miles. I haven't got a DBS.")
        self.assertEqual(value(reading.days), ["Mon", "Thu"])
        self.assertEqual(value(reading.times), ["evening"])
        self.assertEqual(value(reading.max_miles), 5)
        self.assertIs(value(reading.in_person_ok), True)
        self.assertEqual(value(reading.clearance_held), "no")
        self.assertIsNone(reading.online_ok)

    def test_ranges_and_exceptions(self):
        self.assertEqual(value(read("Mon-Wed evenings").days), ["Mon", "Tue", "Wed"])
        self.assertEqual(value(read("any day except Fridays").days), ["Mon", "Tue", "Wed", "Thu", "Sat", "Sun"])

    def test_online_only_and_in_person_only(self):
        online = read("Online only please.")
        self.assertEqual((value(online.online_ok), value(online.in_person_ok)), (True, False))
        in_person = read("In person only.")
        self.assertEqual((value(in_person.online_ok), value(in_person.in_person_ok)), (False, True))

    def test_distances_in_words_and_decimals(self):
        self.assertEqual(value(read("up to half a mile").max_miles), 0.5)
        self.assertEqual(value(read("no further than ten miles").max_miles), 10)
        self.assertEqual(value(read("max 2.5 miles").max_miles), 2.5)

    def test_importance_follows_the_wording(self):
        reading = read("I'd love to help with reading. Ideally with young people. Maybe some cooking.")
        self.assertEqual([i.value[1] for i in reading.interests], ["high", "medium", "low"])


class ShownToThePerson(unittest.TestCase):

    def test_every_value_comes_with_the_words_it_came_from(self):
        reading = read(CASE_A_STATEMENT)
        self.assertEqual(reading.max_miles.words, "I can't travel more than three miles")
        self.assertTrue(any("'Online is fine' was read as: can volunteer online" in n for n in reading.notes()))

    def test_readings_are_carried_into_the_result_notes(self):
        form = VolunteerForm.from_case_file(PROJECT / "cases" / "case_a.json")
        form.fill_from(read("I can no longer volunteer online."))
        volunteer, _ = form.to_volunteer()
        result = match(volunteer, OPPORTUNITIES, CONCEPTS)
        self.assertTrue(any("no longer volunteer online" in note for note in result.assumptions))


if __name__ == "__main__":
    unittest.main()
