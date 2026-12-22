"""Find a good plan with simulated annealing before the solver takes over.

It adds, drops or swaps a few blocks at a time. Better plans are kept, and worse ones are sometimes kept early
on, which stops it getting stuck. Breaking a rule costs points instead of being banned, and costs more over time.
"""

import math
import random
import time

ROUNDS = 2


def find_districts(chosen: set, next_to: list) -> list[set]:
    """Split chosen blocks into connected districts."""
    left, found = set(chosen), []
    while left:
        group = set()
        queue = [left.pop()]
        while queue:
            block = queue.pop()
            group.add(block)
            for other in next_to[block]:
                if other in left:
                    left.remove(other)
                    queue.append(other)
        found.append(group)
    return found


def anneal(acres, room, allowed, single_family, next_to, max_acres, min_acres, max_single_family, min_homes,
           max_districts, smallest, seconds, seed=0) -> list[int] | None:
    """Return the best plan found that follows every rule, or None."""
    rng = random.Random(seed)
    per_acre = max_acres / 145  # penalties are in homes per acre, whatever units acres come in

    def score(chosen, strictness=1.0):
        total = sum(acres[i] for i in chosen)
        sizes = [sum(acres[i] for i in d) for d in find_districts(chosen, next_to)] or [0]
        broken = [
            60 * max(0, total - max_acres) / per_acre,
            60 * max(0, min_acres - total) / per_acre,
            100 * max(0, sum(single_family[i] for i in chosen) - max_single_family),
            2 * max(0, min_homes - sum(allowed[i] for i in chosen)),
            sum(20 + 60 * (smallest - s) / per_acre for s in sizes if s < smallest),
            200 * max(0, len(sizes) - max_districts),
            60 * max(0, total / 2 - max(sizes)) / per_acre,
        ]
        return sum(room[i] for i in chosen) - strictness * (sum(broken) + 40 * sum(b > 0 for b in broken)), not any(broken)

    current = set()
    best, best_value = None, -math.inf
    began = time.time()
    while (progress := (time.time() - began) / seconds) < 1:
        cooled = progress * ROUNDS % 1  # warm up again at the start of each round
        heat = 150 * (1 - cooled) ** 3 + 1
        strictness = 0.5 + 2 * cooled
        value = score(current, strictness)[0]
        for _ in range(100):
            trial = set(current)
            for _ in range(rng.choice((1, 1, 2, 3))):
                move = rng.random()
                if trial and move < 0.6:
                    trial.remove(rng.choice(tuple(trial)))
                if move > 0.3 or not trial:
                    nearby = next_to[rng.choice(tuple(trial))] if trial and rng.random() < 0.8 else ()
                    trial.add(rng.choice(nearby or range(len(acres))))
            new, valid = score(trial, strictness)
            if new >= value or rng.random() < math.exp((new - value) / heat):
                current, value = trial, new
                if valid and new > best_value:  # a valid plan has no penalties, so its score is its room
                    best, best_value = sorted(trial), new
    return best


def spread_flow(chosen, next_to, acres):
    """Turn a plan into the solver's flow: starting blocks, their supply, and the acres sent along each link."""
    supply, flows = {}, {}
    for district in find_districts(set(chosen), next_to):
        root = min(district)
        order, parent = [root], {root: None}
        for block in order:
            for other in next_to[block]:
                if other in district and other not in parent:
                    parent[other] = block
                    order.append(other)
        load = {i: acres[i] for i in district}
        for block in reversed(order[1:]):
            flows[parent[block], block] = load[block]
            load[parent[block]] += load[block]
        supply[root] = load[root]
    return supply, flows
