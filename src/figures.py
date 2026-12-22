"""Draw the map of both plans and the chart of the single-family tradeoff."""

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd
import requests

from blocks import can_rezone
from scenarios import PROCESSED, RESULTS, ROOT, load

FIGURES = ROOT / "figures"
STATIONS = "https://arcgisserver.digital.mass.gov/arcgisserver/rest/services/AGOL/MBTA_Rapid_Transit/FeatureServer/0/query"
BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e7e7e7"
plt.rcParams.update({"font.family": "sans-serif", "text.color": INK, "svg.fonttype": "none"})


def stations(land):
    west, south, east, north = land.to_crs(4326).total_bounds
    params = {"where": "1=1", "geometry": f"{west},{south},{east},{north}", "geometryType": "esriGeometryEnvelope",
              "inSR": 4326, "outSR": 4326, "outFields": "*", "f": "geojson"}
    response = requests.get(STATIONS, params=params, timeout=60)
    response.raise_for_status()
    return gpd.GeoDataFrame.from_features(response.json()["features"], crs=4326).to_crs(land.crs)


def draw_map(lots, land):
    adopted = lots[can_rezone(lots) & lots.adopted_zone.notna()]
    best = lots[lots.lot_id.isin(pd.read_csv(RESULTS / "optimized_lots.csv").lot_id)]
    stops = stations(land)
    west, south, east, north = pd.concat([adopted, best]).total_bounds
    fig, axes = plt.subplots(1, 2, figsize=(13, 6.3))
    for ax, plan, color, name in [(axes[0], adopted, BLUE, "Brookline's adopted plan"), (axes[1], best, ORANGE, "Optimized plan")]:
        land.plot(ax=ax, color="#f0f0f0", edgecolor="white", linewidth=0.15)
        plan.plot(ax=ax, color=color)
        stops.plot(ax=ax, color=INK, edgecolor="white", linewidth=1, markersize=34, zorder=5)
        ax.set(xlim=(west - 250, east + 250), ylim=(south - 250, north + 250))
        ax.set_axis_off()
        ax.set_title(f"{name}\n", loc="left", fontsize=14, fontweight="bold")
        ax.text(0, 1.012, f"Room for {plan.room.sum():,.0f} more homes on {plan.acres.sum():.0f} acres",
                transform=ax.transAxes, fontsize=12, color=MUTED)
    fig.text(0.01, 0.005, "Dots are rapid transit stations. Both plans are scored with the same building rules, and leave out civic sites, "
             "care homes, affordable housing\nand Harvard Street. Room is what zoning could allow, not a forecast. "
             "Data: EOHLC, MassGIS, Town of Brookline.", fontsize=9.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(FIGURES / "plan_map.png", dpi=170, facecolor="white")


def draw_tradeoff():
    table = pd.read_csv(RESULTS / "scenarios.csv")
    curve = table[table.version.str.contains("Main|to 100|to 250")].sort_values("single_family_lots")
    adopted = table.adopted_room[0]
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    ax.plot(curve.single_family_lots, curve.best_room, color=ORANGE, linewidth=2, marker="o", markersize=8, markeredgecolor="white")
    ax.plot(curve.single_family_lots.iloc[0], adopted, color=BLUE, marker="o", markersize=10, markeredgecolor="white", linestyle="")
    for row in curve.itertuples():
        ax.annotate(f"{row.best_room:,}", (row.single_family_lots, row.best_room), xytext=(8, -14), textcoords="offset points", fontsize=10)
    ax.annotate(f"Brookline's adopted plan: {adopted:,.0f}", (curve.single_family_lots.iloc[0], adopted),
                xytext=(11, -4), textcoords="offset points", fontsize=10.5,
                bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
    ax.annotate("Optimized plans", (65, 6880), xytext=(-6, 10), textcoords="offset points", fontsize=10.5, ha="right")
    ax.set(ylim=(0, 10000), xlim=(0, 200))
    ax.set_xlabel("Single-family lots included in the plan", color=MUTED)
    ax.set_ylabel("Room for more homes", color=MUTED)
    ax.yaxis.set_major_formatter("{x:,.0f}")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=MUTED, length=0)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#c2c2c2")
    ax.set_title("More than twice the room with the same number of single-family lots", loc="left", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(FIGURES / "single_family_tradeoff.png", dpi=170, facecolor="white")


if __name__ == "__main__":
    FIGURES.mkdir(exist_ok=True)
    draw_map(*load())
    draw_tradeoff()
