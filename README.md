# Brookline zoning optimization

Massachusetts requires towns with MBTA service to allow apartment buildings near transit. Brookline met the rule with a plan covering mostly land that already has apartments. This project asks: **with the same amount of land and the same building rules, which blocks would leave the most room for new homes?**

**[Explore the interactive map](https://alexweinstein123.github.io/brookline-zoning-optimization/)** or read the [two-page memo](memo/brookline_zoning_memo.pdf).

![Map of Brookline's adopted plan and the optimized plan](figures/plan_map.png)

## Result

| | Adopted plan | Optimized plan |
|---|---|---|
| Land | 142 acres | 142 acres |
| Single-family lots included | 31 | 31 |
| Commercial land included | 4 acres | 34 acres |
| **Room for more homes** | **2,016** | **5,747** |

The optimized plan has about 2.9 times the room. The solver shows that no plan under these rules could have room for more than 6,081, so this one is within 6% of the best possible.

Much of the gain comes from commercial land along Route 9 and in Brookline Village. With no commercial lots in either plan, the optimized plan still has about 2.3 times the room.

Including more single-family lots adds more room, up to about 9,000 homes:

![Room for homes by number of single-family lots](figures/single_family_tradeoff.png)

## How it works

1. **Score each lot.** Room is the number of homes zoning would allow, minus the homes already there. The allowed number uses the state's own formula, rebuilt in Python. It matches the state's count on all 662 lots in Brookline's plan.
2. **Group lots into blocks** and find which blocks face each other across a street.
3. **Choose blocks with an integer program** (OR-Tools CP-SAT). Simulated annealing finds a starting plan from several random starts. The solver improves the best one and measures how far it could be from the best possible.

Every plan has to meet the state's rules (760 CMR 72.00):

- At least 6,990 homes allowed, on at least 41 acres
- At least half the land in one connected district
- No district smaller than five acres
- Within half a mile of transit

Connected districts are the hard part. Each district has a starting block that sends out one unit of flow per acre, and flow only moves between chosen, neighboring blocks.

## Does the result hold up?

| Version | Adopted | Optimized | Ratio |
|---|---|---|---|
| Main result | 2,016 | 5,747 | 2.9 |
| No 30-home limit on any lot | 2,770 | 6,431 | 2.3 |
| No commercial lots | 1,846 | 4,159 | 2.3 |
| Harvard Street included | 2,016 | 6,110 | 3.0 |
| Lots over five acres left out | 2,016 | 5,382 | 2.7 |
| Lots with estimated home counts left out | 2,008 | 5,783 | 2.9 |
| At most three districts | 2,016 | 5,162 | 2.6 |
| Blocks connect across 100 feet, not 160 | 2,016 | 5,346 | 2.7 |

All versions are in [results/scenarios.csv](results/scenarios.csv).

## Limits

- **Room is not a forecast.** It's what zoning could allow. Most lots wouldn't be rebuilt, and the state's rule is about zoning, not producing homes.
- **More room wasn't necessarily Brookline's goal.** The adopted plan meets the state's requirement. This doesn't measure cost, displacement, design or public support.
- **Both plans use one common building rule** (3.5 stories, floor area ratio 1.5). Some adopted districts allow more. Under its own rules, the adopted plan has room for 2,257 homes on the same lots.
- **The optimized plan would rezone shops and offices.** That could cost the town businesses and tax revenue, which this doesn't measure.
- **Existing buildings aren't considered.** One 13-acre condo complex makes up 816 of the 5,747 homes, and condos are hard to redevelop.
- **Lots north of the D Line are limited to 30 homes,** from Brookline's limit of 30,000 square feet of building per lot (zoning bylaw 5.06.4.o). The state counts 1,000 square feet per home.
- **Left out of both plans:** civic and religious sites, care homes, public and affordable housing, and lots with a Harvard Street address. Brookline gave Harvard Street its own zoning in the same 2023 vote.
- **Home counts come from town tax records.** Hotel rooms and care beds aren't counted as homes. Where a building has more than 5,000 square feet per recorded home, homes are estimated from its size.

## Run it

Download Brookline's land file (`46_BROOKLINE_detail.zip`) from the state's [compliance model page](https://www.mass.gov/info-details/mbta-communities-compliance-model-components) into `data/raw/`. Then:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python src/download.py
.venv/Scripts/python src/build_lots.py
.venv/Scripts/python src/scenarios.py
.venv/Scripts/python src/figures.py
.venv/Scripts/python src/web_map.py
.venv/Scripts/python -m pytest
```

`scenarios.py` takes about five minutes. The solver has a time limit, so totals can shift slightly between runs.

## Data

- Land file and unit capacity formula: Massachusetts Executive Office of Housing and Livable Communities
- Adopted districts, property tax parcels, transit stations and lines: MassGIS
- Zoning rules: Brookline Special Town Meeting, November 14, 2023, Article 1
