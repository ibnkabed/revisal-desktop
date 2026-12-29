"""«مهاراتي»: how the student does in each skill over the finished reviews, by fixed code (no AI)."""
from __future__ import annotations

from .rules import RETRY

PASS = 60             # under this percent a skill is weak
ENOUGH = 3            # fewer questions than this are only a first sign
CLEAR = 10            # the rise, in points, that counts as an improvement


def percent(right: int, total: int) -> int:
    return 0 if not total else int(right / total * 100 + 0.5)


def of(sets: list[dict]) -> list[dict]:
    """Each skill of the finished reviews, the weakest first. «أعد أخطائي» does not count: the student has just seen those
    answers. `place` is the bank's section, or the book's unit."""
    done = sorted((s for s in sets if s.get("finishedAt") and not s["title"].endswith(RETRY)), key=lambda s: (s["finishedAt"], s["id"]))
    answers: dict[tuple[str, str], list[bool]] = {}
    for s in done:
        for q, c in zip(s["questions"], s["choices"]):
            if q.get("skill"):
                place = (s.get("unitId") or "") if s["source"]["track"] == "book" else (q.get("section") or "")
                answers.setdefault((place, q["skill"]), []).append(c == q["answer"])
    out = []
    for (place, skill), marks in answers.items():
        half = len(marks) // 2
        old, new = (percent(sum(marks[:half]), half), percent(sum(marks[-half:]), half)) if half >= ENOUGH else (None, None)
        p = percent(sum(marks), len(marks))
        out.append({"place": place, "skill": skill, "percent": p, "questions": len(marks), "early": len(marks) < ENOUGH, "weak": p < PASS,
                    "before": old if old is not None and new >= old + CLEAR else None, "after": new if old is not None and new >= old + CLEAR else None})
    return sorted(out, key=lambda s: (s["percent"], -s["questions"], s["place"], s["skill"]))


def targets(stats: list[dict], unit: dict, count: int) -> list[str]:
    """«راجع مهاراتي الضعيفة» in a unit: its weak skills, the weakest first, going round until `count`. Only skills the
    unit still has (changing its pages renames them)."""
    weak = [s["skill"] for s in stats if s["weak"] and s["place"] == unit["id"] and s["skill"] in unit["skills"]]
    return [weak[i % len(weak)] for i in range(count)] if weak else []
