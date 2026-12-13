# Does it matter which fragment comes first?

A reference can affect another paragraph even when the two are separated by a blank line. A label that looks complete may also be reinterpreted when another bracket follows it. Joining source files can change interpretation in both directions.

## A controlled follow-up

We ran the [placement test](direction.py) on all 652 examples from [CommonMark 0.31.2](https://spec.commonmark.org/0.31.2/) by John MacFarlane, licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). It places a path-bearing fragment on each side of a published example. Eight constructed forms each have a control and an edit. The edits remove a delimiter or a line break. We vary three levels of indentation and four separators, giving 125,184 placement pairs per run. Each pair tests two documents. We compare presence of a particular path with markdown-it-py 3.0.0 in CommonMark mode.

| Checker and label | Errors when probe came first | Errors when probe came last |
| --- | ---: | ---: |
| [Indentation revision, foo](direction-old.json) | 72 | 735 |
| [List revision, foo](direction-new.json) | 72 | 183 |
| [List revision, x93](direction-distinct.json) | 80 | 183 |

**What the name change tested.** The earlier placement study suggested that errors might only occur when a link followed another fragment. Here we saw failures in both directions. The 72 first-position disagreements were confined to the two forms starting with a reference definition. Since `foo` is common in the source, we tested whether label collisions explained the errors. We repeated the run changing only the two reference families to the unused three-character label `x93`. Failures persisted. A collision is unnecessary for this behavior.

The counts describe template instances. A single ambiguous construct can affect many instances. The two reference-definition forms sometimes parse identically despite their different spacing. The results measure this benchmark, without implying that a particular file order is safer in general.

## Replay

Use the pinned specification download from [the audit](SPEC.md), Python 3.13 and markdown-it-py 3.0.0. These commands assume the audit's temporary directory still exists.

~~~sh
cp research/direction.py research/spec_audit.py research/spec_pairs.py "$work/research/"
git show 973ac2f7dcee48616d277d8cca1f3fb42398221a:check_links.py > "$work/check_links.py"
python "$work/research/direction.py" "$work/spec.txt" "$work/old.json"
diff research/direction-old.json "$work/old.json"
git show b90f722b88279ab3bc36d25b567805a77cda49c4:check_links.py > "$work/check_links.py"
python "$work/research/direction.py" "$work/spec.txt" "$work/new.json"
python "$work/research/direction.py" "$work/spec.txt" "$work/distinct.json" --distinct
diff research/direction-new.json "$work/new.json"
diff research/direction-distinct.json "$work/distinct.json"
~~~

The JSON files also count how often the renderer itself changed the path's presence after joining. Each first error lists the example number, indentation width, separator, expected presence and observed presence. Missing count fields mean zero.

## Context revision

[The later revision](direction-context.json) had 64 errors with the probe first and 72 with it last using the original label. Every first-position error was in a reference form. All 72 last-position errors were extra detections across the two fence forms and the edited comment form. The counts apply to this specific grid, which gives the two positions equal weight.

~~~sh
git show 8974f7bb764ebfaf07c3064829d3399e66c2a082:check_links.py > "$work/check_links.py"
python "$work/research/direction.py" "$work/spec.txt" "$work/direction-context.json"
diff research/direction-context.json "$work/direction-context.json"
~~~
