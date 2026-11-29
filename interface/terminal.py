"""Plain text output for the terminal."""

from __future__ import annotations

import textwrap

from matcher.baselines import MATCHER_HOW
from matcher.changes import input_changes, role_changes
from matcher.explain import gaps, note_for_coordinator, reasons_for_volunteer, tier_label, why_left_out

WIDTH = 78
LABEL_WIDTH = 21  # so the text after "For the volunteer:" and similar labels lines up


def format_result(result, show_checks: bool = False) -> str:
    lines = []
    lines += _header(result)
    lines += _recommended_section(result, show_checks)
    lines += _to_check_section(result, show_checks)
    lines += _others_section(result, show_checks)
    lines += _assumptions_section(result)
    return "\n".join(lines)


def format_comparison(result, comparisons) -> str:
    headings = ["This matcher"] + [comparison.name for comparison in comparisons]
    columns = [[c.opportunity.title for c in result.shortlist]]
    for comparison in comparisons:
        columns.append([pick.opportunity.title for pick in comparison.picks])

    lines = ["-" * WIDTH, f"COMPARISON: {result.volunteer.name}", ""]
    lines += wrap("The same volunteer, run through three ways of choosing roles:")
    lines += wrap(f"This matcher: {MATCHER_HOW}", first="  - ", rest="    ")
    for comparison in comparisons:
        lines += wrap(f"{comparison.name}: {comparison.how}", first="  - ", rest="    ")
    lines.append("")
    lines += _table(headings, columns)
    if result.to_check:
        names = ", ".join(c.opportunity.title for c in result.to_check)
        lines += [""] + wrap(f"This matcher also lists to check first: {names}.", first="  ", rest="  ")

    for comparison in comparisons:
        lines += ["", f"{comparison.name}:"]
        for pick in comparison.picks:
            lines += wrap(f"{pick.opportunity.title}: {pick.reason}", first="  picked  ", rest="          ")
        for note in comparison.notes:
            lines += wrap(note, first="  note    ", rest="          ")

    lines.append("")
    return "\n".join(lines)


def format_changes(before, after) -> str:
    first, second = before.volunteer.name.split(":")[0], after.volunteer.name.split(":")[0]
    lines = ["=" * WIDTH, f"WHAT CHANGED FROM {first.upper()} TO {second.upper()}", ""]

    lines.append("In the input:")
    for change in input_changes(before, after) or ["nothing"]:
        lines += wrap(change, first="  - ", rest="    ")

    moved, unchanged = role_changes(before, after)
    lines += ["", "In the result:"]
    for line in moved or ["no role moved"]:
        lines += wrap(line, first="  - ", rest="    ")
    if unchanged:
        lines += [""] + wrap("Unchanged: " + "; ".join(unchanged) + ".", first="  ", rest="  ")

    lines.append("")
    return "\n".join(lines)


def _header(result) -> list[str]:
    volunteer = result.volunteer
    lines = ["=" * WIDTH, volunteer.name]
    if volunteer.statement:
        lines += wrap(f'"{volunteer.statement}"')
    lines.append("-" * WIDTH)
    for line in result.summary:
        lines += wrap(line)
    return lines


def _recommended_section(result, show_checks: bool) -> list[str]:
    lines = ["", "RECOMMENDED"]
    if not result.shortlist:
        lines.append("  (none)")
    for number, candidate in enumerate(result.shortlist, start=1):
        lines += _candidate_block(f"{number}.", candidate, show_checks)
    return lines


def _to_check_section(result, show_checks: bool) -> list[str]:
    if not result.to_check:
        return []
    lines = ["CHECK FIRST: could suit, but something needs confirming before a referral"]
    for candidate in result.to_check:
        lines += _candidate_block("-", candidate, show_checks)
    return lines


def _candidate_block(marker: str, candidate, show_checks: bool) -> list[str]:
    lines = [f"{marker} {candidate.opportunity.title}  [{tier_label(candidate)}]"]
    lines += labelled("For the volunteer:", reasons_for_volunteer(candidate))
    for gap in gaps(candidate):
        lines += labelled("Not a full match:", gap)
    for check in candidate.open_questions:
        lines += labelled("Still unknown:", check.detail)
    lines += labelled("For the coordinator:", note_for_coordinator(candidate))
    if show_checks:
        lines += _check_lines(candidate)
    lines.append("")
    return lines


def _others_section(result, show_checks: bool) -> list[str]:
    lines = ["OTHER ROLES"]
    for candidate in result.others:
        lines.append(f"  {candidate.opportunity.title}  [{tier_label(candidate)}]")
        lines += wrap(why_left_out(candidate), first="      ", rest="      ")
        if show_checks:
            lines += _check_lines(candidate)
    return lines


def _assumptions_section(result) -> list[str]:
    groups = [
        ("Rules the matcher always follows", result.rules),
        ("How the input was entered", result.input_notes),
        ("How the interests were read", result.interest_notes),
    ]
    lines = ["", "ASSUMPTIONS"]
    for heading, notes in groups:
        if notes:
            lines.append(f"  {heading}:")
            for note in notes:
                lines += wrap(note, first="  - ", rest="    ")
    lines.append("")
    return lines


def _check_lines(candidate) -> list[str]:
    lines = [f"      fit score {candidate.fit.score:g} (share of the volunteer's interest weight matched)",
             "      checks:"]
    for check in candidate.checks:
        text = f"{check.name}: {check.detail} (from {check.source})"
        lines += wrap(text, first=f"        [{check.status:^7}] ", rest=" " * 18)
    return lines


def _table(headings: list[str], columns: list[list[str]], width: int = 28) -> list[str]:
    def cell(text: str) -> str:
        return text[: width - 1].ljust(width)

    rows = max(len(column) for column in columns)
    lines = [("     " + "".join(cell(h) for h in headings)).rstrip()]
    for i in range(rows):
        cells = [cell(column[i] if i < len(column) else "-") for column in columns]
        lines.append((f"  {i + 1}  " + "".join(cells)).rstrip())
    return lines


def labelled(label: str, text: str) -> list[str]:
    return wrap(text, first="   " + label.ljust(LABEL_WIDTH), rest="      ")


def wrap(text: str, first: str = "", rest: str = "") -> list[str]:
    return textwrap.wrap(text, WIDTH, initial_indent=first, subsequent_indent=rest) or [first.rstrip()]
