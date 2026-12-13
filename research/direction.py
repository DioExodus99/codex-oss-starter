"""Compare both placements with and without a matching delimiter."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from multiprocessing import Pool
from pathlib import Path

from spec_audit import check_links, examples
from spec_pairs import SEPARATORS, extract, reference

TARGET = "waypoint-630.md"
LINK = f"[guide]({TARGET})"
# Each control is a balanced snippet. Its partner changes just one boundary.
FORMS = {
    "backtick": ("`" + LINK + "`", "`" + LINK),
    "double_tick": ("`` " + LINK + " ``", "`` " + LINK + " "),
    "fence": ("~~~\n" + LINK + "\n~~~", "~~~\n" + LINK),
    "comment": ("<!-- " + LINK + " -->", "<!-- " + LINK),
    "closing_tick": ("`" + LINK + "`", LINK + "`"),
    "opening_link": (LINK, LINK[:-1]),
    "label": ("[guide][foo]\n\n[foo]: " + TARGET, "[guide][foo]\n[foo]: " + TARGET),
    "reference": ("[foo]: " + TARGET + "\n\n[foo]", "[foo]: " + TARGET + "\n[foo]"),
}
INDENTS = ("", "  ", "    ")
DOCS = {}
PROBES = {}


def prepare(source, distinct=False):
    DOCS.update((number, doc.removesuffix("\n")) for number, doc, _ in examples(source))
    for (form, pair), indent, index in product(FORMS.items(), INDENTS, (0, 1)):
        template = pair[index].replace("[foo]", "[x93]") if distinct else pair[index]
        text = "\n".join(indent + line if line else line for line in template.split("\n"))
        PROBES[form, indent, index] = text, bool(reference(text)[TARGET]), bool(extract(text)[TARGET])


def run(number):
    totals = {}
    sample = {}
    for (form, indent, index), (text, alone, predicts) in PROBES.items():
        label = form + ("/edit" if index else "/control")
        row = totals.setdefault(label, Counter())
        for seam, sep in SEPARATORS.items():
            row["pairs"] += 1
            if alone != predicts:
                row["unreliable_alone"] += 1
            statuses = []
            states = []
            for side, a, b in (("before", text, DOCS[number]), ("after", DOCS[number], text)):
                joined = a + sep + b
                expected = bool(reference(joined)[TARGET])
                observed = bool(extract(joined)[TARGET])
                row[side + "_changed"] += expected != alone
                row[side + "_error"] += expected != observed
                states.append(expected)
                statuses.append(expected != observed)
                if expected != observed:
                    row[side + ("_miss" if expected else "_extra")] += 1
                    sample.setdefault(label + "/" + side, [number, len(indent), seam, expected, observed])
            row["reference_asymmetric"] += states[0] != states[1]
            row["both_wrong"] += all(statuses)
    return totals, sample


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--distinct", action="store_true",
                        help="replace foo in probe labels with an unused name")
    args = parser.parse_args()
    raw = args.source.read_bytes()
    if sha256(raw).hexdigest() != "257c41ad946f7a1414a499aca402a1aa8fdac3678532266611348c1cf54f4b80":
        parser.error("expected spec.txt from CommonMark 0.31.2")
    totals = {}
    sample = {}
    with Pool(args.jobs, prepare, (raw.decode(), args.distinct)) as pool:
        for rows, cases in pool.imap(run, range(1, 653)):
            for key, row in rows.items():
                totals.setdefault(key, Counter()).update(row)
            for key, case in cases.items():
                sample.setdefault(key, case)
    assert sum(row["pairs"] for row in totals.values()) == 652 * 8 * 2 * 3 * 4
    report = dict(label="x93" if args.distinct else "foo", checker=sha256(Path(check_links.__file__).read_bytes()).hexdigest(),
                  scores=totals, first_errors=sample)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
