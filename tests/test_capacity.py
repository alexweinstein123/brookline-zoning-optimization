import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "src"))

from build_lots import LOT_CAP, homes_per_lot, load, lot_type, north_of_d_line  # noqa: E402
from blocks import OFF_LIMITS  # noqa: E402
from capacity import ZoningRules, homes_allowed  # noqa: E402

RAW = ROOT / "data" / "raw"
needs_data = pytest.mark.skipif(not (RAW / "adopted_lots.csv").exists(), reason="run src/download.py first")
RULES = ZoningRules(stories=3.5, floor_area_ratio=1.5, lot_coverage=0.65, open_space=0.10, parking_per_home=1)


@needs_data
def test_matches_the_state_on_every_adopted_lot():
    lots = pd.read_csv(RAW / "adopted_lots.csv")
    districts = pd.read_csv(RAW / "adopted_districts.csv").set_index("ZONECOD")
    land, _, _ = load()
    shapes = lots[["LOC_ID"]].merge(land[["LOC_ID", "geometry"]], on="LOC_ID", how="left").geometry
    ours = []
    for lot, north in zip(lots.itertuples(), north_of_d_line(gpd.GeoSeries(shapes, crs=land.crs))):
        d = districts.loc[lot.ZONECOD]
        cap = LOT_CAP if north else float("inf")
        ours.append(homes_allowed(lot.PRCL_SF, lot.TTL_E_L, ZoningRules(d.STORIES, d.FAR, d.LOTCOV, d.OSRQ_PC, d.PRKNPDU, cap)))
    assert len(lots) == 662
    assert ours == lots.F_L_M__.tolist()


@needs_data
def test_land_file_matches_the_official_minimum_land_area():
    land, _, _ = load()
    acres = (land.SQFT - land.Tot_Exclud).clip(lower=0).sum() / 43560
    assert round(acres * 0.015) == 41  # 1.5% of developable land, 760 CMR 72.12


def test_worked_example():
    # 10,000 sq ft: 2,000 open space, 3,600 parking, 4,400 building x 3.5 stories = 15.4 homes
    assert homes_allowed(10_000, 0, RULES) == 15


def test_lot_too_small_for_three_homes_gets_none():
    assert homes_allowed(1_500, 0, RULES) == 0


def test_fully_excluded_lot_gets_none():
    assert homes_allowed(10_000, 10_000, RULES) == 0


def test_hotel_rooms_are_not_homes_and_condos_add_up():
    tax = pd.DataFrame({
        "LOC_ID": ["hotel", "condo", "condo", "condo"], "PROP_ID": ["1", "2", "3", "3"], "USE_CODE": ["300", "102", "102", "102"],
        "UNITS": [264, 1, 1, 1], "YEAR_BUILT": 1990, "TOTAL_VAL": 1, "BLD_AREA": 1,
    })
    assert homes_per_lot(tax).set_index("LOC_ID").homes_now.to_dict() == {"hotel": 0, "condo": 2}


def test_blank_tax_record_is_unknown_not_zero():
    tax = pd.DataFrame({"LOC_ID": ["a"], "PROP_ID": ["1"], "USE_CODE": [None], "UNITS": [0], "YEAR_BUILT": 1900, "TOTAL_VAL": 1, "BLD_AREA": 1})
    assert homes_per_lot(tax).empty


@pytest.mark.parametrize("codes, expected", [
    ("101", "single-family"), ("102, 325", "apartments, condos or mixed use"), ("325", "commercial"),
    ("337", "vacant or parking"), ("960", OFF_LIMITS), ("013", "apartments, condos or mixed use"),
    ("114", OFF_LIMITS), ("093", OFF_LIMITS),
])
def test_lot_type(codes, expected):
    assert lot_type(codes) == expected
