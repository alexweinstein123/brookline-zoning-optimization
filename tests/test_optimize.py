import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from optimize import quick_search, solve  # noqa: E402
from search import find_districts  # noqa: E402

GRID = 4
PAIRS = [(i, i + 1) for i in range(GRID**2) if i % GRID < GRID - 1] + [(i, i + GRID) for i in range(GRID**2 - GRID)]
NEXT_TO = [[b for pair in PAIRS if i in pair for b in pair if b != i] for i in range(GRID**2)]


def best_by_checking_everything(blocks, max_acres, max_single_family, max_districts):
    acres, room, homes = blocks.acres.to_numpy(), blocks.room.to_numpy(), blocks.single_family.to_numpy()
    best = 0
    for size in range(1, len(blocks) + 1):
        for chosen in combinations(range(len(blocks)), size):
            chosen = list(chosen)
            total = acres[chosen].sum()
            if room[chosen].sum() <= best or total > max_acres or total < 8 or homes[chosen].sum() > max_single_family:
                continue
            sizes = [acres[list(d)].sum() for d in find_districts(set(chosen), NEXT_TO)]
            if len(sizes) <= max_districts and min(sizes) >= 5 and 2 * max(sizes) >= total:
                best = room[chosen].sum()
    return best


@pytest.mark.parametrize("seed", range(6))
def test_finds_the_same_answer_as_checking_every_plan(seed):
    random = np.random.default_rng(seed)
    blocks = pd.DataFrame({
        "acres": random.integers(1, 5, GRID**2).astype(float), "room": random.integers(0, 40, GRID**2),
        "allowed": 50, "single_family": random.integers(0, 4, GRID**2),
    })
    limits = dict(max_acres=16, max_single_family=8, max_districts=1 + seed % 2)
    best = best_by_checking_everything(blocks, **limits)
    rules = dict(min_homes=0, min_acres=8)
    start = quick_search(blocks, PAIRS, **limits, **rules, seconds=1)
    assert blocks.room.iloc[start].sum() <= best
    for hint in (None, start):
        plan = solve(blocks, PAIRS, **limits, **rules, seconds=30, workers=4, start=hint)
        assert plan.proven and plan.room == best


def test_no_plan_when_the_rules_cannot_be_met():
    blocks = pd.DataFrame({"acres": [6.0] * 4, "room": 10, "allowed": 20, "single_family": 0})
    assert solve(blocks, [(0, 1), (1, 2), (2, 3)], max_acres=24, min_acres=8, min_homes=500, seconds=10) is None
