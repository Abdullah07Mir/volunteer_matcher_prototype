"""Run the matcher as a small web page on your own computer.

    python app.py

This opens http://localhost:8000 in your browser. Describe the volunteer in
your own words and press "Fill in the form from this text", or fill in the
fields directly, or both. Then press "Find matches". Only the Python standard
library is used, the page only runs on your own computer, and nothing is sent
anywhere.
"""

import argparse
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from interface.statement_reader import read_statement
from interface.web_form import VolunteerForm
from interface.web_page import render_page
from matcher import ConceptMap, InputError, load_opportunities, load_verifications, match
from matcher.baselines import compare_with_simple_search

HERE = Path(__file__).resolve().parent
CASES = {"A": HERE / "cases" / "case_a.json", "B": HERE / "cases" / "case_b.json"}


class MatcherPage(BaseHTTPRequestHandler):
    # Loaded once in main() and shared by every request.
    opportunities = []
    concept_map = None
    verifications = []  # coordinator-only records, loaded from their own file, never shown on the page

    def do_GET(self):
        url = urlparse(self.path)
        if url.path != "/":
            self.send_error(404)
            return

        case = parse_qs(url.query).get("case", ["A"])[0].upper()
        if case in CASES:
            form = VolunteerForm.from_case_file(CASES[case])
            self.send_html(self.page_with_results(form))
        else:
            self.send_html(self.page_without_results(VolunteerForm()))

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        fields = parse_qs(body, keep_blank_values=True)

        form = VolunteerForm.from_posted_fields(fields)
        action = fields.get("action", ["match"])[0]

        if action == "read":
            self.send_html(self.page_after_reading(form))
        else:
            self.send_html(self.page_with_results(form))

    def page_after_reading(self, form: VolunteerForm) -> str:
        """Fill the form from the volunteer's own words. Matching waits until the person has checked it."""
        if not form.statement:
            problem = "Write something in the box first, then press Fill in the form from this text."
            return self.page_with_problems(form, [problem])

        reading = read_statement(form.statement, self.concept_map)
        form.fill_from(reading)
        return render_page(form, self.opportunities, self.concept_map, reading=reading)

    def page_with_results(self, form: VolunteerForm) -> str:
        # Collect problems from reading the form and from the matcher's own
        # validation, so everything that needs fixing is shown at once.
        volunteer, problems = form.to_volunteer()
        try:
            result = match(volunteer, self.opportunities, self.concept_map,
                           verifications=self.verifications)
        except InputError as error:
            problems += error.problems

        if problems:
            return self.page_with_problems(form, problems)

        comparisons = None
        if form.compare:
            comparisons = compare_with_simple_search(result, self.opportunities)

        return render_page(form, self.opportunities, self.concept_map, result=result, comparisons=comparisons)

    def page_with_problems(self, form: VolunteerForm, problems: list) -> str:
        return render_page(form, self.opportunities, self.concept_map, problems=problems)

    def page_without_results(self, form: VolunteerForm) -> str:
        return render_page(form, self.opportunities, self.concept_map)

    def send_html(self, page: str):
        data = page.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass  # keep the terminal quiet


def main():
    parser = argparse.ArgumentParser(description="Run the matcher as a local web page.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    args = parser.parse_args()

    try:
        MatcherPage.opportunities = load_opportunities(HERE / "data" / "opportunities.json")
        MatcherPage.concept_map = ConceptMap.from_file(HERE / "data" / "concepts.json")
        MatcherPage.verifications = load_verifications(HERE / "data" / "restricted" / "verifications.json")
    except InputError as error:
        print("A data file could not be used:")
        for problem in error.problems:
            print(f"  - {problem}")
        sys.exit(1)

    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), MatcherPage)
    except OSError:
        print(f"Port {args.port} is already in use. Try another one, for example: python app.py --port 8001")
        sys.exit(1)
    url = f"http://localhost:{args.port}/"
    print(f"Volunteer matcher running at {url}  (press Ctrl+C to stop)")

    if not args.no_browser:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
