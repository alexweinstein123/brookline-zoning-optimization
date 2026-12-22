# Brookline zoning optimization

Massachusetts requires towns with MBTA service to allow apartment buildings near transit. Brookline met the rule with a plan covering mostly land that already has apartments. This project asks: **with the same amount of land and the same building rules, which blocks would leave the most room for new homes?**

![Map of Brookline's adopted plan and the optimized plan](figures/plan_map.png)

## Result

| | Adopted plan | Optimized plan |
|---|---|---|
| Land | 144 acres | 144 acres |
| Single-family lots included | 31 | 31 |
| **Room for more homes** | **1,981** | **4,722** |

The optimized plan has about 2.4 times the room. The solver shows that no plan under these rules could have room for more than 4,842, so this one is within 3% of the best possible.

Including more single-family lots adds more room, up to about 8,700 homes:

![Room for homes by number of single-family lots](figures/single_family_tradeoff.png)

## How it works

1. **Score each lot.** Room is the number of homes zoning would allow, minus the homes already there. The allowed number uses the state's own formula, rebuilt in Python. It matches the state's count on all 662 lots in Brookline's plan.
2. **Group lots into blocks** and find which blocks face each other across a street.
3. **Choose blocks with an integer program** (OR-Tools CP-SAT). Simulated annealing finds a starting plan, and the solver improves it and measures how far it could be from the best.

Every plan has to meet the state's rules (760 CMR 72.00):

- At least 6,990 homes allowed, on at least 41 acres
- At least half the land in one connected district
- No district smaller than five acres
- Within half a mile of transit

Connected districts are the hard part. Each district has a starting block that sends out one unit of flow per acre, and flow only moves between chosen, neighboring blocks.

## Does the result hold up?

| Version | Adopted | Optimized | Ratio |
|---|---|---|---|
| Main result | 1,981 | 4,722 | 2.4 |
| No 30-home limit per lot | 2,788 | 6,340 | 2.3 |
| No commercial lots | 1,811 | 3,804 | 2.1 |
| Harvard Street included | 1,981 | 5,051 | 2.5 |
| Lots with uncertain home counts left out | 1,973 | 4,512 | 2.3 |
| At most three districts | 1,981 | 4,132 | 2.1 |
| Blocks connect across 100 feet, not 160 | 1,981 | 4,185 | 2.1 |

All versions are in [results/scenarios.csv](results/scenarios.csv).

## Limits

- **Room is not a forecast.** It's what zoning could allow. Most lots wouldn't be rebuilt, and the state's rule is about zoning, not producing homes.
- **More room wasn't necessarily Brookline's goal.** The adopted plan meets the state's requirement. This doesn't measure cost, displacement, design or public support.
- **Both plans use one common building rule** (3.5 stories, floor area ratio 1.5). Some adopted districts allow more. Under its own rules, the adopted plan has room for 2,277 homes on the same lots.
- **The 30-home limit per lot was worked out from the state's data,** not read from the zoning bylaw.
- **Left out of both plans:** civic, religious and care sites, public housing, and lots with a Harvard Street address, since Brookline rezoned that street separately in 2023.
- Home counts come from town tax records. Hotel rooms and care beds aren't counted as homes.

## Run it

Download Brookline's land file (`46_BROOKLINE_detail.zip`) from the state's [compliance model page](https://www.mass.gov/info-details/mbta-communities-compliance-model-components) into `data/raw/`. Then:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python src/download.py
.venv/Scripts/python src/build_lots.py
.venv/Scripts/python src/scenarios.py
.venv/Scripts/python src/figures.py
.venv/Scripts/python -m pytest
```

`scenarios.py` takes about three minutes. The solver has a time limit, so totals can shift slightly between runs.

## Data

- Land file and unit capacity formula: Massachusetts Executive Office of Housing and Livable Communities
- Adopted districts, property tax parcels and transit stations: MassGIS
