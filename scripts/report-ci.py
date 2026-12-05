"""Generate the README's fixture table and an Excel report from CI test results."""

import argparse
import json
from pathlib import Path
from xml.etree import ElementTree

import xlsxwriter

LANGUAGE_NAMES = {
    "c": "C",
    "cpp": "C++",
    "gdscript": "Godot / GDScript",
    "javascript": "JavaScript",
    "python": "Python",
    "swift": "Swift",
}
CHECK = "test_supports_doc_matches_extractor["
START = "<!-- fixture-support:start -->"
END = "<!-- fixture-support:end -->"


def languages_from_junit(path):
    passed = set()
    for case in ElementTree.parse(path).iter("testcase"):
        name = case.attrib["name"]
        if name.startswith(CHECK) and all(case.find(tag) is None for tag in (
            "error", "failure", "skipped",
        )):
            passed.add(name.removeprefix(CHECK).removesuffix("]"))
    if passed != LANGUAGE_NAMES.keys():
        raise ValueError(f"Unexpected fixture results: {sorted(passed)}")
    return [(lang, LANGUAGE_NAMES[lang]) for lang in LANGUAGE_NAMES]


def support_table(languages):
    rows = ["| Language | Fixture checks |", "| --- | --- |"]
    rows.extend(f"| {label} | [Verified kinds](docs/languages/{lang}/SUPPORTS.md) |"
                for lang, label in languages)
    return "\n".join(rows)


def write_workbook(destination, languages, coverage, commit, run_url):
    with xlsxwriter.Workbook(destination, {"strings_to_formulas": False}) as book:
        book.set_properties({"title": "Reapermap test coverage"})
        sheet = book.add_worksheet("CI evidence")
        sheet.hide_gridlines(2)
        title = book.add_format({"bold": True, "font_size": 18, "font_color": "#17334D"})
        header = book.add_format({"bold": True, "bg_color": "#17334D", "font_color": "#FFFFFF"})
        percent = book.add_format({"num_format": "0.0%"})

        sheet.set_column("A:A", 24)
        sheet.set_column("B:C", 17)
        sheet.set_column("D:D", 15)
        sheet.set_column("E:E", 50)
        sheet.merge_range("A1:E1", "Reapermap test coverage", title)
        sheet.set_row(0, 29)
        sheet.write("A3", "Tested commit")
        sheet.merge_range("B3:E3", commit)
        sheet.write("A4", "Test run")
        sheet.write_url("B4", run_url, string="GitHub Actions")
        sheet.write_row("A6", ["Python engine", "Covered", "Measured", "Coverage"], header)
        totals = coverage["totals"]
        for row, label, suffix, count_key in (
            (6, "Statements", "lines", "num_statements"),
            (7, "Branches", "branches", "num_branches"),
        ):
            covered = totals[f"covered_{suffix}"]
            total = totals[count_key]
            sheet.write_row(row, 0, [label, covered, total])
            sheet.write_formula(row, 3, f"=B{row + 1}/C{row + 1}", percent, covered / total)

        sheet.merge_range(
            "A10:E10", "Each fixture verifies the documented symbol and reference kinds it produces.")
        sheet.merge_range(
            "A11:E11", "Several documented features can share a kind. Percentages cover Python code.")
        sheet.write_row("A13", ["Language", "Fixture result", "Support notes"], header)
        for row, (lang, label) in enumerate(languages, start=13):
            sheet.write_row(row, 0, [label, "Passed"])
            sheet.write_url(row, 2,
                            f"https://github.com/eSpecialized/reapermap/blob/{commit}/"
                            f"docs/languages/{lang}/SUPPORTS.md", string="Verified kinds")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--junit", type=Path, required=True)
    parser.add_argument("--coverage", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--workbook", type=Path, required=True)
    parser.add_argument("--write-readme", action="store_true")
    args = parser.parse_args()

    languages = languages_from_junit(args.junit)
    readme = Path(__file__).resolve().parents[1] / "README.md"
    original = readme.read_text(encoding="utf-8")
    before, current = original.split(START, 1)
    _, after = current.split(END, 1)
    updated = f"{before}{START}\n{support_table(languages)}\n{END}{after}"
    if args.write_readme:
        readme.write_text(updated, encoding="utf-8")
    elif updated != original:
        raise SystemExit("README fixture table is stale. Rerun this script with --write-readme.")

    coverage = json.loads(args.coverage.read_text(encoding="utf-8"))
    if not coverage["meta"]["branch_coverage"]:
        raise SystemExit("Collect statement and branch coverage with coverage run --branch.")
    args.workbook.parent.mkdir(parents=True, exist_ok=True)
    write_workbook(args.workbook, languages, coverage, args.commit, args.run_url)


if __name__ == "__main__":
    main()
