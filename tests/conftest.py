"""The tests build hundreds of sites; they build them without Kelp's 15 MB of frames (build.py, DEEPFIND_LIGHT). The
frames are held to their hashes by check_site.check_frontdoor on every real build, and by test_release on a full one."""
import os

os.environ.setdefault("DEEPFIND_LIGHT", "1")
