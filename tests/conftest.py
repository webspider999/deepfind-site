"""The tests build hundreds of sites; they build them without Kelp's 15 MB of frames (build.py, DEEPFIND_LIGHT). The
frames are held to their hashes by check_site.check_frontdoor on every real build, and by test_release on a full one."""
import os

os.environ.setdefault("DEEPFIND_LIGHT", "1")


def in_part(items: list, part: str) -> list:
    """the tests of one part of CI's run, "3/10": every tenth test from the fourth, so that the parts together hold each once"""
    k, n = (int(x) for x in part.split("/"))
    if not 0 <= k < n:
        raise ValueError(f"no part {part}")
    return items[k::n]


def pytest_collection_modifyitems(config, items):
    part = os.environ.get("TEST_PART")
    if part:
        mine = in_part(items, part)
        config.hook.pytest_deselected(items=[x for x in items if x not in set(mine)])
        items[:] = mine
