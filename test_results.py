"""Check historical measurements and experiment designs without running the grids."""
from collections import Counter
import json
from hashlib import sha256
from math import factorial
from pathlib import Path
import unittest


DATA = Path(__file__).resolve().with_name("research")
SEAMS = {"adjacent", "space", "newline", "blank"}


def read(name):
    return json.loads((DATA / (name + ".json")).read_text(encoding="utf-8"))


class EvidenceTests(unittest.TestCase):
    def test_marker_controls(self):
        data = read("marker-results")
        size = data["size"]
        self.assertEqual(size, 8)
        self.assertEqual(data["orders"], factorial(size))
        total = size * factorial(size)
        moved = total - size * factorial(size - 1)
        expected = {"travels", "renamed", "left-behind", "rewritten", "identical", "removed"}
        self.assertEqual(set(data["scores"]), expected)
        for case, row in data["scores"].items():
            with self.subTest(case=case):
                self.assertEqual(row, dict(
                    observations=total, extra=0,
                    displaced=moved if case in {"left-behind", "rewritten", "identical"} else 0,
                    correct=moved if case == "left-behind" else 0,
                    missed=moved if case in {"rewritten", "identical"} else 0,
                    unverified=total if case == "removed" else 0))

    def test_git_paths(self):
        data = read("git-paths")
        for path, digest in data["sha256"].items():
            self.assertEqual(sha256((DATA / path).read_bytes()).hexdigest(), digest)
        for fmt in ("sha1", "sha256"):
            row = data["rename"][fmt]
            self.assertEqual(row["object_format"], fmt)
            self.assertEqual(len(row["cases"]), 8)
            self.assertEqual(row["cleared"] + row["remaining"], 8 * 8 * row["width"]**2)
            self.assertEqual(row["cleared"], 1728)
            for case, counts in row["cases"].items():
                expected = {"exact": 1152, "invalid-anchor": 288, "ambiguous-anchor": 288}
                self.assertEqual(counts, dict(missing=1152, suggested=expected.get(case, 0)))
        before, after = [data["inventory"][stage]["comparisons"] for stage in ("old", "new")]
        self.assertEqual(len(before), 3)
        for i, (old, new) in enumerate(zip(before, after, strict=True)):
            self.assertEqual(sum(old.pop("files")), [200007, 200006, 200006][i])
            self.assertEqual(new.pop("files"), [2, 2])
            self.assertEqual(old, new)

    def test_workflow_policy_counts(self):
        data = read("workflow-results")
        self.assertEqual(data["width"], 4)
        scores = data["scores"]
        reviews = 4**4 * 2**4
        self.assertEqual(scores["staged"], reviews)
        self.assertEqual(scores["actions"], 3 * reviews)
        # Three marker states resolve. Only the first path state retains the
        # original file. Three guide states resolve and two include the icon.
        no_new = 3 * 1 * 3 * 2 * 16
        self.assertEqual(scores["new_failures"], reviews - no_new)
        self.assertEqual(scores["never_failures"], 0)
        self.assertEqual(scores["all_failures"] - scores["new_failures"], 168)
        # Each hint applies to one of four states with its flag on. Saved
        # bookmarks add a second source in half of those reviews.
        self.assertEqual(scores["rename_hints"], reviews // 8 + reviews // 16)
        self.assertEqual(scores["conflicts"], scores["rename_hints"])
        self.assertEqual(scores["possible_moves"], scores["conflicts"] + reviews // 4 + reviews // 8)
        self.assertEqual(scores["problems"], 9216)
        self.assertEqual(scores["cleared"], reviews // 2)

    def test_staged_reports_match_under_both_object_formats(self):
        records = [read("staged-" + fmt) for fmt in ("sha1", "sha256")]
        self.assertEqual([r["object_format"] for r in records], ["sha1", "sha256"])
        self.assertEqual(records[0]["sha256"], records[1]["sha256"])
        self.assertEqual(records[0]["sha256"]["staged_parity.py"],
                         sha256((DATA / "staged_parity.py").read_bytes()).hexdigest())
        for record in records:
            self.assertEqual(record["width"], 7)
            self.assertEqual(record["scores"], dict(comparisons=4**7, introduced=35840,
                                                    cleared=30720, possible_retargets=6144))

    def test_staged_controls_after_bookmark_changes(self):
        first, second = (read("staged-six-" + fmt) for fmt in ("sha1", "sha256"))
        self.assertEqual(first.pop("object_format"), "sha1")
        self.assertEqual(second.pop("object_format"), "sha256")
        self.assertEqual(first, second)
        self.assertEqual(first["width"], 6)
        self.assertEqual(first["scores"], dict(comparisons=4**6, introduced=7168,
                                               cleared=6912, possible_retargets=1536))
        self.assertEqual(first["sha256"]["staged_parity.py"],
                         sha256((DATA / "staged_parity.py").read_bytes()).hexdigest())
        for name in ("review_docs.py", "check_links.py", "compare_sections.py"):
            self.assertEqual(first["sha256"][name], read("bookmark-results")["sha256"][name])

    def test_saved_bookmarks_include_invisible_changes(self):
        data = read("bookmark-results")
        self.assertEqual(data["sha256"]["bookmark_test.py"],
                         sha256((DATA / "bookmark_test.py").read_bytes()).hexdigest())
        self.assertEqual(data["size"], 6)
        orders = factorial(data["size"])
        self.assertEqual(set(data["scores"]), {"exact", "marker", "identical", "rewrite", "permanent"})
        for case, row in data["scores"].items():
            stale = 0 if case == "permanent" else 5 * orders
            matched = stale if case in ("exact", "marker") else 0
            self.assertEqual(row, dict(orders=orders, saved=6 * orders, stale=stale,
                                       matched=matched, missed=stale - matched, extra=0))

    def test_unchanged_page_index_counts(self):
        reference = {}
        for variant in ("before", "after"):
            report = read("index-" + variant)
            self.assertEqual(report["pages"], 10000)
            expected = {(n, flag) for n in (0, 1, 10000) for flag in (False, True)}
            for row in report["results"]:
                key = row["changed"], row["follow_edits"]
                expected.remove(key)
                self.assertEqual(row["warnings"], row["changed"])
                self.assertRegex(row["report_sha256"], r"^[a-f0-9]{64}$")
                if variant == "before":
                    self.assertEqual(row["builds"], 20000)
                    reference[key] = row["report_sha256"]
                else:
                    self.assertEqual(row["builds"], 2 * row["changed"])
                    self.assertEqual(row["report_sha256"], reference[key])
            self.assertFalse(expected)

    def test_picture_replay_preserves_the_historical_difference(self):
        report = json.loads((DATA / "picture-replay.json").read_text())
        self.assertEqual(report["manifest"], sha256((DATA / "readmes.json").read_bytes()).hexdigest())
        self.assertEqual(report["checker"], json.loads((DATA / "picture-after.json").read_text())["checker_sha256"])
        for engine in ("markdown_it", "pandoc"):
            totals = report["totals"][engine]
            self.assertEqual((totals["documents"], totals["historical_match"]), (22, 21))
            self.assertEqual((totals["extended_match"], totals["extended_paths"]), (22, 80))
            self.assertEqual(totals["extra"] + totals["missed"], 0)
            self.assertEqual(report["details"]["lepture/mistune"][engine]["extra_local"], 1)

    def test_picture_variants(self):
        for stage, wrong, detected in (("before", 900, 5), ("after", 0, 10)):
            data = json.loads((DATA / f"picture-{stage}.json").read_text())
            self.assertEqual(data["grid"]["cases"], 1800)
            self.assertEqual(data["grid"]["incorrect_cases"], wrong)
            self.assertEqual(data["public_fixture"], dict(removals=10, detected=detected, extra=0))

    def test_readme_history_inputs_and_controls(self):
        report = read("readme-history")
        self.assertEqual(report["manifest"], sha256((DATA / "readmes.json").read_bytes()).hexdigest())
        self.assertEqual(report["generator"], sha256((DATA / "readme_history.py").read_bytes()).hexdigest())
        expected = {entry["repo"] for entry in read("readmes") if "sha256" in entry}
        self.assertEqual(set(report["sections"]), expected)
        self.assertEqual(len(expected), 22)
        self.assertGreater(min(report["sections"].values()), 0)
        sections = sum(report["sections"].values())
        self.assertEqual(sections, 321)
        self.assertEqual(len(report["paths"]), 10)
        for path, counts in report["paths"].items():
            self.assertEqual(counts, dict(exact=sections, edited=sections), path)

    def test_trace_windows_match_before_and_after_batching(self):
        data = read("trace-windows")
        self.assertEqual(data["generator"], sha256((DATA / "trace_windows.py").read_bytes()).hexdigest())
        keys = {f"{fmt}-{kind}" for fmt in ("sha1", "sha256") for kind in ("body", "marker")}
        self.assertEqual(set(data["old"]), keys)
        self.assertEqual(set(data["new"]), keys)
        for key in keys:
            old, new = data["old"][key], data["new"][key]
            self.assertEqual(sum(old.pop("calls").values()), 241130)
            self.assertEqual(sum(new.pop("calls").values()), 22140)
            self.assertEqual(old, new)
            self.assertEqual((new["commits"], new["windows"], new["visits"]), (120, 3700, 152090))
            self.assertEqual(key, new["object_format"] + "-" + new["identity"])
            self.assertRegex(new["reports_sha256"], r"^[0-9a-f]{64}$")

    def test_history_replay(self):
        data = json.loads((DATA / "history-results.json").read_text())
        self.assertEqual(data["sha256"]["history_replay.py"],
                         sha256((DATA / "history_replay.py").read_bytes()).hexdigest())
        self.assertEqual(data["commits"], 1000)
        self.assertEqual(data["first_flagged_position"], 3)
        self.assertEqual(data["endpoint_alerts"], 0)
        self.assertTrue(data["incomplete_range_rejected"])
        self.assertEqual(data["statuses"], dict(same=201, moved=100, unverified=100, unavailable=100))
        self.assertEqual(sum(data["statuses"].values()), data["events"])

    def test_heading_repair_regression_replays(self):
        historical = json.loads((DATA / "repair-final.json").read_text())["scores"]
        for file in ("repair-edit-default.json", "repair-heading-default.json"):
            current = json.loads((DATA / file).read_text())["scores"]
            self.assertEqual(current, historical)

    def test_heading_repair_controls(self):
        old, new = [json.loads((DATA / f"heading-{stage}.json").read_text())
                    for stage in ("before", "after")]
        self.assertEqual(old["scores"].keys(), new["scores"].keys())
        for report in (old, new):
            self.assertEqual(report["sha256"]["heading_repairs.py"],
                             sha256((DATA / "heading_repairs.py").read_bytes()).hexdigest())
            self.assertEqual(sum(r["correct"] for r in report["scores"].values()), 13608)
            self.assertEqual(sum(r["reviews"] for r in report["scores"].values()), 13440)
            self.assertTrue(all(row["missed"] == 0 for row in report["scores"].values()))
        for mode, row in new["scores"].items():
            self.assertEqual(old["scores"][mode]["false"], 1296)
            self.assertEqual(row["false"], 1296 if mode in ("plain", "repeated", "renamed") else 0)

    def test_edited_moves_and_counterexample(self):
        study = json.loads((DATA / "edited-moves.json").read_text())
        orders = factorial(study["size"])
        total = (study["size"] - 1) * orders
        self.assertEqual(study["sha256"]["edited_moves.py"],
                         sha256((DATA / "edited_moves.py").read_bytes()).hexdigest())
        scores = study["scores"]
        self.assertEqual(len(scores), 11)
        for mode, row in scores.items():
            self.assertEqual(row["reviews"], orders)
            self.assertEqual(row["moves"], 0 if mode in ("conflict", "misleading") else total)
            for label in ("default", "opt_in"):
                self.assertEqual(row[label + "_correct"] + row[label + "_missed"], row["moves"])
            self.assertEqual(row["default_false"], 0)
            self.assertEqual(row["opt_in_false"], total if mode == "misleading" else 0)
            self.assertEqual(row["opt_in_correct"] - row["default_correct"],
                             total if mode in ("insert", "delete", "replace") else 0)

    def test_inline_grid(self):
        for name in ("before", "after"):
            rows = read(name)
            self.assertEqual(len(rows), 16)
            for row in rows.values():
                self.assertEqual(sum(row.values()), 131072)

    def test_pull_request_fixtures(self):
        sources = read("pr-snapshots")
        rows = read("pr-results")
        self.assertEqual([(s["repo"], s["pr"]) for s in sources],
                         [(r["repo"], r["pr"]) for r in rows])
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertGreater(row["repair"]["cleared"], 0)
            self.assertEqual(row["repair"]["cleared"], len(row["reversal"]["new_missing_anchors"]))
            self.assertEqual(row["reversal"]["cleared"], 0)
            self.assertEqual(row["unchanged"]["cleared"], 0)
            for direction in ("repair", "unchanged", "reversal"):
                self.assertEqual(row[direction]["other_new"], 0)
                self.assertEqual(row[direction]["moved"], 0)
                if direction != "reversal":
                    self.assertEqual(row[direction]["new_missing_anchors"], [])

    def test_external_documents(self):
        report = read("readme-results")
        self.assertEqual(report["manifest"], sha256((DATA / "readmes.json").read_bytes()).hexdigest())
        included = {item["repo"] for item in read("readmes") if "sha256" in item}
        self.assertEqual(included, set(report["scores"]))
        for key, count in report["totals"].items():
            self.assertEqual(count, sum(r[key] for r in report["scores"].values()))
        for stage in ("before", "after"):
            self.assertEqual(Counter(r[stage + "_class"] for r in report["scores"].values()),
                             report[stage + "_classes"])
        for row in report["scores"].values():
            self.assertEqual(row["before"] - row["before_only"], row["after"] - row["after_only"])

    def test_specification(self):
        for name in ("spec-baseline", "spec-paragraph", "spec-multiline", "spec-quote"):
            report = read(name)
            row = report["counts"]
            self.assertEqual(row["examples"], 652)
            self.assertEqual(row["with_local_path"], 121)
            self.assertEqual(row["expected_paths"], 130)
            self.assertEqual(row["matched_paths"] + row["missing_paths"], 130)
            self.assertEqual(row["exact"] + len(report["mismatches"]), 652)

    def test_transition_chain(self):
        start = read("spec-pairs-second")
        previous = start["checker"]
        errors = {k: v["counts"]["errors"] for k, v in start["scores"].items()}
        transitions = (("spec-transitions", "review-list"), ("changes2", "review2"),
                       ("changes3", "review3"), ("changes4", None), ("changes5", "review5"), ("changes6", None))
        for name, audit in transitions:
            report = read(name)
            self.assertEqual(report["old"], previous)
            previous = report["new"]
            self.assertEqual(set(report["scores"]), SEAMS)
            for seam, data in report["scores"].items():
                row = Counter(data["counts"])
                self.assertEqual(sum(row[k] for k in ("both", "neither", "fixed", "regression")),
                                 652 * 652)
                self.assertEqual(row["neither"] + row["fixed"], errors[seam])
                errors[seam] = row["neither"] + row["regression"]
            if audit:
                review = read(audit)
                self.assertEqual(previous, review["checker"])
                self.assertEqual({k: sum(v["counts"].values()) for k, v in review["scores"].items()},
                                 errors)

    def test_placement_partitions(self):
        for name in ("first", "second", "context", "nested", "raw", "quote"):
            path = DATA / ("placement-" + name + ".json")
            with self.subTest(path=path.name):
                report = read(path.stem)
                self.assertEqual((report["start"], report["stop"]), (1, 652))
                self.assertEqual(report["trials"], 652 * 8 * 12 * 4 * 2 * 4 * 4)
                totals = Counter(report["totals"])
                changed = totals.pop("changed")
                self.assertLessEqual(changed, report["trials"])
                self.assertEqual(sum(totals.values()), report["trials"])
                self.assertEqual(len(report["breakdown"]), 6)
                for groups in report["breakdown"].values():
                    combined = Counter()
                    for row in groups.values():
                        self.assertEqual(sum(row.values()) * len(groups), report["trials"])
                        combined.update(row)
                    self.assertEqual(combined, totals)

    def test_full_renderer_grid(self):
        full = read("renderer-full")
        selective = read("review5")
        self.assertEqual(full["checker"], selective["checker"])
        self.assertEqual(full["filter_sha256"], sha256((DATA / "batch.lua").read_bytes()).hexdigest())
        self.assertEqual(set(full["scores"]), SEAMS)
        for seam, row in full["scores"].items():
            self.assertEqual(sum(row["counts"].values()), 652**2)
            self.assertEqual(sum(row["sampled"].values()), 652*8)
            for column in ("sampled", "with_path"):
                for key, count in row[column].items():
                    self.assertLessEqual(count, row["counts"][key])
            self.assertEqual(row["counts"]["only_markdown_it_differs"],
                             sum(selective["scores"][seam]["counts"].values()))

    def test_entry_points(self):
        report = read("transport")
        self.assertEqual(report["checker"], read("renderer-full")["checker"])
        self.assertEqual(report["totals"]["trials"], 4 * 652 * len(report["right"]))
        self.assertEqual(Counter(report["totals"]), sum((Counter(row) for row in report["scores"].values()),
                                               Counter()))
        changes = [item for group in report["differing"].values() for item in group]
        self.assertEqual(report["totals"]["lua_vs_cli"], sum(not item[2] for item in changes))
        self.assertEqual(report["totals"]["terminated_vs_cli"], sum(not item[3] for item in changes))

    def test_media_controls(self):
        original = read("placement-raw")
        review = read("placement-review")
        media = read("media")
        for field in ("signature", "checker"):
            self.assertEqual(original[field], review[field])
            self.assertEqual(review[field], media[field])
        self.assertEqual(review["outcomes"], media["outcomes"])
        n = original["totals"]["extra"] + original["totals"]["missing"]
        for counts in media["results"].values():
            self.assertEqual(sum(counts.values()), n)
        self.assertEqual(media["results"]["original"]["checker_only_differs"],
                         review["counts"]["renderers_agree"])
        self.assertEqual(sum(media["remaining_by_example"].values()),
                         media["results"]["including_embed"]["checker_only_differs"])

    def test_quoted_boundary(self):
        data = read("quote-results")
        before = read("placement-raw")
        after = read("placement-quote")
        audit = read("placement-delta")
        self.assertEqual(data["checker"], after["checker"])
        self.assertEqual(data["checker"], read("changes6")["new"])
        self.assertEqual(sum(data["counts"].values()), 7 * 4 * 3 * 10 * 6 * 6)
        self.assertEqual(sum((Counter(v) for v in data["by_start"].values()), Counter()),
                         data["counts"])
        self.assertEqual(audit["signatures"], [before["signature"], after["signature"]])
        difference = before["totals"]["missing"] - after["totals"]["missing"]
        self.assertEqual(difference, audit["counts"]["fixed"])
        self.assertEqual(sum(r["added"] for r in audit["changed"].values()), difference)
        self.assertEqual(audit["counts"]["split_unchanged"],
                         after["totals"]["extra"] + after["totals"]["missing"])

    def test_orderings(self):
        sizes = read("order-results")["by_size"]
        self.assertEqual(set(map(int, sizes)), set(range(2, 11)))
        for key, conditions in sizes.items():
            n = int(key)
            self.assertEqual(len(conditions), 6)
            for mode, row in conditions.items():
                self.assertEqual(row["versions"], factorial(n))
                self.assertEqual(row["moved"], 0 if mode == "unique" else (n-1)*factorial(n))
                self.assertEqual(row["moved"], row["detected"] + row["missed"])

    def test_name_permutations(self):
        sizes = read("identity-results")["by_size"]
        self.assertEqual(set(map(int, sizes)), set(range(2, 11)))
        for key, modes in sizes.items():
            n = int(key)
            self.assertEqual(len(modes), 6)
            for row in modes.values():
                self.assertEqual(row["versions"], factorial(n))
                self.assertEqual(row["moved"], (n-1)*factorial(n))
                self.assertEqual(row["exact"] + row["missed"], row["moved"])
                self.assertLessEqual(row["version_with_false"], row["false"])
            # Each subject changes slot in all but (n-1)! of the n! orders.
            one = factorial(n) - factorial(n-1)
            self.assertEqual(modes["deleted"]["missed"], one)
            self.assertEqual(modes["switched"]["missed"], 2*one)

    def test_frozen_replays(self):
        final = read("review-final")
        self.assertEqual(final["scores"], read("review-results")["scores"])
        self.assertEqual(final["hashes"]["check_links"], read("readme-results")["checker"])
        for module, digest in final["hashes"].items():
            self.assertEqual(digest, read("repair-final")["sha256"][module + ".py"])
        for name in ("order", "identity"):
            short = read(name + "-replay")
            self.assertEqual(set(map(int, short["by_size"])), set(range(2, 9)))
            original = read(name + "-results")["by_size"]
            self.assertEqual(short["by_size"], {str(n): original[str(n)] for n in range(2, 9)})
            for module in ("check_links", "compare_sections"):
                key = module if name == "order" else module + ".py"
                self.assertEqual(short["sha256"][key], final["hashes"][module])
        collision = read("collision-replay")
        self.assertEqual(collision["checker"], final["hashes"]["check_links"])
        for key in ("generator", "size", "docs", "exact", "confusion", "examples"):
            self.assertEqual(collision[key], read("collision-after")[key])

    def test_folder_matrix(self):
        report = read("review-results")
        n = report["size"]
        self.assertEqual(report["scores"], read("review-replay")["scores"])
        self.assertEqual(report["batches"], 5 * 4 * 6)
        self.assertEqual(len(report["scores"]), 6)
        for row in report["scores"].values():
            self.assertEqual(row["reviews"], 5 * 4 * factorial(n) * (2**n - 1))
            self.assertLessEqual(row["exact_policy"], row["reviews"])

    def test_collision_inventory(self):
        original = read("collision-before")
        revised = read("collision-after")
        self.assertEqual(original["generator"], revised["generator"])
        for report in (original, revised):
            self.assertEqual(report["docs"], 18**4)
            matrix = report["confusion"]
            self.assertEqual(sum(sum(r.values()) for r in matrix.values()), 6 * report["docs"])
            for kind, row in matrix.items():
                self.assertEqual(sum(row.values()), sum(original["confusion"][kind].values()))
            mistakes = sum(v for k, row in matrix.items() for label, v in row.items() if k != label)
            self.assertLessEqual(report["docs"] - report["exact"], mistakes)
            self.assertLessEqual(mistakes, (report["docs"] - report["exact"]) * 6)

    def test_link_repairs(self):
        self.assertEqual(read("repair-after")["scores"], read("repair-final")["scores"])
        for name in ("repair-pilot", "repair-pilot-after", "repair-before", "repair-after"):
            report = read(name)
            n = report["size"]
            self.assertEqual(len(report["scores"]), 4 * 3)
            for row in report["scores"].values():
                self.assertEqual(row["reviews"], factorial(n) * (3**n - 1))
                # Per moved subject, one stale choice and one repair choice.
                # Each of the remaining subjects has three independent states.
                self.assertEqual(row["stale"], (n - 1) * factorial(n) * 3**(n - 1))
                self.assertEqual(row["stale"], row["repaired"])
                self.assertEqual(row["stale"], row["correct"] + row["missed"])
                self.assertLessEqual(row["clean_with_alert"], row["false"])


if __name__ == "__main__":
    unittest.main()
