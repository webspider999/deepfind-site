# deepfind.com

The site that serves DeepFind's issued records at their permanent addresses, `https://deepfind.com/r/<ID>`, with `.json` and `.txt` beside each, the library at `/r`, the ID lookup at `/lookup` and every record at once at `/bulk`.

- `build.sh` fetches the record store ([deepfind-records](https://github.com/webspider999/deepfind-records)) and the format ([negative-result-record](https://github.com/webspider999/negative-result-record)) at the exact commits in `site.lock`, runs the store's own check, builds `public/` with `build.py`, then checks the result with `check_site.py`. Any failure fails the deploy, and Vercel keeps serving the last good version.
- `render.py` writes each record's page, data and text (the record page, Day 6). The data at a record's address is the store's file byte for byte.
- `api/lookup.py` answers `/lookup` and any `/r/` address that holds no record: an issued ID goes to its record; anything else gets a plain answer saying what is wrong (not an ID, fails the check digits, a draft ID, a reserved example, not issued), as a page, `.json` or `.txt`.
- `vercel.json`: clean URLs, the two rewrites to the lookup, and `noindex` on `*.vercel.app` so only deepfind.com is indexed.

To publish new records: issue them into the store, then move `RECORDS_COMMIT` in `site.lock` to the store's new commit. Nothing else changes.

Tests: `sh build.sh && PYTHONPATH=_pydeps python3 -m pytest -q tests`.
