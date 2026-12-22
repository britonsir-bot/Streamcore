# Windows server tests

Run from this directory with `python -m unittest discover -s tests -v` after installing `requirements-dev.txt`. The API test covers media-root scanning, SQLite-backed search, and HTTP byte-range responses, including suffix ranges. SQLite connections are explicitly closed to avoid Windows file-handle locks during temporary-directory cleanup.
