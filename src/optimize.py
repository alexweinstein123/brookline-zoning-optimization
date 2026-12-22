"""Choose the blocks that make room for the most new homes, under the state's rules.

This is an integer program solved with OR-Tools CP-SAT. Each block is either in the plan or not.
Connected districts are enforced with a flow: every district has one starting block that sends out an
acre of flow for each acre in the district, and flow can only move between chosen, neighboring blocks.

The solver is slow to find a first plan, so quick_search() finds a good one for it to improve. The solver then
also measures how far that could be from the best possible plan.
"""

from dataclasses import dataclass

from ortools.sat.python import cp_model

from search import anneal, spread_flow

MIN_HOMES = 6990  # 760 CMR 72.12, Brookline
MIN_ACRES = 41
MIN_DISTRICT_ACRES = 5  # smaller pieces don't count toward the minimum
MAX_DISTRICTS = 6  # as many five-acre pieces as the adopted plan has
SCALE = 100  # the solver needs whole numbers, so work in hundredths of an acre


@dataclass
class Plan:
    blocks: list[int]  # row numbers of the chosen blocks
    room: int
    best_possible: float  # no plan can beat this
    proven: bool

    @property
    def gap(self) -> float:
        return self.best_possible / self.room - 1 if self.room else float("inf")


def links(blocks, pairs):
    """List each block's neighbors."""
    next_to = [[] for _ in range(len(blocks))]
    for i, j in pairs:
        next_to[i].append(j)
        next_to[j].append(i)
    return next_to


def quick_search(blocks, pairs, max_acres, max_single_family=None, room="room", allowed="allowed",
                 max_districts=MAX_DISTRICTS, min_homes=MIN_HOMES, min_acres=MIN_ACRES, seconds=40, seed=0):
    """Find a good plan with a random search. Returns its blocks, or None if no plan followed every rule."""
    columns = [blocks[c].astype(int).tolist() for c in (room, allowed, "single_family")]
    if max_single_family is None:
        max_single_family = sum(columns[2])
    return anneal([round(a * SCALE) for a in blocks.acres], *columns, links(blocks, pairs), int(max_acres * SCALE),
                  min_acres * SCALE, max_single_family, min_homes, max_districts, MIN_DISTRICT_ACRES * SCALE, seconds, seed)


def solve(blocks, pairs, max_acres, max_single_family=None, room="room", allowed="allowed",
          max_districts=MAX_DISTRICTS, min_homes=MIN_HOMES,
          min_acres=MIN_ACRES, seconds=60, workers=8, start=None) -> Plan | None:
    acres = [round(a * SCALE) for a in blocks.acres]
    homes, capacity = blocks[room].astype(int).tolist(), blocks[allowed].astype(int).tolist()
    budget, smallest = int(max_acres * SCALE), MIN_DISTRICT_ACRES * SCALE
    every = range(len(blocks))
    next_to = links(blocks, pairs)

    m = cp_model.CpModel()
    chosen = [m.new_bool_var(f"block{i}") for i in every]
    first = [m.new_bool_var(f"start{i}") for i in every]
    main = [m.new_bool_var(f"main{i}") for i in every]
    supply = [m.new_int_var(0, budget, f"supply{i}") for i in every]

    total = sum(a * x for a, x in zip(acres, chosen))
    m.add(total <= budget)
    m.add(total >= min_acres * SCALE)
    m.add(sum(c * x for c, x in zip(capacity, chosen)) >= min_homes)

    if max_single_family is not None:
        m.add(sum(int(s) * x for s, x in zip(blocks.single_family, chosen)) <= max_single_family)
    m.add(sum(first) <= max_districts)
    m.add_exactly_one(main)
    flows = {}
    inflow, outflow = [[] for _ in every], [[] for _ in every]
    for i, j in pairs:
        for a, b in ((i, j), (j, i)):
            flow = m.new_int_var(0, budget, f"flow{a}_{b}")
            m.add(flow <= budget * chosen[a])
            m.add(flow <= budget * chosen[b])
            flows[a, b] = flow
            outflow[a].append(flow)
            inflow[b].append(flow)
    for i in every:
        if acres[i] < smallest:  # too small to stand alone; not needed, but it speeds up the search
            m.add(sum(chosen[j] for j in next_to[i]) >= chosen[i])
        m.add_implication(first[i], chosen[i])
        m.add_implication(main[i], first[i])
        m.add(supply[i] <= budget * first[i])
        m.add(supply[i] >= smallest * first[i])
        m.add(2 * supply[i] >= total).only_enforce_if(main[i])  # one district has at least half the land
        m.add(supply[i] + sum(inflow[i]) == sum(outflow[i]) + acres[i] * chosen[i])

    m.maximize(sum(r * x for r, x in zip(homes, chosen)))

    if start is not None:
        start_supply, start_flows = spread_flow(start, next_to, acres)
        biggest = max(start_supply, key=start_supply.get)
        for i in every:
            m.add_hint(chosen[i], i in start)
            m.add_hint(first[i], i in start_supply)
            m.add_hint(main[i], i == biggest)
            m.add_hint(supply[i], start_supply.get(i, 0))
        for link, flow in flows.items():
            m.add_hint(flow, start_flows.get(link, 0))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_workers = workers
    status = solver.solve(m)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    return Plan([i for i in every if solver.value(chosen[i])], round(solver.objective_value),
                solver.best_objective_bound, status == cp_model.OPTIMAL)
