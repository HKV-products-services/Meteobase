# Meteobase

Processing chain for the Meteobase precipitation grids of the Netherlands. It combines KNMI
weather radar with rain gauge data from KNMI and DWD (Germany) into hourly precipitation
grids at 1 km resolution, using kriging with external drift (KED). The chain was used to
recompute the grids for 2013–2018.

The main entry point is the notebook
[`scripts/Meteobase_generatie.ipynb`](scripts/Meteobase_generatie.ipynb), which runs the
whole chain step by step, with checks after each phase. The notebook text is in Dutch.
GitHub's notebook viewer does not support the links in its table of contents; to read it
online with working links, open it in
[nbviewer](https://nbviewer.org/github/HKV-products-services/Meteobase/blob/main/scripts/Meteobase_generatie.ipynb).

![Overview of the processing chain](scripts/figuren/Meteobase_keten.png)

---

## Processing chain

| Phase | What happens | Main scripts |
|---|---|---|
| A. Download | Fetch radar (KNMI Data Platform), Dutch hourly and daily stations (KNMI), German stations (DWD) | `scripts/download_data/`, notebook `data_inlezen_python.ipynb` |
| B. Radar preparation | Read the 3-hour radar accumulations, project them to the RD grid (EPSG:28992), combine months into years, derive hourly values from the overlapping 3-hour sums (non-negative least squares), and transpose to one row per hour | `scripts/preprocessing_radar/` |
| C. Clutter filter | Remove ground clutter and anomalous propagation with a Gabella filter plus a static mask per year (Python) | `scripts/run_gabella.py`, `scripts/gabella_filter.py` |
| D. Split per month | Split the yearly radar files into monthly files for the kriging | `scripts/preprocessing_radar/split_radarfiles2months.R` |
| E. Stations | Radar values at the daily stations, downscaling of daily totals to hourly values with the radar, and one station database per year | `scripts/preprocessing_radar/merge_radar_at_stations.R`, `scripts/preprocessing_stations/` |
| F. Kriging | KED per hour, with the radar as drift and spoke correction factors applied to the radar; falls back to IDW or radar only when needed | `scripts/kriging_hires_snel.R`, `scripts/functions/` |
| G. Results | Monthly NetCDF files with hourly grids, plus checks and maps | `scripts/checks/` |

### Clutter filter (phase C)

`run_gabella.py` applies the texture part of the Gabella filter (Gabella & Notarpietro,
2002) to each hourly radar image: a cell is flagged as clutter when too few of its
neighbours have a similar intensity. On top of that, a static mask per year flags cells that
are often marked as clutter or whose annual total is clearly above that of their
surroundings. Flagged cells get the mean of their unflagged neighbours. The analysis scripts
behind these choices are in `scripts/gabella/`.

### Spoke correction (phase F)

Beam blockage near the radars gives radial bands with too little precipitation ("spokes").
Correction factors per cell and year are in `spaken/factoren/` (`spokestats_*`). They are
always ≥ 1. `scripts/preprocessing_corrections/begrens_spaakfactoren.py` limits factors that
would lift a cell clearly above its surroundings; `functions/corrections.R` applies them in
the kriging. For 2017, when KNMI replaced the De Bilt radar by Herwijnen, the Herwijnen
factors are used for the whole year.

### Kriging (phase F)

`kriging_hires_snel.R` interpolates the station data per hour with KED (`gstat`), using the
radar as external drift and an exponential variogram. The decision logic is in
`functions/kriging_core_algorithm.R`:

| Radar | Stations | Result |
|---|---|---|
| Rain | Rain | KED (radar used if KED fails) |
| No rain | Rain | IDW of the stations |
| Rain or no rain | All dry | Radar values |
| Missing | Available | IDW of the stations |
| Available | Missing | Radar values |

Each hour gets a status code that records which branch was used.

---

## Repository structure

```text
Meteobase/
├── LICENSE                       GPL-3.0
├── README-pixi.md                Setting up the pixi environments and VS Code
├── pixi.toml, pixi.lock          R 4.1 environment (default) and Python environment (gabella)
├── locaties/                     Grid definitions, land mask, station lists, radar sites,
│                                 azimuth/distance maps and the clutter/spoke maps of the
│                                 original Meteobase processing
├── spaken/                       Azimuth/distance/spoke maps per radar (De Bilt, Den Helder,
│   │                             Herwijnen) on the 1 km grid
│   └── factoren/                 Spoke and clutter factors per year (spokestats_*, clutterstats_*)
└── scripts/
    ├── Meteobase_generatie.ipynb Main notebook: the whole chain, phases A–G
    ├── verwerking_R.ipynb        Technical log per step (changes, tests, findings)
    ├── download_data/            Phase A: downloads of radar, KNMI and DWD stations
    ├── preprocessing_radar/      Phase B and D: reading, projecting and converting radar data
    ├── run_gabella.py            Phase C: Gabella filter (command line)
    ├── gabella_filter.py         Phase C: filter functions
    ├── gabella/                  Analysis scripts behind the filter settings
    ├── preprocessing_stations/   Phase E: station databases and downscaling (neerschalen.R)
    ├── preprocessing_corrections/  Spoke factors: derivation, orientation and limiting
    ├── kriging_hires_snel.R      Phase F: kriging (used for the 2013–2018 recomputation)
    ├── kriging_hires.R           Original kriging script
    ├── functions/                Kriging core, spoke correction, NetCDF output
    ├── checks/                   Checks per phase and comparisons with the original grids
    │   └── fase_d/               Validation of the recomputed grids 2013–2018
    ├── postprocessing/           NetCDF header adjustments
    ├── hulpmiddelen/             Helpers, e.g. draai_kriging.ps1 to run the kriging for a year
    ├── setup/                    Jupyter kernel registration
    └── figuren/                  Figures used in the notebook
```

The folders `output/` (working files and results) and
`download/` (raw data) are created locally and are not part of the repository.

Some scripts contain the placeholder `<PATH_TO_DATA>`: replace it with the folder that holds
your downloaded data and intermediate results.

---

## Data formats

| Format | Role |
|---|---|
| HDF5 (`.h5`) | Raw KNMI radar accumulations |
| CSV matrix (`.dat`) | Radar per cell: one row per hour, one column per land cell, values in 0.01 mm |
| SQLite (`.db`) | Station metadata and precipitation series per year |
| ASCII grid (`.asc`) | Maps (spoke, distance, azimuth) on the 1 km RD grid |
| NetCDF (`.nc`) | Final hourly precipitation grids per month (RD grid, 0.01 mm) |

---

## Getting started

1. Install [pixi](https://pixi.sh) and set up the environments as described in
   [README-pixi.md](README-pixi.md): an R 4.1 environment for the chain and a Python
   environment `gabella` for the clutter filter and the analysis scripts.
2. Download the data (phase A). The radar download needs a KNMI Data Platform API key,
   read from the environment variable `KNMI_API_KEY` or a `.env` file.
3. Open `scripts/Meteobase_generatie.ipynb` with the kernel **R (Meteobase)**, set the
   years and folders in the settings cell, and run the phases in order.

---

## Dependencies

**R** (4.1, defined in `pixi.toml`): `sp`, `gstat`, `raster`, `rgdal`, `ncdf4`, `hdf5r`,
`RSQLite`, `bigmemory`, `nnls`, `fields`, plus `IRkernel`, `languageserver`, `jsonlite` and
`tidyverse` for VS Code and Jupyter.

**Python** (3.12, environment `gabella` in `pixi.toml`): `numpy`, `scipy`, `pandas`,
`matplotlib`, `pyproj`. The download scripts also use `requests` and `tqdm`.

**Not in the environment:** two packages that some older scripts load are not on
conda-forge.

- `spectralGP` – loaded with `require()` in `kriging_hires.R`, `functions/corrections.R`,
  `preprocessing_radar/detect_spokes_hires.R` and `checks/compare_*.R`.
  `require()` only warns when a package is missing, so the scripts keep running.
- `h5r` – used by `newlandmask_hires.R`. The radar reader of the chain uses `hdf5r`.

---

## Data sources

| Source | Data | Access |
|---|---|---|
| [KNMI](https://www.knmi.nl) | Radar: 3-hour accumulations (`radar_tar_corr_accum_03h`) | [KNMI Data Platform](https://dataplatform.knmi.nl/) API (key required) |
| [KNMI](https://www.knmi.nl) | Dutch stations: automatic (hourly) and manual rain gauges (daily) | KNMI API |
| [DWD](https://www.dwd.de) | German stations (hourly and daily) | Open Data, ZIP files per station: [hourly](https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/hourly/precipitation/historical/), [daily](https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/daily/more_precip/historical/) |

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
