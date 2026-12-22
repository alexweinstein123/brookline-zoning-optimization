# Brookline zoning optimization

Under the same state rules, which lots could Brookline have zoned to make room for the most new homes near transit?

**Status:** in progress. Lots are scored; the optimization isn't built yet.

## Data

| File | Source |
|---|---|
| `46_BROOKLINE_detail.zip` | [MBTA Communities compliance model components](https://www.mass.gov/info-details/mbta-communities-compliance-model-components), downloaded by hand into `data/raw/` |
| Adopted lots and districts | MassGIS, MBTA Communities 3A District Atlas |
| Town tax records | MassGIS property tax parcels |

## Run it

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python src/download.py
.venv/Scripts/python src/build_lots.py
.venv/Scripts/python -m pytest
```

Output: `data/processed/scored_lots.gpkg` (for ArcGIS Pro) and `scored_lots.csv`.
