"""Terminal version.

    python run.py                     both cases, then what changed between them
    python run.py --case B            one case
    python run.py --case A --compare  compare with two simple searches
    python run.py --case A --checks   show every check and where each fact came from
    python run.py --profile my.json   your own volunteer file (copy cases/case_a.json)

For the web page: python app.py
"""

import argparse
import sys
from pathlib import Path

from interface.terminal import format_changes, format_comparison, format_result
from matcher import ConceptMap, InputError, load_opportunities, load_verifications, load_volunteer, match
from matcher.baselines import compare_with_simple_search

HERE = Path(__file__).resolve().parent
CASES = {"A": HERE / "cases" / "case_a.json", "B": HERE / "cases" / "case_b.json"}


def main():
    args = read_arguments()

    try:
        opportunities = load_opportunities(HERE / "data" / "opportunities.json")
        concept_map = ConceptMap.from_file(HERE / "data" / "concepts.json")
        # restricted coordinator records, kept separate from the volunteer files
        verifications = load_verifications(HERE / "data" / "restricted" / "verifications.json")

        results = []
        for path in files_to_run(args):
            result = match(load_volunteer(path), opportunities, concept_map, verifications=verifications)
            results.append(result)
            print(format_result(result, show_checks=args.checks))

            if args.compare:
                print(format_comparison(result, compare_with_simple_search(result, opportunities)))

        # both cases went through the same match(), show what changed between them
        if len(results) == 2:
            print(format_changes(results[0], results[1]))

    except InputError as error:
        print("The input could not be used:")
        for problem in error.problems:
            print(f"  - {problem}")
        sys.exit(1)


def read_arguments():
    parser = argparse.ArgumentParser(description="Recommend volunteering roles for a volunteer.")
    who = parser.add_mutually_exclusive_group()
    who.add_argument("--case", type=str.upper, choices=sorted(CASES), help="run one of the two cases")
    who.add_argument("--profile", type=Path, help="path to your own volunteer JSON file")
    parser.add_argument("--compare", action="store_true", help="also run keyword search and a simple filter")
    parser.add_argument("--checks", action="store_true", help="show every hard check for each role")
    return parser.parse_args()


def files_to_run(args) -> list:
    if args.profile:
        return [args.profile]
    if args.case:
        return [CASES[args.case]]
    return list(CASES.values())


if __name__ == "__main__":
    main()
