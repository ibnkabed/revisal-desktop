import copy
import json
import random

import pytest

from rd import bank, rules, skills
from rd.paths import BANK


@pytest.mark.parametrize("track, count", [("qudurat", 4007), ("tahsili", 2004)])
def test_the_banks_inside_the_app(track, count):
    file = bank.check(json.loads((BANK / f"{track}.json").read_text(encoding="utf-8")))
    assert len(file["questions"]) == count
    assert all((BANK / "images" / q["image"]).is_file() for q in file["questions"] if q.get("image"))


SAMPLE = {"sections": [{"id": "verbal", "name": "اللفظي"}, {"id": "quant", "name": "الكمي"}], "questions": [
    {"id": f"q{i}", "section": "verbal" if i < 4 else "quant", "skill": s, "text": "t", "options": ["14", "20", "24", "9"], "answer": 0}
    for i, s in enumerate(["", "التناظر", "إكمال", "التناظر", "الحساب", "الهندسة"]) if i]}


def test_a_faulty_bank_is_refused():
    bank.check(copy.deepcopy(SAMPLE))
    for change in ({"id": "q2"}, {"section": "x"}, {"options": ["14", "1 4", "24", "9"]}, {"answer": 4}, {"text": " "}):
        broken = copy.deepcopy(SAMPLE)
        broken["questions"][0].update(change)
        with pytest.raises(ValueError):
            bank.check(broken)
    signed = copy.deepcopy(SAMPLE)
    signed["questions"][0]["options"] = ["14", "−14", "24", "9"]
    bank.check(signed)


def test_no_question_repeats_before_the_round_ends():
    rng, pool, seen, given = random.Random(3), SAMPLE["questions"], set(), []
    for _ in range(2):
        drawn, seen = bank.draw(pool, 2, seen, rng=rng)
        given += [q["id"] for q in drawn]
    assert len(set(given)) == 4
    last, seen = bank.draw(pool, 2, seen, rng=rng)
    assert len({q["id"] for q in last}) == 2 and any(q["id"] not in given for q in last) and len(seen) == 2
    assert len({q["skill"] for q in bank.spread(bank.pool(SAMPLE, "verbal"), 2, rng)}) == 2
    assert len(bank.draw(pool, 10, set(), rng=rng)[0]) == 5


def test_weak_skills_come_first():
    pool = [{"id": f"p{i}", "section": "verbal", "skill": "أ" if i < 4 else f"ب{i}"} for i in range(12)]
    rng, weak, seen, given = random.Random(5), {("verbal", "أ")}, {"p0"}, []
    for turn in range(2):
        drawn, seen = bank.draw(pool, 5, seen, weak, rng)
        if not turn:
            assert {q["id"] for q in drawn[:3]} == {"p1", "p2", "p3"} and len(drawn) == 5
        given += [q["id"] for q in drawn]
    assert len(set(given)) == 10 and "p0" not in given
    end, seen = bank.draw(pool, 5, seen, weak, rng)
    assert len({q["id"] for q in end}) == 5 and any(q["id"] not in given and q["id"] != "p0" for q in end) and len(seen) == 5


def review(day, answers, title="القدرات", done=True, track="qudurat"):
    return {"id": str(day), "title": title, "source": {"track": track}, "unitId": "u1" if track == "book" else "",
            "finishedAt": f"2026-01-0{day}T00:00:00Z" if done else "", "choices": [0 if ok else 1 for _, ok in answers],
            "questions": [{"skill": s, "answer": 0, "section": "verbal"} for s, _ in answers]}


def test_my_skills():
    old = review(1, [("أ", 0), ("أ", 0), ("أ", 1), ("ب", 1), ("ج", 0), ("", 0)])
    new = review(2, [("أ", 1), ("أ", 1), ("أ", 0), ("ب", 1), ("ب", 0)])
    stats = skills.of([new, old, review(3, [("أ", 1), ("ج", 1)], "القدرات" + rules.RETRY), review(4, [("ب", 0)], done=False)])
    assert [(s["skill"], s["percent"], s["questions"], s["early"], s["weak"]) for s in stats] == [
        ("ج", 0, 1, True, True), ("أ", 50, 6, False, True), ("ب", 67, 3, False, False)]
    assert (stats[1]["before"], stats[1]["after"]) == (33, 67) and stats[2]["before"] is None and skills.of([]) == []
    mine = skills.of([review(1, [("أ", 0), ("ج", 0), ("ب", 1)], track="book")])
    assert skills.targets(mine, {"id": "u1", "skills": ["أ", "ب"]}, 3) == ["أ"] * 3
    assert skills.targets(mine, {"id": "u2", "skills": ["أ", "ب"]}, 3) == []
