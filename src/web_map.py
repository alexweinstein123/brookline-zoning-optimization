"""Write the lots in both plans to docs/data.js for the interactive map (docs/index.html)."""

import json

import pandas as pd

from blocks import can_rezone
from figures import stations
from scenarios import RESULTS, ROOT, load


def main():
    lots, land = load()
    chosen = set(pd.read_csv(RESULTS / "optimized_lots.csv").lot_id)
    lots = lots[can_rezone(lots)]
    lots = lots.assign(adopted=lots.adopted_zone.notna(), optimized=lots.lot_id.isin(chosen))
    lots = lots[lots.adopted | lots.optimized]

    totals = {}
    for plan in ("adopted", "optimized"):
        included = lots[lots[plan]]
        totals[plan] = {
            "room": int(included.room.sum()), "acres": round(included.acres.sum()), "lots": len(included),
            "homes_now": int(included.homes_now.sum()), "full": int((included.room == 0).sum()),
            "single_family": int((included.lot_type == "single-family").sum()),
            "commercial": round(included.acres[included.lot_type == "commercial"].sum()),
        }

    shapes = lots.assign(
        geometry=lots.geometry.simplify(0.3), address=lots.address.fillna("").map(short_address),
        homes_now=lots.homes_now.astype(int), room=lots.room.astype(int), acres=lots.acres.round(2),
    ).to_crs(4326)
    columns = ["address", "lot_type", "acres", "homes_now", "homes_estimated", "allowed", "room", "adopted", "optimized", "geometry"]
    lot_json = json.loads(shapes[columns].to_json(drop_id=True))
    round_off(lot_json)
    points = [[round(p.y, 6), round(p.x, 6)] for p in stations(land).to_crs(4326).geometry]

    text = "\n".join(f"const {name} = {json.dumps(value, separators=(',', ':'))};"
                     for name, value in [("TOTALS", totals), ("STATIONS", points), ("LOTS", lot_json)])
    (ROOT / "docs" / "data.js").write_text(text + "\n", encoding="utf-8")
    print(f"docs/data.js: {len(lots)} lots, {len(text) / 1e6:.1f} MB")
    print(totals)


def short_address(address):
    """Turn '545 BOYLSTON ST 545, BOYLSTON ST, BROOKLINE, 02445' into '545 Boylston St'."""
    first, street, *_ = [part.strip() for part in address.split(",")] + [""]
    end = first.find(street) + len(street) if street and street in first else len(first)
    return first[:end].title()


def round_off(lots):
    """Six decimals of a degree is about four inches. More just makes the file bigger."""
    def trim(part):
        return [trim(p) for p in part] if isinstance(part[0], (list, tuple)) else [round(x, 6) for x in part]
    for lot in lots["features"]:
        lot["geometry"]["coordinates"] = trim(lot["geometry"]["coordinates"])


if __name__ == "__main__":
    main()
