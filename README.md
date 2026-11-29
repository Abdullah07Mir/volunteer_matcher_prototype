# Volunteer matcher

A small prototype of one part of an intelligent brokering service, built for the TeamKinetic and Nottingham Trent University KTP pre-interview exercise.

It takes a volunteer's situation and the 7 fictional opportunity records from the candidate pack, and returns up to 3 recommendations in order. Each comes with a reason for the volunteer and a note for the coordinator. Roles that could suit but need something confirmed first are listed separately, and every other role is shown with the reason it was left out.

## Running it

You need Python 3.8 or later. Nothing else needs to be installed, and there are no accounts or API keys. On Windows, use `py` if `python` is not found (for example `py app.py`). On a Mac or Linux it may be `python3`.

If you would rather not run anything, `sample_output.txt` shows the full terminal output for both cases, the comparison with simple search, and what changed between the cases.

**In the browser** (the easiest way to change the input):

```
python app.py
```

This opens a page on your own computer at http://localhost:8000. Load Case A or Case B, or start blank. There are three ways to give the input:

- **Write it.** Describe the volunteer in your own words and press **Fill in the form from this text**. Each field the text mentions is filled in, shown next to the words it came from. Anything the text does not mention is left as it was and listed as not found, never guessed.
- **Fill it in.** Pick requirements like search filters, and type interests in the volunteer's own words, each with an importance.
- **Both.** Write what is easy to write, then correct or complete the fields.

Nothing is matched until you press **Find matches**, so a person always checks what was read. Tick *compare with simple search* to see keyword search and a time and distance filter next to the result.

To see Case B appear from Case A, load Case A, replace the text with *"I can no longer volunteer online."*, press **Fill in the form from this text**, and then **Find matches**. Only the online box changes.

**In the terminal:**

```
python run.py                      # Case A, Case B, then what changed between them
python run.py --case A --compare   # side by side with keyword search and a simple filter
python run.py --case A --checks    # every hard check, with where each fact came from
python run.py --profile my.json    # your own volunteer file (copy cases/case_a.json to start)
python -m unittest discover tests  # 110 tests
```

## What the two cases give

| | Recommended | Check first | Left out |
|---|---|---|---|
| **Case A** | 1. Digital access buddy (strong fit)<br>2. Digital skills facilitator (weaker but viable: a group session) | Form-filling volunteer (distance not recorded)<br>Youth reading mentor (clearance not verified for this role) | Food parcel packer (matches nothing asked for)<br>Conversation partner (5 miles)<br>Community café host (daytime) |
| **Case B** | 1. Digital skills facilitator (weaker but viable) | Form-filling volunteer (closest match, distance not recorded)<br>Youth reading mentor | Digital access buddy (online only), and the three above |

Only one fact changes between the cases. `python run.py` ends with a **What changed** section that shows it:

```
In the input:
  - Can volunteer online: yes -> no

In the result:
  - Digital access buddy: recommended #1 -> excluded. Why: Online only, and
    you need an in-person role.
  - Digital skills facilitator: recommended #2 -> recommended #1. Its own
    checks and fit did not change. It moved because other roles moved.

  Unchanged: Form-filling volunteer (check first); Youth reading mentor (check
  first); Food parcel packer (possible but not a match); Conversation partner
  (excluded); Community café host (excluded).
```

## How it works

1. **Read the statement (optional).** `interface/statement_reader.py` reads days, times, online or in person, travel distance, clearance and interests from plain English using simple rules, with no AI model, account or API key. It only fills in the form, and a person checks it before matching. It never marks a clearance as verified, because only a coordinator can do that. It sits outside the `matcher` folder on purpose: reading someone's words is collecting input, not matching.
2. **Validate.** All input goes through one set of checks before matching: real days and times, a sensible travel distance, a known role for any verified clearance, and so on. Every problem is reported at once, in plain words.
3. **Read the words.** The volunteer's interests and each listing go through the same concept map (`data/concepts.json`). So "one to one" and "individually" both become one-to-one support, and "computers" and "online forms" both become digital support. The matching phrase is quoted back in the explanation. Words after "not", "no" or "avoid" are read as things to avoid.
4. **Check the requirements.** Availability, location and listed requirements are hard checks, run before any scoring. Each gives pass, fail or unknown. A missing fact gives unknown, never a pass or a fail, and says what a coordinator would need to confirm.
5. **Score the interests.** Only interests are scored, by importance. A role cannot score its way past a failed check.
6. **Sort into tiers.** Strong fit, weaker but viable, unconfirmed, possible but not a match, or excluded.
7. **Recommend.** Up to 3 roles with nothing left to confirm, best fit first. Unconfirmed roles go in a separate *check first* list, because a referral that falls through later costs the coordinator time. If fewer than 3 can be recommended, the result says why.

**Every result shows its assumptions in three groups:** the rules the matcher always follows, how this volunteer's details were entered (including which words each value was read from), and how each interest was read. When a field is filled again, older notes about it are replaced, so nothing is said twice.

**Safeguarding is role-specific, and verification is restricted.** A volunteer can say they hold a clearance. Only a coordinator can record that it has been checked for a particular role, and those records live in their own file, `data/restricted/verifications.json`. They are joined to the volunteer by id only inside `match()`, and nothing restricted is copied into the volunteer's details. The requirement only passes once a coordinator has verified the clearance for that role, which matches the volunteer's actual problem: they do not know if their clearance is valid for a new role. The statement reader can never mark a clearance as verified.

## Which facts are trusted, and for what

| Fact | Where it comes from | How it is used |
|---|---|---|
| Day, time, online or in person, distance, requirement | The opportunity record. `when_where` and `requirement_text` keep the record's exact words. The fields used for checking are read from them, and online or in person follows the pack's rule that every role shown with a distance is in person. | Hard checks, trusted as recorded. A missing value is unknown. |
| Days, times, travel, online or in person, whether they hold a clearance | The volunteer, unchecked | Hard checks, taken as stated |
| Clearance verified for a role | A coordinator, in the restricted file | The only thing that can meet a safeguarding requirement |
| Activity tags, such as "one-to-one support" | Our reading of the listing text, from `data/concepts.json` | Ranking only. Never decides whether a role is possible. |
| Interests and their importance | The volunteer's own words | Ranking only |

## Where to look

| The brief asks for | Where it is |
|---|---|
| Different wording for similar activities | `matcher/concepts.py`, `matcher/interests.py`, `data/concepts.json` |
| Requirements kept apart from preferences, and checked first | `matcher/checks.py` (requirements), `matcher/fit.py` (preferences) |
| Missing facts and unconfirmed eligibility | `matcher/checks.py`, the `unknown(...)` results |
| Up to 3 recommendations, in order, with reasons | `matcher/shortlist.py` (`match`), `matcher/explain.py` |
| Strong fit, weaker but viable, unconfirmed | `matcher/shortlist.py` (`Tier`, `_choose_tier`) |
| What the volunteer needs to know and what the coordinator must check | `matcher/explain.py` |
| Recorded facts kept apart from derived ones | `data/opportunities.json` holds only the record; tags come from `data/concepts.json` |
| Personal data kept apart from restricted organisational data | `cases/` (what the volunteer says), `data/restricted/verifications.json` (coordinator only), joined in `matcher/restricted.py` and `match()` |
| Incomplete or inconsistent records | `matcher/validation.py` (inconsistent values), `matcher/checks.py` (missing facts become unknown) |
| Comparison with simpler search | `matcher/baselines.py`, `python run.py --compare` |
| Assumptions made visible | the notes in `cases/*.json` and every reading of the statement, printed under ASSUMPTIONS |
| Natural language, structured input, or both | `interface/statement_reader.py` fills the form from text; the form takes structured input |
| How the result responds when circumstances change | `matcher/changes.py`, the What changed section of `python run.py` |
| Missing facts not added to make a role fit | `matcher/checks.py` returns unknown; the statement reader leaves unmentioned fields alone |

## How the code is organised

The `matcher` folder makes decisions and nothing else. The `interface` folder collects input and shows results. The web page and the terminal contain no matching logic, so they always give the same answer.

```
app.py                         web page (standard library only)
run.py                         terminal

data/opportunities.json        the 7 records, holding only what each record says
data/concepts.json             our phrase map, an interpretation kept apart from the records
cases/case_a.json, case_b.json the two cases, with notes on how each statement was read
data/restricted/               coordinator-only records (clearance verifications), kept apart

matcher/models.py              Opportunity, Volunteer, Preference, Check, and loading
matcher/validation.py          checking input before it is matched
matcher/restricted.py          coordinator-only verification records, kept apart from volunteer details
matcher/concepts.py            finding concepts in any text
matcher/interests.py           reading the volunteer's interests, including things to avoid
matcher/checks.py              hard checks: availability, location, requirements
matcher/fit.py                 scoring interests against a role
matcher/shortlist.py           tiers, recommendations, the check-first list, and match()
matcher/explain.py             sentences for the volunteer and the coordinator
matcher/baselines.py           keyword search and a simple filter, for comparison
matcher/changes.py             what changed between two results, such as Case A and Case B

interface/terminal.py          text output
interface/statement_reader.py  reading the volunteer's own words into the form
interface/notes.py             notes on how the input was entered, replaced when a field is filled again
interface/web_form.py          the web form's values, turned into a Volunteer
interface/web_page.py          builds the page from interface/templates/

tests/test_matching.py         the cases, uncertainty, safeguarding, wording, ranking, what changed
tests/test_reader.py           reading statements, including 20 written in other words, and that nothing is ever guessed
tests/test_validation.py       bad input is caught, good input is not
tests/test_interface.py        the web form and terminal output
```

To add roles, add entries to `data/opportunities.json`. To teach it new wording, add phrases to `data/concepts.json`. A new hard check is one function in `matcher/checks.py`, added to `run_all_checks()`.

## Data

All data is the fictional data from the candidate pack: the 7 opportunity records and the two cases. No real volunteer or organisation data is used. The web page only runs on your own computer (it listens on 127.0.0.1), and nothing is sent anywhere.

The data sits in three separate places, loaded separately:

| What | Where | Who it comes from |
|---|---|---|
| Opportunity records | `data/opportunities.json` | the organisation's listing |
| Volunteer details | `cases/*.json`, or the form | the volunteer, unchecked |
| Clearance verifications | `data/restricted/verifications.json` | a coordinator, restricted |

The web page is the volunteer's view. It shows only what a volunteer would enter, including whether they *say* they hold a clearance, and it can never mark a clearance as verified. Coordinator records are read from the restricted file by both `run.py` and `app.py`, and are never shown on the page.

To see a verification take effect, add `{"volunteer_id": "case_volunteer", "credential": "safeguarding_clearance", "role_id": "youth_reading_mentor"}` to `data/restricted/verifications.json`, then run `python run.py` (or restart `python app.py` and load a case). The Youth reading mentor moves onto the recommendations, and the volunteer's own file stays unchanged.

## Limits

- **Coverage.** The concept map only knows the phrases it has been given, and with 7 records it is close to being written around this data. Anything it cannot read is reported rather than ignored.
- **Negative wording.** Everything after the first negative word counts as something to avoid, unless it describes the people being helped ("people who can't get online"). More complicated sentences can still be misread, which is why every reading is shown.
- **Reading statements.** The statement reader only knows the patterns written into it. It handles many ways of describing days, times, travel and clearance, but not all. That is why it only fills in the form for a person to check, and never runs the match on its own.
- **What the tests show.** The tests check that the logic does what it is meant to do. They cannot show that the results are what real volunteers or coordinators would choose.
