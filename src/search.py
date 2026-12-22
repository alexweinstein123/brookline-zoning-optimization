"""Find a good starting plan with simulated annealing, so the solver doesn't have to start from nothing.

It adds, drops or swaps one block at a time. Better plans are kept, and worse ones are sometimes kept early
on, which stops it getting stuck. Breaking a rule costs points instead of being banned.
"""

import math
import random
import time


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

    def score(chosen):
        total = sum(acres[i] for i in chosen)
        sizes = [sum(acres[i] for i in d) for d in find_districts(chosen, next_to)] or [0]
        broken = [
            60 * max(0, total - max_acres) / per_acre,
            60 * max(0, min_acres - total) / per_acre,
            40 * max(0, sum(single_family[i] for i in chosen) - max_single_family),
            2 * max(0, min_homes - sum(allowed[i] for i in chosen)),
            sum(20 + 60 * (smallest - s) / per_acre for s in sizes if s < smallest),
            200 * max(0, len(sizes) - max_districts),
            60 * max(0, total / 2 - max(sizes)) / per_acre,
        ]
        return sum(room[i] for i in chosen) - sum(broken), not any(broken)

    current, value = set(), score(set())[0]
    best, best_value = None, -math.inf
    start = time.time()
    while (progress := (time.time() - start) / seconds) < 1:
        heat = 80 * (1 - progress) ** 2 + 0.5
        for _ in range(100):
            trial, move = set(current), rng.random()
            if trial and move < 0.6:
                trial.remove(rng.choice(tuple(trial)))
            if move > 0.3 or not current:
                nearby = next_to[rng.choice(tuple(current))] if current and rng.random() < 0.8 else ()
                trial.add(rng.choice(nearby or range(len(acres))))
            new, valid = score(trial)
            if new >= value or rng.random() < math.exp((new - value) / heat):
                current, value = trial, new
                if valid and new > best_value:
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
