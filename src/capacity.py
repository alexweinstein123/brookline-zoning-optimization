"""The state's formula for how many homes zoning allows on a lot.

Follows the EOHLC MBTA Communities Compliance Model (v1.5, August 2024), "District" worksheets.
"""

import math
from dataclasses import dataclass

SQFT_PER_HOME = 1000  # the state assumes 1,000 sq ft of building per home
MIN_OPEN_SPACE = 0.20  # at least 20% of every lot is treated as open space


@dataclass(frozen=True)
class ZoningRules:
    stories: float
    floor_area_ratio: float
    lot_coverage: float
    open_space: float
    parking_per_home: float
    max_homes_per_lot: float = math.inf


def parking_share(spaces_per_home: float) -> float:
    """Share of the lot, after open space, that the state sets aside for parking."""
    for limit, share in [(0, 0.0), (0.5, 0.30), (1, 0.45), (1.25, 0.55), (1.5, 0.60)]:
        if spaces_per_home <= limit:
            return share
    return 0.65


def homes_allowed(lot_sqft: float, excluded_sqft: float, rules: ZoningRules) -> int:
    """Homes the zoning allows on one lot: the smallest of the state's limits."""
    if lot_sqft - excluded_sqft <= 0:
        return 0

    open_space = max(excluded_sqft / lot_sqft, rules.open_space, MIN_OPEN_SPACE) * lot_sqft
    footprint = (lot_sqft - open_space) * (1 - parking_share(rules.parking_per_home))
    by_building = footprint * rules.stories / SQFT_PER_HOME
    if by_building > 3:
        by_building = math.floor(by_building)
    elif by_building > 2.5:
        by_building = 3
    else:
        by_building = 0

    limit = min(
        by_building,
        lot_sqft * rules.lot_coverage * rules.stories / SQFT_PER_HOME,
        lot_sqft * rules.floor_area_ratio / SQFT_PER_HOME,
        rules.max_homes_per_lot,
    )
    if limit < 2.5:  # under three homes isn't multi-family housing
        return 0
    if limit < 3:
        return 3
    return math.floor(limit + 0.5)  # Excel rounds halves up; Python's round() doesn't
