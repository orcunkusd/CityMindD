# Local release work
1. Authenticate source and checkpoint the four review changes.
2. Inventory tracked content with scripts/inspect_tree.py. Treat structural checks separately from runtime evidence.
3. Secure local access, run the API and test each page against it. Exercise the operator graph in an isolated directory.
4. Verify persistence, failure handling and optional integrations. Keep SQLite authoritative.
5. Check deployment prerequisites, regression and release evidence. Preserve formal gates and independent review.
