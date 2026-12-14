# Will my staged review agree with the pull request?

A maintainer stages a link to a renamed page, fixes it in the editor and opens a pull request from the staged files. The editor can look clean even when the pull request still has a broken link. Try `python demo.py --staged` to see both repairs.

## Which check should block a merge?

In the [workflow with hints](../examples/review-with-hints.yml), a missing link fails the check even when the reviewer suggests the right new address. A link that still works but looks misplaced appears in the job summary for a human to check.

We tested the [pinned runner](https://github.com/DioExodus99/codex-oss-starter/tree/bb95b61fdf7549e7f4a67269771c70b474c7c3eb) with three policies. The same 4,096 synthetic reviews were used for each policy.

| Policy | Would fail | Would pass |
| --- | ---: | ---: |
| `all` | 3,976 | 120 |
| `new` | 3,808 | 288 |
| `never` | 0 | 4,096 |

The difference between `all` and `new` was 168 reviews with only possible moves. Changing the policy preserved the reports. The fixture contains valid inputs throughout. Invalid inputs still return exit code 2.

## What the replay checks

The [generator](workflow_replay.py) varies four independent changes with four choices each.

- A bookmark stays correct, points to the wrong instructions, loses the exact wording or loses the file.
- A guide stays put, moves intact, changes during a move or appears twice at new paths.
- Setup sections stay put, swap places, swap with an edit or disappear.
- An image and a previously missing document change availability.

For each proposal the replay switches four options on and off independently. They cover checking markers, suggesting identical file moves, following small edits and including two saved bookmarks. That gives 256 proposals × 16 option sets. Counts include repeated observations of the same links.

The base branch fixes a missing document after branching. The working files contain unrelated links. The replay reviews the index against the common ancestor and makes a disposable commit from the same index. It passes the advanced base and the proposed commit to the action runner. After substituting the proposed commit ID for the staged label, it checks the entire summary against the local Markdown report. It also checks expected counts, rename targets, marker evidence, exit codes, log output and unchanged index bytes.

The [recorded totals](workflow-results.json) include 768 marker conflicts and 768 identical-file suggestions across the 4,096 staged reviews. We checked 12,288 local runner invocations per configuration. These are local calls to the Python runner. They do not exercise GitHub's hosted checkout or measure usage, accuracy on real pull requests or the probability that a project will fail a check.

## Reproduce

Run `python research/workflow_replay.py` from the project root for 16 option sets on a single clean proposal. For the full replay, run the commands below with Git and Python 3.10+ on Linux. Use a checkout of the pinned runner with the generator copied to its research directory to reproduce the original conditions. Running from a newer checkout checks for changes in the results.

~~~sh
set -eu
work=$(mktemp -d)
python3 research/workflow_replay.py --width 4 > "$work/sha1.json"
python3 research/workflow_replay.py --width 4 --object-format sha256 > "$work/sha256.json"
diff -u research/workflow-results.json "$work/sha1.json"
diff -u "$work/sha1.json" "$work/sha256.json"
~~~

Both runs used Git 2.56.1. Python 3.12 with SHA-1 and Python 3.13 with SHA-256 produced identical totals. The two runs repeat the same inputs. For a separate index-to-commit comparison, see [the staged review study](STAGED.md).
