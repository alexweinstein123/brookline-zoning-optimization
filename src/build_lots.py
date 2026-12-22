"""Score every developable Brookline lot near transit: homes allowed minus homes already there."""

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from blocks import OFF_LIMITS
from capacity import SQFT_PER_HOME, ZoningRules, homes_allowed

DATA = Path(__file__).parents[1] / "data"
RAW, PROCESSED = DATA / "raw", DATA / "processed"
SQFT_PER_ACRE = 43560

# One rule for every lot, so plans differ only in location. These are the adopted M-1.5 district rules.
BASE = dict(stories=3.5, floor_area_ratio=1.5, lot_coverage=0.65, open_space=0.10, parking_per_home=1)
LOT_CAP = 30  # 30,000 sq ft of building per lot, north of the D Line only (zoning bylaw 5.06.4.o.2.b)

# The town's UNITS field counts rooms or beds for these: hotels, inns, nursing homes, hospitals
NOT_HOMES = {"300", "301", "302", "304", "305"}
# Homes on lots with no tax record, from the use code in the state's land file
HOMES_BY_CODE = {"101": 1, "104": 2, "105": 3}
UNDEVELOPABLE = {"132", "392"}
MAX_SQFT_PER_HOME = 5000  # more building than this per recorded home means the record is missing homes


def lot_type(codes: str) -> str:
    """Group a lot by its state use codes. The first match wins."""
    all_codes = [c.strip()[:3] for c in str(codes).split(",")]
    has = lambda *prefixes: any(c.startswith(prefixes) for c in all_codes)
    if has("9", "09", "114", "304", "305", "35", "14"):
        return OFF_LIMITS
    if has("102", "111", "112", "12", "172", "01", "03"):
        return "apartments, condos or mixed use"
    if has("101"):
        return "single-family"
    if has("104", "105", "108", "109"):
        return "two- or three-family"
    if has("106", "13", "336", "337", "39"):
        return "vacant or parking"
    if has("3", "4"):
        return "commercial"
    return "other"


def homes_per_lot(tax: pd.DataFrame) -> pd.DataFrame:
    """Add up the tax records on each lot (a condo building has one record per condo)."""
    tax = tax.dropna(subset="USE_CODE").drop_duplicates(["LOC_ID", "PROP_ID"])  # no use code means a blank record
    code = tax.USE_CODE.str[:3]
    tax = tax.assign(homes=tax.UNITS.fillna(0).where(~code.isin(NOT_HOMES), 0))
    return tax.groupby("LOC_ID", as_index=False).agg(
        homes_now=("homes", "sum"),
        year_built=("YEAR_BUILT", "max"),
        total_value=("TOTAL_VAL", "sum"),
        building_sqft=("BLD_AREA", "sum"),
        tax_codes=("USE_CODE", lambda s: ", ".join(sorted(set(s)))),
    )


def north_of_d_line(shapes: gpd.GeoSeries) -> np.ndarray:
    """True for lots north of the D Line, which crosses Brookline from west to east."""
    green = gpd.read_file(RAW / "green_line.geojson").to_crs(shapes.crs)
    west, _, east, _ = shapes.total_bounds
    track = shapely.get_coordinates(green[green.ROUTE == "D - Riverside"].geometry)
    track = track[(track[:, 0] > west - 1000) & (track[:, 0] < east + 1000)]
    track = track[track[:, 0].argsort()]
    middle = shapes.representative_point()
    return middle.y.to_numpy() > np.interp(middle.x, track[:, 0], track[:, 1])


def load():
    land = gpd.read_file(f"zip://{RAW / '46_BROOKLINE_detail.zip'}")
    tax = pd.read_csv(RAW / "tax_records.csv", dtype={"USE_CODE": str, "PROP_ID": str})
    adopted = pd.read_csv(RAW / "adopted_lots.csv")
    return land, tax, adopted


def build(land, tax, adopted) -> gpd.GeoDataFrame:
    adopted = adopted.rename(columns={"ZONECOD": "adopted_zone", "F_L_M__": "adopted_allowed", "RB_RSDN": "homes_2021"})
    lots = land.merge(homes_per_lot(tax), on="LOC_ID", how="left").merge(
        adopted[["LOC_ID", "adopted_zone", "adopted_allowed", "homes_2021"]], on="LOC_ID", how="left", validate="1:1"
    )
    lots["codes"] = lots.tax_codes.fillna(lots.UseCodes)
    lots["homes_estimated"] = lots.homes_now.isna()
    lots["homes_now"] = lots.homes_now.fillna(lots.UseCodes.str[:3].map(HOMES_BY_CODE))
    lots["lot_type"] = lots.codes.map(lot_type)
    # One big affordable complex is listed with six homes, for example. Estimate these from building size.
    has_homes = lots.codes.fillna("").str.contains(r"\b(?:102|111|112|114|01\d|03\d)")
    missing = has_homes & (lots.building_sqft > MAX_SQFT_PER_HOME * lots.homes_now.clip(lower=1))
    lots.loc[missing, "homes_now"] = (lots.building_sqft[missing] / SQFT_PER_HOME).round()
    lots["homes_estimated"] |= missing
    lots["developable_acres"] = (lots.SQFT - lots.Tot_Exclud).clip(lower=0) / SQFT_PER_ACRE

    near = lots.TRANSIT == "Y"
    steps = {
        "All lots in Brookline": near | ~near,
        "Near transit (within half a mile)": near,
        "Has developable land": near & (lots.developable_acres > 0),
    }
    steps["Not listed as undevelopable"] = steps["Has developable land"] & ~lots.codes.str[:3].isin(UNDEVELOPABLE)
    steps["Homes there now are known"] = steps["Not listed as undevelopable"] & lots.homes_now.notna()
    for name, keep in steps.items():
        print(f"{name:36}{keep.sum():>7,} lots{lots.ACRES[keep].sum():>8,.0f} acres")
    lost = lots[lots.adopted_zone.notna() & ~keep]
    print(f"Adopted lots dropped: {len(lost)} ({lost.adopted_allowed.sum():.0f} homes allowed)\n")
    lots = lots[keep].copy()

    lots["north_of_d_line"] = north_of_d_line(lots.geometry)
    limited, unlimited = ZoningRules(**BASE, max_homes_per_lot=LOT_CAP), ZoningRules(**BASE)
    lots["allowed"] = [homes_allowed(s, e, limited if north else unlimited)
                       for s, e, north in zip(lots.SQFT, lots.Tot_Exclud, lots.north_of_d_line)]
    lots["allowed_no_cap"] = [homes_allowed(s, e, unlimited) for s, e in zip(lots.SQFT, lots.Tot_Exclud)]
    lots["room"] = (lots.allowed - lots.homes_now).clip(lower=0)
    lots["room_no_cap"] = (lots.allowed_no_cap - lots.homes_now).clip(lower=0)
    lots["adopted_room"] = (lots.adopted_allowed - lots.homes_now).clip(lower=0)

    keep_columns = {"LOC_ID": "lot_id", "Address": "address", "ACRES": "acres", "SQFT": "sqft", "Tot_Exclud": "excluded_sqft"}
    return lots.rename(columns=keep_columns)[[
        "lot_id", "address", "lot_type", "codes", "acres", "developable_acres", "sqft", "excluded_sqft", "year_built",
        "total_value", "homes_now", "homes_estimated", "homes_2021", "allowed", "room", "allowed_no_cap", "room_no_cap", "north_of_d_line",
        "adopted_zone", "adopted_allowed", "adopted_room", "geometry",
    ]]


if __name__ == "__main__":
    lots = build(*load())
    PROCESSED.mkdir(parents=True, exist_ok=True)
    lots.to_file(PROCESSED / "scored_lots.gpkg", driver="GPKG")
    lots.drop(columns="geometry").to_csv(PROCESSED / "scored_lots.csv", index=False)

    summary = lots.groupby("lot_type").agg(lots=("acres", "size"), acres=("acres", "sum"), homes_now=("homes_now", "sum"),
                                           allowed=("allowed", "sum"), room=("room", "sum"))
    print(summary.sort_values("room", ascending=False).round(0).astype(int).to_string())
    print(f"\nHomes estimated on {lots.homes_estimated.sum()} lots with missing records")
    zoned = lots[lots.adopted_zone.notna()]
    print(f"Adopted plan: {len(zoned)} lots, {zoned.acres.sum():.0f} acres, {zoned.homes_now.sum():,.0f} homes now, "
          f"{zoned.adopted_allowed.sum():,.0f} allowed, room for {zoned.adopted_room.sum():,.0f}")
    print(f"Same lots under the one common rule: {zoned.allowed.sum():,} allowed, room for {zoned.room.sum():,.0f}")
