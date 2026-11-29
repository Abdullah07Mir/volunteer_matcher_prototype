"""Building the HTML for the web page.

The page layout and styles are in templates/page.html and the form is in
templates/form.html. This file fills them in with the form values and the
match result. Every piece of text from the user or the data is escaped.
"""

from __future__ import annotations

from html import escape
from pathlib import Path
from string import Template

from matcher import Tier
from matcher.checks import miles
from matcher.explain import gaps, note_for_coordinator, reasons_for_volunteer, tier_label, why_left_out
from matcher.models import DAY_NAMES, IMPORTANCE

from .statement_reader import FIELD_NAMES, StatementReading, describe
from .web_form import CLEARANCE, CLEARANCE_CHOICES, INTEREST_BOXES, VolunteerForm

TEMPLATES = Path(__file__).resolve().parent / "templates"
PAGE = Template((TEMPLATES / "page.html").read_text(encoding="utf-8"))
FORM = Template((TEMPLATES / "form.html").read_text(encoding="utf-8"))

TIMES = ["daytime", "evening"]

# CSS class for each tier, used to colour the cards and badges.
TIER_STYLE = {
    Tier.STRONG: "strong",
    Tier.WEAKER: "weaker",
    Tier.UNCONFIRMED: "unconfirmed",
    Tier.NO_MATCH: "no-match",
    Tier.EXCLUDED: "excluded",
}


def render_page(form: VolunteerForm, opportunities, concept_map,
                result=None, comparisons=None, problems=None, reading=None) -> str:
    return PAGE.substitute(
        form=render_form(form, opportunities, reading),
        problems=render_problems(problems) if problems else "",
        results=render_results(result, comparisons) if result else "",
        records=render_records(opportunities, concept_map),
    )


def render_problems(problems: list[str]) -> str:
    items = "".join(f"<li>{escape(problem)}</li>" for problem in problems)
    return f'<div class="problems"><strong>Please fix the following, then press Find matches again:</strong><ul>{items}</ul></div>'



# ---- the form --------------------------------------------------------------

def render_form(form: VolunteerForm, opportunities, reading=None) -> str:
    # Only roles that actually need a clearance can have one verified for them.
    needs_clearance = [o for o in opportunities if CLEARANCE in o.requirements]
    verified_for = "".join(
        checkbox("verified_for", o.id, o.id in form.clearance_verified_for, label=o.title)
        for o in needs_clearance
    )

    return FORM.substitute(
        volunteer_id=escape(form.volunteer_id),
        statement=escape(form.statement),
        reading=render_reading(reading) if reading else "",
        notes=_notes(form.notes),
        hidden_notes="".join(f'<input type="hidden" name="note" value="{escape(note.encode())}">' for note in form.notes),
        days="".join(checkbox("days", day, day in form.days) for day in DAY_NAMES),
        times="".join(checkbox("times", time, time in form.times) for time in TIMES),
        online=checkbox("online", "yes", form.online, label="online"),
        in_person=checkbox("in_person", "yes", form.in_person, label="in person"),
        max_miles=escape(form.max_miles),
        clearance_held=dropdown("clearance_held", CLEARANCE_CHOICES, form.clearance_held),
        verified_for=verified_for or "<small>no role needs one</small>",
        interests=_interest_boxes(form.interests),
        compare=checkbox("compare", "yes", form.compare, label="compare with simple search"),
    )


def _interest_boxes(interests: list[tuple[str, str]]) -> str:
    # Show the volunteer's interests, then empty boxes up to INTEREST_BOXES.
    filled = list(interests)
    while len(filled) < INTEREST_BOXES:
        filled.append(("", "medium"))

    importance_choices = {name: name for name in IMPORTANCE}
    boxes = []
    for i, (text, importance) in enumerate(filled[:INTEREST_BOXES]):
        boxes.append(
            '<div class="interest">'
            f'<input type="text" name="interest_{i}" value="{escape(text)}" '
            'placeholder="e.g. help older people with their computers, not in a group">'
            f'{dropdown(f"importance_{i}", importance_choices, importance)}'
            "</div>"
        )
    return "\n".join(boxes)


def _notes(notes) -> str:
    if not notes:
        return ""
    items = "".join(f"<li>{escape(note.text)}</li>" for note in notes)
    return f"<details><summary>How the input was entered</summary><ul>{items}</ul></details>"


def render_reading(reading: StatementReading) -> str:
    """Show what was read from the text, and the words each value came from."""
    rows = []
    for name, label in FIELD_NAMES.items():
        found = getattr(reading, name)
        if name != "interests" and found:
            rows.append(f"<tr><td>{escape(label.capitalize())}</td><td>{escape(describe(name, found.value))}</td>"
                        f"<td>&ldquo;{escape(found.words)}&rdquo;</td></tr>")
    for interest in reading.interests:
        text, importance = interest.value
        rows.append(f"<tr><td>Interest</td><td>{escape(text)} ({escape(importance)} importance)</td>"
                    f"<td>&ldquo;{escape(interest.words)}&rdquo;</td></tr>")

    parts = ['<div class="reading">', "<strong>Read from the text. Please check the fields below, then press Find matches.</strong>"]
    if rows:
        parts.append("<table><tr><th>Field</th><th>Filled in as</th><th>From the words</th></tr>" + "".join(rows) + "</table>")
    else:
        parts.append("<p>Nothing in the text could be read into the form.</p>")

    missing = reading.not_found()
    if missing:
        parts.append(f"<p>Not mentioned in the text, so left as they were: {escape(', '.join(missing))}.</p>")
    for remark in reading.remarks:
        parts.append(f"<p>{escape(remark)}</p>")

    parts.append("</div>")
    return "\n".join(parts)


def checkbox(name: str, value: str, ticked: bool, label: str = "") -> str:
    tick = " checked" if ticked else ""
    return (
        f'<label class="pill"><input type="checkbox" name="{name}" value="{escape(value)}"{tick}>'
        f"{escape(label or value)}</label>"
    )


def dropdown(name: str, choices: dict, chosen: str) -> str:
    options = []
    for value, label in choices.items():
        selected = " selected" if value == chosen else ""
        options.append(f'<option value="{escape(value)}"{selected}>{escape(label)}</option>')
    return f'<select name="{name}">' + "".join(options) + "</select>"


# ---- the results -----------------------------------------------------------

def render_results(result, comparisons=None) -> str:
    parts = ['<section class="results">', "<h2>Recommended</h2>"]
    parts += [f'<p class="summary">{escape(line)}</p>' for line in result.summary]

    if result.shortlist:
        parts.append('<ol class="cards">')
        parts += [_card(candidate) for candidate in result.shortlist]
        parts.append("</ol>")
    else:
        parts.append("<p><em>No role can be recommended on confirmed information.</em></p>")

    if result.to_check:
        parts.append("<h2>Check first</h2>")
        parts.append("<p>These could suit, but something needs confirming before a referral.</p>")
        parts.append('<ul class="cards check-first">')
        parts += [_card(candidate) for candidate in result.to_check]
        parts.append("</ul>")

    parts.append(_others_table(result.others))
    parts.append(_assumptions(result))
    if comparisons:
        parts.append(_comparison_table(result, comparisons))

    parts.append("</section>")
    return "\n".join(parts)


def _card(candidate) -> str:
    rows = [("For the volunteer", reasons_for_volunteer(candidate))]
    rows += [("Not a full match", gap) for gap in gaps(candidate)]
    rows += [("Still unknown", check.detail) for check in candidate.open_questions]
    rows.append(("For the coordinator", note_for_coordinator(candidate)))
    details = "".join(f"<dt>{escape(label)}</dt><dd>{escape(text)}</dd>" for label, text in rows)

    opportunity = candidate.opportunity
    style = TIER_STYLE[candidate.tier]
    return (
        f'<li class="card {style}">'
        f'<h3>{escape(opportunity.title)} <span class="badge {style}">{escape(tier_label(candidate))}</span></h3>'
        f'<p class="listing">{escape(opportunity.description)} &middot; {escape(opportunity.when_where)}</p>'
        f"<dl>{details}</dl>"
        f"{_checks_table(candidate)}"
        "</li>"
    )


def _checks_table(candidate) -> str:
    rows = []
    for check in candidate.checks:
        rows.append(
            f"<tr><td>{escape(check.name)}</td>"
            f'<td class="{check.status}">{escape(check.status)}</td>'
            f"<td>{escape(check.detail)}</td><td>{escape(check.source)}</td></tr>"
        )
    return (
        "<details><summary>Every check</summary>"
        f"<p>Fit score {candidate.fit.score:g}: the share of the volunteer's interest weight this role matches.</p>"
        "<table>"
        "<tr><th>Check</th><th>Result</th><th>Detail</th><th>Fact from</th></tr>"
        + "".join(rows)
        + "</table></details>"
    )


def _others_table(others) -> str:
    rows = []
    for candidate in others:
        style = TIER_STYLE[candidate.tier]
        rows.append(
            f"<tr><td>{escape(candidate.opportunity.title)}</td>"
            f'<td><span class="badge {style}">{escape(tier_label(candidate))}</span></td>'
            f"<td>{escape(why_left_out(candidate))}</td></tr>"
        )
    return (
        "<h2>Other roles</h2><table>"
        "<tr><th>Role</th><th>Result</th><th>Why</th></tr>"
        + "".join(rows)
        + "</table>"
    )


def _assumptions(result) -> str:
    groups = [
        ("Rules the matcher always follows", result.rules),
        ("How the input was entered", result.input_notes),
        ("How the interests were read", result.interest_notes),
    ]
    parts = ["<h2>Assumptions</h2>"]
    for heading, notes in groups:
        if notes:
            items = "".join(f"<li>{escape(note)}</li>" for note in notes)
            parts.append(f"<h4>{escape(heading)}</h4><ul>{items}</ul>")
    return "".join(parts)


def _comparison_table(result, comparisons) -> str:
    headings = ["This matcher"] + [comparison.name for comparison in comparisons]
    columns = [[c.opportunity.title for c in result.shortlist]]
    for comparison in comparisons:
        columns.append([pick.opportunity.title for pick in comparison.picks])

    header = "".join(f"<th>{escape(h)}</th>" for h in headings)
    rows = []
    for i in range(max(len(column) for column in columns)):
        cells = "".join(f"<td>{escape(column[i]) if i < len(column) else '-'}</td>" for column in columns)
        rows.append(f"<tr><td>{i + 1}</td>{cells}</tr>")

    notes = []
    for comparison in comparisons:
        items = "".join(f"<li>{escape(note)}</li>" for note in comparison.notes)
        notes.append(f"<h4>{escape(comparison.name)}</h4><ul>{items}</ul>")

    also = ""
    if result.to_check:
        names = ", ".join(c.opportunity.title for c in result.to_check)
        also = f"<p>This matcher also lists to check first: {escape(names)}.</p>"

    return (
        "<h2>Compared with simple search</h2>"
        f"<table><tr><th>#</th>{header}</tr>{''.join(rows)}</table>"
        + also
        + "".join(notes)
    )


# ---- the records -----------------------------------------------------------

def render_records(opportunities, concept_map) -> str:
    rows = []
    for opportunity in opportunities:
        concepts = concept_map.find_concepts(opportunity.full_text)
        tags = ", ".join(f"{concept_map.label(c)} ('{phrase}')" for c, phrase in concepts.items())
        when = f"{DAY_NAMES.get(opportunity.day, opportunity.day)} {opportunity.time}, {_where(opportunity)}"
        rows.append(
            f"<tr><td>{escape(opportunity.title)}</td><td>{escape(opportunity.description)}</td>"
            f"<td>{escape(when)}</td><td>{escape(opportunity.requirement_text)}</td>"
            f'<td class="derived">{escape(tags)}</td></tr>'
        )

    return (
        '<details class="records"><summary>Opportunity records and the tags read from them</summary>'
        "<p>The first four columns are what each record says. The last column is our reading of "
        "the text, from data/concepts.json, and is not part of the record.</p>"
        "<table><tr><th>Role</th><th>What it involves</th><th>When and where</th>"
        "<th>Requirement</th><th>Tags we read</th></tr>"
        + "".join(rows)
        + "</table></details>"
    )


def _where(opportunity) -> str:
    if opportunity.mode == "online":
        return "online"
    if opportunity.distance_miles is None:
        return "in person, distance not recorded"
    return "in person, " + miles(opportunity.distance_miles)
