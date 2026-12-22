"""Download Brookline's town tax records and adopted districts from MassGIS.

The third input, 46_BROOKLINE_detail.zip, is downloaded by hand from mass.gov (see README).
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

RAW = Path(__file__).parents[1] / "data" / "raw"
ATLAS = "https://services1.arcgis.com/hGdibHYSPO59RG1h/arcgis/rest/services/MBTA_Communities_3A_District_Atlas/FeatureServer"
RAIL = "https://arcgisserver.digital.mass.gov/arcgisserver/rest/services/AGOL/MBTA_Rapid_Transit/FeatureServer/4"
TAX = "https://arcgisserver.digital.mass.gov/arcgisserver/rest/services/AGOL/L3Parcels_feature_service/FeatureServer/0"
PAGE = 2000


def query(url: str, **params) -> dict:
    response = requests.get(f"{url}/query", params={"f": "json", "returnGeometry": "false", **params}, timeout=60)
    response.raise_for_status()
    result = response.json()
    if "error" in result:
        raise RuntimeError(result["error"])
    return result


def fetch(url: str, where: str, fields: str) -> pd.DataFrame:
    total = query(url, where=where, returnCountOnly="true")["count"]

    def page(offset):
        return query(url, where=where, outFields=fields, orderByFields="OBJECTID",
                     resultOffset=offset, resultRecordCount=PAGE)["features"]

    with ThreadPoolExecutor(4) as pool:
        rows = [f["attributes"] for features in pool.map(page, range(0, total, PAGE)) for f in features]
    table = pd.DataFrame(rows)
    assert len(table) == total and table.OBJECTID.is_unique, f"expected {total} rows, got {len(table)}"
    return table


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    # Owner names are left out on purpose: the analysis doesn't need them
    tables = {
        "tax_records.csv": (TAX, "TOWN_ID=46", "OBJECTID,LOC_ID,PROP_ID,USE_CODE,UNITS,YEAR_BUILT,BLD_AREA,LAND_VAL,BLDG_VAL,TOTAL_VAL"),
        "adopted_lots.csv": (f"{ATLAS}/1", "MUNI='Brookline'", "OBJECTID,LOC_ID,ZONECOD,PRCL_SF,TTL_E_L,F_L_M__,RB_RSDN"),
        "adopted_districts.csv": (f"{ATLAS}/0", "MUNI='Brookline'",
                                  "OBJECTID,ZONECOD,ZONENAM,ACRS_CM,STORIES,FAR,LOTCOV,OSRQ_PC,PRKNPDU,MFUC_DIST"),
    }
    for name, args in tables.items():
        table = fetch(*args)
        table.to_csv(RAW / name, index=False)
        print(f"{name}: {len(table):,} rows")

    params = {"where": "LINE='GREEN'", "outFields": "ROUTE", "outSR": 4326, "f": "geojson"}
    response = requests.get(f"{RAIL}/query", params=params, timeout=60)
    response.raise_for_status()
    (RAW / "green_line.geojson").write_text(response.text, encoding="utf-8")
    print("green_line.geojson: saved")
