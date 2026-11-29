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
        self.assertEqual(form.to_verifications(), [])

    def test_text_never_changes_coordinator_records(self):
        form = VolunteerForm(clearance_verified_for=["youth_reading_mentor"])
        form.fill_from(read("I don't have a DBS."))
        self.assertEqual(form.clearance_held, "no")
        self.assertEqual(form.clearance_verified_for, ["youth_reading_mentor"])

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
        self.assertTrue(any("'Online is fine' was read as: can volunteer online" in note.text for note in reading.notes()))

    def test_readings_are_carried_into_the_result_notes(self):
        form = VolunteerForm.from_case_file(PROJECT / "cases" / "case_a.json")
        form.fill_from(read("I can no longer volunteer online."))
        volunteer, _ = form.to_volunteer()
        result = match(volunteer, OPPORTUNITIES, CONCEPTS)
        self.assertTrue(any("no longer volunteer online" in note for note in result.assumptions))


if __name__ == "__main__":
    unittest.main()


# Fictional statements written in many different ways, none taken from the cases.
OTHER_STATEMENTS = [
    "I work full time so I can only help after 6pm on weekdays. I live close by, maybe 2 miles at most. I'm good with computers and phones.",
    "Retired teacher, free most mornings and afternoons Monday to Wednesday. Happy to help children with reading. I have an up to date DBS.",
    "I'm a student, free every evening. I can't drive so nothing more than a mile away. I'd love to practise English with people.",
    "I'd prefer to volunteer from home, online only. Any day works. I like helping older people with technology.",
    "Weekends only please. I enjoy cooking and working as part of a team. Up to 4 miles is fine.",
    "I can do Tuesday and Thursday evenings. I don't want to work in a group. One to one would be ideal.",
    "Happy to help remotely or in person within 3 miles, Wednesdays and Fridays after work. No DBS yet.",
    "I'm free on Fridays. I'd like to help at a cafe welcoming people.",
    "I can volunteer on Mondays but not in the evenings.",
    "Free weekday daytimes, I can travel up to five miles. I'm not sure if my DBS is still valid. Would like to help people fill in forms online.",
    "I have a car so distance is no problem. Evenings are best. I'd like to support young people.",
    "I can only do online. Thursday nights. I'm patient and like explaining tech to people one-on-one.",
    "Every weekday except Wednesday, evenings. 2 miles max. I'd rather not do group sessions.",
    "My safeguarding check was done last year for a school. I can volunteer Saturdays and Sundays, anywhere within 10 miles. I like reading with kids.",
    "Help people who struggle with online banking, ideally one to one. Monday evenings. Online is ok.",
    "I'm free weeknights. Within walking distance only. I like packing food parcels.",
    "Can do in person only, 1.5 miles max, Tue-Thu evenings, interested in digital skills and teaching a group.",
    "I don't have any safeguarding clearance. Fridays after 5pm. I love conversation and meeting new people.",
    "Any time on Saturdays. Not online please. Up to half a mile.",
    "I'd like to help. I'm flexible.",
]


class AnyStatement(unittest.TestCase):
    """The reader has to cope with anyone's words, not just the two cases."""

    def test_every_value_quotes_words_that_are_really_in_the_statement(self):
        for statement in OTHER_STATEMENTS + [CASE_A_STATEMENT]:
            reading = read(statement)
            plain = statement.replace("’", "'")
            found = [getattr(reading, name) for name in
                     ["days", "times", "online_ok", "in_person_ok", "max_miles", "clearance_held"]]
            for item in [f for f in found if f] + reading.interests:
                with self.subTest(statement=statement, words=item.words):
                    self.assertIn(item.words, plain)

    def test_any_statement_goes_through_the_form_and_matcher_safely(self):
        from matcher import InputError
        for statement in OTHER_STATEMENTS:
            with self.subTest(statement):
                form = VolunteerForm()
                form.statement = statement
                form.fill_from(read(statement))
                volunteer, _ = form.to_volunteer()
                try:
                    result = match(volunteer, OPPORTUNITIES, CONCEPTS)
                except InputError as error:
                    self.assertTrue(error.problems)  # missing details are reported, not guessed
                    continue
                self.assertLessEqual(len(result.shortlist), 3)
                for candidate in result.shortlist:
                    self.assertEqual(candidate.open_questions, [])

    def test_clock_times(self):
        self.assertEqual(value(read("after 6pm on weekdays").times), ["evening"])
        self.assertEqual(value(read("Fridays after 5pm").times), ["evening"])
        self.assertEqual(value(read("any day before 5pm").times), ["daytime"])

    def test_every_evening_means_every_day(self):
        reading = read("free every evening")
        self.assertEqual(len(value(reading.days)), 7)
        self.assertEqual(value(reading.times), ["evening"])

    def test_more_ways_of_saying_online(self):
        only = read("I can only do online.")
        self.assertEqual((value(only.online_ok), value(only.in_person_ok)), (True, False))
        both = read("Happy to help remotely or in person.")
        self.assertEqual((value(both.online_ok), value(both.in_person_ok)), (True, True))
        self.assertIs(value(read("I'd like to volunteer from home.").online_ok), True)

    def test_forms_are_an_interest_even_without_the_word_online(self):
        reading = read("I'd like to help people fill in forms.")
        self.assertEqual(len(reading.interests), 1)
        self.assertIn("form_help", CONCEPTS.find_concepts(reading.interests[0].value[0]))

    def test_saying_only_which_times_do_not_work_leaves_times_empty(self):
        reading = read("I can volunteer on Mondays but not in the evenings.")
        self.assertIsNone(reading.times)
        self.assertTrue(any("times were left for you" in remark for remark in reading.remarks))

    def test_things_the_text_does_not_state_are_not_invented(self):
        self.assertIsNone(read("I have a car so distance is no problem.").max_miles)
        self.assertIsNone(read("Within walking distance only.").max_miles)


class NotesAreNotRepeated(unittest.TestCase):

    def test_one_note_per_piece_of_the_statement(self):
        notes = read(CASE_A_STATEMENT).notes()
        days_and_times = [n for n in notes if "weekday evenings" in n.text]
        self.assertEqual(len(days_and_times), 1)
        self.assertEqual(set(days_and_times[0].about), {"days", "times"})

    def test_reading_a_case_statement_again_does_not_repeat_anything(self):
        form = VolunteerForm.from_case_file(PROJECT / "cases" / "case_a.json")
        case_notes = [note.text for note in form.notes]
        form.fill_from(read(form.statement))

        texts = [note.text for note in form.notes]
        self.assertEqual(len(texts), len(set(texts)))
        self.assertFalse(set(case_notes) & set(texts))  # replaced by what was read

    def test_notes_about_fields_that_were_not_read_again_are_kept(self):
        form = VolunteerForm.from_case_file(PROJECT / "cases" / "case_a.json")
        form.fill_from(read("I can no longer volunteer online."))
        texts = " ".join(note.text for note in form.notes)
        self.assertIn("'Weekday evenings' is read as Monday to Friday", texts)
        self.assertIn("cannot volunteer online", texts)

    def test_a_newer_reading_replaces_an_older_one(self):
        form = VolunteerForm()
        form.fill_from(read("I'm free on Mondays."))
        form.fill_from(read("I'm free on Tuesdays."))
        day_notes = [note for note in form.notes if "days" in note.about]
        self.assertEqual(len(day_notes), 1)
        self.assertIn("Tuesdays", day_notes[0].text)

    def test_notes_survive_from_one_page_to_the_next(self):
        from interface.notes import Note
        note = Note(("days", "times"), "A note | with a bar in it")
        self.assertEqual(Note.decode(note.encode()), note)

    def test_results_group_the_notes(self):
        result = match(case("A"), OPPORTUNITIES, CONCEPTS)
        self.assertTrue(any("never taken as verified" in rule for rule in result.rules))
        self.assertTrue(result.input_notes)
        self.assertTrue(result.interest_notes)
