# Working in this repository

Start with README.md for the supported Markdown syntax. Keep check_links.py usable as a standalone script on Python 3.10+ with the standard library.

- Keep scans read-only and offline. Never fetch destinations or follow directory symlinks.
- Add a small example to test_links.py for each parser change. Use temporary directories and synthetic data.
- Run both commands from the repository root before proposing a change.

```sh
python -m unittest -v
python check_links.py .
```

Report the checks run and any known limitations. If behavior changes, update the README examples in the same patch.

For anchor and version-comparison changes, also run these checks. Comparing a tree with itself should produce no new problems or moves.

~~~sh
python check_links.py . --anchors --fail-empty
python review_docs.py . .
~~~

Use synthetic fixtures for document comparisons. Preserve historical research inputs and report changed failure counts alongside gains. Optional studies explain their own dependencies in the research folder.
