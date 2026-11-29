"""Tests for the matching logic. Run from the project folder with:

    python -m unittest discover tests
"""

import itertools
import unittest
from dataclasses import replace

from helpers import CLEARANCE, CONCEPTS, OPPORTUNITIES, case, opportunity, titles

from matcher import Credential, Opportunity, Preference, Settings, Tier, match
from matcher.baselines import keyword_search, time_and_distance_filter
from matcher.checks import check_location, check_requirements
from matcher.interests import read_interests
from matcher.models import FAIL, PASS, UNKNOWN


class TheTwoCases(unittest.TestCase):

    def test_case_a_recommends_two_and_lists_two_to_check(self):
        result = match(case("A"), OPPORTUNITIES, CONCEPTS)
        self.assertEqual(titles(result.shortlist), ["Digital access buddy", "Digital skills facilitator"])
        self.assertEqual(titles(result.to_check), ["Form-filling volunteer", "Youth reading mentor"])

    def test_case_a_tier_for_every_role(self):
        result = match(case("A"), OPPORTUNITIES, CONCEPTS)
        expected = {
            "digital_access_buddy": Tier.STRONG,
            "form_filling_volunteer": Tier.UNCONFIRMED,
            "digital_skills_facilitator": Tier.WEAKER,
            "youth_reading_mentor": Tier.UNCONFIRMED,
            "food_parcel_packer": Tier.NO_MATCH,
            "community_cafe_host": Tier.EXCLUDED,
            "conversation_partner": Tier.EXCLUDED,
        }
        for opportunity_id, tier in expected.items():
            with self.subTest(opportunity_id):
                self.assertEqual(result.find(opportunity_id).tier, tier)

    def test_case_b_drops_the_online_role(self):
        result = match(case("B"), OPPORTUNITIES, CONCEPTS)
        self.assertEqual(result.find("digital_access_buddy").tier, Tier.EXCLUDED)
        self.assertEqual(titles(result.shortlist), ["Digital skills facilitator"])
        self.assertEqual(titles(result.to_check), ["Form-filling volunteer", "Youth reading mentor"])

    def test_case_b_explains_why_fewer_than_three(self):
        summary = " ".join(match(case("B"), OPPORTUNITIES, CONCEPTS).summary)
        self.assertIn("Only 1 role can be recommended on confirmed information", summary)
        self.assertIn("The closest match needs something confirmed first: Form-filling volunteer", summary)


class RulesThatAlwaysHold(unittest.TestCase):
    """Try many combinations of input and check the key rules every time."""

    def test_recommendations_are_confirmed_and_never_more_than_three(self):
        interest_sets = [
            [Preference("help people one to one", 3), Preference("use my digital support skills", 2)],
            [Preference("work with young people", 2)],
            [Preference("anything", 1)],
            [],
        ]
        combinations = itertools.product(
            [True, False],                        # online
            [True, False],                        # in person
            [None, 0, 1, 2, 3, 6],                # furthest travel
            ["yes", "no", "unknown"],             # clearance held
            [["evening"], ["daytime", "evening"]],  # times
            interest_sets,
        )

        checked = 0
        for online, in_person, miles, held, times, interests in combinations:
            if not online and not in_person:
                continue  # not valid input, covered by the validation tests
            volunteer = case("A")
            volunteer.online_ok, volunteer.in_person_ok = online, in_person
            volunteer.max_travel_miles, volunteer.times = miles, times
            volunteer.credentials = {CLEARANCE: Credential(held=held)}
            volunteer.preferences = interests

            result = match(volunteer, OPPORTUNITIES, CONCEPTS)
            checked += 1

            self.assertLessEqual(len(result.shortlist), 3)
            for candidate in result.shortlist:
                self.assertEqual(candidate.open_questions, [], candidate.opportunity.title)
                self.assertEqual(candidate.failed_checks, [], candidate.opportunity.title)
            for candidate in result.to_check:
                self.assertTrue(candidate.open_questions, candidate.opportunity.title)

        self.assertGreater(checked, 400)

    def test_cannot_ask_for_more_than_three(self):
        from matcher import InputError
        with self.assertRaises(InputError):
            match(case("A"), OPPORTUNITIES, CONCEPTS, Settings(max_results=5))

    def test_same_input_gives_the_same_order(self):
        first = titles(match(case("A"), OPPORTUNITIES, CONCEPTS).shortlist)
        second = titles(match(case("A"), list(reversed(OPPORTUNITIES)), CONCEPTS).shortlist)
        self.assertEqual(first, second)


class MissingAndUncertainFacts(unittest.TestCase):

    def test_missing_distance_is_unknown_not_fail(self):
        check = check_location(opportunity("form_filling_volunteer"), case("A"))
        self.assertEqual(check.status, UNKNOWN)
        self.assertIn("Confirm the venue", check.to_confirm)

    def test_recording_the_distance_moves_form_filling_onto_the_shortlist(self):
        with_distance = [
            replace(o, distance_miles=2) if o.id == "form_filling_volunteer" else o
            for o in OPPORTUNITIES
        ]
        result = match(case("B"), with_distance, CONCEPTS)
        self.assertEqual(titles(result.shortlist)[0], "Form-filling volunteer")
        self.assertEqual(result.find("form_filling_volunteer").tier, Tier.STRONG)

    def test_travel_limit_includes_the_limit_itself(self):
        volunteer = case("A")
        volunteer.max_travel_miles = 2
        self.assertEqual(check_location(opportunity("youth_reading_mentor"), volunteer).status, PASS)
        volunteer.max_travel_miles = 1.5
        self.assertEqual(check_location(opportunity("youth_reading_mentor"), volunteer).status, FAIL)

    def test_unknown_travel_limit_is_unknown(self):
        volunteer = case("A")
        volunteer.max_travel_miles = None
        self.assertEqual(check_location(opportunity("food_parcel_packer"), volunteer).status, UNKNOWN)


class SafeguardingIsRoleSpecific(unittest.TestCase):

    def clearance_check(self, credential, role_id="youth_reading_mentor"):
        volunteer = case("A")
        volunteer.credentials = {CLEARANCE: credential} if credential else {}
        return check_requirements(opportunity(role_id), volunteer)[0]

    def test_holding_a_clearance_is_not_enough(self):
        check = self.clearance_check(Credential(held="yes"))
        self.assertEqual(check.status, UNKNOWN)
        self.assertIn("not been checked for this role", check.detail)

    def test_verified_for_this_role_passes(self):
        check = self.clearance_check(Credential(held="yes", verified_for=["youth_reading_mentor"]))
        self.assertEqual(check.status, PASS)
        self.assertEqual(check.source, "coordinator's verification")

    def test_verified_for_a_different_role_does_not_count(self):
        other_role = replace(opportunity("youth_reading_mentor"), id="another_youth_role",
                             title="Another youth role")
        volunteer = case("A")
        volunteer.credentials = {CLEARANCE: Credential(held="yes", verified_for=["youth_reading_mentor"])}
        check = check_requirements(other_role, volunteer)[0]
        self.assertEqual(check.status, UNKNOWN)

    def test_no_clearance_fails(self):
        self.assertEqual(self.clearance_check(Credential(held="no")).status, FAIL)

    def test_clearance_never_mentioned_is_unknown(self):
        check = self.clearance_check(None)
        self.assertEqual(check.status, UNKNOWN)
        self.assertIn("Ask whether the volunteer holds", check.to_confirm)

    def test_verifying_the_clearance_moves_the_mentor_onto_the_shortlist(self):
        volunteer = case("B")
        volunteer.credentials = {CLEARANCE: Credential(held="yes", verified_for=["youth_reading_mentor"])}
        result = match(volunteer, OPPORTUNITIES, CONCEPTS)
        self.assertIn("Youth reading mentor", titles(result.shortlist))


class DifferentWording(unittest.TestCase):

    def test_one_to_one_and_individually_mean_the_same(self):
        for text in ["help people one to one", "Support adults individually", "one-to-one sessions"]:
            with self.subTest(text):
                self.assertIn("one_to_one", CONCEPTS.find_concepts(text))

    def test_digital_support_found_without_the_word_digital(self):
        self.assertIn("digital_support", CONCEPTS.find_concepts("Help people individually with online forms"))

    def test_plurals_match(self):
        self.assertIn("digital_support", CONCEPTS.find_concepts("help people with computers"))

    def test_an_online_role_is_not_automatically_digital_work(self):
        chat = Opportunity(id="chat", title="Phone friend", description="Chat with adults to practise English",
                           day="Mon", time="evening", mode="online")
        self.assertNotIn("digital_support", CONCEPTS.find_concepts(chat.full_text))

    def test_phrases_do_not_match_inside_other_words(self):
        self.assertNotIn("group_work", CONCEPTS.find_concepts("a classic novel"))

    def test_unreadable_interest_is_reported(self):
        volunteer = case("A")
        volunteer.preferences.append(Preference("gardening"))
        result = match(volunteer, OPPORTUNITIES, CONCEPTS)
        self.assertTrue(any("Could not link 'gardening'" in note for note in result.assumptions))

    def test_own_words_find_the_same_role_as_the_case_wording(self):
        volunteer = case("B")
        volunteer.preferences = [Preference("help people individually with computers", 3)]
        result = match(volunteer, OPPORTUNITIES, CONCEPTS)
        self.assertEqual(titles(result.to_check)[0], "Form-filling volunteer")
        self.assertEqual(result.find("form_filling_volunteer").fit_level, "strong")


class ThingsToAvoid(unittest.TestCase):

    def test_words_after_not_are_read_as_things_to_avoid(self):
        interests, notes = read_interests([Preference("one to one, not in a group", 3)], CONCEPTS)
        readings = [(interest.concepts, interest.to_avoid) for interest in interests]
        self.assertEqual(readings, [(["one_to_one"], False), (["group_work"], True)])
        self.assertIn("avoiding group activity", notes[0])

    def test_something_to_avoid_lowers_the_fit(self):
        volunteer = case("A")
        volunteer.preferences = [
            Preference("use my digital support skills", 3),
            Preference("I am not keen on groups", 3),
        ]
        facilitator = match(volunteer, OPPORTUNITIES, CONCEPTS).find("digital_skills_facilitator")
        self.assertEqual(facilitator.tier, Tier.NO_MATCH)
        self.assertTrue(facilitator.fit.avoided)

    def test_a_negative_about_the_people_helped_is_not_something_to_avoid(self):
        for text in ["help people who can't get online", "help people who are not confident with computers"]:
            with self.subTest(text):
                interests, _ = read_interests([Preference(text, 3)], CONCEPTS)
                self.assertEqual([(i.concepts, i.to_avoid) for i in interests], [(["digital_support"], False)])

    def test_a_sentence_with_two_ideas_shares_its_weight(self):
        volunteer = case("A")
        volunteer.preferences = [Preference("one-on-one help with online banking", 3)]
        facilitator = match(volunteer, OPPORTUNITIES, CONCEPTS).find("digital_skills_facilitator")
        self.assertEqual(facilitator.fit.score, 0.5)


class Ranking(unittest.TestCase):

    def test_better_fit_ranks_higher(self):
        result = match(case("A"), OPPORTUNITIES, CONCEPTS)
        scores = [c.fit.score for c in result.shortlist]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_weights_change_the_order(self):
        volunteer = case("A")
        volunteer.credentials = {CLEARANCE: Credential(held="yes", verified_for=["youth_reading_mentor"])}

        volunteer.preferences = [Preference("help people one to one", 3), Preference("use my digital support skills", 1)]
        one_to_one_first = titles(match(volunteer, OPPORTUNITIES, CONCEPTS).shortlist)

        volunteer.preferences = [Preference("help people one to one", 1), Preference("use my digital support skills", 3)]
        digital_first = titles(match(volunteer, OPPORTUNITIES, CONCEPTS).shortlist)

        self.assertLess(one_to_one_first.index("Youth reading mentor"), one_to_one_first.index("Digital skills facilitator"))
        self.assertLess(digital_first.index("Digital skills facilitator"), digital_first.index("Youth reading mentor"))

    def test_nothing_fits_gives_an_empty_shortlist_with_a_reason(self):
        volunteer = case("A")
        volunteer.days = ["Sat", "Sun"]
        result = match(volunteer, OPPORTUNITIES, CONCEPTS)
        self.assertEqual(result.shortlist, [])
        self.assertIn("No role can be recommended on confirmed information.", result.summary)
        self.assertTrue(any("availability 7" in line for line in result.summary))

    def test_a_role_matching_nothing_does_not_fill_a_space(self):
        result = match(case("B"), OPPORTUNITIES, CONCEPTS)
        self.assertNotIn("Food parcel packer", titles(result.shortlist))


class WhatChanged(unittest.TestCase):

    def test_case_a_to_case_b_names_the_input_change_and_each_move(self):
        from matcher.changes import input_changes, role_changes
        before = match(case("A"), OPPORTUNITIES, CONCEPTS)
        after = match(case("B"), OPPORTUNITIES, CONCEPTS)

        self.assertEqual(input_changes(before, after), ["Can volunteer online: yes -> no"])

        moved, unchanged = role_changes(before, after)
        self.assertEqual(len(moved), 2)
        self.assertIn("Digital access buddy: recommended #1 -> excluded. Why: Online only", moved[0])
        self.assertIn("Digital skills facilitator: recommended #2 -> recommended #1", moved[1])
        self.assertIn("moved because other roles moved", moved[1])
        self.assertEqual(len(unchanged), 5)

    def test_no_change_in_input_means_no_change_in_result(self):
        from matcher.changes import input_changes, role_changes
        first = match(case("A"), OPPORTUNITIES, CONCEPTS)
        second = match(case("A"), OPPORTUNITIES, CONCEPTS)
        self.assertEqual(input_changes(first, second), [])
        self.assertEqual(role_changes(first, second)[0], [])


class SimpleSearches(unittest.TestCase):

    def test_keyword_search_ignores_requirements(self):
        picks = [p.opportunity.title for p in keyword_search(OPPORTUNITIES, case("A"))]
        self.assertIn("Youth reading mentor", picks)

    def test_keyword_search_ignores_online_only(self):
        picks = [p.opportunity.title for p in keyword_search(OPPORTUNITIES, case("B"))]
        self.assertIn("Digital access buddy", picks)

    def test_simple_filter_drops_a_role_with_no_distance(self):
        picks = [p.opportunity.title for p in time_and_distance_filter(OPPORTUNITIES, case("A"))]
        self.assertNotIn("Form-filling volunteer", picks)


if __name__ == "__main__":
    unittest.main()
