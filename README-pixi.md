# Working with the pixi environment in VS Code

The R environment for Meteobase is defined in `pixi.toml` and locked in `pixi.lock`.
It runs on Windows only and uses R 4.1 (`r-raster` and `r-terra` have no conda-forge build for win-64
that works with newer R).

## Requirements

- [pixi](https://pixi.sh)
- VS Code with the extensions **R** (REditorSupport) and **Jupyter** (Microsoft)

## One-time setup

From the repo root:

    pixi install
    pixi run check-packages
    pixi run install-kernel

`check-packages` should end with `R version 4.1.3 ... - alle pakketten geladen`.
`install-kernel` registers the Jupyter kernel **R (Meteobase)**. Run it again after
moving or re-cloning the repo, because the kernel refers to the absolute path of
`pixi.toml`.

## Starting VS Code

Close all VS Code windows, then from the repo root:

    pixi run code .

R in this environment only works when the environment is activated. Started this
way, VS Code and the R extension inherit the activated environment. Always open the
repo root as the folder, so that `${workspaceFolder}` in `.vscode/settings.json`
points to the folder containing `.pixi`.

## R scripts

Open an `.R` file and press **Ctrl+Enter** to run a line or selection. When the R
extension asks to install the package `sess`, click **Yes**. It isn't on
conda-forge, so pixi can't manage it.

## Notebooks

Open an `.ipynb` file, click **Select Kernel** → **Jupyter Kernel...** →
**R (Meteobase)**.

## Terminal

Use `pixi shell` to activate the environment in a terminal, or prefix single
commands with `pixi run`, e.g. `pixi run Rscript scripts/kriging_hires.R`.

## Python environment for the Gabella filter

`pixi.toml` also defines a separate environment `gabella` (Python 3.12 with numpy,
scipy, pandas, matplotlib and pyproj) for `scripts/run_gabella.py` and the analysis
scripts in `scripts/gabella/`. It is independent of the R environment, so adding it
did not change any R package. Install it once:

    pixi install -e gabella

Run a script with `pixi run -e gabella python scripts/run_gabella.py ...`. The
notebook `scripts/Meteobase_generatie.ipynb` (phase C) calls it this way itself.
Checked 2026-11-09: on the first 300 hours of 2014 its output is byte-identical to
the final run made with the conda environment `agv`.

## Adding packages

    pixi add r-<package>

Commit both `pixi.toml` and `pixi.lock`. Don't use `install.packages()`: packages
installed that way are not in the lock file. R is pinned to 4.1, so pixi refuses
packages that would change it.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Notebook kernel dies immediately | Run `pixi run install-kernel` again and reload VS Code |
| *Failed to get list of R functions … `jsonlite`* | VS Code was not started with `pixi run code .` |
| R terminal does not start | Check that you opened the repo root, and that `pixi install` has run |
| *[sess] Failed to connect to IPC endpoint* | Expected with R 4.1. The newest `processx` for R 4.1 (3.8.4) is probably too old for `sess`. Running code works; plots open in a separate window and the variable overview is not available |
