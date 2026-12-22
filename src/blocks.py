"""Group lots into city blocks and work out which blocks face each other across a street."""

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

FEET = 0.3048
STREET_FEET = 160  # Beacon Street, the widest street Brookline's adopted plan crosses
OFF_LIMITS = "civic, care or affordable housing"


def group_touching(shapes: gpd.GeoSeries, gap_feet: float = 0) -> np.ndarray:
    """Label shapes so that any two within the gap share a label."""
    shapes = shapes.reset_index(drop=True)
    a, b = shapes.sindex.query(shapes, predicate="dwithin", distance=gap_feet * FEET)
    graph = coo_matrix((np.ones(len(a)), (a, b)), shape=(len(shapes), len(shapes)))
    return connected_components(graph, directed=False)[1]


def can_rezone(lots: gpd.GeoDataFrame) -> pd.Series:
    """Leave out civic sites, care homes and affordable housing, and Harvard Street, which got its own new zoning in 2023."""
    return (lots.lot_type != OFF_LIMITS) & ~lots.address.fillna("").str.contains("HARVARD ST,")


def make_blocks(usable: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Lots that touch are one block. Streets aren't lots, so they separate the blocks."""
    usable = usable.assign(block=group_touching(usable.geometry), single_family=usable.lot_type == "single-family")
    blocks = usable.dissolve("block", aggfunc={
        "acres": "sum", "allowed": "sum", "room": "sum", "allowed_no_cap": "sum", "room_no_cap": "sum",
        "homes_now": "sum", "single_family": "sum", "lot_id": "size",
    })
    return blocks.rename(columns={"lot_id": "lots"}).sort_index()


def neighbors(blocks: gpd.GeoDataFrame, land: gpd.GeoDataFrame, street_feet: float = STREET_FEET) -> list[tuple[int, int]]:
    """Pairs of blocks within a street's width of each other, with no other lot in between."""
    shapes = blocks.geometry.reset_index(drop=True)
    a, b = shapes.sindex.query(shapes, predicate="dwithin", distance=street_feet * FEET)
    a, b = a[a < b], b[a < b]
    gaps = shapely.shortest_line(shapes.values[a], shapes.values[b])
    # Trim the ends so a gap line doesn't count as crossing the two lots it connects
    trimmed = [shapely.ops.substring(g, 0.02, 0.98, normalized=True) for g in gaps]
    blocked = set(land.sindex.query(np.array(trimmed), predicate="intersects")[0])
    return [(int(i), int(j)) for n, (i, j) in enumerate(zip(a, b)) if n not in blocked]
