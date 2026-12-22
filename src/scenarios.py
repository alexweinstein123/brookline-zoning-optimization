"""Compare Brookline's adopted plan with optimized plans, and test how much the answer depends on our choices."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import geopandas as gpd
import pandas as pd

from blocks import OFF_LIMITS, STREET_FEET, can_rezone, group_touching, make_blocks, neighbors
from optimize import MAX_DISTRICTS, MIN_ACRES, MIN_DISTRICT_ACRES, MIN_HOMES, quick_search, solve

ROOT = Path(__file__).parents[1]
PROCESSED, RESULTS = ROOT / "data" / "processed", ROOT / "results"
SECONDS = 45
AT_ONCE, WORKERS = 4, 4
SEARCHES = 4  # random starts per version


def load():
    land = gpd.read_file(f"zip://{ROOT / 'data' / 'raw' / '46_BROOKLINE_detail.zip'}")
    return gpd.read_file(PROCESSED / "scored_lots.gpkg"), land


def check(chosen, max_acres, max_single_family, allowed, street_feet=STREET_FEET, max_districts=MAX_DISTRICTS):
    """Test a finished plan against every rule, lot by lot, without using the solver."""
    pieces = chosen.groupby(group_touching(chosen.geometry, street_feet)).acres.sum()
    total = chosen.acres.sum()
    rules = {
        "land limit": total <= max_acres + 0.5,  # the solver rounds each block to 0.01 acre
        "minimum land": total >= MIN_ACRES,
        "homes allowed": chosen[allowed].sum() >= MIN_HOMES,
        "pieces of five acres": pieces.min() >= MIN_DISTRICT_ACRES - 0.05,
        "half connected": pieces.max() >= total / 2 - 0.5,
        "number of districts": len(pieces) <= max_districts,
        "single-family limit": max_single_family is None or (chosen.lot_type == "single-family").sum() <= max_single_family,
    }
    return [name for name, passed in rules.items() if not passed]


def set_up(lots, land, limit="same", usable=None, cap=True, street_feet=STREET_FEET, max_districts=MAX_DISTRICTS):
    """Turn one version into a problem for the solver. The adopted plan's land and single-family lots set the limits."""
    lots = lots[can_rezone(lots) if usable is None else usable]
    adopted = lots[lots.adopted_zone.notna()]
    blocks = make_blocks(lots)
    return lots, dict(
        blocks=blocks, pairs=neighbors(blocks, land, street_feet), max_acres=adopted.acres.sum(),
        max_single_family=int((adopted.lot_type == "single-family").sum()) if limit == "same" else limit,
        room="room" if cap else "room_no_cap", allowed="allowed" if cap else "allowed_no_cap", max_districts=max_districts,
    )


def search(problem, seed):
    return quick_search(**problem, seed=seed)


def finish(name, lots, problem, starts, street_feet=STREET_FEET):
    """Improve the best starting plan, then score and check it."""
    blocks, room, allowed = problem["blocks"], problem["room"], problem["allowed"]
    start = max((s for s in starts if s), key=lambda s: blocks[room].iloc[s].sum(), default=None)
    plan = solve(**problem, start=start, seconds=SECONDS, workers=WORKERS)
    row = {"version": name, "adopted_room": lots[room][lots.adopted_zone.notna()].sum()}
    if plan is None:
        return row, None
    chosen = lots[pd.Series(group_touching(lots.geometry), index=lots.index).isin(plan.blocks)]
    assert chosen[room].sum() == plan.room
    broken = check(chosen, problem["max_acres"], problem["max_single_family"], allowed, street_feet, problem["max_districts"])
    row |= {
        "best_room": plan.room, "times_adopted": round(plan.room / row["adopted_room"], 2),
        "most_it_could_be": round(plan.best_possible), "acres": round(chosen.acres.sum(), 1), "lots": len(chosen),
        "homes_allowed": chosen[allowed].sum(), "homes_now": chosen.homes_now.sum(),
        "single_family_lots": (chosen.lot_type == "single-family").sum(), "rules_broken": ", ".join(broken),
    }
    return row, chosen


def versions(lots):
    base = can_rezone(lots)
    yield "Main result", {}
    for limit in (100, 250, 500, None):
        yield f"Up to {limit} single-family lots" if limit else "Any number of single-family lots", dict(limit=limit)
    yield "No 30-home limit per lot", dict(cap=False)
    yield "No commercial lots", dict(usable=base & (lots.lot_type != "commercial"))
    yield "Harvard Street included", dict(usable=lots.lot_type != OFF_LIMITS)
    yield "Lots with estimated home counts left out", dict(usable=base & ~lots.homes_estimated)
    yield "Lots over five acres left out", dict(usable=base & (lots.acres <= 5))
    yield "At most three districts", dict(max_districts=3)
    yield "Blocks connect across 100 feet, not 160", dict(street_feet=100)


if __name__ == "__main__":
    lots, land = load()
    problems = [(name, options, *set_up(lots, land, **options)) for name, options in versions(lots)]
    with ProcessPoolExecutor(AT_ONCE * WORKERS - 1) as pool:
        starts = [[pool.submit(search, problem, seed) for seed in range(SEARCHES)] for *_, problem in problems]
        starts = [[job.result() for job in jobs] for jobs in starts]
    with ProcessPoolExecutor(AT_ONCE) as pool:
        jobs = [pool.submit(finish, name, usable, problem, found, options.get("street_feet", STREET_FEET))
                for (name, options, usable, problem), found in zip(problems, starts)]
        results = [job.result() for job in jobs]
    table = pd.DataFrame([row for row, _ in results])
    RESULTS.mkdir(exist_ok=True)
    table.to_csv(RESULTS / "scenarios.csv", index=False)
    main = results[0][1]
    main.to_file(PROCESSED / "optimized_plan.gpkg", driver="GPKG")
    main[["lot_id"]].to_csv(RESULTS / "optimized_lots.csv", index=False)
    print(table.to_string(index=False))
