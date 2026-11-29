"""Tests for the matching logic. Run from the project folder with:

    python -m unittest discover tests
"""

import itertools
import unittest
from dataclasses import replace

from helpers import CLEARANCE, CONCEPTS, OPPORTUNITIES, PROJECT, case, opportunity, titles

from matcher import Opportunity, Preference, Settings, Tier, Verification, match
from matcher.baselines import keyword_search, time_and_distance_filter
from matcher.checks import check_location, check_requirements
from matcher.concepts import read_interests
from matcher.models import FAIL, PASS, UNKNOWN


class TheTwoCases(unittest.TestCase):

    def test_case_a(self):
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
        self.assertIn("Only 1 role can be recommended from what is confirmed so far", summary)
        self.assertIn("The closest match needs something confirmed first: Form-filling volunteer", summary)


class RulesThatAlwaysHold(unittest.TestCase):

    def test_shortlist_rules_hold_for_many_inputs(self):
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
            volunteer.credentials = {CLEARANCE: held}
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


class TagsOnlyAffectRanking(unittest.TestCase):

    def test_tags_never_change_hard_checks(self):
        from matcher import ConceptMap
        no_tags = ConceptMap(labels={}, phrases={}, conflicts={})
        for letter in "AB":
            with self.subTest(case=letter):
                with_tags = match(case(letter), OPPORTUNITIES, CONCEPTS)
                without_tags = match(case(letter), OPPORTUNITIES, no_tags)
                for opportunity_id in [o.id for o in OPPORTUNITIES]:
                    a, b = with_tags.find(opportunity_id), without_tags.find(opportunity_id)
                    self.assertEqual([(c.name, c.status) for c in a.checks], [(c.name, c.status) for c in b.checks])

    def test_the_pack_rules_are_shown_as_assumptions(self):
        rules = " ".join(match(case("A"), OPPORTUNITIES, CONCEPTS).rules)
        self.assertIn("Any role with a distance is treated as in person", rules)
        self.assertIn("only used for ranking", rules)


class MissingAndUncertainFacts(unittest.TestCase):

    def test_missing_distance_is_unknown_not_fail(self):
        check = check_location(opportunity("form_filling_volunteer"), case("A"))
        self.assertEqual(check.status, UNKNOWN)
        self.assertIn("Confirm the venue", check.to_confirm)

    def test_known_distance_moves_form_filling_up(self):
        with_distance = [
            replace(o, distance_miles=2) if o.id == "form_filling_volunteer" else o
            for o in OPPORTUNITIES
        ]
        result = match(case("B"), with_distance, CONCEPTS)
        self.assertEqual(titles(result.shortlist)[0], "Form-filling volunteer")
        self.assertEqual(result.find("form_filling_volunteer").tier, Tier.STRONG)

    def test_record_missing_day_time_mode(self):
        gappy = replace(OPPORTUNITIES[0], id="gappy", title="Gappy role", day=None, time=None, mode=None)
        candidate = match(case("A"), OPPORTUNITIES + [gappy], CONCEPTS).find("gappy")
        self.assertEqual(candidate.tier, Tier.UNCONFIRMED)
        to_confirm = " ".join(check.to_confirm for check in candidate.open_questions)
        self.assertIn("Confirm the day and time", to_confirm)
        self.assertIn("online or in person", to_confirm)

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


# coordinator has checked the case volunteer's clearance for the mentor role
MENTOR_VERIFIED = Verification("case_volunteer", CLEARANCE, "youth_reading_mentor")


class SafeguardingIsRoleSpecific(unittest.TestCase):

    def clearance_check(self, held, verified=frozenset(), role_id="youth_reading_mentor"):
        volunteer = case("A")
        volunteer.credentials = {CLEARANCE: held} if held else {}
        return check_requirements(opportunity(role_id), volunteer, verified)[0]

    def test_holding_a_clearance_is_not_enough(self):
        check = self.clearance_check("yes")
        self.assertEqual(check.status, UNKNOWN)
        self.assertIn("not been checked for this role", check.detail)

    def test_verified_for_this_role_passes(self):
        check = self.clearance_check("yes", verified={(CLEARANCE, "youth_reading_mentor")})
        self.assertEqual(check.status, PASS)
        self.assertEqual(check.source, "coordinator's restricted records")

    def test_verified_for_other_role(self):
        other_role = replace(opportunity("youth_reading_mentor"), id="another_youth_role", title="Another youth role")
        volunteer = case("A")
        check = check_requirements(other_role, volunteer, {(CLEARANCE, "youth_reading_mentor")})[0]
        self.assertEqual(check.status, UNKNOWN)

    def test_no_clearance_fails(self):
        self.assertEqual(self.clearance_check("no").status, FAIL)

    def test_clearance_never_mentioned_is_unknown(self):
        check = self.clearance_check(None)
        self.assertEqual(check.status, UNKNOWN)
        self.assertIn("Ask whether the volunteer holds", check.to_confirm)

    def test_verified_mentor_is_recommended(self):
        result = match(case("B"), OPPORTUNITIES, CONCEPTS, verifications=[MENTOR_VERIFIED])
        self.assertIn("Youth reading mentor", titles(result.shortlist))
        self.assertTrue(any("Coordinator records show" in note for note in result.input_notes))


class RestrictedRecordsStaySeparate(unittest.TestCase):

    def test_case_files_have_no_verifications(self):
        import json
        for name in ["case_a", "case_b"]:
            with self.subTest(name):
                with open(PROJECT / "cases" / f"{name}.json", encoding="utf-8") as file:
                    data = json.load(file)
                self.assertEqual(data["credentials"], {CLEARANCE: "yes"})
                self.assertNotIn("verified_for", json.dumps(data))

    def test_the_restricted_file_loads_on_its_own(self):
        from matcher import load_verifications
        records = load_verifications(PROJECT / "data" / "restricted" / "verifications.json")
        self.assertEqual(records, [])  # the case volunteer has not been verified for any role yet

    def test_volunteer_not_modified(self):
        volunteer = case("B")
        before = dict(volunteer.credentials)
        match(volunteer, OPPORTUNITIES, CONCEPTS, verifications=[MENTOR_VERIFIED])
        self.assertEqual(volunteer.credentials, before)

    def test_another_volunteers_record_is_not_used(self):
        someone_else = Verification("another_volunteer", CLEARANCE, "youth_reading_mentor")
        result = match(case("B"), OPPORTUNITIES, CONCEPTS, verifications=[someone_else])
        self.assertNotIn("Youth reading mentor", titles(result.shortlist))

    def test_volunteer_cannot_self_verify(self):
        from matcher import InputError, volunteer_from_dict
        with self.assertRaises(InputError) as raised:
            volunteer_from_dict({"credentials": {CLEARANCE: {"held": "yes", "verified_for": ["youth_reading_mentor"]}}})
        self.assertIn("can only come from coordinator records", raised.exception.problems[0])

    def test_coordinator_record_wins(self):
        volunteer = case("B")
        volunteer.credentials = {CLEARANCE: "unknown"}
        result = match(volunteer, OPPORTUNITIES, CONCEPTS, verifications=[MENTOR_VERIFIED])
        self.assertIn("Youth reading mentor", titles(result.shortlist))
        self.assertTrue(any("coordinator's record is used" in note for note in result.input_notes))


class DifferentWording(unittest.TestCase):

    def test_one_to_one_and_individually_mean_the_same(self):
        for text in ["help people one to one", "Support adults individually", "one-to-one sessions"]:
            with self.subTest(text):
                self.assertIn("one_to_one", CONCEPTS.find_concepts(text))

    def test_digital_without_the_word(self):
        self.assertIn("digital_support", CONCEPTS.find_concepts("Help people individually with online forms"))

    def test_plurals_match(self):
        self.assertIn("digital_support", CONCEPTS.find_concepts("help people with computers"))

    def test_online_role_not_digital(self):
        chat = Opportunity(id="chat", title="Phone friend", description="Chat with adults to practise English",
                           day="Mon", time="evening", mode="online")
        self.assertNotIn("digital_support", CONCEPTS.find_concepts(chat.full_text))

    def test_phrases_do_not_match_inside_other_words(self):
        self.assertNotIn("group_work", CONCEPTS.find_concepts("a classic novel"))

    def test_no_readable_interests(self):
        volunteer = case("A")
        volunteer.preferences = [Preference("gardening", 3)]
        result = match(volunteer, OPPORTUNITIES, CONCEPTS)
        self.assertIn("None of the interests could be read, so roles are checked but not ranked for fit.",
                      result.interest_notes)

    def test_unreadable_interest_is_reported(self):
        volunteer = case("A")
        volunteer.preferences.append(Preference("gardening"))
        result = match(volunteer, OPPORTUNITIES, CONCEPTS)
        self.assertTrue(any("Could not link 'gardening'" in note for note in result.assumptions))

    def test_own_words(self):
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

    def test_people_who_cant(self):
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

        volunteer.preferences = [Preference("help people one to one", 3), Preference("use my digital support skills", 1)]
        one_to_one_first = titles(match(volunteer, OPPORTUNITIES, CONCEPTS, verifications=[MENTOR_VERIFIED]).shortlist)

        volunteer.preferences = [Preference("help people one to one", 1), Preference("use my digital support skills", 3)]
        digital_first = titles(match(volunteer, OPPORTUNITIES, CONCEPTS, verifications=[MENTOR_VERIFIED]).shortlist)

        self.assertLess(one_to_one_first.index("Youth reading mentor"), one_to_one_first.index("Digital skills facilitator"))
        self.assertLess(digital_first.index("Digital skills facilitator"), digital_first.index("Youth reading mentor"))

    def test_nothing_fits(self):
        volunteer = case("A")
        volunteer.days = ["Sat", "Sun"]
        result = match(volunteer, OPPORTUNITIES, CONCEPTS)
        self.assertEqual(result.shortlist, [])
        self.assertIn("No role can be recommended from what is confirmed so far.", result.summary)
        self.assertTrue(any("availability 7" in line for line in result.summary))

    def test_no_match_not_used_as_filler(self):
        result = match(case("B"), OPPORTUNITIES, CONCEPTS)
        self.assertNotIn("Food parcel packer", titles(result.shortlist))


class WhatChanged(unittest.TestCase):

    def test_short_reasons_talk_about_the_volunteer(self):
        # the comparison and "what changed" are read by staff, so no "you" or "your"
        from matcher.explain import short_reason
        for name in ["A", "B"]:
            volunteer = case(name)
            result = match(volunteer, OPPORTUNITIES, CONCEPTS)
            for candidate in result.shortlist + result.to_check + result.others:
                for check in candidate.checks:
                    words = short_reason(check, candidate.opportunity, volunteer).split()
                    self.assertNotIn("you", words)
                    self.assertNotIn("your", words)

    def test_case_a_to_b(self):
        from matcher.changes import input_changes, role_changes
        before = match(case("A"), OPPORTUNITIES, CONCEPTS)
        after = match(case("B"), OPPORTUNITIES, CONCEPTS)

        self.assertEqual(input_changes(before, after), ["Can volunteer online: yes -> no"])

        moved, unchanged = role_changes(before, after)
        self.assertEqual(len(moved), 2)
        self.assertIn("Digital access buddy: recommended #1 -> excluded. Why: It's online only", moved[0])
        self.assertIn("Digital skills facilitator: recommended #2 -> recommended #1", moved[1])
        self.assertIn("because other roles did", moved[1])
        self.assertEqual(len(unchanged), 5)

    def test_no_change(self):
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

    def test_filter_says_when_and_how_far(self):
        reasons = {p.opportunity.title: p.reason for p in time_and_distance_filter(OPPORTUNITIES, case("A"))}
        self.assertEqual(reasons["Digital skills facilitator"], "Friday evening, 1 mile")
        self.assertEqual(reasons["Digital access buddy"], "Wednesday evening, online")

    def test_keyword_search_says_which_words(self):
        reasons = {p.opportunity.title: p.reason for p in keyword_search(OPPORTUNITIES, case("A"))}
        self.assertEqual(reasons["Youth reading mentor"], "matching words: one, support")

    def test_simple_filter_drops_a_role_with_no_distance(self):
        picks = [p.opportunity.title for p in time_and_distance_filter(OPPORTUNITIES, case("A"))]
        self.assertNotIn("Form-filling volunteer", picks)


if __name__ == "__main__":
    unittest.main()
