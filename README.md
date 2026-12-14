# Meteobase

Precipitation raster generation pipeline for hydrological modelling. Combines ground-based weather station data (KNMI, DWD) with KNMI radar data to produce gridded precipitation fields at two spatial resolutions via kriging with external drift (KED).

---

## Overview

The pipeline runs in five stages:

```text
1. Download        — fetch station data from KNMI and DWD APIs
2. Radar prep      — reproject HDF5 radar images to Dutch RD grid
3. Spike correction— detect and correct radar beam artefacts ("spokes")
4. Kriging         — merge station + radar into gridded NetCDF output
5. Validation      — compare annual precipitation maps before/after correction
```

Two resolution variants run in parallel throughout:

- **hires** — 804 × 748 pixels at ~1 km resolution
- **lores** — 277 × 277 pixels at ~2.5–5 km resolution

---

## Repository structure

```text
Meteobase/
├── locaties/                          # Grid definitions, station lists, shapefiles
│   ├── cells_hires_RD_all.dat         # Land cell coordinates, high-res RD grid
│   ├── cells_lores_RD_all.dat         # Land cell coordinates, low-res RD grid
│   ├── dagstations_*.csv / uurstations_*.csv  # Station metadata (NL + DE)
│   ├── radars.csv                     # Radar site metadata
│   └── *.dat  (azimap, distmap, ...)  # Azimuth/distance/clutter/spoke maps
│
├── scripts/
│   ├── preprocessing_stations/        # Stage 1 – download and load station data
│   ├── preprocessing_radar/           # Stage 2 – radar reprojection and conversion
│   ├── preprocessing_corrections/     # Stage 3 – spoke artefact correction
│   ├── postprocessing/                # Header modifications on output files
│   └── checks/                        # Stage 5 – validation and comparison maps
│
├── kriging_hires.R                    # Stage 4 – kriging, high resolution
├── kriging_lores.R                    # Stage 4 – kriging, low resolution
├── newlandmask_hires.R                # Regenerate land mask (hires)
└── newlandmask_lores.R                # Regenerate land mask (lores)
```

---

## Pipeline stages

### Stage 1 — Download station data (`scripts/preprocessing_stations/`)

| Script | Language | Description |
|---|---|---|
| `download_dagwaarden.py` | Python | Daily precipitation from KNMI API |
| `download_uurwaarden.py` | Python | Hourly precipitation from KNMI API; converts WGS84 → RD |
| `download_DWD.py` | Python | Unpacks and converts DWD hourly/daily precipitation ZIP files (ZIP → text); the ZIP files must be downloaded by hand from DWD Open Data (see Data sources) |
| `DWD2RD.py` | Python | Converts DWD station coordinates WGS84 → RD (pyproj) |
| `dagstations_toDB.py` | Python | Loads daily station files into SQLite database |
| `uurstations_toDB.py` | Python | Loads hourly station files into SQLite database |

German station IDs are offset (+100 000 hourly / +200 000 daily) to avoid collisions with Dutch IDs.

**Outputs:** SQLite databases (`YYYY_dagwaarden.db`, `YYYY_uurwaarden.db`).

---

### Stage 2 — Radar preprocessing (`scripts/preprocessing_radar/`)

Raw KNMI radar data arrive as 3-hourly HDF5 files (`RAD_NL25_RAC_03H_*.h5`, 700 × 765 pixels in a stereographic projection).

Key scripts:

| Script | Description |
|---|---|
| `read_project_radardata_hires/lores.R` | Reprojects HDF5 images from radar projection to RD; writes cell matrix (rows = time, cols = grid cells) |
| `convert3to1_2_hires/lores.R` | Interpolates 3-hourly → 1-hourly values |
| `combine_monthly_files_hires/lores.R` | Concatenates monthly matrices into annual files |
| `merge_radar_at_stations.R` | Extracts radar values at station locations for bias analysis |
| `detect_spokes_hires/lores.R` | Flags spoke artefacts in the radar time series |

**Outputs:** Annual matrix files (`YYYY_data_01h_M.dat`), datetime index files.

---

### Stage 3 — Spoke correction (`scripts/preprocessing_corrections/`)

Radar beams from De Bilt and Den Helder produce radial stripe artefacts. The correction scripts:

1. Build a clutter mask (pixels exceeding 1.15× local mean or > 2000 mm/yr within a search radius).
2. Define manual azimuth bands for each radar per year.
3. Compute a correction factor = median(neighbours) / median(spoke pixels) for each band.
4. Apply factors in-place to the annual precipitation matrix.

**Outputs:** Correction factor tables (`spokestats_YYYY_*.dat`), before/after ASCII grids and PNG maps.

---

### Stage 4 — Kriging (`kriging_hires.R` / `kriging_lores.R`)

Performs kriging with external drift (KED), using radar as the drift variable and ground station observations as the primary variable.

Decision logic (8-condition binary tree):

| Radar | Stations | Method |
|---|---|---|
| Available | Available | KED |
| Available | None | Radar only |
| None | Available | IDW interpolation |
| None | None | No-data flag |
| Kriging fails | — | Fallback to IDW or radar-only |

**Inputs:** SQLite station database, monthly radar matrix, `cells_hires_RD_all.dat`.  
**Outputs:** Monthly NetCDF files with gridded precipitation (`daily_precip` variable, units 0.1 mm), PNG diagnostics.

---

### Stage 5 — Validation (`scripts/checks/`)

| Script | Description |
|---|---|
| `analyse_output.R` | Annual precipitation sum maps from NetCDF output; extracts daily maxima |
| `compare_mbmaps.R` | Three-panel PNG: uncorrected | corrected | difference per year |
| `compare_spokes.R` | Same comparison for an earlier correction version |

---

## Data formats

| Format | Role | Dimensions |
|---|---|---|
| HDF5 (`.h5`) | Raw KNMI radar images | 700 × 765 (radar projection) |
| CSV matrix (`.dat`) | Intermediate time × cell arrays | rows = timesteps, cols = grid cells |
| SQLite (`.db`) | Station metadata + precipitation time series | — |
| ASCII grid (`.asc`) | Intermediate and diagnostic maps | 804 × 748 / 277 × 277 |
| NetCDF4 (`.nc`) | Final kriged precipitation grids | grid + time |
| PNG | Diagnostic visualisations | — |

---

## Dependencies

**Python** (≥ 3.x):

- `pyproj` — coordinate transformations (WGS84 ↔ RD)
- `urllib`, `sqlite3`, `zipfile` — standard library

**R** (4.1, defined in `pixi.toml`):

- `sp`, `gstat` — spatial data and kriging
- `raster` — grid operations
- `ncdf4` — NetCDF read/write
- `hdf5r` — HDF5 radar file reading
- `RSQLite` — station database access
- `bigmemory`, `nnls` — 3-hour to 1-hour radar conversion
- `fields` — plotting (`image.plot()`)

The environment also contains tooling for VS Code and Jupyter: `IRkernel`,
`languageserver`, `jsonlite`, `tidyverse`.

**Missing from the environment:** two packages that the scripts load are not
on conda-forge, so pixi cannot install them.

- `spectralGP` — loaded with `require()` in `kriging_hires.R`,
  `functions/corrections.R`, `preprocessing_radar/detect_spokes_hires.R`, the
  lores versions and `checks/compare_*.R`. `require()` only warns when a
  package is missing, so the scripts keep running. The kriging calls
  `image.plot()`, which needs `fields`; load `fields` explicitly with
  `library(fields)`.
- `h5r` — used by the lores radar reader and by `readRadarImageData()` in
  `newlandmask_*.R`. The hires radar reader uses `hdf5r`.

For the R environment and VS Code, see [README-pixi.md](README-pixi.md).

---

## Data sources

| Source | Data | Access |
|---|---|---|
| [KNMI](https://www.knmi.nl) | Dutch station data (daily + hourly) | HTTP API |
| [DWD](https://www.dwd.de) | German station data (hourly + daily) | Open Data, ZIP files per station: [hourly](https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/precipitation/historical/), [daily](https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/daily/more_precip/historical/) |
| KNMI Radar | 3-hourly composite radar (RAD_NL25) | HDF5 files (local/network path) |

Station and radar data are open data with an attribution requirement: KNMI datasets
are published under the licence stated per dataset on the
[KNMI Data Platform](https://dataplatform.knmi.nl/) (mostly CC BY 4.0); DWD data are
CC BY 4.0 ([terms of use](https://opendata.dwd.de/climate_environment/CDC/Terms_of_use.txt)).
The station lists in `locaties/` are derived from these sources. Raw station and radar
data are not part of this repository; the scripts in `scripts/download_data/` fetch them.

---

## Licence

Copyright © HKV and Het Waterschapshuis. Contact: Ruud Hurkmans (hurkmans@hkv.nl).

This repository is free software: you can redistribute it and/or modify it under the
terms of the [GNU General Public License](LICENSE) as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later version
(GPL-3.0-or-later). This includes the derived grids and factors in `locaties/` and
`spaken/`.

This program is distributed in the hope that it will be useful, but WITHOUT ANY
WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A
PARTICULAR PURPOSE. See the GNU General Public License for more details.

Exception: `scripts/gabella_filter.py` is a port of `filter_gabella` from
[wradlib](https://github.com/wradlib/wradlib); the parts derived from wradlib remain
under the MIT licence, whose notice is included in that file.
