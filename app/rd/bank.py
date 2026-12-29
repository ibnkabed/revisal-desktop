"""The question banks of القدرات and التحصيلي, inside the app as bank/<track>.json, and how a review draws from them:
every question once before any comes again, and each review spread over as many skills as it can."""
from __future__ import annotations

import json
import random
import re
import threading

from .paths import BANK

TRACKS = {"qudurat": "القدرات", "tahsili": "التحصيلي"}
_cache: dict[str, dict] = {}
_lock = threading.Lock()


def check(raw: dict) -> dict:
    """A bank with a faulty question is refused by that question's id, so a broken bank never ships."""
    known, ids = {s["id"] for s in raw["sections"]}, set()
    for q in raw["questions"]:
        bare = [re.sub(r"\s", "", o) for o in q["options"]]       # told apart with their signs: «−14» is not «14»
        problem = ("unknown section" if q["section"] not in known else "repeated id" if q["id"] in ids
                   else "options" if len(bare) != 4 or len(set(bare)) != 4 or not all(bare)
                   else "answer" if q["answer"] not in (0, 1, 2, 3) else "empty" if not q["text"].strip() and not q.get("image") else "")
        if problem:
            raise ValueError(f"{q['id']}: {problem}")
        ids.add(q["id"])
    return raw


def load(track: str) -> dict:
    """Read once. The app's own copy was checked when it was built (tests/test_bank.py)."""
    with _lock:
        if track not in _cache:
            _cache[track] = json.loads((BANK / f"{track}.json").read_text(encoding="utf-8"))
        return _cache[track]


def pool(bank: dict, section: str = "") -> list[dict]:
    return [q for q in bank["questions"] if not section or q["section"] == section]


def spread(questions: list[dict], count: int, rng=random) -> list[dict]:
    """`count` of the questions, skills taking turns in a random order, each skill's questions shuffled."""
    groups: dict[str, list[dict]] = {}
    for q in questions:
        groups.setdefault(q["skill"], []).append(q)
    keys = sorted(groups)
    rng.shuffle(keys)
    for k in keys:
        rng.shuffle(groups[k])
    out: list[dict] = []
    while len(out) < count and any(groups.values()):
        for k in keys:
            if groups[k] and len(out) < count:
                out.append(groups[k].pop())
    return out


def draw(questions: list[dict], count: int, seen: set[str], weak: set = frozenset(), rng=random) -> tuple[list[dict], set[str]]:
    """`count` questions and the ids seen afterwards. Unseen ones come first; when fewer are left than asked, a new round
    starts and the rest come from it, never twice in one review. `weak` (section, skill) pairs come first among the
    unseen: they change the order only, never the round."""
    if not questions or count <= 0:
        return [], set(seen)

    def take(items: list[dict], n: int) -> list[dict]:
        first = spread([q for q in items if (q["section"], q["skill"]) in weak], n, rng) if weak else []
        return first + spread([q for q in items if (q["section"], q["skill"]) not in weak], n - len(first), rng)

    seen, picked = set(seen), []
    fresh = [q for q in questions if q["id"] not in seen]
    if len(fresh) < count:
        picked = take(fresh, len(fresh))
        seen -= {q["id"] for q in questions}
        taken = {q["id"] for q in picked}
        fresh = [q for q in questions if q["id"] not in taken]
    picked += take(fresh, min(count - len(picked), len(fresh)))
    return picked, seen | {q["id"] for q in picked}
