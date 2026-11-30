# Volunteer matcher

Prototype for the TeamKinetic / NTU KTP exercise. It takes a volunteer's details and the 7 fictional opportunity records from the candidate pack and returns up to 3 recommendations, each with a reason. Roles that might suit but need something confirmed first are listed separately. Every other role is shown with the reason it was left out.

Python 3.8+, standard library only. No installs, accounts or API keys. On Windows use `py` instead of `python` if needed.

`sample_output.txt` has the full terminal output if you just want to see the results.

## Running it

Web page:

```
python app.py
```

This opens http://localhost:8000. Load Case A or Case B, or start with an empty form. You can paste what the volunteer said and press **Fill the form from this text**, fill in the fields yourself, or do both. Nothing is matched until you press **Find matches**, so you can check what was read first. Tick *also compare with simple search* to see the comparison.

To get Case B from Case A, load Case A, replace the text with *"I can no longer volunteer online."*, fill the form from it and press Find matches. Only the online box changes.

Terminal:

```
python run.py                      # both cases, then what changed between them
python run.py --case A --compare   # compare with keyword search and a simple filter
python run.py --case A --checks    # show every check and where each fact came from
python run.py --profile my.json    # your own volunteer (copy cases/case_a.json)
python -m unittest discover tests  # 115 tests
```

## Results for the two cases

| | Recommended | Check first | Left out |
|---|---|---|---|
| Case A | 1. Digital access buddy (strong fit)<br>2. Digital skills facilitator (weaker: group session) | Form-filling volunteer (no distance on record)<br>Youth reading mentor (clearance not verified for this role) | Food parcel packer (no match)<br>Conversation partner (5 miles)<br>Community café host (daytime) |
| Case B | 1. Digital skills facilitator | Form-filling volunteer<br>Youth reading mentor | Digital access buddy (online only), and the three above |

`python run.py` ends with what changed between the cases:

```
In the input:
  - Can volunteer online: yes -> no

In the result:
  - Digital access buddy: recommended #1 -> excluded. Why: It's online only
    and the volunteer can't do online.
  - Digital skills facilitator: recommended #2 -> recommended #1. Nothing
    about this role changed. It moved because other roles did.
```

## How it works

1. Validate the input and report every problem at once.
2. Read interests and listings through the same concept map (`data/concepts.json`), so "one to one" and "individually" both count as one-to-one support. Words after "not" or "avoid" count as things to avoid.
3. Hard checks: availability, location and requirements. Each gives pass, fail or unknown. Missing facts are unknown, never guessed.
4. Score interests by importance. Tags only affect this score, never the hard checks.
5. Give each role a tier: strong fit, weaker but viable, unconfirmed, possible but not a match, or excluded.
6. Recommend up to 3 confirmed roles, best fit first. Unconfirmed ones go under "check first".

Every result lists its assumptions under three headings: the rules used for every volunteer, how the input was entered and how each interest was read.

## Files

```
app.py, run.py              web page and terminal
data/opportunities.json     the 7 records (when_where and requirement_text keep the original wording)
data/concepts.json          phrases for each concept (our reading, not part of the records)
data/restricted/            coordinator clearance verifications, kept apart from volunteer details
cases/                      Case A and Case B

matcher/                    all the matching logic, no I/O
  models.py                 data classes and loading
  validation.py             input checks
  concepts.py               reading listings and interests into concepts
  checks.py                 hard checks
  fit.py                    interest score
  matching.py               tiers, ranking and match()
  explain.py                explanation text for the volunteer and the coordinator
  changes.py                what changed between two results
  baselines.py              keyword search and simple filter for the comparison
  restricted.py             coordinator verifications

interface/                  terminal output, web page, statement reader
tests/
```

To add a role, add it to `data/opportunities.json`. To handle new wording, add phrases to `data/concepts.json`.

## Data

All data is the fictional data from the candidate pack. The web page only runs on your machine (127.0.0.1) and doesn't send anything anywhere.

A safeguarding clearance only counts once a coordinator has verified it for that role. Those records live in `data/restricted/verifications.json`, separate from what the volunteer says, and the web page can't change them. To try it, add `{"volunteer_id": "case_volunteer", "credential": "safeguarding_clearance", "role_id": "youth_reading_mentor"}` to that file and run `python run.py`.

## Limits

- The concept map only knows the phrases in `data/concepts.json`. Unreadable interests are reported, not ignored.
- Negative wording is handled simply, so some sentences will be misread. Every reading is shown so it can be corrected.
- The statement reader works on patterns, so it won't understand everything. It only fills in the form and never runs the match itself.
- The tests check the logic does what it should. They can't show the results are what real volunteers or coordinators would choose.
