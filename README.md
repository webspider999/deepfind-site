# deepfind.com

The site that serves DeepFind's issued records at their permanent addresses, `https://deepfind.com/r/<ID>`, with `.json` and `.txt` beside each, the library at `/r`, the ID lookup at `/lookup` and every record at once at `/bulk`.

- `build.sh` fetches the record store ([deepfind-records](https://github.com/webspider999/deepfind-records)) and the format ([negative-result-record](https://github.com/webspider999/negative-result-record)) at the exact commits in `site.lock`, runs the store's own check, builds `public/` with `build.py`, then checks the result with `check_site.py`. Any failure fails the deploy, and Vercel keeps serving the last good version.
- `render.py` writes each record's page, data and text (the record page, Day 6). The data at a record's address is the store's file byte for byte.
- `api/lookup.py` answers `/lookup` and any `/r/` address that holds no file. An issued ID goes to its record when written in lower case, with spaces, dashes (any kind), invisible or direction marks, other scripts' digits, a `.json`, `.txt` or `/v1` ending, a slash at the end, or as the record's pasted address; whether an ID is issued comes only from `ISSUED`, the store's numbers written in by `build.py --function`. Anything else gets a plain answer saying what is wrong, as a page, `.json` or `.txt`: not an ID; fails the check digits; a draft ID; running number 0, never issued; one of the two reserved examples, not issued yet; well formed but not issued; two different IDs in one address (400); no such version (every record is at version 1 so far); or, if a record's own address ever reaches it, issued but not served (503), never a redirect to itself.
- `vercel.json`: clean URLs, the two rewrites to the lookup, and `noindex` on `*.vercel.app` so only deepfind.com is indexed.

To publish new records: issue them into the store; move `RECORDS_COMMIT` in `site.lock` to the store's new commit; run `WRITE_FUNCTION=1 sh build.sh` (it also writes the store's issued numbers and the pages' look into `api/lookup.py`); run the tests; commit `site.lock` and `api/lookup.py` together. Vercel runs `build.sh` without `WRITE_FUNCTION`, so if the function does not match the store, `check_site.py` fails the deploy and the last good version stays live.

Tests: `sh build.sh && PYTHONPATH=_pydeps python3 -m pytest -q tests`.
